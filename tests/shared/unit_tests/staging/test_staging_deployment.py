"""Offline release handoff and deployment guards. No Docker or registry required."""

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from importlib import import_module
from unittest.mock import Mock

import pytest
import yaml

from scripts.staging import deploy as staging
from scripts.infrastructure import verify_application as verify
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
SHA = "1" * 40
DIGEST = "sha256:" + "a" * 64
IMAGE = "ghcr.io/example/shop-rc@" + DIGEST
VERSIONS = {"WORDPRESS_VERSION": "6.8.3"}


def test_staging_module_imports_without_project_installation():
    """Exercise workflow imports without installed packages or starting a stack."""
    result = subprocess.run(
        [sys.executable, "-E", "-S", "-m", "scripts.staging.deploy", "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    for option in ("--release", "--evidence-dir", "--allure-export-dir"):
        assert option in result.stdout


@pytest.fixture
def consumer(monkeypatch):
    """Simulate a Staging-only rerun consuming the previous producer attempt."""
    monkeypatch.syspath_prepend(str(ROOT / ".github/scripts/release"))
    for name, value in {
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REPOSITORY": "Example/Shop",
        "GITHUB_SHA": SHA,
        "GITHUB_ACTOR": "actor",
        "GITHUB_RUN_ID": "42",
        "GITHUB_RUN_ATTEMPT": "2",
        "CANDIDATE_ATTEMPT": "1",
        "CANDIDATE_DIGEST": DIGEST,
        "GHCR_CANDIDATE_PACKAGE": "shop-rc",
        "GHCR_CANDIDATE_VISIBILITY": "public",
        "OWNER_TYPE": "User",
        "GH_TOKEN": "dummy",
    }.items():
        monkeypatch.setenv(name, value)
    return import_module("validate_candidate")


@pytest.fixture
def manifest():
    """Represent the complete candidate record, independent of job outputs."""
    return dict(
        status="candidate",
        repository="Example/Shop",
        visibility="public",
        commit=SHA,
        run_id="42",
        attempt="1",
        digest=DIGEST,
        image=IMAGE,
        versions=VERSIONS.copy(),
        tag=f"sha-{SHA}-42-1",
    )


@pytest.mark.parametrize(
    "field",
    [
        "status",
        "repository",
        "visibility",
        "commit",
        "run_id",
        "attempt",
        "digest",
        "image",
        "versions",
        "tag",
    ],
)
def test_changed_or_missing_fields_block_deployment(consumer, manifest, field):
    assert consumer.validate(manifest, VERSIONS) == IMAGE
    for value in (None, "unexpected"):
        manifest[field] = value
        with pytest.raises(consumer.PublicationError, match=field):
            consumer.validate(manifest, VERSIONS)


@pytest.mark.parametrize(
    "name,value",
    [
        ("CANDIDATE_ATTEMPT", "3"),
        ("CANDIDATE_DIGEST", ""),
        ("GITHUB_REF", "refs/heads/feature"),
        ("GITHUB_EVENT_NAME", "pull_request"),
    ],
)
def test_untrusted_producer_is_blocked(consumer, manifest, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(consumer.PublicationError):
        consumer.validate(manifest, VERSIONS)


@pytest.mark.parametrize("private", [True, False])
def test_registry_readback_checks_revision(consumer, monkeypatch, private):
    policy = "private" if private else "public"
    monkeypatch.setenv("GHCR_CANDIDATE_VISIBILITY", policy)
    visibility = Mock()
    monkeypatch.setattr(consumer, "require_visibility", visibility)
    info = [
        {
            "RepoDigests": [IMAGE],
            "Config": {
                "Labels": {
                    "org.opencontainers.image.revision": SHA,
                    "org.opencontainers.image.source": "https://github.com/Example/Shop",
                }
            },
        }
    ]
    docker = Mock(return_value=json.dumps(info))
    monkeypatch.setattr(consumer, "docker_command", docker)
    consumer.pull(IMAGE)
    assert visibility.call_args.args[-1] == policy
    assert [c.args[2] for c in docker.call_args_list] == (
        ["login"] if private else []
    ) + ["pull", "image"]
    assert docker.call_args_list[-2].args[-1] == IMAGE
    info[0]["Config"]["Labels"]["org.opencontainers.image.revision"] = "other"
    docker.return_value = json.dumps(info)
    monkeypatch.setenv("GH_TOKEN", "dummy")
    with pytest.raises(consumer.PublicationError, match="revision"):
        consumer.pull(IMAGE)


def test_staging_workflow_consumes_same_run():
    workflow = yaml.load(
        (ROOT / ".github/workflows/continuous-delivery.yml").read_text(
            encoding="utf-8"
        ),
        Loader=yaml.BaseLoader,
    )
    job = workflow["jobs"]["staging"]
    assert job["needs"] == "candidate" and job["environment"] == "staging"
    assert job["permissions"] == {"contents": "read", "packages": "read"}
    steps = job["steps"]
    assert "needs.candidate.outputs.attempt" in steps[1]["with"]["name"]
    assert "needs.candidate.outputs.digest" in steps[2]["env"]["CANDIDATE_DIGEST"]
    validation = next(step for step in steps if step.get("id") == "validation")
    assert "steps.pull.outputs.image" in validation["env"]["STAGING_IMAGE"]
    assert all("docker build" not in step.get("run", "") for step in steps)
    assert [step["id"] for step in steps if "continue-on-error" in step] == [
        "approval",
        "allure_upload",
    ]


def test_staging_uses_shared_readiness():
    """Staging must consume the same lifecycle and bootstrap file as the checkout."""
    assert staging.packaged_store is verify.packaged_store
    assert (
        staging.BOOTSTRAP == ROOT / "docker/devops/environments/staging/bootstrap.php"
    )


@pytest.mark.parametrize(
    "image", ["shop:latest", IMAGE[:-1], "docker.io/example/shop@" + DIGEST]
)
def test_stage_refuses_tags_and_unknown_sources(image):
    with pytest.raises(ValueError, match="digest"):
        with staging.deploy(image):
            pytest.fail("untrusted image reached deployment")


def test_staging_hands_digest_and_cleanup_observer_to_readiness(monkeypatch, capsys):
    """Keep the original image, configure the shop and record cleanup on exit."""
    credentials = {
        "WC_KEY": "synthetic-key",
        "WC_SECRET": "synthetic-secret",
        "WP_ADMIN_APP_PASSWORD": "synthetic-password",
    }
    wp = Mock(return_value=json.dumps(credentials))
    access = Mock()
    evidence = Mock()

    @contextmanager
    def stack(image, *, staging, on_removed):
        assert image == IMAGE and staging is True
        yield wp, {"WP_PORT": "39001"}
        on_removed()

    monkeypatch.setattr(staging, "packaged_store", stack)
    monkeypatch.setattr(staging, "check_access", access)
    with staging.deploy(IMAGE, evidence=evidence) as runtime:
        wp.assert_called_once_with(
            "eval-file", "-", stdin=staging.BOOTSTRAP.read_text(encoding="utf-8")
        )
        assert runtime == {"WP_PORT": "39001", **credentials}
        access.assert_called_once_with(runtime)
        evidence.removed.assert_not_called()
    evidence.removed.assert_called_once_with()
    output = capsys.readouterr()
    assert all(value not in output.out + output.err for value in credentials.values())


def test_bootstrap_failure_releases_stack(monkeypatch):
    events = []

    @contextmanager
    def stack(*args, **kwargs):
        try:
            yield Mock(return_value="{}"), {}
        finally:
            events.append("removed")

    monkeypatch.setattr(staging, "packaged_store", stack)
    with pytest.raises(ValueError, match="credentials"):
        with staging.deploy(IMAGE):
            pytest.fail("incomplete credentials")
    assert events == ["removed"]


def test_staging_profile_never_loads_checkout_or_external_hosts(tmp_path, monkeypatch):
    from EcommerceAPI.src.utils.env_utils import load_profile_dotenv
    from EcommerceAPI.src.configs.config_loader import local_stack_url

    (tmp_path / ".env").write_text("STAGING_TEST_SENTINEL=local")
    monkeypatch.delenv("STAGING_TEST_SENTINEL", raising=False)
    assert load_profile_dotenv("staging", tmp_path) is None
    assert "STAGING_TEST_SENTINEL" not in os.environ
    monkeypatch.delenv("COMPOSE_PROJECT_NAME", raising=False)
    with pytest.raises(RuntimeError):
        local_stack_url("staging", "https://staging.example.com/")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "wc-staging-" + "1" * 20)
    monkeypatch.setenv("WP_PORT", "32771")
    for route in ["/", "/graphql", "/wp-json/wc/v3/"]:
        assert (
            local_stack_url("staging", "https://staging.example.com" + route)
            == "http://127.0.0.1:32771" + route
        )


def test_staging_rejects_shared_database_and_public_ports():
    """A later Compose edit must not expose the database or reuse another stack."""
    db = {
        "environment": {"MYSQL_DATABASE": "wc_staging", "MYSQL_USER": "staging"},
        "volumes": [
            {"source": "staging_db", "type": "volume", "target": "/var/lib/mysql"}
        ],
        "ports": [{"host_ip": "127.0.0.1", "published": "0"}],
        "networks": {"default": {}},
    }
    site = {
        "environment": {
            "WORDPRESS_DB_HOST": "db:3306",
            "WORDPRESS_DB_NAME": "wc_staging",
            "WORDPRESS_DB_USER": "staging",
        },
        "networks": {"default": {}},
    }
    model = {
        "services": {"db": db, "wordpress": site, "wpcli": site},
        "volumes": {"staging_db": {"name": "project_staging_db"}, "application": {}},
        "networks": {"default": {"name": "project_default"}},
    }
    verify.check_staging(model, "project")
    with pytest.raises(ValueError, match="storage"):
        verify.check_staging(model, "another")
    db["ports"][0]["host_ip"] = "0.0.0.0"
    with pytest.raises(ValueError, match="loopback"):
        verify.check_staging(model, "project")
