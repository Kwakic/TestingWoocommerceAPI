"""Exercise disposable application and Staging lifecycles without a Docker daemon."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.infrastructure import verify_application as readiness
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
IMAGE = "ghcr.io/example/shop@sha256:" + "a" * 64
LOCAL = "wc-pr:local"


def compose_model(project, image):
    """Provide only the merged Compose fields the isolation checks consume."""
    site = {
        "volumes": [
            {"type": "volume", "source": "application", "target": "/var/www/html"}
        ],
        "environment": {
            "WORDPRESS_DB_HOST": "db:3306",
            "WORDPRESS_DB_NAME": "wc_staging",
            "WORDPRESS_DB_USER": "staging",
        },
        "networks": {"default": {}},
    }
    return {
        "services": {
            "wordpress": dict(site, image=image, pull_policy="never"),
            "wpcli": site,
            "db": {
                "volumes": [
                    {
                        "type": "volume",
                        "source": "staging_db",
                        "target": "/var/lib/mysql",
                    }
                ],
                "environment": {
                    "MYSQL_DATABASE": "wc_staging",
                    "MYSQL_USER": "staging",
                },
                "networks": {"default": {}},
            },
        },
        "networks": {"default": {"name": project + "_default"}},
        "volumes": {
            name: {"name": f"{project}_{name}"}
            for name in ("application", "staging_db")
        },
    }


@pytest.fixture
def docker(monkeypatch, tmp_path):
    """Record Compose operations and supply successful responses until a chosen fault."""
    monkeypatch.chdir(tmp_path)
    versions = dict(
        line.split("=", 1)
        for line in (ROOT / "docker/dev/application/versions.env")
        .read_text()
        .splitlines()
        if line and not line.startswith("#")
    )
    state = SimpleNamespace(commands=[], projects=[], fault=None)

    def respond(command, **kwargs):
        if command[1] == "image":
            assert command[-1] == IMAGE
            return "local-id"
        if command[1] == "container":
            assert command[-1] == "running-site"
            return "other-id" if state.fault == "identity" else "local-id"

        assert command[:3] == ["docker", "compose", "--project-name"]
        project = command[3]
        staging = project.startswith("wc-staging-")
        env = kwargs["env"]
        assert kwargs["cwd"] == ROOT
        assert env["WP_PORT"] == env["MYSQL_HOST_PORT"] == "0"
        assert env["STACK_BIND_PREFIX"] == "127.0.0.1:"
        assert env["CHECK_IMAGE"] == (IMAGE if staging else LOCAL)
        prefix = [
            "--env-file",
            str(ROOT / "docker/dev/application/versions.env"),
            "-f",
            "docker-compose.wp.yml",
            "-f",
            "docker/shared/compose.application.yml",
        ]
        if staging:
            prefix.extend(["-f", "docker/devops/environments/staging/compose.yml"])
        assert command[4 : 4 + len(prefix)] == prefix
        args = command[4 + len(prefix) :]
        state.commands.append(args)
        if args[0] in {"up", "down"} and args[0] == state.fault:
            raise RuntimeError(state.fault)
        if args[0] == "config":
            state.projects.append(project)
            return json.dumps(
                compose_model(
                    project, "wrong" if state.fault == "model" else env["CHECK_IMAGE"]
                )
            )
        assert project == state.projects[-1]
        if args[0] == "ps":
            return "running-site"
        if args[0] == "port":
            host = "0.0.0.0" if state.fault == "port" else "127.0.0.1"
            return host + (":39001" if args[1] == "wordpress" else ":39002")
        if args[0] == "run":
            wp = args[args.index("wp") + 1 :]
            if wp == ["core", "version"]:
                return (
                    "wrong" if state.fault == "core" else versions["WORDPRESS_VERSION"]
                )
            if wp[:2] == ["core", "install"]:
                assert "--prompt=admin_password" in wp
                assert kwargs["input"].strip() and kwargs[
                    "input"
                ].strip() not in " ".join(command)
            if wp[:2] == ["plugin", "list"]:
                return json.dumps(
                    [
                        {
                            "name": name,
                            "status": "active",
                            "version": versions[key + "_VERSION"],
                        }
                        for name, key in [
                            ("woocommerce", "WOOCOMMERCE"),
                            ("wp-graphql", "WPGRAPHQL"),
                            ("wp-graphql-woocommerce", "WPGRAPHQL_WOOCOMMERCE"),
                        ]
                        if state.fault != "plugin" or name != "woocommerce"
                    ]
                )
            if wp[:2] == ["theme", "get"]:
                return json.dumps(
                    {
                        "status": "active",
                        "version": (
                            "wrong"
                            if state.fault == "theme"
                            else versions["THEME_VERSION"]
                        ),
                    }
                )
        if args[-1] == "http://localhost/wp-json/wc/v3":
            return json.dumps({"namespace": "wc/v3", "routes": {"/wc/v3/products": {}}})
        if args[-1] == "http://localhost/graphql":
            return json.dumps({"data": {"products": {"nodes": []}}})
        return ""

    monkeypatch.setattr(readiness, "subprocess", SimpleNamespace(check_output=respond))
    return state


def test_verification_owns_fresh_projects(docker):
    """A second call must never inherit the first call's project."""
    for _ in range(2):
        readiness.verify(LOCAL)
        assert docker.commands[-2][-1] == "/opt/application/files.sha256"
        assert docker.commands[-1] == ["down", "--volumes"]
    assert len(set(docker.projects)) == 2
    assert all(name.startswith("wc-check-") for name in docker.projects)


