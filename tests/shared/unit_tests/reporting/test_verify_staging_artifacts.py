"""Verify downloaded artifacts offline, with real writers and synthetic inputs."""

from hashlib import sha256
import json
import stat
from zipfile import ZipFile, ZipInfo

import pytest

from scripts.reporting.verification import verify_staging_artifacts as verifier

from .helpers import save

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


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
        "team",
        "criticality",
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
    if damage in ("team", "criticality"):
        # Only business entities carry a tier. Choose by label, never ZIP order.
        first = next(
            name
            for name, body in results.items()
            if name.endswith("-result.json")
            and any(label["name"] == damage for label in json.loads(body)["labels"])
        )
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
    elif damage in ("team", "criticality"):
        label = next(entry for entry in data["labels"] if entry["name"] == damage)
        label["value"] = "tampered"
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
