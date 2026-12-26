"""Opt-in Docker transport checks. Uses only locally inspected immutable IDs."""
from concurrent.futures import ThreadPoolExecutor
import json
import secrets
import subprocess
import time


def docker(*args):
    return subprocess.run(["docker", *args], check=True, capture_output=True,
                          timeout=45, text=True).stdout.strip()


def local_id(image):
    return docker("image", "inspect", "--format", "{{.Id}}", image)


def main():
    pg, client = local_id("postgres:16-alpine"), local_id("python:3.12-alpine")
    run = secrets.token_hex(16)
    label = "workcell.fixture=" + run
    start = time.monotonic()

    def launch(i):
        cid = docker("run", "--pull=never", "-d", "--network=none", "--label", label,
                     "--memory=512m", "--log-driver=none",
                     "-e", "POSTGRES_HOST_AUTH_METHOD=trust", pg)
        for _ in range(60):
            try:
                docker("exec", cid, "pg_isready", "-h", "127.0.0.1", "-U", "postgres")
                break
            except subprocess.CalledProcessError:
                time.sleep(.3)
        else:
            raise TimeoutError("postgres")
        state = json.loads(docker("inspect", cid))[0]
        assert state["HostConfig"]["NetworkMode"] == "none"
        assert not state["HostConfig"]["PortBindings"]
        assert set(state["NetworkSettings"]["Networks"]) == {"none"}
        docker("exec", cid, "psql", "-U", "postgres", "-c",
               f"create table marker(val int); insert into marker values ({i})")
        return cid

    def check(pair):
        i, cid = pair
        assert docker("exec", cid, "psql", "-U", "postgres", "-Atc", "select val from marker") == str(i)
        probe = """import socket,os
assert os.listdir('/sys/class/net') == ['lo']
assert not os.path.exists('/var/run/docker.sock')
s=socket.create_connection(('127.0.0.1',5432),2)
s.close()
"""
        docker("run", "--rm", "--pull=never", "--label", label, "--network=container:" + cid,
               "--read-only", "--cap-drop=ALL", client, "python", "-c", probe)

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            cells = list(pool.map(launch, range(4)))
            elapsed = time.monotonic() - start
            list(pool.map(check, enumerate(cells)))
            docker("restart", cells[0])
            for _ in range(40):
                try:
                    check((0, cells[0]))
                    break
                except subprocess.CalledProcessError:
                    time.sleep(.25)
            else:
                raise TimeoutError("restart")
            print(json.dumps(dict(postgres=pg, client=client, seconds=round(elapsed, 3),
                                  cells=len(cells), port=5432, restart=True)))
    finally:
        owned = docker("ps", "-aq", "--no-trunc", "--filter", "label=" + label).splitlines()
        for cid in owned:
            state = json.loads(docker("inspect", cid))[0]
            if state["Id"] == cid and state["Config"]["Labels"].get("workcell.fixture") == run:
                docker("rm", "-fv", cid)


if __name__ == "__main__":
    main()