def test_wrong_image_rejected_before_startup(docker):
    docker.fault = "model"
    with pytest.raises(ValueError, match="local image"):
        readiness.verify(LOCAL)
    assert docker.commands == [["config", "--format", "json"]]


def test_staging_owns_runtime_until_caller_exits(docker):
    """Check the digest handoff and require cleanup before notifying evidence."""
    removed = Mock()
    with readiness.packaged_store(IMAGE, staging=True, on_removed=removed) as (
        _,
        runtime,
    ):
        assert runtime["COMPOSE_PROJECT_NAME"].startswith("wc-staging-")
        assert runtime["API_ENV"] == "staging"
        assert (runtime["WP_PORT"], runtime["DB_PORT"]) == ("39001", "39002")
        assert docker.commands[1][-4:] == ["--pull", "never", "--no-build", "wordpress"]
        removed.assert_not_called()
    assert docker.commands[-1] == ["down", "--volumes"]
    removed.assert_called_once_with()


@pytest.mark.parametrize(
    "fault,error,message",
    [
        ("up", RuntimeError, "up"),
        ("identity", ValueError, "identity differs"),
        ("port", ValueError, "loopback"),
        ("core", ValueError, "core version"),
        ("theme", ValueError, "Twenty Twenty-Four"),
        ("plugin", ValueError, "active plugins"),
        ("caller", RuntimeError, "caller"),
        ("down", RuntimeError, "down"),
    ],
)
def test_cleanup_after_failure(docker, fault, error, message):
    """An attempted teardown alone cannot confirm successful removal."""
    docker.fault = fault
    removed = Mock()
    with pytest.raises(error, match=message):
        with readiness.packaged_store(IMAGE, staging=True, on_removed=removed):
            assert fault in {"caller", "down"}
            if fault == "caller":
                raise RuntimeError("caller")
    assert docker.commands[-1] == ["down", "--volumes"]
    assert docker.commands.count(["down", "--volumes"]) == 1
    assert removed.call_count == (0 if fault == "down" else 1)


@pytest.mark.parametrize("fault", ["external", "network", "build", "fixed-port"])
def test_staging_refuses_shared_resources(fault):
    model = compose_model("project", IMAGE)
    site = model["services"]["wordpress"]
    if fault == "external":
        model["volumes"]["staging_db"]["external"] = True
    elif fault == "network":
        model["networks"]["default"]["name"] = "another_default"
    elif fault == "build":
        site["build"] = {"context": "."}
    else:
        site["ports"] = [{"host_ip": "127.0.0.1", "published": "8080"}]
    with pytest.raises(ValueError):
        readiness.check_staging(model, "project")
