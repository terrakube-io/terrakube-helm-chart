"""Approve only the API pods observed after the old ReplicaSet has drained."""
import json
import os
import ssl
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPSHandler, ProxyHandler, Request

ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")
MARKER = "terrakube.io/vcs-rollout"


def matches(template, revision, image):
    return (template["metadata"].get("annotations", {}).get(MARKER) == revision
            and any(c["name"] == "terrakube-api" and c["image"] == image
                    for c in template["spec"]["containers"]))


def ready(deployment, revision, image):
    desired = deployment["spec"]["replicas"]
    status = deployment.get("status", {})
    return (desired > 0 and not deployment["metadata"].get("deletionTimestamp")
            and matches(deployment["spec"]["template"], revision, image)
            and status.get("observedGeneration") == deployment["metadata"]["generation"]
            and all(status.get(key) == desired for key in
                    ("replicas", "updatedReplicas", "readyReplicas", "availableReplicas")))


def verify(request, namespace, revision, image):
    base = f"/api/v1/namespaces/{namespace}"
    path = f"/apis/apps/v1/namespaces/{namespace}/deployments/terrakube-api"
    deployment = request(path)
    if not ready(deployment, revision, image):
        return False
    labels = deployment["spec"]["selector"]["matchLabels"]
    selector = ",".join(f"{k}={v}" for k, v in labels.items())
    pods = request(base + "/pods?" + urlencode({"labelSelector": selector}))
    if pods["metadata"].get("continue") or len(pods["items"]) != deployment["spec"]["replicas"]:
        return False
    ids = []
    for pod in pods["items"]:
        if pod["metadata"].get("deletionTimestamp") or not matches(pod, revision, image):
            return False
        if not any(c["type"] == "Ready" and c["status"] == "True"
                   for c in pod.get("status", {}).get("conditions", [])):
            return False
        ids.append(pod["metadata"]["uid"])
    latest = request(path)
    if not ready(latest, revision, image) or any(
            deployment["metadata"][k] != latest["metadata"][k] for k in ("uid", "generation")):
        return False
    request(base + "/configmaps/terrakube-vcs-" + revision,
            {"data": {"approved": "\n".join([revision, *sorted(ids)])}})
    return True


def main():
    context = ssl.create_default_context(cafile=str(ACCOUNT / "ca.crt"))
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context))

    def request(path, patch=None):
        token = (ACCOUNT / "token").read_text().strip()
        headers = {"Authorization": "Bearer " + token}
        data = None
        if patch is not None:
            headers["Content-Type"] = "application/merge-patch+json"
            data = json.dumps(patch).encode()
        req = Request("https://kubernetes.default.svc" + path, data, headers,
                      method="PATCH" if patch else "GET")
        with opener.open(req, timeout=10) as response:
            return json.load(response)

    namespace = (ACCOUNT / "namespace").read_text().strip()
    while True:  # Kubernetes enforces the Job deadline.
        try:
            if verify(request, namespace, os.environ["REVISION"], os.environ["IMAGE"]):
                print("Approved VCS migration for ready API replicas")
                return
        except HTTPError as error:
            print("Kubernetes returned", error.code, flush=True)
        except (URLError, TimeoutError):
            print("Waiting for Kubernetes API", flush=True)
        time.sleep(5)


if __name__ == "__main__":
    main()
