"""Produce a reviewed four-service recipe from a locally staged image ID."""
import json
import re
import sys


def recipe(image):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected an immutable local image ID")
    python = ["/usr/local/bin/python", "/opt/cell/service.py"]
    services = {s: dict(image=image, memory_mb=512, command=[*python, "start", s],
                        health=[*python, "health", s]) for s in ("postgres", "redis", "worker", "web")}
    services["worker"]["idle"] = [*python, "idle", "worker"]
    return services


if __name__ == "__main__":
    print(json.dumps(recipe(sys.argv[1]), indent=2))
