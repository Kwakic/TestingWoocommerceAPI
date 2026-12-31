"""Offline coverage for registry failure policy, credential lifetime and CI wiring."""

from pathlib import Path
from unittest.mock import Mock, call

import pytest
import yaml

from scripts.infrastructure import docker_hub
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.fixture
def hub(monkeypatch):
    """Keep simulated pulls, credentials and backoff out of the host environment."""
    monkeypatch.setattr(docker_hub, "subprocess", Mock())
    monkeypatch.setattr(docker_hub, "time", Mock())
    for name in ("DOCKERHUB_USERNAME", "DOCKERHUB_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    return docker_hub


def response(error=""):
    return Mock(returncode=int(bool(error)), stderr=error, stdout="")


@pytest.mark.parametrize(
    "error,reason",
    [
        (
            "429 Too Many Requests: too many failed login attempts for username or IP address",
            "lockout",
        ),
        ("authentication required - incorrect username or password", "authentication"),
        ("429 You have reached your pull rate limit", "quota"),
        ("access denied", "denied"),
        ("manifest unknown", "image references"),
    ],
)
def test_permanent_failures_stop_without_retry(hub, error, reason):
    hub.subprocess.run.return_value = response(error)
    with pytest.raises(hub.InfrastructureError, match=reason):
        hub.prepare(["compose"])
    hub.subprocess.run.assert_called_once()
    hub.time.sleep.assert_not_called()


@pytest.mark.parametrize(
    "error", ["429 Too Many Requests", "503 Service Unavailable", "connection reset"]
)
def test_transient_failures_are_bounded(hub, error):
    hub.subprocess.run.return_value = response(error)
    with pytest.raises(hub.InfrastructureError, match="3 attempt"):
        hub.prepare(["compose"])
    assert hub.subprocess.run.call_count == 3
    assert hub.time.sleep.call_args_list == [call(15), call(30)]


def test_recovered_build_pulls_only_pinned_helpers(hub):
    hub.subprocess.run.side_effect = [
        response("failed to fetch oauth token: 429 Too Many Requests"),
        response(),
        response(),
    ]
    hub.prepare(["docker", "build", "docker/dev/application"])
    calls = hub.subprocess.run.call_args_list
    assert calls[0].args == calls[1].args
    assert "docker/shared/compose.application.yml" in calls[2].args[0]
    assert calls[2].args[0][-2:] == ["db", "wpcli"]
    hub.time.sleep.assert_called_once_with(15)


def test_plugin_failure_never_rebuilds(hub):
    hub.subprocess.run.return_value = response("curl: (22) plugin download failed 503")
    with pytest.raises(hub.InfrastructureError, match="outside Docker Hub"):
        hub.prepare(["docker", "build", "docker/dev/application"])
    hub.subprocess.run.assert_called_once()


@pytest.mark.parametrize("authenticated", [True, False])
def test_inputs_are_scoped_to_login(hub, monkeypatch, capsys, authenticated):
    if authenticated:
        monkeypatch.setenv("DOCKERHUB_USERNAME", "example")
        monkeypatch.setenv("DOCKERHUB_TOKEN", "dummy-token")
    hub.subprocess.run.return_value = response()
    hub.prepare(["compose"])
    calls = hub.subprocess.run.call_args_list
    assert len(calls) == 1 + authenticated
    if authenticated:
        assert calls[0].args[0][-1] == "--password-stdin"
        assert calls[0].kwargs["input"] == "dummy-token"
    assert calls[-1].args[0][-3:] == ["db", "wpcli", "wordpress"]
    for entry in calls:
        assert "dummy-token" not in str(entry.args)
        assert "DOCKERHUB_TOKEN" not in entry.kwargs["env"]
        assert not Path(entry.kwargs["env"]["DOCKER_CONFIG"]).exists()
    assert "dummy-token" not in capsys.readouterr().out


def test_incomplete_credentials_block_login(hub, monkeypatch):
    monkeypatch.setenv("DOCKERHUB_USERNAME", "example")
    with pytest.raises(hub.InfrastructureError, match="both"):
        hub.prepare(["compose"])
    hub.subprocess.run.assert_not_called()


def test_login_rejection_never_falls_back_or_logs_secrets(hub, monkeypatch, capsys):
    """Keep the original failure visible without exposing Docker's raw response."""
    monkeypatch.setenv("DOCKERHUB_USERNAME", "example")
    monkeypatch.setenv("DOCKERHUB_TOKEN", "dummy-token")
    hub.subprocess.run.return_value = response(
        "incorrect username or password dummy-token"
    )
    with pytest.raises(hub.InfrastructureError, match="login failed") as error:
        hub.prepare(["compose"])
    hub.subprocess.run.assert_called_once()
    hub.time.sleep.assert_not_called()
    captured = capsys.readouterr()
    assert "dummy-token" not in captured.out + captured.err + str(error.value)
    assert not Path(
        hub.subprocess.run.call_args.kwargs["env"]["DOCKER_CONFIG"]
    ).exists()


def test_staging_pulls_only_pinned_helpers_without_building(hub):
    hub.subprocess.run.return_value = response()
    hub.prepare(["helpers"])
    hub.subprocess.run.assert_called_once()
    command = hub.subprocess.run.call_args.args[0]
    assert "docker/shared/compose.application.yml" in command
    assert command[-5:] == ["pull", "--policy", "missing", "db", "wpcli"]
    assert "build" not in command


def test_docker_hub_workflow_boundaries():
    """Only live callers forward the named pair. Forks keep mandatory jobs."""
    workflows = {
        path.stem: yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        for path in (ROOT / ".github/workflows").glob("*.yml")
    }
    names = {"DOCKERHUB_USERNAME", "DOCKERHUB_TOKEN"}
    for workflow in workflows.values():
        for job in workflow["jobs"].values():
            if job.get("uses") == "./.github/workflows/reusable-test-runner.yml":
                forwarded = job.get("secrets", {})
                assert isinstance(forwarded, dict)
                live = job["with"].get("setup_woocommerce") != "false"
                assert names.intersection(forwarded) == (names if live else set())
    for workflow, job, mode in [
        ("pr-validation", "application", "docker build"),
        ("reusable-test-runner", "test", "compose"),
        ("continuous-delivery", "candidate", "docker build"),
        ("continuous-delivery", "staging", "helpers"),
    ]:
        pipeline = workflows[workflow]
        definition = pipeline["jobs"][job]
        steps = definition["steps"]
        command = f"python3 -m scripts.infrastructure.docker_hub {mode}"
        (step,) = [s for s in steps if s.get("run", "").strip().startswith(command)]
        # Module lookup and Compose paths both depend on a full checkout at the root.
        for level in (pipeline, definition):
            defaults = level.get("defaults", {}).get("run", {})
            assert defaults.get("working-directory", ".") in (".", "./")
        assert step.get("working-directory", ".") in (".", "./")
        (checkout,) = [
            s
            for s in steps[: steps.index(step)]
            if s.get("uses", "").startswith("actions/checkout@")
        ]
        assert (
            not {"ref", "repository", "path", "sparse-checkout"}
            & checkout.get("with", {}).keys()
        )
        for name in names:
            value = step["env"][name]
            assert f"secrets.{name}" in value
            if workflow != "continuous-delivery":
                assert "head.repo.full_name == github.repository" in value
                assert "dependabot[bot]" in value
