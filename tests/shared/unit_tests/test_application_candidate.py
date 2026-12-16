"""Exercise packaging failures with synthetic responses and no registry or Docker."""

import io
import json
import re
from importlib import import_module
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest
import yaml

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
ROOT = Path(__file__).resolve().parents[3]
DIGEST = "sha256:" + "a" * 64


@pytest.fixture
def publisher(monkeypatch):
    """Import the Actions entry point without running its credentialed main."""
    monkeypatch.syspath_prepend(str(ROOT / ".github/scripts"))
    return import_module("publish_candidate")


@pytest.fixture
def readiness(monkeypatch):
    """Use the same response validators as the live Compose check."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return import_module("verify_application")


def test_locked_build_inputs():
    """Each external ZIP has a version and SHA-256, with no mutable base image."""
    package = ROOT / "docker/application"
    assert re.search(
        r"^FROM wordpress:[^@\s]+@sha256:[0-9a-f]{64}$",
        (package / "Dockerfile").read_text(),
        re.MULTILINE,
    )
    versions = dict(
        line.split("=", 1)
        for line in (package / "versions.env").read_text().splitlines()
        if line and not line.startswith("#")
    )
    for key in ("WOOCOMMERCE", "WPGRAPHQL", "WPGRAPHQL_WOOCOMMERCE"):
        assert versions[key + "_VERSION"]
        assert re.fullmatch("[0-9a-f]{64}", versions[key + "_SHA256"])


@pytest.mark.parametrize("service", ["wordpress", "wpcli"])
def test_check_refuses_checkout_mounts_or_another_image(readiness, service):
    """Fail before the entrypoint can copy files into an existing checkout."""
    mount = {"type": "volume", "source": "application", "target": "/var/www/html"}
    site = {"image": "wc:check", "pull_policy": "never", "volumes": [mount]}
    config = {
        "services": {"wordpress": site, "wpcli": {"volumes": [mount]}},
        "volumes": {"application": {"name": "test_application"}},
    }
    readiness.check_stack(config, "test", "wc:check")
    with pytest.raises(ValueError, match="local image"):
        readiness.check_stack(config, "test", "other:version")
    with pytest.raises(ValueError, match="shared"):
        readiness.check_stack(config, "other", "wc:check")
    config["services"][service]["volumes"] = [{**mount, "type": "bind"}]
    with pytest.raises(ValueError, match="isolated"):
        readiness.check_stack(config, "test", "wc:check")


def test_readiness_requires_both_woocommerce_interfaces(readiness):
    rest = {"namespace": "wc/v3", "routes": {"/wc/v3/products": {}}}
    graph = {"data": {"products": {"nodes": []}}}
    readiness.check_endpoints(rest, graph)
    with pytest.raises(ValueError):
        readiness.check_endpoints({}, graph)
    with pytest.raises(ValueError):
        readiness.check_endpoints(rest, {**graph, "errors": [{"message": "partial"}]})


@pytest.mark.parametrize("change", [{"status": "inactive"}, {"version": "unexpected"}])
def test_plugin_must_be_active_at_locked_version(readiness, change):
    versions = {
        "WOOCOMMERCE_VERSION": "1",
        "WPGRAPHQL_VERSION": "1",
        "WPGRAPHQL_WOOCOMMERCE_VERSION": "1",
        "THEME_VERSION": "1",
    }
    plugins = [
        {"name": name, "status": "active", "version": "1"}
        for name in ("woocommerce", "wp-graphql", "wp-graphql-woocommerce")
    ]
    plugins[0].update(change)
    with pytest.raises(ValueError):
        readiness.check_components(
            plugins, {"status": "active", "version": "1"}, versions
        )


@pytest.mark.parametrize("visibility", ["public", "internal", None])
def test_refuse_nonprivate_registry(monkeypatch, publisher, visibility):
    response = io.StringIO(json.dumps({"visibility": visibility}))
    monkeypatch.setattr(publisher, "urlopen", Mock(return_value=response))
    with pytest.raises(RuntimeError):
        publisher.require_private("https://example.invalid", "fake", allow_new=True)


@pytest.mark.parametrize("code", [403, 404, 500])
def test_only_first_lookup_can_accept_absent_package(monkeypatch, publisher, code):
    url = "https://example.invalid"
    error = HTTPError(url, code, "unavailable", {}, None)
    monkeypatch.setattr(publisher, "urlopen", Mock(side_effect=error))
    if code == 404:
        publisher.require_private(url, "fake", allow_new=True)
    else:
        with pytest.raises(HTTPError):
            publisher.require_private(url, "fake", allow_new=True)
    with pytest.raises(HTTPError):
        publisher.require_private(url, "fake")


def test_digest_must_come_from_one_matching_registry_receipt(publisher):
    line = f"verified: digest: {DIGEST} size: 123"
    assert publisher.pushed_digest(line, "verified") == DIGEST
    for invalid in ("", line.replace("verified", "other"), line + "\n" + line, DIGEST):
        with pytest.raises(ValueError):
            publisher.pushed_digest(invalid, "verified")


def test_candidate_workflow_is_main_only_and_checks_before_publishing():
    path = ROOT / ".github/workflows/continuous-delivery.yml"
    workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert workflow["on"] == {"push": {"branches": ["main"]}}
    assert workflow["permissions"] == {}
    job = workflow["jobs"]["candidate"]
    assert job["permissions"] == {"contents": "read", "packages": "write"}
    commands = [s["run"] for s in job["steps"] if "run" in s]
    assert len(commands) == 3
    assert "docker build" in commands[0] and "docker/application" in commands[0]
    assert "verify_application.py" in commands[1]
    assert "publish_candidate.py" in commands[2]
    assert all("continue-on-error" not in step for step in job["steps"])


@pytest.mark.parametrize("same_image", [True, False])
def test_manifest_requires_verified_registry_identity(
    monkeypatch, tmp_path, publisher, same_image
):
    """Simulate a registry receipt and readback without login or network access."""
    monkeypatch.chdir(tmp_path)
    for key, value in {
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_REPOSITORY": "Example/Shop",
        "OWNER_TYPE": "User",
        "GITHUB_SHA": "b" * 40,
        "GITHUB_RUN_ID": "321",
        "GITHUB_RUN_ATTEMPT": "2",
        "GITHUB_ACTOR": "example",
        "GH_TOKEN": "dummy-token",
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
    }.items():
        monkeypatch.setenv(key, value)
    versions = tmp_path / "docker/application/versions.env"
    versions.parent.mkdir(parents=True)
    versions.write_text("WORDPRESS_VERSION=1.2.3\n")
    tag = "sha-" + "b" * 40 + "-321-2"
    receipt = f"{tag}: digest: {DIGEST} size: 333"
    ids = "abc\nabc" if same_image else "abc\ndef"
    docker = Mock()
    docker.check_output.side_effect = [receipt, ids]
    monkeypatch.setattr(publisher, "subprocess", docker)
    monkeypatch.setattr(publisher, "require_private", Mock())
    manifest = tmp_path / "candidate.json"
    if not same_image:
        with pytest.raises(RuntimeError, match="differs"):
            publisher.main()
        assert not manifest.exists()
        return
    publisher.main()
    candidate = json.loads(manifest.read_text())
    assert candidate["status"] == "candidate"
    assert candidate["image"] == f"ghcr.io/example/shop-woocommerce@{DIGEST}"
    assert candidate["tag"] == tag
    assert candidate["versions"] == {"WORDPRESS_VERSION": "1.2.3"}
    assert "dummy-token" not in manifest.read_text()
    assert publisher.require_private.call_count == 2
