"""Run manually with Docker and the chart's Valkey image available locally."""
import io
import secrets
import subprocess
import tarfile
from contextlib import ExitStack

from test_valkey_security import render


IMAGE = "docker.io/valkey/valkey:9.0.2"
PRIMARY = "test-valkey-0.test-valkey-headless.terrakube.svc.cluster.local"
KEY = "TerrakubeRedisPassword"
REPLICA_KEY = "TerrakubeValkeyReplicationPassword"


def docker(*args, data=None):
    # Never echo rendered credentials, initialization output or server logs.
    return subprocess.run(["docker", *args], input=data, capture_output=True,
                          timeout=60, check=True).stdout.decode().strip()


def fixture():
    resources = render("--set", "valkey.replica.enabled=true,valkey.replica.replicas=1",
                       "--set", "valkey.replica.persistence.size=1Gi")
    pod = resources[("StatefulSet", "test-valkey")]["spec"]["template"]["spec"]
    if pod["containers"][0]["image"] != IMAGE:
        raise RuntimeError("Check the test image against the packaged chart")
    scripts = resources[("ConfigMap", "test-valkey-init-scripts")]["data"]
    passwords = resources[("Secret", "test-valkey-credentials")]["stringData"]
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as archive:
        for name, text in [("init.sh", scripts["init.sh"]),
                           ("check.sh", pod["initContainers"][1]["command"][2]),
                           (KEY, passwords[KEY]), (REPLICA_KEY, passwords[REPLICA_KEY])]:
            entry = tarfile.TarInfo(name)
            content = text.encode()
            entry.size = len(content)
            entry.mode = 0o600
            archive.addfile(entry, io.BytesIO(content))
    return payload.getvalue()


def start(stack, network, index, payload):
    options = ["--network", network, "--user", "1000:1000", "--read-only", "--cap-drop", "ALL",
               "--security-opt", "no-new-privileges", "--memory", "384m", "--pids-limit", "100"]
    if index == 0:
        options += ["--network-alias", PRIMARY]
    for path in ("/tmp", "/data", "/etc/valkey", "/valkey-users-secret"):
        options += ["--tmpfs", f"{path}:rw,nosuid,nodev,noexec,size=32m,uid=1000,gid=1000,mode=0700"]
    cid = docker("run", "--pull=never", "-d", "--rm", *options, "--env", f"POD_INDEX={index}",
                 "--entrypoint", "/bin/sh", IMAGE, "-c", "sleep 240")
    stack.callback(docker, "rm", "-f", cid)
    docker("exec", "-i", cid, "sh", "-ec", """
        cd /tmp
        tar -xf -
        cp TerrakubeRedisPassword /valkey-users-secret/
        target=/valkey-users-secret/TerrakubeValkeyReplicationPassword
        if sh -e init.sh; then exit 11; fi
        for value in '' 'bad value' "$(cat TerrakubeRedisPassword)"; do
            printf '%s' "$value" > "$target"
            sh -e init.sh
            if sh -e check.sh; then exit 12; fi
        done
        cp TerrakubeValkeyReplicationPassword "$target"
        sh -e init.sh
        sh -e check.sh
    """, data=payload)
    docker("exec", "-d", cid, "sh", "-ec",
           "exec valkey-server /data/conf/valkey.conf >/tmp/server.log 2>&1")
    return cid


def verify(cid, commands):
    docker("exec", cid, "sh", "-ec", """
        export VALKEYCLI_AUTH="$(cat /valkey-users-secret/TerrakubeRedisPassword)"
        cli() { valkey-cli --raw "$@" 2>&1; }
        for i in $(seq 1 30); do [ "$(cli PING)" = PONG ] && break; sleep 1; done
        test "$(cli PING)" = PONG
        cli INFO server | grep -q 'valkey_version:'
        cli REPLCONF listening-port 0 | grep -q NOPERM
        cli CONFIG GET maxmemory | grep -q NOPERM
        cli ACL WHOAMI | grep -q NOPERM
    """ + commands)


def main():
    payload = fixture()
    with ExitStack() as stack:
        network = docker("network", "create", "--internal", "tk-valkey-" + secrets.token_hex(6))
        stack.callback(docker, "network", "rm", network)
        primary = start(stack, network, 0, payload)
        verify(primary, """
            test "$(cli SET tk:sync first)" = OK
            export VALKEYCLI_AUTH="$(cat /valkey-users-secret/TerrakubeValkeyReplicationPassword)"
            test "$(cli --user replica PING)" = PONG
            cli --user replica GET tk:sync | grep -q NOPERM
            cli --user replica SET tk:sync invalid | grep -q NOPERM
            cli --user replica INFO | grep -q NOPERM
        """)
        print("PASS credential checks and separate application and replication permissions")
        secondary = start(stack, network, 1, payload)
        verify(secondary, """
            for i in $(seq 1 25); do
                cli INFO replication | grep -q 'master_link_status:up' && break
                sleep 1
            done
            cli INFO replication | grep -q 'master_link_status:up'
            test "$(cli GET tk:sync)" = first
            cli SET tk:sync invalid | grep -q READONLY
        """)
        verify(primary, 'test "$(cli SET tk:sync second)" = OK')
        verify(secondary, """
            for i in $(seq 1 10); do [ "$(cli GET tk:sync)" = second ] && break; sleep 1; done
            test "$(cli GET tk:sync)" = second
        """)
        print("PASS initial synchronization, read-only replica and subsequent writes")


if __name__ == "__main__":
    main()
