"""Render the chart and check the bundled Valkey security boundary."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


CHART = Path(__file__).resolve().parents[1] / "charts/terrakube"
ACL = ("~* &* +@read +@write +@connection +@transaction +@scripting "
       "+@pubsub -@admin -@dangerous +info")
REPLICA_KEY = "TerrakubeValkeyReplicationPassword"


def helm(*arguments, release="test", namespace="terrakube", check=True):
    return subprocess.run([
        os.getenv("HELM", "helm"), "template", release, str(CHART),
        "--namespace", namespace, *arguments,
    ], check=check, capture_output=True, text=True)


def render(*arguments, release="test", namespace="terrakube"):
    output = helm(*arguments, release=release, namespace=namespace).stdout
    return {(document["kind"], document["metadata"]["name"]): document
            for document in yaml.safe_load_all(output) if document}


def env_from_names(deployment):
    sources = deployment["spec"]["template"]["spec"]["containers"][0]["envFrom"]
    return [source["secretRef"]["name"] for source in sources if "secretRef" in source]


def password_env(deployment):
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    return [entry["valueFrom"]["secretKeyRef"] for entry in container.get("env") or []
            if entry["name"] == "TerrakubeRedisPassword"]


class ValkeySecurityTest(unittest.TestCase):
    def test_fresh_install_uses_owned_random_secret_and_fixed_acl(self):
        resources = render()
        secret = resources[("Secret", "test-valkey-credentials")]
        password = secret["stringData"]["TerrakubeRedisPassword"]
        self.assertEqual(len(password), 64)
        self.assertTrue(password.isalnum())
        self.assertNotEqual(password, "7p9iWVeRV4S944")
        self.assertEqual(secret["metadata"]["annotations"], {
            "helm.sh/resource-policy": "keep",
            "meta.helm.sh/release-name": "test",
            "meta.helm.sh/release-namespace": "terrakube",
        })

        init = resources[("ConfigMap", "test-valkey-init-scripts")]["data"]["init.sh"]
        self.assertIn(f'user default on #$PASSHASH {ACL}"', init)
        self.assertNotIn("+@all", init)
        self.assertNotIn("user replica", init)
        self.assertNotIn(REPLICA_KEY, secret["stringData"])
        self.assertLess(init.index("+@pubsub"), init.index("-@admin -@dangerous"))

    def test_upgrade_preserves_only_info_after_category_denials(self):
        overlay = CHART.parents[1] / "examples/valkey-upgrade.yaml"
        resources = render("--values", str(overlay))
        init = resources[("ConfigMap", "test-valkey-init-scripts")]["data"]["init.sh"]
        self.assertIn(f'user default on #$PASSHASH {ACL}"', init)
        acl_line = next(line for line in init.splitlines() if "user default on #" in line)
        grants = acl_line.split("-@dangerous ", 1)[1].split('"', 1)[0]
        self.assertEqual(grants, "+info")

    def test_consumers_share_only_the_release_secret(self):
        resources = render()
        api = resources[("Deployment", "terrakube-api")]
        executor = resources[("Deployment", "terrakube-executor")]
        valkey = resources[("Deployment", "test-valkey")]
        self.assertEqual(password_env(api), [
            {"name": "test-valkey-credentials", "key": "TerrakubeRedisPassword"},
        ])
        self.assertNotIn("test-valkey-credentials", env_from_names(api))

        raw_secret = next(volume for volume in executor["spec"]["template"]["spec"]["volumes"]
                          if volume["name"] == "raw-secret")
        projected = [source["secret"]["name"]
                     for source in raw_secret["projected"]["sources"]]
        self.assertIn("test-valkey-credentials", projected)
        self.assertEqual(raw_secret["projected"]["sources"][-1]["secret"]["items"], [
            {"key": "TerrakubeRedisPassword", "path": "TerrakubeRedisPassword"},
        ])

        users_secret = next(volume for volume in valkey["spec"]["template"]["spec"]["volumes"]
                            if volume["name"] == "valkey-users-secret")
        self.assertEqual(users_secret["secret"]["secretName"], "test-valkey-credentials")

    def test_consumers_follow_service_overrides(self):
        resources = render("--set", "valkey.fullnameOverride=team-cache",
                           "--set", "valkey.service.port=6380")
        self.assertIn(("Secret", "team-cache-credentials"), resources)
        for consumer in ("api", "executor"):
            settings = resources[("ConfigMap", f"terrakube-{consumer}-config")]["data"]
            self.assertEqual(settings["TerrakubeRedisHostname"], "team-cache")
            self.assertEqual(settings["TerrakubeRedisPort"], "6380")

    def test_published_package_uses_correct_secret_in_both_workloads(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = os.getenv("HELM", "helm")
            subprocess.run([binary, "package", str(CHART), "--destination", directory],
                           check=True, capture_output=True)
            chart = next(Path(directory).glob("*.tgz"))
            for replica, kind in ((False, "Deployment"), (True, "StatefulSet")):
                for external in (False, True):
                    with self.subTest(replica=replica, external=external):
                        secret = "managed-cache" if external else "sample-valkey-credentials"
                        args = [binary, "template", "sample", str(chart),
                                "--set", "valkey.replica.persistence.size=1Gi",
                                "--set", f"valkey.replica.enabled={str(replica).lower()}"]
                        if external:
                            args += ["--set", "valkey.auth.createSecret=false",
                                     "--set", f"valkey.auth.usersExistingSecret={secret}"]
                        raw = subprocess.check_output(args, text=True)
                        self.assertNotIn("@release", raw)
                        resources = {(doc["kind"], doc["metadata"]["name"]): doc
                                     for doc in yaml.safe_load_all(raw) if doc}
                        self.assertEqual(("Secret", secret) in resources, not external)
                        script = resources[("ConfigMap", "sample-valkey-init-scripts")]["data"]["init.sh"]
                        self.assertEqual('user replica on #$PASSHASH -@all +psync +replconf +ping"'
                                         in script, replica)
                        self.assertEqual("masteruser replica" in script, replica)
                        self.assertIn(f'user default on #$PASSHASH {ACL}"', script)
                        if not external:
                            data = resources[("Secret", secret)]["stringData"]
                            self.assertEqual(REPLICA_KEY in data, replica)
                            if replica:
                                self.assertEqual(len(data[REPLICA_KEY]), 64)
                                self.assertNotEqual(data["TerrakubeRedisPassword"], data[REPLICA_KEY])
                        for name in ("terrakube-api", "terrakube-executor"):
                            consumer = resources[("Deployment", name)]
                            self.assertNotIn(REPLICA_KEY, str(consumer))
                            self.assertNotIn(secret, env_from_names(consumer))
                        pod = resources[(kind, "sample-valkey")]["spec"]["template"]["spec"]
                        self.assertEqual(REPLICA_KEY in pod["initContainers"][1]["command"][2], replica)
                        self.assertEqual([v["secret"]["secretName"] for v in pod["volumes"]
                                          if v["name"] == "valkey-users-secret"], [secret])
                        self.assertEqual([c["name"] for c in pod["initContainers"]], [
                            "sample-valkey-init", "check-valkey-credential",
                        ])
                        self.assertEqual(pod["initContainers"][1]["image"],
                                         pod["containers"][0]["image"])
                        self.assertEqual(password_env(resources[("Deployment", "terrakube-api")]),
                                         [{"key": "TerrakubeRedisPassword", "name": secret}])

    def test_replica_permissions_and_credentials_cannot_be_reassigned(self):
        for override in (
            "valkey.replica.replicationUser=default",
            "valkey.auth.aclUsers.replica.passwordKey=TerrakubeRedisPassword",
            "valkey.auth.aclUsers.replica.password=inline",
            "valkey.auth.aclUsers.replica.permissions=+@all",
            f"valkey.auth.aclUsers.default.permissions={ACL} +psync",
        ):
            for flags in ([], ["--skip-schema-validation"]):
                with self.subTest(override=override, flags=flags):
                    result = helm(*flags, "--set", "valkey.replica.enabled=true",
                                  "--set", "valkey.replica.persistence.size=1Gi",
                                  "--set-string", override, check=False)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn("unknown flag", result.stderr)

    def test_network_policy_selects_dependency_labels_and_port(self):
        resources = render(
            "--set", "valkey.nameOverride=cache",
            "--set", "valkey.service.port=6380",
        )
        policy = resources[("NetworkPolicy", "test-valkey-access")]["spec"]
        self.assertEqual(policy["podSelector"]["matchLabels"], {
            "app.kubernetes.io/name": "cache",
            "app.kubernetes.io/instance": "test",
        })
        allowed = [rule["from"][0]["podSelector"]["matchLabels"]
                   for rule in policy["ingress"]]
        self.assertEqual(len(allowed), 3)
        self.assertIn({
            "app.kubernetes.io/name": "terrakube",
            "app.kubernetes.io/instance": "test",
            "app.kubernetes.io/component": "terrakube-api",
        }, allowed)
        self.assertIn({
            "app.kubernetes.io/name": "terrakube",
            "app.kubernetes.io/instance": "test",
            "app.kubernetes.io/component": "terrakube-executor",
        }, allowed)
        self.assertIn({
            "app.kubernetes.io/name": "cache",
            "app.kubernetes.io/instance": "test",
        }, allowed)
        self.assertNotIn({}, allowed)
        self.assertTrue(all(rule["ports"] == [{"protocol": "TCP", "port": 6380}]
                            for rule in policy["ingress"]))

        valkey = resources[("Deployment", "test-cache")]
        container_port = valkey["spec"]["template"]["spec"]["containers"][0]["ports"][0]
        self.assertEqual(container_port, {
            "name": "tcp", "containerPort": 6380, "protocol": "TCP",
        })
        service = resources[("Service", "test-cache")]
        self.assertEqual(service["spec"]["ports"][0]["targetPort"], "tcp")

    def test_releases_have_distinct_secrets_and_policy_selectors(self):
        alpha = render(release="alpha")
        beta = render(release="beta")
        self.assertIn(("Secret", "alpha-valkey-credentials"), alpha)
        self.assertIn(("Secret", "beta-valkey-credentials"), beta)
        self.assertNotIn(("Secret", "beta-valkey-credentials"), alpha)

        alpha_policy = alpha[("NetworkPolicy", "alpha-valkey-access")]["spec"]
        beta_policy = beta[("NetworkPolicy", "beta-valkey-access")]["spec"]
        self.assertEqual(alpha_policy["podSelector"]["matchLabels"]
                         ["app.kubernetes.io/instance"], "alpha")
        self.assertEqual(beta_policy["podSelector"]["matchLabels"]
                         ["app.kubernetes.io/instance"], "beta")
        self.assertTrue(all(rule["from"][0]["podSelector"]["matchLabels"]
                            ["app.kubernetes.io/instance"] == "alpha"
                            for rule in alpha_policy["ingress"]))

    def test_operator_managed_secret_renders_offline_and_is_not_created(self):
        resources = render(
            "--is-upgrade",
            "--set", "valkey.auth.createSecret=false",
            "--set", "valkey.auth.usersExistingSecret=managed-valkey",
        )
        self.assertNotIn(("Secret", "managed-valkey"), resources)
        self.assertEqual(password_env(resources[("Deployment", "terrakube-api")]),
                         [{"key": "TerrakubeRedisPassword", "name": "managed-valkey"}])

        valkey = resources[("Deployment", "test-valkey")]
        users_secret = next(volume for volume in valkey["spec"]["template"]["spec"]["volumes"]
                            if volume["name"] == "valkey-users-secret")
        self.assertEqual(users_secret["secret"]["secretName"], "managed-valkey")
        init = resources[("ConfigMap", "test-valkey-init-scripts")]["data"]["init.sh"]
        self.assertIn('get_user_password "default" "TerrakubeRedisPassword"', init)
        guard = valkey["spec"]["template"]["spec"]["initContainers"][1]
        self.assertEqual(guard["name"], "check-valkey-credential")
        self.assertIn('test -n "$password"', guard["command"][2])
        self.assertIn('/etc/valkey/users.acl', guard["command"][2])

    def test_environment_executor_projects_only_the_password_key(self):
        resources = render("--set", "executor.emptyDirSecret=false",
                           "--set", "valkey.auth.createSecret=false",
                           "--set", "valkey.auth.usersExistingSecret=existing")
        worker = resources[("Deployment", "terrakube-executor")]
        self.assertEqual(password_env(worker), [
            {"key": "TerrakubeRedisPassword", "name": "existing"},
        ])
        self.assertNotIn("existing", env_from_names(worker))

    def test_operator_managed_mode_requires_a_secret_name(self):
        result = helm("--set", "valkey.auth.createSecret=false", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("valkey.auth.usersExistingSecret", result.stderr)

    def test_guard_is_present_once_and_preserves_custom_init_containers(self):
        resources = render("--set", "valkey.extraInitContainers[0].name=custom",
                           "--set", "valkey.extraInitContainers[0].image=fixture:v1")
        pod = resources[("Deployment", "test-valkey")]["spec"]["template"]["spec"]
        self.assertEqual([c["name"] for c in pod["initContainers"]], [
            "test-valkey-init", "check-valkey-credential", "custom",
        ])

    def test_offline_upgrade_cannot_replace_generated_password(self):
        for initialize in ("true", "false"):
            result = helm("--is-upgrade", "--set", f"valkey.auth.initializeOnUpgrade={initialize}",
                          check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Generated Valkey Secret test-valkey-credentials is unavailable",
                          result.stderr)

    def test_external_redis_omits_bundled_controls(self):
        resources = render("--set", "api.defaultRedis=false")
        self.assertNotIn(("Secret", "test-valkey-credentials"), resources)
        self.assertNotIn(("NetworkPolicy", "test-valkey-access"), resources)
        self.assertNotIn("test-valkey-credentials",
                         env_from_names(resources[("Deployment", "terrakube-api")]))

    def test_zero_secret_ephemeral_mode_does_not_open_valkey(self):
        resources = render(
            "--set", "api.ephemeralExecution.enabled=true",
            "--set", "api.serviceAccountName=test",
            "--set", "executor.zeroSecret.enabled=true",
            "--set", "api.version=2.35.0",
            "--set", "executor.version=2.35.0",
            "--set", "registry.version=2.35.0",
        )
        policy = resources[("NetworkPolicy", "test-valkey-access")]["spec"]
        allowed = [rule["from"][0]["podSelector"]["matchLabels"]
                   for rule in policy["ingress"]]
        self.assertEqual(len(allowed), 2)
        self.assertNotIn({}, allowed)
        self.assertNotIn("test-valkey-credentials",
                         env_from_names(resources[("Deployment", "terrakube-executor")]))
        self.assertEqual(password_env(resources[("Deployment", "terrakube-executor")]), [])
        api_env = resources[("Deployment", "terrakube-api")]["spec"]["template"]["spec"] \
            ["containers"][0]["env"]
        self.assertNotIn("ExecutorEphemeralSecret", [item["name"] for item in api_env])

    def test_legacy_ephemeral_mode_fails_closed(self):
        result = helm("--set", "api.ephemeralExecution.enabled=true", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Legacy ephemeral execution cannot use bundled Valkey", result.stderr)

    def test_unsafe_acl_overrides_are_rejected(self):
        overrides = [
            ("valkey.auth.aclUsers.default.password=known-password", None),
            (f"valkey.auth.aclUsers.default.permissions={ACL} +config", None),
            (f"valkey.auth.aclUsers.default.permissions={ACL} +@dangerous", None),
            ("valkey.auth.aclUsers.default.permissions="
             "~* &* -@admin -@dangerous +@read +@write", None),
            ("valkey.auth.aclConfig=user backdoor on >known ~* &* +@all", None),
            ("valkey.auth.aclUsers.backdoor.permissions=~* &* +@all",
             "valkey.auth.aclUsers.backdoor.passwordKey=backdoor"),
        ]
        for first, second in overrides:
            arguments = ["--set-string", first]
            if second:
                arguments.extend(["--set-string", second])
            with self.subTest(override=first):
                self.assertNotEqual(helm(*arguments, check=False).returncode, 0)


if __name__ == "__main__":
    unittest.main()
