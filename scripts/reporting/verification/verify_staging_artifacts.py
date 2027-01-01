"""Reconcile three original GitHub Actions ZIPs offline, without extracting them.

The run record must come from an independent review of GitHub's run summary
and artifact checksums. A match verifies consistency, never permission to
publish, merge or deploy. See the QA release handbook for the record format.
"""

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re
import stat
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from scripts.staging import allure_export as allure
from scripts.staging.evidence import Evidence, FIELDS
from scripts.staging.validation import ROOT

# These are small, flat text-only artifacts. Bound compressed and expanded
# bytes separately. No member name is ever used as a filesystem destination.
MAX_BYTES = 16 * 1024 * 1024
MAX_FILES = 10000
RESULT_NAME = re.compile(r"[a-f0-9-]{36}-result\.json")
IDENTITY = ("commit", "run_id", "attempt", "candidate_attempt", "image")


def _require(condition):
    if not condition:
        raise ValueError("Inconsistent hosted evidence")


def _json(raw):
    """Reject ambiguous records instead of letting the last duplicate key win."""

    def unique(pairs):
        data = dict(pairs)
        _require(len(data) == len(pairs))
        return data

    data = json.loads(raw, object_pairs_hook=unique)
    _require(isinstance(data, dict))
    return data


def _read_zip(path, digest, required, *, results=False):
    _require(not path.is_symlink() and path.is_file())
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    _require(len(raw) <= MAX_BYTES and sha256(raw).hexdigest() == digest)
    files = {}
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        _require(
            len(entries) <= MAX_FILES and sum(e.file_size for e in entries) <= MAX_BYTES
        )
        for item in entries:
            name = item.filename
            _require(
                name == item.orig_filename
                and name not in files
                and (name in required or (results and RESULT_NAME.fullmatch(name)))
                and stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG)
                and not item.flag_bits & 1
                and item.compress_type in (ZIP_STORED, ZIP_DEFLATED)
            )
            files[name] = archive.read(item)
    _require(required <= files.keys())
    return files


def validate_record(run):
    """Validate all filename components before selecting this attempt's ZIPs."""
    fields = {*IDENTITY, "run_number", "release", "export", "sha256"}
    if set(run) != fields:
        _require(set(run) == fields | {"complete", "synthetic"})
        _require(type(run["synthetic"]) is bool and type(run["complete"]) is bool)
    _require(set(run["sha256"]) == {"candidate", "evidence", "allure"})
    _require(
        all(re.fullmatch("[0-9a-f]{64}", digest) for digest in run["sha256"].values())
    )
    _require(type(run["run_number"]) is int and run["run_number"] > 0)
    _require(run["release"] in ("PASS", "FAIL") and run["export"] in ("OK", "PARTIAL"))
    identity = {key: run[key] for key in IDENTITY} | {"environment": "staging"}
    allure.evidence_identity(identity)
    _require(int(run["candidate_attempt"]) <= int(run["attempt"]))
    return identity


def _candidate(files, identity):
    """Compare the candidate to the checkout's package and component policy."""
    # Only the read job opens source archives. Keep the Pages writer stdlib-only.
    import yaml

    policy = yaml.safe_load(
        (ROOT / ".github/workflows/continuous-delivery.yml").read_text(encoding="utf-8")
    )["env"]
    versions = (ROOT / "docker/dev/application/versions.env").read_text(
        encoding="utf-8"
    )
    repo = allure.REPOSITORY
    owner = repo.split("/")[0].lower()
    image = identity["image"]
    digest = image.split("@")[1]
    _require(image == f"ghcr.io/{owner}/{policy['GHCR_CANDIDATE_PACKAGE']}@{digest}")
    commit, run, attempt = (
        identity["commit"],
        identity["run_id"],
        identity["candidate_attempt"],
    )
    expected = {
        "status": "candidate",
        "visibility": policy["GHCR_CANDIDATE_VISIBILITY"],
        "repository": repo,
        "commit": commit,
        "run_id": run,
        "attempt": attempt,
        "tag": f"sha-{commit}-{run}-{attempt}",
        "image": image,
        "digest": digest,
        "versions": dict(
            line.split("=", 1) for line in versions.splitlines() if "_VERSION=" in line
        ),
    }
    _require(_json(files["candidate.json"]) == expected)


def _evidence(files, identity, run):
    """Check suite policy and regenerate the two projections without parsing XML."""
    data = _json(files["staging.json"])
    _require(
        set(data)
        == {
            *identity,
            "schema_version",
            "status",
            "deployment",
            "runtime",
            "teardown",
            "suites",
            "totals",
        }
    )
    _require(all(data[key] == value for key, value in identity.items()))
    _require(type(data["schema_version"]) is int and data["schema_version"] == 1)
    _require(data["deployment"] == data["runtime"] == "PASS")
    _require(data["teardown"] in ("PASS", "UNCONFIRMED"))
    _require(data["status"] == run["release"])
    _require(all(type(value) is int for value in data["totals"].values()))
    reason = allure.coverage_reason(data)
    _require(run["export"] == ("PARTIAL" if reason else "OK"))
    for row in data["suites"].values():
        if row["status"] == "NOT_RUN":
            continue
        _require(set(row) == {*FIELDS, "status", "seconds", "cases"})
        seconds = row["seconds"]
        _require(
            type(seconds) in (int, float) and math.isfinite(seconds) and seconds >= 0
        )
        for case in row["cases"]:
            _require(
                set(case) == {"name", "status"}
                and re.fullmatch(r"test_\w+::test_\w+", case["name"], re.ASCII)
            )
    _require(
        files["summary.md"].decode().replace("\r\n", "\n")
        == Evidence.render_summary(data)
    )
    xml = BytesIO()
    Evidence.render_junit(data).write(xml, encoding="utf-8", xml_declaration=True)
    # ElementTree can use Windows line endings when writing to a file path.
    _require(
        files["junit.xml"].replace(b"\r\n", b"\n")
        == xml.getvalue().replace(b"\r\n", b"\n")
    )
    return data


