"""Exercise packaging failures with synthetic responses and no registry or Docker."""

import io
import json
import re
import tarfile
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
    package = ROOT / "docker/dev/application"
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


@pytest.mark.parametrize("visibility", ["internal", None, "unknown"])
def test_refuse_unverified_registry(monkeypatch, publisher, visibility):
    response = io.StringIO(json.dumps({"visibility": visibility}))
    monkeypatch.setattr(publisher, "urlopen", Mock(return_value=response))
    with pytest.raises(RuntimeError):
        publisher.require_visibility("https://example.invalid", "fake", "public")


@pytest.mark.parametrize(
    "code,reason",
    [
        (401, "authentication"),
        (403, "authorization"),
        (404, "visibility"),
        (500, "visibility"),
    ],
)
def test_metadata_failure_blocks_upload(monkeypatch, publisher, code, reason):
    url = "https://example.invalid"
    error = HTTPError(url, code, "unavailable", {}, None)
    monkeypatch.setattr(publisher, "urlopen", Mock(side_effect=error))
    with pytest.raises(publisher.PublicationError, match=reason):
        publisher.require_visibility(url, "fake", "private")


def test_digest_must_come_from_one_matching_registry_receipt(publisher):
    line = f"verified: digest: {DIGEST} size: 123"
    assert publisher.pushed_digest(line, "verified") == DIGEST
    for invalid in ("", line.replace("verified", "other"), line + "\n" + line, DIGEST):
        with pytest.raises(publisher.PublicationError):
            publisher.pushed_digest(invalid, "verified")


