"""Run: python3 lab4/check.py. Briefly stops the lab4 database and restarts the app."""

import json
import socket
import subprocess
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


KUBECTL = ["kubectl", "--context", "lab3", "-n", "lab4"]
NETWORK_ERRORS = (URLError, TimeoutError, ConnectionError, socket.timeout)


def kubectl(*args):
    return subprocess.check_output([*KUBECTL, *args], text=True).strip()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def request(path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = Request("http://127.0.0.1:18084" + path, data=body, method=method,
                  headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=10) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def wait_ready(timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            code, body = request("/ready")
            if code == 200 and json.loads(body)["status"] == "ready":
                return
        except NETWORK_ERRORS:
            pass
        time.sleep(1)
    raise RuntimeError("Application did not become ready")


def forward_port():
    return subprocess.Popen([*KUBECTL, "port-forward", "svc/planner", "18084:8080"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def check_init():
    pods = json.loads(kubectl("get", "pods", "-l", "app=planner", "-o", "json"))["items"]
    pod = next(p for p in pods if not p["metadata"].get("deletionTimestamp"))
    status = next(s for s in pod["status"]["initContainerStatuses"] if s["name"] == "init-db")
    require(status["state"].get("terminated", {}).get("exitCode") == 0,
            "Init container did not complete successfully")
    require(pod["spec"]["containers"][0]["image"] == "study-planner:lab4",
            "Application is not using the custom image")


def tasks():
    code, body = request("/api/tasks")
    require(code == 200, "Cannot list tasks")
    return json.loads(body)["tasks"]


def main():
    for name in ("postgres", "planner"):
        print(kubectl("rollout", "status", f"deployment/{name}", "--timeout=300s"))
    check_init()
    deployments = json.loads(kubectl("get", "deployments", "-o", "json"))["items"]
    require(len(deployments) == 2, "Expected two deployments")
    for deployment in deployments:
        labels = deployment["spec"]["template"]["metadata"]["labels"]
        require(labels.get("lab") == "lab4" and
                labels.get("app.kubernetes.io/part-of") == "study-planner",
                "Additional labels are missing")
    print("PASS: two deployments, custom image, successful init and additional labels", flush=True)

    forward = forward_port()
    database_stopped = False
    task_id = None
    try:
        wait_ready()
        for path in ("/", "/static/app.js", "/static/style.css", "/health"):
            require(request(path)[0] == 200, f"Cannot load {path}")
        payload = {"title": "lab4-check-" + uuid.uuid4().hex,
                   "course": "Kubernetes", "priority": "high", "due_date": "2026-12-10"}
        code, body = request("/api/tasks", "POST", payload)
        require(code == 201, f"Create failed: {body!r}")
        created = json.loads(body)
        task_id = created["id"]
        require(created["title"] == payload["title"], "Created task differs")
        code, body = request(f"/api/tasks/{task_id}/complete", "POST")
        require(code == 200 and json.loads(body)["status"] == "done", "Complete failed")
        require(any(t["id"] == task_id and t["status"] == "done" for t in tasks()), "Task missing")
        print("PASS: web interface, static files, create, list and complete", flush=True)

        database_stopped = True
        print(kubectl("scale", "deployment/postgres", "--replicas=0"))
        kubectl("wait", "--for=delete", "pod", "-l", "app=postgres", "--timeout=120s")
        require(request("/health")[0] == 200, "Liveness failed without database")
        require(request("/ready")[0] == 503, "Readiness should fail without database")
        require(request("/api/tasks")[0] == 503, "API should report unavailable database")
        kubectl("wait", "--for=condition=Ready=false", "pod", "-l", "app=planner", "--timeout=45s")
        print("PASS: database outage keeps server alive and makes Pod not ready", flush=True)

        print(kubectl("scale", "deployment/postgres", "--replicas=1"))
        kubectl("rollout", "status", "deployment/postgres", "--timeout=180s")
        database_stopped = False
        wait_ready()
        kubectl("wait", "--for=condition=Ready", "pod", "-l", "app=planner", "--timeout=45s")
        require(any(t["id"] == task_id and t["status"] == "done" for t in tasks()),
                "Task lost after database Pod recreation")
        print("PASS: PostgreSQL scale 1 -> 0 -> 1 preserves data and readiness recovers", flush=True)

        forward.terminate()
        forward.wait(timeout=10)
        print(kubectl("rollout", "restart", "deployment/planner"))
        kubectl("rollout", "status", "deployment/planner", "--timeout=180s")
        check_init()
        forward = forward_port()
        wait_ready()
        require(any(t["id"] == task_id and t["status"] == "done" for t in tasks()),
                "Task lost after application restart")
        code, body = request(f"/api/tasks/{task_id}", "DELETE")
        require(code == 200 and json.loads(body)["deleted"], "Delete failed")
        require(all(t["id"] != task_id for t in tasks()), "Deleted task still present")
        task_id = None
        print("PASS: application restart repeats init safely; delete works", flush=True)
    finally:
        if database_stopped:
            kubectl("scale", "deployment/postgres", "--replicas=1")
            kubectl("rollout", "status", "deployment/postgres", "--timeout=180s")
        if task_id is not None and forward.poll() is None:
            try:
                request(f"/api/tasks/{task_id}", "DELETE")
            except NETWORK_ERRORS:
                pass
        forward.terminate()
        forward.wait(timeout=10)


if __name__ == "__main__":
    main()