def _observation(filename, raw):
    """Round-trip through the exporter's closed schema, including ownership labels."""
    result = _json(raw)
    uid = result["uuid"]
    _require(
        UUID(uid).version == 4
        and str(UUID(uid)) == uid
        and filename == f"{uid}-result.json"
    )
    labels = {item["name"]: item["value"] for item in result["labels"]}
    statuses = {value: key for key, value in allure.STATUSES.items()}
    case = allure.Observation(
        result["historyId"],
        result["name"],
        labels["suite"],
        labels["entity"],
        labels.get("browser"),
        statuses[result["status"]],
        result.get("statusDetails", {}).get("message"),
        result["start"],
        result["stop"],
    )
    _require(result == (case.result() | {"uuid": uid}))
    return case


def _compare(files, evidence, number):
    properties, executor = allure.export_metadata(
        allure.evidence_identity(evidence), number
    )
    _require(
        files.pop("environment.properties").decode().replace("\r\n", "\n") == properties
    )
    actual = _json(files.pop("executor.json"))
    _require(type(actual["buildOrder"]) is int and actual == executor)
    cases = [_observation(name, raw) for name, raw in files.items()]
    _require(cases and len({c.history_id for c in cases}) == len(cases))
    # ZIP order is arbitrary. Evidence omits parameter values, so compare
    # multiplicities of each static source and outcome, never just totals.
    expected = Counter(
        (suite, case["name"], case["status"])
        for suite, row in evidence["suites"].items()
        for case in row["cases"]
        if case["status"] != "NOT_RUN"
    )
    _require(expected == Counter((c.suite, c.source_name, c.status) for c in cases))
    return Counter(c.status for c in cases)


class VerificationError(ValueError):
    """Expose the failed verification stage only, never archive data or paths."""


@dataclass(frozen=True)
class VerifiedBundle:
    """Retain the exact verified bytes so rendering cannot reopen changed ZIPs."""

    record: dict
    files: dict[str, bytes]
    outcomes: Counter
    complete: bool


def verified_bundle(record: Path | dict, directory: Path) -> VerifiedBundle:
    """Recheck a reviewed record or retained ledger entry against the original ZIPs."""
    stage = "run record"
    try:
        run = _json(record.read_bytes()) if isinstance(record, Path) else record
        validate_record(run)
        suffix = f"{run['commit']}-{run['run_id']}-{run['attempt']}.zip"
        paths = {
            "candidate": directory
            / f"woocommerce-candidate-{run['commit']}-{run['candidate_attempt']}.zip",
            "evidence": directory / f"staging-evidence-{suffix}",
            "allure": directory / f"staging-allure-{run['export']}-{suffix}",
        }
    except Exception:
        raise VerificationError(stage) from None
    return verify_archives(run, paths)


def verify_archives(
    run: dict, paths: dict[str, Path], *, from_actions=False
) -> VerifiedBundle:
    """Verify exact archives from reviewed names or a trusted Actions ID selection.

    The Actions API attests the ZIP digests. Derive the image from the bound
    manifest and completeness from evidence, never from an artifact label.
    """
    stage = "candidate"
    try:
        checksums = run["sha256"]
        manifest = _read_zip(
            paths["candidate"], checksums["candidate"], {"candidate.json"}
        )
        if from_actions:
            run = run | {"image": _json(manifest["candidate.json"])["image"]}
        identity = validate_record(run)
        _candidate(manifest, identity)
        stage = "release evidence"
        evidence = _evidence(
            _read_zip(
                paths["evidence"],
                checksums["evidence"],
                {"staging.json", "summary.md", "junit.xml"},
            ),
            identity,
            run,
        )
        stage = "Allure results"
        files = _read_zip(
            paths["allure"],
            checksums["allure"],
            {"executor.json", "environment.properties"},
            results=True,
        )
        counts = _compare(files.copy(), evidence, run["run_number"])
        complete = allure.coverage_reason(evidence) is None
        _require(run.get("complete", complete) is complete)
        if from_actions:
            run = run | {"complete": complete, "synthetic": False}
        return VerifiedBundle(run, files, counts, complete)
    except Exception:
        raise VerificationError(stage) from None


def verify(record: Path, directory: Path) -> dict:
    """Verify one original download set against an independently trusted run record."""
    bundle = verified_bundle(record, directory)
    return {
        "release": bundle.record["release"],
        "export": bundle.record["export"],
        "outcomes": bundle.outcomes,
    }


def main(argv=None) -> int:
    """Return 0 for consistent full coverage, 2 for diagnostics only, 1 for rejection."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "record", type=Path, help="Reviewed run JSON with ZIP checksums"
    )
    parser.add_argument(
        "directory", type=Path, help="Folder containing the original ZIPs"
    )
    args = parser.parse_args(argv)
    try:
        result = verify(args.record, args.directory)
    except VerificationError as error:
        print(f"REJECTED - check {error} against the reviewed workflow attempt.")
        return 1
    counts = result["outcomes"]
    print(f"Verified 3 ZIPs | release {result['release']} | export {result['export']}")
    print(" | ".join(f"{status} {counts[status]}" for status in allure.STATUSES))
    if result["export"] == "PARTIAL":
        print("Diagnostics only. Exclude from complete trends.")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
