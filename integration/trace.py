"""Trace fixture descendants without retaining network payloads or raw trace data."""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def trace(argv):
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "sockets"
        result = subprocess.run(["strace", "-f", "-qq", "-s", "0", "-e",
                                 "trace=connect,sendto,sendmsg,sendmmsg", "-o", log, *argv],
                                timeout=300, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode:
            raise SystemExit("Trace target failed or tracing unavailable")
        calls = log.read_text(errors="replace").splitlines()
        ipv4 = [line for line in calls if "AF_INET" in line]
        external = [line for line in ipv4 if 'inet_addr("127.0.0.1")' not in line
                    or re.search(r"htons\(53\)", line)]
        print(json.dumps(dict(calls=len(calls), ip_destinations=len(ipv4),
                              external_or_dns=len(external))))
        if external or not calls:
            raise SystemExit(1)


if __name__ == "__main__":
    trace(sys.argv[1:])