def test_candidate_workflow_is_main_only_and_checks_before_publishing():
    path = ROOT / ".github/workflows/continuous-delivery.yml"
    workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    assert workflow["on"] == {"push": {"branches": ["main"]}}
    assert workflow["permissions"] == {}
    assert workflow["concurrency"]["queue"] == "max"
    assert workflow["concurrency"]["cancel-in-progress"] == "false"
    job = workflow["jobs"]["candidate"]
    assert job["permissions"] == {"contents": "read", "packages": "write"}
    commands = [s["run"] for s in job["steps"] if "run" in s]
    assert len(commands) == 3
    assert "docker build" in commands[0] and "docker/dev/application" in commands[0]
    assert "--provenance=false --sbom=false" in commands[0]
    policy = workflow["env"]
    assert (
        policy["GHCR_CANDIDATE_PACKAGE"]
        == "testingwoocommerceapi-woocommerce-candidate"
    )
    assert policy["GHCR_CANDIDATE_VISIBILITY"] == "public"
    assert (
        "github.event.repository.visibility"
        in job["steps"][-2]["env"]["SOURCE_VISIBILITY"]
    )
    assert "verify_application.py" in commands[1]
    assert "publish_candidate.py" in commands[2]
    assert job["steps"][-2]["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert all("continue-on-error" not in step for step in job["steps"])


@pytest.fixture
def publication(monkeypatch, tmp_path, publisher):
    """Provide an isolated Actions workspace with no real token or Docker access."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    monkeypatch.delenv("GHCR_CANDIDATE_PACKAGE", raising=False)
    monkeypatch.delenv("GHCR_CANDIDATE_VISIBILITY", raising=False)
    monkeypatch.setenv("SOURCE_VISIBILITY", "public")
    monkeypatch.setattr(publisher, "verify_public_image", Mock())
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
    versions = tmp_path / "docker/dev/application/versions.env"
    versions.parent.mkdir(parents=True)
    versions.write_text("WORDPRESS_VERSION=1.2.3\n")
    tag = "sha-" + "b" * 40 + "-321-2"
    receipt = f"{tag}: digest: {DIGEST} size: 333"

    def run(command, **kwargs):
        action = command[3]
        output = {"push": receipt, "image": "abc\nabc"}.get(action, "")
        return Mock(returncode=0, stdout=output, stderr="")

    docker = Mock(side_effect=run)
    monkeypatch.setattr(publisher.subprocess, "run", docker)
    monkeypatch.setattr(
        publisher, "urlopen", Mock(side_effect=lambda *a, **k: private())
    )
    return docker, tag


def private():
    """Each API read consumes its own response stream."""
    return io.StringIO('{"visibility":"private"}')


@pytest.mark.parametrize("policy", ["private", "public"])
def test_manifest_requires_verified_registry_identity(
    tmp_path, publisher, publication, policy, monkeypatch
):
    """Both policies require the same verified immutable identity."""
    docker, tag = publication
    monkeypatch.setenv("GHCR_CANDIDATE_VISIBILITY", policy)
    monkeypatch.setenv("GHCR_CANDIDATE_PACKAGE", "reviewed-shop")
    publisher.urlopen.side_effect = [
        io.StringIO(json.dumps({"visibility": policy})) for _ in range(2)
    ]
    manifest = tmp_path / "candidate.json"
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    publisher.main()
    assert output.read_text().splitlines() == [f"digest={DIGEST}", "attempt=2"]
    calls = [call.args[0][3:] for call in docker.call_args_list]
    assert calls[0] == ["login", "ghcr.io", "-u", "example", "--password-stdin"]
    assert "dummy-token" not in str(calls)
    assert publisher.verify_public_image.called == (policy == "public")
    image = "ghcr.io/example/reviewed-shop"
    assert len(calls) == 5
    assert calls[-3] == ["push", f"{image}:{tag}"]
    assert calls[-2] == ["pull", f"{image}@{DIGEST}"]
    candidate = json.loads(manifest.read_text())
    assert candidate["status"] == "candidate"
    assert candidate["image"] == f"{image}@{DIGEST}"
    assert candidate["tag"] == tag
    assert candidate["versions"] == {"WORDPRESS_VERSION": "1.2.3"}
    assert "dummy-token" not in manifest.read_text()
    assert candidate["visibility"] == policy
    assert publisher.urlopen.call_count == 2
    assert publisher.urlopen.call_args.args[0].full_url == (
        "https://api.github.com/users/example/packages/container/reviewed-shop"
    )


@pytest.mark.parametrize(
    "expected,actual",
    [("private", "public"), ("public", "private"), ("public", None), ("private", None)],
)
@pytest.mark.parametrize("after_push", [True, False])
def test_unexpected_visibility_blocks_candidate(
    tmp_path, publisher, publication, expected, actual, after_push, monkeypatch
):
    """A failed post-check must block the manifest even after a successful push."""
    docker, tag = publication
    if expected == "public":
        monkeypatch.setenv("GHCR_CANDIDATE_VISIBILITY", expected)
    responses = [expected, actual] if after_push else [actual]
    publisher.urlopen.side_effect = [
        io.StringIO(json.dumps({"visibility": v})) for v in responses
    ]
    with pytest.raises(publisher.PublicationError, match=f"expected {expected}"):
        publisher.main()
    assert not (tmp_path / "candidate.json").exists()
    assert (tag in str(docker.call_args_list)) == after_push
    if not after_push:
        docker.assert_not_called()


@pytest.mark.parametrize(
    "action,code,output,reason",
    [
        ("login", 1, "unauthorized", "authentication failed"),
        ("push", 1, "error from registry: denied", "authorization denied"),
        ("push", 1, "layer aa403bb connection reset", "Docker exited"),
        ("push", 0, "missing receipt", "publication unverified"),
        ("pull", 1, "denied", "Pull candidate by digest failed"),
        ("image", 0, "abc\ndef", "differs"),
    ],
)
def test_publisher_reports_stage_without_secrets(
    tmp_path, publisher, publication, action, code, output, reason, capsys
):
    docker, _ = publication
    normal = docker.side_effect

    def fail_one_stage(command, **kwargs):
        if command[3] == action:
            return Mock(returncode=code, stdout=output, stderr="dummy-token")
        return normal(command, **kwargs)

    docker.side_effect = fail_one_stage
    with pytest.raises(publisher.PublicationError, match=reason) as failure:
        publisher.main()
    assert "dummy-token" not in str(failure.value) + capsys.readouterr().out
    assert not (tmp_path / "candidate.json").exists()


def test_missing_package_never_initializes(publication, publisher):
    docker, _ = publication
    publisher.urlopen.side_effect = HTTPError(
        "https://example.invalid", 404, "missing", {}, None
    )
    with pytest.raises(publisher.PublicationError, match="404"):
        publisher.main()
    docker.assert_not_called()


@pytest.mark.parametrize(
    "variable,value",
    [
        ("VISIBILITY", ""),
        ("VISIBILITY", "internal"),
        ("PACKAGE", "other/name"),
        ("PACKAGE", "image:latest"),
    ],
)
def test_invalid_policy_is_rejected(
    monkeypatch, publisher, publication, variable, value
):
    monkeypatch.setenv("GHCR_CANDIDATE_" + variable, value)
    with pytest.raises(publisher.PublicationError):
        publisher.main()
    publisher.urlopen.assert_not_called()


@pytest.mark.parametrize("source", ["private", "public"])
def test_public_safety_failure_stops_before_login(
    monkeypatch, publisher, publication, source
):
    monkeypatch.setenv("GHCR_CANDIDATE_VISIBILITY", "public")
    monkeypatch.setenv("SOURCE_VISIBILITY", source)
    publisher.verify_public_image.side_effect = ValueError("sensitive content")
    reason = (
        "Public image verification failed" if source == "public" else "public source"
    )
    with pytest.raises(publisher.PublicationError, match=reason):
        publisher.main()
    publication[0].assert_not_called()


@pytest.mark.parametrize(
    "change", ["metadata", "inputs", "distribution", "labels", "description"]
)
def test_public_image_rejects_unreviewed_content(monkeypatch, publisher, change):
    """Any new file content, command, environment variable or extra label blocks release."""
    guard = import_module("public_image")
    labels = {
        "org.opencontainers.image.source": "https://github.com/Example/Shop",
        "org.opencontainers.image.revision": "abc",
        # Exercise the actual build flag so a workflow/policy mismatch fails offline.
        "org.opencontainers.image.description": re.search(
            r'--label "org\.opencontainers\.image\.description=([^"]+)"',
            (ROOT / ".github/workflows/continuous-delivery.yml").read_text(
                encoding="utf-8"
            ),
        ).group(1),
    }
    hashes = guard.APPROVED.copy()
    monkeypatch.setattr(guard, "inspect_image", Mock(return_value=(labels, hashes)))
    guard.verify_public_image("local", "Example/Shop", "abc")
    if change == "labels":
        labels["unexpected"] = "private data"
    elif change == "description":
        labels["org.opencontainers.image.description"] = "unreviewed data"
    else:
        hashes[change] = "changed"
    with pytest.raises(ValueError):
        guard.verify_public_image("local", "Example/Shop", "abc")


def test_public_layer_hash_covers_bytes_paths_and_hidden_files(publisher):
    """A renamed file, changed content or unexpected dotfile requires review."""
    guard = import_module("public_image")

    def layer(files):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            for path, data in files.items():
                entry = tarfile.TarInfo(path)
                entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))
        stream.seek(0)
        return guard.layer_fingerprint(stream)

    approved = layer({"app": b"public"})
    assert layer({"app": b"changed"}) != approved
    assert layer({"other": b"public"}) != approved
    assert layer({"app": b"public", ".env": b"private"}) != approved
