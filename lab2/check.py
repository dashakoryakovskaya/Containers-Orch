"""Run with python3 check.py. Requires Docker Compose and free lab2 container names.

Uses a separate Compose project and deletes only its own test data on completion.
"""

import json
import subprocess
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
PROJECT = "lab2-check-" + uuid.uuid4().hex[:8]
COMPOSE = ["docker", "compose", "--project-name", PROJECT]


def run(*args, capture=False, check=True):
    return subprocess.run(
        args, cwd=ROOT, check=check, text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )


def compose(*args, **kwargs):
    return run(*COMPOSE, *args, **kwargs)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def request(base, path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = Request(base + path, data=body, method=method,
                  headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=5) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def wait_ready(base, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            status, body = request(base, "/ready")
            if status == 200 and json.loads(body)["status"] == "ready":
                return
        except (URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(1)
    raise RuntimeError("Application did not become ready")


def state(name):
    return json.loads(run("docker", "inspect", name, capture=True).stdout)[0]["State"]


def main():
    compose("config", "--quiet")
    for name in ("lab2-db", "lab2-init", "lab2-app"):
        exists = run("docker", "container", "inspect", name,
                     capture=True, check=False).returncode == 0
        require(not exists, f"Container {name} already exists; stop its project first")

    config = json.loads(compose("config", "--format", "json", capture=True).stdout)
    port = config["services"]["app"]["ports"][0]["published"]
    base = f"http://127.0.0.1:{port}"

    try:
        compose("up", "-d", "--build")
        wait_ready(base)
        init = state("lab2-init")
        require(init["Status"] == "exited" and init["ExitCode"] == 0,
                "Init did not finish successfully")
        for name in ("lab2-db", "lab2-app"):
            deadline = time.monotonic() + 60
            while state(name).get("Health", {}).get("Status") != "healthy":
                require(time.monotonic() < deadline, f"{name} is not healthy")
                time.sleep(1)
        print("PASS: init completed; database and application are healthy", flush=True)

        for path in ("/", "/static/app.js", "/static/style.css", "/health"):
            require(request(base, path)[0] == 200, f"Cannot load {path}")
        payload = {"title": "Compose integration check", "course": "Containers",
                   "priority": "high", "due_date": "2026-12-10"}
        status, body = request(base, "/api/tasks", "POST", payload)
        require(status == 201, f"Create failed: {body!r}")
        task = json.loads(body)
        task_id = task["id"]
        require(task["title"] == payload["title"], "Created task differs")
        status, body = request(base, f"/api/tasks/{task_id}/complete", "POST")
        require(status == 200 and json.loads(body)["status"] == "done", "Complete failed")
        print("PASS: web interface, static assets, create and complete", flush=True)

        compose("down")
        compose("up", "-d")
        wait_ready(base)
        status, body = request(base, "/api/tasks")
        tasks = json.loads(body)["tasks"]
        require(status == 200 and any(t["id"] == task_id and t["status"] == "done"
                                     for t in tasks), "Task lost after recreation")
        print("PASS: data survives container recreation; init is repeatable", flush=True)

        compose("stop", "db")
        require(request(base, "/health")[0] == 200, "HTTP process stopped with database")
        require(request(base, "/ready")[0] == 503, "Readiness should fail without database")
        require(request(base, "/api/tasks")[0] == 503, "API should report unavailable database")
        compose("start", "db")
        wait_ready(base)
        print("PASS: database outage is reported and application recovers", flush=True)

        status, body = request(base, f"/api/tasks/{task_id}", "DELETE")
        require(status == 200 and json.loads(body)["deleted"], "Delete failed")
        tasks = json.loads(request(base, "/api/tasks")[1])["tasks"]
        require(all(t["id"] != task_id for t in tasks), "Deleted task still present")
        print("PASS: delete; all integration checks passed", flush=True)
    except BaseException:
        compose("ps", "-a", check=False)
        compose("logs", "--no-color", "--tail", "100", check=False)
        raise
    finally:
        compose("down", "--volumes", "--remove-orphans", check=False)


if __name__ == "__main__":
    main()
