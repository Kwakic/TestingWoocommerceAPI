"""Verify downloaded artifacts offline, with real writers and synthetic inputs."""

from hashlib import sha256
import json
import stat
from zipfile import ZipFile, ZipInfo

import pytest

from scripts import staging_allure as allure
from scripts import verify_staging_artifacts as verifier
from scripts.staging_evidence import Evidence
from scripts.staging_validation import ROOT, SECRETS

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
COMMIT = "a" * 40
DIGEST = "sha256:" + "d" * 64
IMAGE = "ghcr.io/kwakic/testingwoocommerceapi-woocommerce-candidate@" + DIGEST


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    """Make a hosted-style attempt from synthetic observations and real writers."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setenv("CANDIDATE_ATTEMPT", "1")

    def build(problem=None, *, number=12, attempt=2):
        run_id = str(309 + number)
        commit = COMMIT if number == 12 else f"{number:040x}"
        monkeypatch.setenv("GITHUB_RUN_ID", run_id)
        monkeypatch.setenv("GITHUB_RUN_ATTEMPT", str(attempt))
        monkeypatch.setenv("GITHUB_SHA", commit)
        folder = tmp_path / f"source-{number}-{attempt}"
        source = Evidence(folder / "mandatory", IMAGE, allure.SUITES)
        source.data.update(deployment="PASS", runtime="PASS")
        cases = []
        for suite in allure.SUITES:
            source.start(suite)
            if suite == "Smoke" and problem == "setup":
                # The child reports the fixture error and marks its remaining
                # selected case NOT_RUN. Only the error goes into Allure.
                error = allure.Case(
                    "tests/shared/test_store.py::test_smoke",
                    suite,
                    "ERROR",
                    1,
                    5,
                    "setup_error",
                )
                cases.append(error)
                assert not source.collect(
                    suite,
                    [
                        error.evidence_line(),
                        b"STAGING_CASE NOT_RUN test_store test_remaining",
                    ],
                    [2, 0, 0, 1, 0, 1, 2],
                )
                break
            failed = problem == suite
            status = "FAIL" if failed else "PASS"
            browser = "chromium" if suite == "UI" else None
            scope = "ui" if browser else "shared"
            case = allure.Case(
                f"tests/{scope}/test_store.py::test_{suite.lower()}",
                suite,
                status,
                1,
                25,
                "assertion" if failed else None,
                browser,
            )
            group = [case]
            if suite == "Integration":
                for param in ("a", "b"):
                    group.append(
                        allure.Case(
                            f"tests/products/test_shop.py::test_read[{param}]",
                            suite,
                            "SKIP",
                            2,
                            10,
                        )
                    )
            cases.extend(group)
            assert source.collect(
                suite,
                [c.evidence_line() for c in group],
                [len(group), 1, len(group) - 1, int(failed), 0, 0, int(failed)],
            )
            source.suites[suite]["status"] = status
            if failed and suite == "Smoke":
                break
        source.removed()
        source.save(problem is None)
        runtime = {name: "synthetic-private-" + name for name in SECRETS}
        result = allure.export_allure(
            folder, cases, source.data, runtime, run_number=number
        )
        assert result.status in ("OK", "PARTIAL")
        versions = (ROOT / "docker/dev/application/versions.env").read_text(
            encoding="utf-8"
        )
        manifest = {
            "status": "candidate",
            "visibility": "public",
            "repository": allure.REPOSITORY,
            "commit": commit,
            "run_id": run_id,
            "attempt": "1",
            "tag": f"sha-{commit}-{run_id}-1",
            "image": IMAGE,
            "digest": DIGEST,
            "versions": dict(
                line.split("=", 1)
                for line in versions.splitlines()
                if "_VERSION=" in line
            ),
        }
        record = {key: source.data[key] for key in verifier.IDENTITY}
        record.update(
            run_number=number,
            release=source.data["status"],
            export=result.status,
            sha256={},
        )
        names = {
            "candidate": f"woocommerce-candidate-{commit}-1.zip",
            "evidence": f"staging-evidence-{commit}-{run_id}-{attempt}.zip",
            "allure": f"staging-allure-{result.status}-{commit}-{run_id}-{attempt}.zip",
        }
        files = {
            "candidate": {"candidate.json": json.dumps(manifest).encode()},
            "evidence": {p.name: p.read_bytes() for p in source.directory.iterdir()},
            "allure": {
                p.name: p.read_bytes() for p in (result.directory / "results").iterdir()
            },
        }
        return record, names, files

    return build


def save(tmp_path, record, names, files):
    """Recompute checksums after mutation so tests exercise content verification."""
    for kind, members in files.items():
        path = tmp_path / names[kind]
        with ZipFile(path, "w") as archive:
            for name, body in reversed(list(members.items())):
                archive.writestr(name, body)
        record["sha256"][kind] = sha256(path.read_bytes()).hexdigest()
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record))
    return path


@pytest.mark.parametrize(
    "problem,verdict,export,exit_code",
    [(None, "PASS", "OK", 0), ("UI", "FAIL", "OK", 0), ("Smoke", "FAIL", "PARTIAL", 2)],
)
def test_real_writers_reconcile_in_any_zip_order(
    tmp_path, bundle, capsys, problem, verdict, export, exit_code
):
    record = save(tmp_path, *bundle(problem))
    assert verifier.main([str(record), str(tmp_path)]) == exit_code
    log = capsys.readouterr().out
    assert f"release {verdict} | export {export}" in log
    if problem == "Smoke":
        assert "Diagnostics only" in log and "FAIL 1 | SKIP 0" in log
    else:
        assert "SKIP 2" in log


@pytest.mark.parametrize("kind", ["candidate", "evidence", "allure"])
@pytest.mark.parametrize("damage", ["missing", "corrupt", "checksum"])
def test_original_zip_required(tmp_path, bundle, kind, damage):
    record, names, files = bundle()
    path = save(tmp_path, record, names, files)
    target = tmp_path / names[kind]
    if damage == "missing":
        target.unlink()
    else:
        target.write_bytes(b"bad zip")
        if damage == "corrupt":
            record["sha256"][kind] = sha256(target.read_bytes()).hexdigest()
            path.write_text(json.dumps(record))
    with pytest.raises(verifier.VerificationError):
        verifier.verify(path, tmp_path)


@pytest.mark.parametrize(
    "kind,key,bad",
    [
        ("candidate", "attempt", "2"),
        ("candidate", "digest", "sha256:" + "b" * 64),
        ("candidate", "commit", "b" * 40),
        ("candidate", "versions", {}),
        ("candidate", "repository", "other/shop"),
        ("candidate", "tag", "latest"),
        ("evidence", "candidate_attempt", "2"),
        ("evidence", "attempt", "1"),
        ("evidence", "run_id", "322"),
        ("evidence", "environment", "ci"),
        ("evidence", "image", "shop:latest"),
        ("evidence", "teardown", "UNCONFIRMED"),
        ("evidence", "totals", {}),
        ("evidence", "status", "FAIL"),
        ("allure", "buildUrl", "https://example.invalid"),
        ("allure", "buildOrder", 11),
    ],
)
def test_reject_cross_run_metadata(tmp_path, bundle, kind, key, bad):
    record, names, files = bundle()
    name = {
        "candidate": "candidate.json",
        "evidence": "staging.json",
        "allure": "executor.json",
    }[kind]
    data = json.loads(files[kind][name])
    data[key] = bad
    files[kind][name] = json.dumps(data).encode()
    with pytest.raises(verifier.VerificationError):
        verifier.verify(save(tmp_path, record, names, files), tmp_path)


@pytest.mark.parametrize(
    "damage",
    [
        "case",
        "status",
        "unskip",
        "label",
        "history",
        "uuid",
        "timing",
        "attachment",
        "duplicate_key",
        "no_result",
        "summary",
        "junit",
        "environment",
        "extra",
        "hidden",
        "traversal",
        "link",
    ],
)
def test_reject_inconsistent_contents_safely(tmp_path, bundle, capsys, damage):
    record, names, files = bundle()
    results = files["allure"]
    first, second, *_ = [n for n in results if n.endswith("-result.json")]
    if damage in ("status", "unskip"):
        # UUID filenames have no stable traversal order. Select by outcome so
        # the mutation always changes the evidence, including on Linux runners.
        original = "passed" if damage == "status" else "skipped"
        first = next(
            name
            for name, body in results.items()
            if name.endswith("-result.json") and json.loads(body)["status"] == original
        )
    data = json.loads(results[first])
    if damage == "case":
        data["name"] = data["fullName"] = "test_store::test_other"
    elif damage in ("status", "unskip"):
        data["status"] = "skipped" if damage == "status" else "passed"
        assert data["status"] != original
    elif damage == "label":
        data["labels"][0]["value"] = "ci"
    elif damage == "history":
        data["historyId"] = json.loads(results[second])["historyId"]
    elif damage == "uuid":
        data["uuid"] = json.loads(results[second])["uuid"]
    elif damage == "timing":
        data["stop"] = -1
    elif damage == "attachment":
        data["attachments"] = [{"name": "private-data"}]
    elif damage == "duplicate_key":
        results["executor.json"] = (
            b'{"name":"private-data",' + results["executor.json"][1:]
        )
    elif damage == "no_result":
        del results[second]
    elif damage in ("summary", "junit"):
        files["evidence"][
            "summary.md" if damage == "summary" else "junit.xml"
        ] = b"private-data"
    elif damage == "environment":
        results["environment.properties"] += b"ENV=ci\n"
    elif damage == "link":
        link = ZipInfo("environment.properties")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        results[link] = results.pop("environment.properties")
    else:
        name = {
            "traversal": "../private-data",
            "hidden": ".private-data",
            "extra": "private-data-attachment.txt",
        }[damage]
        results[name] = b"private-data"
    results[first] = json.dumps(data).encode()
    path = save(tmp_path, record, names, files)
    assert verifier.main([str(path), str(tmp_path)]) == 1
    output = capsys.readouterr()
    assert "REJECTED" in output.out and "private-data" not in str(output)
    assert str(tmp_path) not in str(output)


def test_partial_cannot_claim_full_coverage(tmp_path, bundle):
    record, names, files = bundle("Smoke")
    record["export"] = "OK"
    names["allure"] = names["allure"].replace("PARTIAL", "OK")
    with pytest.raises(verifier.VerificationError, match="release evidence"):
        verifier.verify(save(tmp_path, record, names, files), tmp_path)


def test_fixture_error_omits_blocked_cases(tmp_path, bundle):
    record = save(tmp_path, *bundle("setup"))
    assert verifier.verify(record, tmp_path) == {
        "release": "FAIL",
        "export": "PARTIAL",
        "outcomes": {"ERROR": 1},
    }


@pytest.mark.parametrize(
    "change",
    [
        {"candidate_attempt": "3"},
        {"attempt": "../2"},
        {"commit": "a" * 39},
        {"release": "UNKNOWN"},
        {"export": "REJECTED"},
        {"sha256": {}},
        {"local": True},
        {"run_id": "0"},
    ],
)
def test_untrusted_record_rejected_before_archive_access(tmp_path, bundle, change):
    record, _, _ = bundle()
    path = tmp_path / "record.json"
    path.write_text(json.dumps(record | change))
    with pytest.raises(verifier.VerificationError, match="run record"):
        verifier.verify(path, tmp_path)


def test_independent_checksum_catches_repacked_candidate(tmp_path, bundle):
    record, names, files = bundle()
    path = save(tmp_path, record, names, files)
    with ZipFile(tmp_path / names["candidate"], "a") as archive:
        archive.comment = b"changed without touching candidate.json"
    with pytest.raises(verifier.VerificationError, match="candidate"):
        verifier.verify(path, tmp_path)


def test_duplicate_member_and_limits(tmp_path, monkeypatch):
    path = tmp_path / "archive.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("candidate.json", b"{}")
        with pytest.warns(UserWarning):
            archive.writestr("candidate.json", b"{}")
    digest = sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        verifier._read_zip(path, digest, {"candidate.json"})
    monkeypatch.setattr(verifier, "MAX_BYTES", 1)
    with pytest.raises(ValueError):
        verifier._read_zip(path, digest, {"candidate.json"})
