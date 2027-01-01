"""Replay GitHub metadata and synthetic archives without API or write access."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from zipfile import ZipFile

import pytest
import yaml

from scripts.reporting.preview import preview_staging_source as preview
from scripts.reporting.preview import hosted_publisher as hosted
from scripts.reporting.publisher import github_sources as github
from scripts.reporting.publisher import publisher_sources as sources
from scripts.reporting.verification.verify_staging_artifacts import VerificationError
from tests.shared.unit_tests.paths import ROOT
from .helpers import PUBLISHED, save, simulate

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]
SNAPSHOT = ROOT / "tests/shared/unit_tests/fixtures/staging-source-11.json"


@pytest.fixture
def metadata():
    """Only public fields read by the verifier, including exact upload intervals."""
    return json.loads(SNAPSHOT.read_bytes())


@pytest.fixture
def archives(metadata, bundle, tmp_path):
    """Model a second Staging attempt that reused the first candidate job."""

    def make(problem=None, damage=None):
        record, names, files = bundle(problem)
        if damage:
            damage(files)
        save(tmp_path, record, names, files)
        run = metadata["run"]
        result = "failure" if problem else "success"
        run.update(
            id=321,
            run_number=12,
            run_attempt=2,
            head_sha=record["commit"],
            conclusion=result,
        )
        for job in metadata["jobs"]:
            job.update(run_id=321, head_sha=run["head_sha"])
            if job["name"] != "candidate":
                job["run_attempt"] = 2
        staging = metadata["jobs"][1]
        staging["conclusion"] = staging["steps"][0]["conclusion"] = result
        paths = {}
        for a, kind in zip(metadata["artifacts"], ("evidence", "allure", "candidate")):
            a["name"] = names[kind].removesuffix(".zip")
            a["digest"] = "sha256:" + record["sha256"][kind]
            a["workflow_run"].update(id=321, head_sha=run["head_sha"])
            paths[a["id"]] = tmp_path / names[kind]
        return paths

    return make


def verify(metadata, paths):
    run = metadata["run"]
    return sources.verify_staging(
        sources.source(run),
        run,
        metadata["jobs"],
        metadata["artifacts"],
        paths.__getitem__,
    )


@pytest.mark.parametrize("problem", [None, "UI", "Smoke"])
def test_hosted_verifier_with_only_pyyaml(metadata, archives, tmp_path, problem):
    """Keep local pytest plugins and installed packages out of the hosted verifier."""
    paths = archives(problem)
    dependencies = tmp_path / "dependencies"
    shutil.copytree(Path(yaml.__file__).parent, dependencies / "yaml")
    # A fresh isolated interpreter cannot inherit pytest's module cache or
    # PYTHONPATH. The prepare job installs only PyYAML for the candidate policy.
    program = """
import json
from pathlib import Path
import sys

sys.path[:0] = sys.argv[1:]
from scripts.reporting.publisher import publisher_sources as sources

