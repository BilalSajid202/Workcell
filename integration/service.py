"""Reference backend. Each command runs in one of Workcell's four service containers."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

PG = Path("/usr/lib/postgresql/15/bin")
DATA = Path("/var/lib/postgresql/data")
HOST = "127.0.0.1"
QUEUE = os.environ["WORKCELL_QUEUE"]
DATABASE = os.environ["WORKCELL_DATABASE"]
PENDING = QUEUE + ":pending"
DRAINING = QUEUE + ":draining"
READY = Path("/tmp/worker-ready")


def password(service):
    return Path(os.environ["WORKCELL_" + service.upper() + "_FILE"]).read_text().strip()


def connect(db=DATABASE, host=HOST):
    import psycopg
    return psycopg.connect(host=host, dbname=db, user="workcell", password=password("postgres"),
                           autocommit=True, connect_timeout=3)


def postgres():
    if not (DATA / "PG_VERSION").exists():
        subprocess.run([PG / "initdb", "-D", DATA, "--username=workcell", "--auth=scram-sha-256",
                        "--pwfile=" + os.environ["WORKCELL_POSTGRES_FILE"], "--no-locale", "-E", "UTF8"],
                       check=True, timeout=30)
    # Bootstrap via a private socket before accepting TCP connections. Repeat safely
    # if the initial run stopped between initdb and schema creation.
    if not (DATA / "workcell-initialized").exists():
        ctl = [PG / "pg_ctl", "-D", DATA, "-w", "-t", "15"]
        subprocess.run([*ctl, "-o", "-k /tmp -c listen_addresses=''", "start"], check=True, timeout=20)
        try:
            from psycopg import sql
            with connect("postgres", "/tmp") as conn:
                if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DATABASE,)).fetchone():
                    conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
            with connect(DATABASE, "/tmp") as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS jobs (marker integer PRIMARY KEY, queue text NOT NULL)")
            (DATA / "workcell-initialized").touch()
        finally:
            subprocess.run([*ctl, "-m", "fast", "stop"], check=True, timeout=20)
    os.execl(PG / "postgres", str(PG / "postgres"), "-D", str(DATA), "-k", "/tmp", "-h", HOST)


def broker():
    from redis import Redis
    return Redis(host=HOST, password=password("redis"), socket_connect_timeout=2, socket_timeout=3)


def redis_server():
    # Store only a Redis ACL password digest on private tmpfs.
    digest = hashlib.sha256(password("redis").encode()).hexdigest()
    Path("/tmp/users.acl").write_text("user default on #" + digest + " ~* &* +@all\n")
    os.execl("/usr/bin/redis-server", "redis-server", "--bind", HOST, "--aclfile", "/tmp/users.acl",
             "--dir", "/data", "--appendonly", "yes", "--appendfsync", "always", "--save", "")


def application():
    from celery import Celery
    app = Celery("workcell", broker=f"redis://:{password('redis')}@{HOST}:6379/0")
    app.conf.update(task_default_queue=QUEUE, task_ignore_result=True, task_acks_late=True,
                    worker_prefetch_multiplier=1, accept_content=["json"],
                    broker_transport_options={"visibility_timeout": 60})

    @app.task(name="workcell.store", bind=True)
    def store(task, marker):
        client = broker()
        # The integration runner can hold a real job in flight for the drain test.
        if client.exists(QUEUE + ":hold"):
            client.set(QUEUE + ":active", 1, ex=90)
            while client.exists(QUEUE + ":hold"):
                time.sleep(.1)
            client.delete(QUEUE + ":active")
        with connect() as conn:
            conn.execute("INSERT INTO jobs VALUES (%s,%s) ON CONFLICT DO NOTHING", (marker, QUEUE))
        client.srem(PENDING, task.request.id)

    return app


def worker():
    from celery.signals import worker_ready
    app = application()

    @worker_ready.connect(weak=False)
    def online(**kwargs):
        broker().delete(DRAINING)
        READY.touch()

    app.worker_main(["worker", "--pool=solo", "--concurrency=1", "--without-gossip", "--without-mingle",
                     "--without-heartbeat", "--hostname=worker@localhost", "--queues=" + QUEUE,
                     "--loglevel=ERROR"])


def drain():
    # The same atomic gate protects job admission in web(). A refused stop must
    # leave the producer open. Any unacknowledged application work fails closed.
    return broker().eval("""
        if redis.call('SCARD',KEYS[1]) > 0 or redis.call('LLEN',KEYS[2]) > 0 then return 0 end
        redis.call('SET',KEYS[3],'1')
        return 1
    """, 3, PENDING, QUEUE, DRAINING)


def web():
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from uuid import uuid4
    app = application()
    client = broker()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/jobs" or self.headers.get("Content-Length") not in map(str, range(1, 10)):
                return self.send_error(400)
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            if not raw.isdigit():
                return self.send_error(400)
            ident = uuid4().hex
            if not client.eval("""
                if redis.call('EXISTS',KEYS[1]) == 1 then return 0 end
                return redis.call('SADD',KEYS[2],ARGV[1])
            """, 2, DRAINING, PENDING, ident):
                return self.send_error(409)
            app.send_task("workcell.store", args=[int(raw)], queue=QUEUE, task_id=ident)
            self.send_response(202)
            self.end_headers()

        def do_GET(self):
            with connect() as conn:
                rows = conn.execute("SELECT marker,queue FROM jobs ORDER BY marker").fetchall()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(rows).encode())

    HTTPServer((HOST, 8080), Handler).serve_forever()


def healthy(service):
    if service == "postgres":
        with connect() as conn:
            return conn.execute("SELECT current_database()").fetchone()[0] == DATABASE
    if service == "web":
        from http.client import HTTPConnection
        sock = HTTPConnection(HOST, 8080, timeout=2)
        sock.request("GET", "/jobs")
        return sock.getresponse().status == 200
    if service == "worker" and not READY.exists():
        return False
    return broker().ping()


if __name__ == "__main__":
    os.umask(0o077)
    command, service, *args = sys.argv[1:]
    if command == "health":
        raise SystemExit(0 if healthy(service) else 1)
    if command == "idle":
        raise SystemExit(0 if drain() else 1)
    if command == "start":
        if args and service == "redis":
            time.sleep(int(args[0]))
        {"postgres": postgres, "redis": redis_server, "web": web, "worker": worker}[service]()
    else:
        raise SystemExit(2)
