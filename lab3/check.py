"""Check the deployed lab3 cluster: python3 lab3/check.py.

Briefly stops PostgreSQL and restarts Nextcloud to check data persistence.
"""

import base64
import json
import socket
import subprocess
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


KUBECTL = ["kubectl", "--context", "lab3", "-n", "lab3"]
NETWORK_ERRORS = (URLError, TimeoutError, ConnectionError, socket.timeout)


def kubectl(*args):
    return subprocess.check_output([*KUBECTL, *args], text=True).strip()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    for name in ("postgres", "nextcloud"):
        print(kubectl("rollout", "status", f"deployment/{name}", "--timeout=600s"))
    config = json.loads(kubectl("get", "configmap", "nextcloud-configmap", "-o", "json"))["data"]
    secret = json.loads(kubectl("get", "secret", "nextcloud-secret", "-o", "json"))["data"]
    password = base64.b64decode(secret["NEXTCLOUD_ADMIN_PASSWORD"]).decode()
    auth = base64.b64encode(f'{config["NEXTCLOUD_ADMIN_USER"]}:{password}'.encode()).decode()
    credentials = {"Authorization": f"Basic {auth}"}
    forward = subprocess.Popen([*KUBECTL, "port-forward", "svc/nextcloud", "18083:80"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def request(path, method="GET", data=None):
        req = Request("http://127.0.0.1:18083" + path, data=data,
                      method=method, headers=credentials)
        try:
            with urlopen(req, timeout=15) as response:
                return response.status, response.read()
        except HTTPError as exc:
            return exc.code, exc.read()

    def wait_http(path, expected=None, timeout=90):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                code, body = request(path)
                if code == 200 and (expected is None or body == expected):
                    return body
            except NETWORK_ERRORS:
                pass
            time.sleep(2)
        raise RuntimeError(f"HTTP check failed: {path}")

    filename = "lab3-check-" + uuid.uuid4().hex + ".txt"
    path = f'/remote.php/dav/files/{config["NEXTCLOUD_ADMIN_USER"]}/{filename}'
    payload = b"Lab3: Nextcloud and PostgreSQL persistence check.\n"
    database_stopped = False
    try:
        status = json.loads(wait_http("/status.php"))
        require(status["installed"] and not status["maintenance"], "Nextcloud is not installed")
        dbtype = kubectl("exec", "deployment/nextcloud", "--", "runuser", "-u", "www-data",
                         "--", "php", "occ", "config:system:get", "dbtype")
        require(dbtype == "pgsql", f"Expected PostgreSQL, got {dbtype}")
        print("PASS: Nextcloud is installed and uses PostgreSQL", flush=True)
        require(request(path, "PUT", payload)[0] == 201, "WebDAV upload failed")
        wait_http(path, payload)
        print("PASS: authenticated upload and download", flush=True)

        database_stopped = True
        print(kubectl("scale", "deployment/postgres", "--replicas=0"))
        kubectl("wait", "--for=delete", "pod", "-l", "app=postgres", "--timeout=120s")
        try:
            code, _ = request(path)
            require(code >= 500, "Expected database outage to make WebDAV unavailable")
        except NETWORK_ERRORS:
            # With no database endpoints, PHP may wait for its connection timeout.
            pass
        print(kubectl("scale", "deployment/postgres", "--replicas=1"))
        kubectl("rollout", "status", "deployment/postgres", "--timeout=180s")
        database_stopped = False
        wait_http(path, payload)
        print("PASS: PostgreSQL scale 1 -> 0 -> 1 preserves data", flush=True)

        # port-forward is tied to the old Pod; restart it after the rollout.
        forward.terminate()
        forward.wait(timeout=10)
        print(kubectl("rollout", "restart", "deployment/nextcloud"))
        kubectl("rollout", "status", "deployment/nextcloud", "--timeout=300s")
        forward = subprocess.Popen([*KUBECTL, "port-forward", "svc/nextcloud", "18083:80"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_http(path, payload)
        require(request(path, "DELETE")[0] == 204, "Cannot remove test file")
        print("PASS: Nextcloud restart preserves files; test file removed", flush=True)
    finally:
        if database_stopped:
            kubectl("scale", "deployment/postgres", "--replicas=1")
        forward.terminate()
        forward.wait(timeout=10)


if __name__ == "__main__":
    main()