data, paths = json.load(sys.stdin)
run = data["run"]
bundle = sources.verify_staging(
    sources.source(run), run, data["jobs"], data["artifacts"],
    lambda artifact_id: Path(paths[str(artifact_id)]),
)
assert "pytest" not in sys.modules and "EcommerceAPI.plugins.reporting" not in sys.modules
print(bundle.record["release"], bundle.complete)
"""
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", program, str(ROOT), str(dependencies)],
        input=json.dumps([metadata, {key: str(path) for key, path in paths.items()}]),
        capture_output=True,
        text=True,
        timeout=30,
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr
    expected = {None: "PASS True", "UI": "FAIL True", "Smoke": "FAIL False"}
    assert result.stdout.strip() == expected[problem]


def test_snapshot_matches_reviewed_record_and_current_workflow(metadata):
    run = metadata["run"]
    record = json.loads((ROOT / "docs/ci/evidence/staging-run-11.json").read_bytes())
    item = sources.source(run)
    selected, actual = sources._select(item, metadata["jobs"], metadata["artifacts"])
    assert actual == {k: record[k] for k in actual}
    assert set(selected) == {"candidate", "evidence", "allure"}
    workflow = yaml.load(
        (ROOT / sources.CD_PATH).read_text(encoding="utf-8"), Loader=yaml.BaseLoader
    )
    assert workflow["name"] == run["name"]
    assert workflow["on"] == {"push": {"branches": ["main"]}}
    for job in metadata["jobs"]:
        (spec,) = (
            v for k, v in workflow["jobs"].items() if v.get("name", k) == job["name"]
        )
        assert {s["name"] for s in job["steps"]} <= {
            s.get("name") for s in spec["steps"]
        }


@pytest.mark.parametrize("event", ["current", "retry", "jobs", "artifacts", "failure"])
def test_fresh_paginated_read(metadata, archives, event):
    paths = archives()
    run = metadata["run"]
    calls = []

    def get(endpoint):
        assert endpoint == "actions/runs/321"
        calls.append(endpoint)
        if event == "retry" and len(calls) == 2:
            return run | {"run_attempt": 3}
        return run

    def pages(endpoint):
        field = "jobs" if "/jobs?" in endpoint else "artifacts"
        if field == "jobs":
            assert "filter=all" in endpoint
        rows = metadata[field]
        if event == "failure":
            raise OSError("private diagnostic")
        for row in rows[:-1] if event == field else rows:
            yield {"total_count": len(rows), field: [row]}

    def verify_current():
        return sources.read_staging_run(
            sources.source(run), get, pages, paths.__getitem__
        )

    if event == "current":
        assert verify_current().complete and len(calls) == 2
    else:
        with pytest.raises(VerificationError) as error:
            verify_current()
        assert "private" not in str(error.value)
        assert len(calls) == (2 if event == "retry" else 1)


@pytest.mark.parametrize(
    "problem,complete", [(None, True), ("UI", True), ("Smoke", False), ("setup", False)]
)
def test_verify_from_content_with_reused_candidate(
    metadata, archives, problem, complete
):
    paths = archives(problem)
    expected = sources.source(metadata["run"])
    calls = []

    def download(artifact_id):
        calls.append(artifact_id)
        return paths[artifact_id]

    result = sources.verify_staging(expected, download=download, **metadata)
    assert sorted(calls) == sorted(paths)
    assert result.complete is result.record["complete"] is complete
    assert result.record["release"] == ("FAIL" if problem else "PASS")
    assert result.record["candidate_attempt"] == "1" and result.record["attempt"] == "2"
    assert result.record["export"] == ("OK" if complete else "PARTIAL")
    assert result.record["synthetic"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("repository", {}),
        ("head_repository", {"full_name": "other/fork"}),
        ("head_branch", "feature/pr"),
        ("name", "Continuous Delivery"),
        ("workflow_id", 1),
        ("path", ".github/workflows/ui.yml"),
        ("event", "workflow_dispatch"),
        ("event", "pull_request"),
        ("head_sha", "a" * 39),
        ("run_number", True),
        ("run_attempt", 0),
        ("id", -1),
        ("status", "in_progress"),
        ("conclusion", "timed_out"),
        ("conclusion", "cancelled"),
        ("run_attempt", 2),
    ],
)
def test_untrusted_or_superseded_source_prevents_download(metadata, field, value):
    expected = sources.source(metadata["run"])
    metadata["run"][field] = value
    with pytest.raises(VerificationError):
        sources.verify_staging(
            expected, download=lambda _: pytest.fail("download"), **metadata
        )


@pytest.mark.parametrize(
    "issue",
    [
        "candidate",
        "evidence",
        "allure",
        "duplicate",
        "two labels",
        "expired",
        "missing expiry",
        "digest",
        "missing digest",
        "duplicate id",
        "foreign",
        "wrong sha",
        "wrong branch",
        "wrong repo",
        "early",
        "late",
        "missing job",
        "stale reporting",
        "approval",
        "reporting",
        "step",
        "candidate failed",
        "superseded",
        "cross run job",
        "duplicate job",
        "upload failed",
    ],
)
def test_missing_or_untrusted_metadata_blocks_all_downloads(metadata, issue):
    inv = metadata["artifacts"]
    candidate, staging, reporting = jobs = metadata["jobs"]
    a = inv[1]
    if issue in ("candidate", "evidence", "allure"):
        inv.pop({"candidate": 2, "evidence": 0, "allure": 1}[issue])
    elif issue == "duplicate":
        inv.append(a.copy())
    elif issue == "two labels":
        inv.append(a | {"name": a["name"].replace("OK", "PARTIAL"), "id": 112})
    elif issue == "expired":
        a["expired"] = True
    elif issue == "missing expiry":
        del a["expired"]
    elif issue == "digest":
        a["digest"] = "sha256:wrong"
    elif issue == "missing digest":
        del a["digest"]
    elif issue == "duplicate id":
        a["id"] = inv[0]["id"]
    elif issue == "foreign":
        a["workflow_run"]["id"] = 77
    elif issue == "wrong sha":
        a["workflow_run"]["head_sha"] = "a" * 40
    elif issue == "wrong branch":
        a["workflow_run"]["head_branch"] = "test"
    elif issue == "wrong repo":
        a["workflow_run"]["repository_id"] = 7
    elif issue == "early":
        a["created_at"] = "2026-12-29T22:16:51Z"
    elif issue == "late":
        a["created_at"] = "2026-12-29T22:16:54Z"
    elif issue == "missing job":
        jobs.pop()
    elif issue == "stale reporting":
        reporting["run_attempt"] = 0
    elif issue == "approval":
        staging["steps"][2]["conclusion"] = "failure"
    elif issue == "reporting":
        reporting["conclusion"] = "failure"
    elif issue == "step":
        reporting["steps"] = []
    elif issue == "candidate failed":
        candidate["conclusion"] = "failure"
    elif issue == "superseded":
        staging["run_attempt"] = 2
    elif issue == "cross run job":
        staging["run_id"] = 2
    elif issue == "duplicate job":
        jobs.append(staging | {"id": 712})
    else:
        staging["steps"][-1]["conclusion"] = "skipped"
    with pytest.raises(VerificationError):
        sources.verify_staging(
            sources.source(metadata["run"]),
            download=lambda _: pytest.fail("download"),
            **metadata,
        )


@pytest.mark.parametrize(
    "damage", ["suite", "status", "label", "ZIP", "manifest", "missing result"]
)
def test_digest_and_content_both_required(metadata, archives, damage):
    def mutate(files):
        if damage == "suite":
            evidence = json.loads(files["evidence"]["staging.json"])
            del evidence["suites"]["Contract"]
            files["evidence"]["staging.json"] = json.dumps(evidence).encode()
        elif damage == "manifest":
            m = json.loads(files["candidate"]["candidate.json"])
            m["image"] = m["image"].replace("sha256:", "sha256:0")
            files["candidate"]["candidate.json"] = json.dumps(m).encode()
        elif damage in ("status", "missing result"):
            raw = files["allure"]
            name = next(
                k
                for k in raw
                if k.endswith("-result.json")
                and json.loads(raw[k])["status"] == "passed"
            )
            if damage == "status":
                raw[name] = json.dumps(
                    json.loads(raw[name]) | {"status": "skipped"}
                ).encode()
            else:
                del raw[name]

    paths = archives("Smoke" if damage == "label" else None, mutate)
    if damage == "label":
        a = metadata["artifacts"][1]
        a["name"] = a["name"].replace("PARTIAL", "OK")
    if damage == "ZIP":
        next(iter(paths.values())).write_bytes(b"replaced")
    with pytest.raises(VerificationError):
        verify(metadata, paths)


@pytest.mark.parametrize("problem", [None, "UI", "Smoke", "expired", "corrupt"])
def test_hosted_download_uses_verified_ids_and_discards_archives(
    metadata, archives, monkeypatch, problem, tmp_path, publisher
):
    """A timed-out run still requires consistent job, evidence and result data."""
    paths = archives(problem if problem in ("UI", "Smoke") else None)
    run = metadata["run"]
    if problem in ("UI", "Smoke"):
        run["conclusion"] = "timed_out"
        metadata["jobs"][1]["conclusion"] = "timed_out"
    if problem == "expired":
        metadata["artifacts"][0]["expired"] = True
    downloads = []

    def pages(endpoint):
        if endpoint.startswith("actions/workflows/"):
            runs = [run] if f"/{sources.CD_WORKFLOW_ID}/" in endpoint else []
            return [{"total_count": len(runs), "workflow_runs": runs}]
        field = "jobs" if "/jobs?" in endpoint else "artifacts"
        return [{"total_count": len(metadata[field]), field: metadata[field]}]

    def download(endpoint, stdout, **kwargs):
        artifact_id = int(endpoint.split("/")[-2])
        assert endpoint == f"actions/artifacts/{artifact_id}/zip"
        downloads.append(Path(stdout.name))
        stdout.write(
            b"bad" if problem == "corrupt" else paths[artifact_id].read_bytes()
        )

    monkeypatch.setattr(github, "pages", pages)
    monkeypatch.setattr(github, "get", lambda _: run)
    monkeypatch.setattr(github, "gh_api", download)
    item = sources.source(run)
    if problem == "expired":
        with pytest.raises(sources.ExpiredArtifact):
            github.read_staging(item)
        assert not downloads
    elif problem == "corrupt":
        with pytest.raises(VerificationError):
            github.read_staging(item)
        assert downloads
    else:
        # Exercise the complete dispatch and upload boundary with a CI-only site.
        root = tmp_path / "checkout"
        root.mkdir()
        publisher.write_portal(root, PUBLISHED)
        (root / "build.json").write_text("{}")
        (root / ".nojekyll").touch()
        base = "d" * 40
        monkeypatch.setattr(hosted.subprocess, "check_output", lambda *a, **kw: base)
        monkeypatch.setattr(github, "current_base", lambda: base)
        monkeypatch.setattr(hosted.builder, "_check_cli", lambda: None)
        monkeypatch.setattr(hosted.builder.publisher, "run_allure", simulate)
        first = dict.fromkeys(github.WORKFLOWS, 11)
        assert hosted.scan(tmp_path, root, first, str(run["id"]))
        result, checked, unavailable, changes = hosted.prepare(tmp_path, first)
        assert result.exit_code == checked == unavailable == 0
        assert "staging/release/" in changes and len(downloads) == 3
        metadata_only = github.staging_metadata(item)
        assert len(downloads) == 3
        report = tmp_path / "site/staging/release"
        assert (report / "index.html").exists() is (problem != "Smoke")
        state = json.loads((report / "publication.json").read_bytes())
        assert metadata_only["sha256"] == state["latest_attempt"]["sha256"]
        assert state["latest_attempt"]["release"] == ("FAIL" if problem else "PASS")
        assert bool(state["latest_complete"]) is (problem != "Smoke")
    assert all(not path.parent.exists() for path in downloads)


def test_dry_run_only_forwards_generated_site(
    metadata, archives, tmp_path, monkeypatch
):
    archives("UI")
    monkeypatch.setattr(preview.builder, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(preview.builder, "_check_cli", lambda: None)
    monkeypatch.setattr(preview.builder.publisher, "run_allure", simulate)
    monkeypatch.setattr(
        preview.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected process")
    )
    path = preview.preview(metadata, tmp_path, publish=False)
    with ZipFile(path) as archive:
        assert all(
            n.startswith("staging/release/") or n == "staging/"
            for n in archive.namelist()
        )
        assert not any(
            n.endswith(
                (
                    ".zip",
                    "-result.json",
                    "safe-status.json",
                    "before.json",
                    "staging.json",
                )
            )
            for n in archive.namelist()
        )
        assert "staging/release/index.html" in archive.namelist()
        state = json.loads(archive.read("staging/release/publication.json"))
        assert state["latest_complete"]["release"] == "FAIL"
        assert state["latest_successful"] is None
    with pytest.raises(VerificationError, match="disabled"):
        preview.preview(metadata, tmp_path, publish=True)
    assert list((tmp_path / "reports").iterdir()) == [path.parent]


@pytest.mark.parametrize(
    "reason,code", [("partial", 2), ("cancelled", 0), ("missing", 1)]
)
def test_no_site_and_safe_exit(metadata, archives, tmp_path, monkeypatch, reason, code):
    archives("Smoke")
    if reason == "cancelled":
        metadata["run"]["conclusion"] = "cancelled"
    elif reason == "missing":
        metadata["artifacts"].pop()
    monkeypatch.setattr(preview.builder, "REPORTS", tmp_path / "reports")
    path = tmp_path / "metadata.json"
    path.write_text(json.dumps(metadata))
    assert preview.main(["--metadata", str(path), "--artifacts", str(tmp_path)]) == code
    assert not (tmp_path / "reports").exists()


def test_reconciliation_recovers_coincident_completions_and_gaps(metadata):
    run = metadata["run"]
    runs = [
        run | dict(path=f".github/workflows/{s}.yml", id=n, run_number=n)
        for n, s in enumerate(("ui", "smoke", "integration"), start=12)
    ]
    runs.append(run | {"conclusion": "failure"})
    pages = [
        {"total_count": 4, "workflow_runs": runs[:1]},
        {"total_count": 4, "workflow_runs": runs[1:]},
    ]
    first = {s: 11 for s in ("staging", "ui", "smoke", "integration")}
    planned = sources.reconcile(pages, first, {})
    assert {s.suite for s in planned} == set(first)
    recorded = {s.run_id: s.attempt for s in planned}
    assert not sources.reconcile(pages, first, recorded)
    del recorded[13]
    runs[0]["run_attempt"] = 2
    assert {
        (s.run_id, s.attempt) for s in sources.reconcile(pages, first, recorded)
    } == {(13, 1), (12, 2)}
    assert not sources.reconcile(pages, {"staging": 12}, {})
    with pytest.raises(VerificationError, match="incomplete"):
        sources.reconcile(pages[:1], first, {})
    with pytest.raises(VerificationError, match="overlapping"):
        sources.reconcile([pages[0], pages[0]], first, {})


def test_four_producers_preserve_staging_on_ci_updates(
    metadata,
    archives,
    tmp_path,
    monkeypatch,
    publisher,
    submissions,
    simulate_cli,
):
    """Rehearse one recovered Staging release and three CI jobs on a local site."""
    paths = archives("UI")
    runs = [metadata["run"]]
    prepare, _ = submissions
    requests = {}
    for number, suite in enumerate(("ui", "integration", "smoke"), start=13):
        requests[suite] = prepare(
            number, suite, ("chromium" if suite == "ui" else "orders",)
        )
        runs.append(
            metadata["run"]
            | {
                "path": f".github/workflows/{suite}.yml",
                "id": int(requests[suite]["run_id"]),
                "run_number": number,
                "head_sha": requests[suite]["commit"],
                "run_attempt": 1,
                "conclusion": "success",
            }
        )
    first = dict.fromkeys(["ui", "integration", "staging", "smoke"], 12)
    planned = sources.reconcile([dict(total_count=4, workflow_runs=runs)], first, {})
    assert len(planned) == 4
    current = tmp_path / "site"
    (staging,) = (r for r in planned if r.suite == "staging")
    with monkeypatch.context() as override:
        override.setattr(preview.builder, "_check_cli", lambda: None)
        override.setattr(preview.builder.publisher, "run_allure", simulate)
        data = sources.verify_staging(staging, download=paths.__getitem__, **metadata)
        preview.builder.render_preview(data, current, tmp_path)
    state = current / "publication-state/staging/release"
    state.mkdir(parents=True)
    (state / "before.json").write_bytes(b"{}")

    def staging_bytes(root):
        return {
            p.relative_to(root): p.read_bytes()
            for sub in ("staging", "publication-state/staging")
            for p in (root / sub).rglob("*")
            if p.is_file()
        }

    before = staging_bytes(current)
    for item in planned:
        if item.suite != "staging":
            output = tmp_path / item.suite
            publisher.publish_reports(current, output, **requests[item.suite])
            assert staging_bytes(output) == before
            current = output
    for target in ("orders/smoke", "orders/integration", "ui", "staging/release"):
        assert (current / target / "index.html").is_file()
