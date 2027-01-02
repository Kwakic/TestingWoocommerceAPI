"""Validate the public site and the per-producer receipts that travel with it.

A producer owns a set of current report trees. Older attempts refer to the
same destinations after rollover, so store each current tree hash once.
Do not use the bounded Allure trend to infer which attempts were processed.
"""

from dataclasses import fields
from hashlib import file_digest, sha256
from pathlib import Path
import re

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.publisher.publisher_sources import PRODUCERS, Source
from scripts.reporting.allure.staging_history import NAMES, digest, require

from scripts.reporting.portal.generate_portal import ENTITY_METADATA, read_summary

SUITES = {name for name, _ in PRODUCERS.values()}
STATE = Path("publication-state")
ROLLOUT = STATE / "rollout.json"
ROOT_FILES = {"index.html", "style.css", "build.json", ".nojekyll"}
# Only these fixed codes may cross into the public ledger or Actions summary.
SOURCE_ERRORS = {
    "candidate": "INVALID_CANDIDATE",
    "release evidence": "INVALID_EVIDENCE",
    "Allure results": "INVALID_ALLURE",
    "source API": "SOURCE_API_FAILED",
    "source inventory or download": "DOWNLOAD_FAILED",
    "missing or ambiguous artifact": "MISSING_OR_AMBIGUOUS_UPLOAD",
    "upload interval": "UPLOAD_TIMING_MISMATCH",
    "required job outcome": "JOB_OUTCOME_MISMATCH",
    "artifact digest": "INVALID_DIGEST",
    "expired or unavailable artifact": "EXPIRED",
}
REASONS = {
    *SOURCE_ERRORS.values(),
    "INVALID_SOURCE",
    "REPLAY_UNAVAILABLE",
    "GENERATION_FAILED",
}
# These are static assets emitted by the pinned Allure CLI, never test uploads.
PLUGINS = {
    "behaviors/index.js": "1db0d55ecf6ba837a75f327fd2e7e8be4c22167ce47cfea00d793018fe62f4b8",
    "packages/index.js": "55a609e3493d08730b0dab8e9a512ff73cc0309a534eb5eac43429679e7fbd62",
    "screen-diff/index.js": "1e0ac631ef2904b2f0bcd99c5dc24ffef7eb3c6643fac6fe20088615151498c1",
    "screen-diff/styles.css": "4b3c1877c0587cc96c4e14563c0df0bd0ab9bdfd5e1d40d1aca531d917b96d35",
}
STAGING_FILES = {
    "app.js",
    "index.html",
    "styles.css",
    "publication.json",
    "favicon.ico",
    "export/mail.html",
    "export/influxDbData.txt",
    "export/prometheusData.txt",
    *(f"history/{name}" for name in NAMES),
    *(f"data/{name}.csv" for name in ("behaviors", "categories", "suites")),
    *(
        f"data/{name}.json"
        for name in ("behaviors", "categories", "packages", "suites", "timeline")
    ),
    *(
        f"widgets/{name}.json"
        for name in (
            "behaviors",
            "categories-trend",
            "categories",
            "duration-trend",
            "duration",
            "environment",
            "executors",
            "history-trend",
            "launch",
            "retry-trend",
            "severity",
            "status-chart",
            "suites",
            "summary",
        )
    ),
}


def targets(suite):
    """Derive destinations from the same entity registry as the CI publisher."""
    if suite == "staging":
        return {"staging/release"}
    if suite == "ui":
        return {"ui"}
    return {f"{entity}/{suite}" for entity in ENTITY_METADATA} | (
        {"shared/smoke"} if suite == "smoke" else set()
    )


def receipt_path(suite):
    """Keep receipts outside reports and the CI replay manifest glob."""
    return STATE / "receipts" / f"{suite}-receipt.json"


def tree_hash(root, *, exclude=()):
    """Bind relative paths and file bytes without timestamps or ambiguous joins."""
    files = {}
    for path in root.rglob("*"):
        builder._plain(path)
        if path.is_file() and path.relative_to(root).as_posix() not in exclude:
            with path.open("rb") as stream:
                files[path.relative_to(root).as_posix()] = file_digest(
                    stream, "sha256"
                ).hexdigest()
    return digest(files)


def receipt(site, suite, attempts):
    """Bind a producer's ordered attempts to all its current outputs and checkpoints."""
    reports = {}
    for target in targets(suite):
        report, state = site / target, site / STATE / target
        if report.exists():
            reports[target] = {
                "content_sha256": tree_hash(report),
                "state_sha256": tree_hash(state),
            }
    body = {"suite": suite, "attempts": attempts, "reports": reports}
    return body | {"receipt_sha256": digest(body)}


def _positive(value):
    return type(value) is int and 0 < value < 2**63


def check_boundaries(first):
    """Require one explicit inclusive boundary for every supported workflow."""
    require(
        isinstance(first, dict)
        and first.keys() == SUITES
        and all(_positive(value) for value in first.values()),
        "invalid rollout",
    )


def _check_attempts(rows, suite, first, reports):
    require(isinstance(rows, list) and len(rows) <= 50000, "receipt limit")
    last = (0, 0)
    for row in rows:
        require(
            isinstance(row, dict)
            and row.keys() == {"source", "status", "reason", "targets"}
        )
        require(
            isinstance(row["source"], dict)
            and row["source"].keys() == {f.name for f in fields(Source)}
        )
        item = Source(**row["source"])
        require(item.suite == suite and item.conclusion in ("success", "failure"))
        require(all(_positive(n) for n in (item.run_id, item.number, item.attempt)))
        require(re.fullmatch("[a-f0-9]{40}", item.commit) and item.number >= first)
        require(last < (item.number, item.attempt), "receipt ordering")
        last = item.number, item.attempt
        if row["status"] == "ABANDONED_EXPIRED":
            require(row["reason"] == "EXPIRED" and row["targets"] == [])
        elif row["status"] == "UNRESOLVED":
            require(row["reason"] in REASONS and row["targets"] == [])
        else:
            require(
                row["status"] == "APPLIED"
                or (
                    suite == "staging"
                    and row["status"] == "PARTIAL"
                    and item.conclusion == "failure"
                )
            )
            require(
                row["reason"] is None
                and row["targets"]
                and row["targets"] == sorted(set(row["targets"]))
                and set(row["targets"]) <= reports.keys(),
                "missing report",
            )


def staging_state(site, first):
    """Return ordered attempts and verified Staging records for validation and display."""
    rows = _read_receipt(site, "staging", first)
    points, latest, history, _ = builder.load_site(site)
    applied = {}
    verified = []
    for row in rows:
        if row["status"] in ("UNRESOLVED", "ABANDONED_EXPIRED"):
            continue
        item = Source(**row["source"])
        verified.append((item, row["status"] == "APPLIED"))
        if row["status"] == "APPLIED":
            applied[item.number] = item

    def matches(run, item, complete):
        require(
            Source.from_release(run) == item and run["complete"] is complete,
            "Staging receipt mismatch",
        )

    require(
        bool(verified) == bool(latest) and len(points) == len(applied),
        "missing Staging receipt",
    )
    if latest:
        matches(latest, *verified[-1])
    for point, item in zip(points, applied.values()):
        matches(point, item, True)
    return rows, points, latest, history


def _check_ci(site, suite, rows, first):
    """Match retained CI source IDs in both directions. Older receipts survive eviction."""
    for target in targets(suite):
        manifest = site / STATE / target / "runs.json"
        expected = {
            row["source"]["number"]: row["source"]
            for row in rows
            if target in row["targets"]
        }
        if not manifest.exists():
            require(not expected, "missing CI replay ledger")
            continue
        data = builder._read(manifest)
        floor = data["floor"]
        require(
            type(floor) is int
            and floor >= 0
            and 0 < len(data["runs"]) <= builder.publisher.HISTORY_LIMIT
        )
        retained = {}
        previous = floor
        for run in data["runs"]:
            number = run["run_number"]
            require(_positive(number) and number > previous, "CI ledger ordering")
            previous = number
            if number >= first:
                retained[number] = run
        require(
            set(retained) == {n for n in expected if n > floor}, "CI receipt mismatch"
        )
        for number, run in retained.items():
            item = expected[number]
            require(
                run["source_run_id"] == str(item["run_id"])
                and run["commit"] == item["commit"]
                and 1 <= run.get("source_attempt", 1) <= item["attempt"],
                "CI identity",
            )
        latest = data["runs"][-1]
        report = builder._read(site / target / "publication.json")
        require(
            all(report.get(k) == v for k, v in latest.items() if k != "artifacts"),
            "CI report identity",
        )


def _check_staging_file(path, name):
    if name.startswith("plugin/"):
        asset = name.removeprefix("plugin/")
        require(
            asset in PLUGINS
            and path.stat().st_size <= 1024 * 1024
            and sha256(path.read_bytes()).hexdigest() == PLUGINS[asset],
            "unexpected plugin",
        )
    elif re.fullmatch(r"data/test-cases/[a-f0-9]{1,16}\.json", name):
        case = builder._read(path)
        require(
            not any(
                case.get(k)
                for k in ("attachments", "steps", "beforeStages", "afterStages")
            )
            and not case.get("testStage", {}).get("attachments")
            and not case.get("testStage", {}).get("steps"),
            "Staging attachment",
        )
    else:
        require(name in STAGING_FILES, "unexpected Staging file")


def _check_files(site):
    """Allow CI attachments only inside their reports. Reject private inputs everywhere."""
    builder._check_tree(site)
    known = {t for suite in SUITES for t in targets(suite)}
    receipts = {receipt_path(s) for s in SUITES}
    for path in site.rglob("*"):
        rel = path.relative_to(site)
        require(
            all(
                not name.startswith(".") and "\\" not in name and ":" not in name
                for name in rel.parts
            )
            or rel.as_posix() == ".nojekyll",
            "private path",
        )
        if path.is_dir():
            continue
        name = rel.as_posix()
        if (
            name in ROOT_FILES
            or rel in receipts
            or rel in (ROLLOUT, builder.CHECKPOINT)
        ):
            continue
        if name.startswith("staging/release/"):
            _check_staging_file(path, name.removeprefix("staging/release/"))
            continue
        if rel.parts[0] == "publication-state":
            require(
                rel.parent.relative_to(STATE).as_posix() in known - {"staging/release"}
                and re.fullmatch(r"runs\.json|[1-9][0-9]*\.json\.gz", path.name),
                "unexpected replay file",
            )
            continue
        target = "ui" if rel.parts[0] == "ui" else "/".join(rel.parts[:2])
        require(
            target in known - {"staging/release"} and name.startswith(target + "/"),
            "unknown report path",
        )
        require(
            path.suffix.lower() not in {".zip", ".tar", ".gz", ".tgz", ".7z", ".env"}
            and path.name.lower()
            not in {
                "safe-status.json",
                "approval.json",
                "candidate.json",
                "staging.json",
                "publication-source.json",
                "environment.properties",
                "executor.json",
                "junit.xml",
            }
            and not path.name.lower().endswith(("-result.json", "-container.json")),
            "private input",
        )
    for name in ("index.html", "style.css", "build.json"):
        require(
            (site / name).is_file() and (site / name).stat().st_size, "missing portal"
        )
    require(isinstance(builder._read(site / "build.json"), dict))
    for target in known - {"staging/release"}:
        folder = site / target
        if folder.exists() or (site / STATE / target).exists():
            require(
                all(
                    (folder / f).is_file() and (folder / f).stat().st_size
                    for f in ("app.js", "styles.css", "index.html")
                )
                and read_summary(folder),
                "invalid CI report",
            )


def _read_receipt(site, suite, first):
    """Check the receipt schema and bind the report bytes before using its data."""
    saved = builder._read(site / receipt_path(suite))
    require(
        isinstance(saved, dict)
        and saved.keys() == {"suite", "reports", "attempts", "receipt_sha256"}
        and isinstance(saved["reports"], dict),
        "invalid receipt schema",
    )
    rows = saved["attempts"]
    _check_attempts(rows, suite, first[suite], saved["reports"])
    require(saved == receipt(site, suite, rows), "receipt hash mismatch")
    return rows


def validate(site, first, *, allow_legacy=False):
    """Verify every receipt before reconciliation and again before handoff.

    The only migration input without receipts is a CI-only base. A caller
    must explicitly allow that initial import. The output always has state.
    """
    check_boundaries(first)
    empty = {suite: [] for suite in SUITES}
    builder._plain(site)
    if not site.exists() or not any(site.iterdir()):
        require(allow_legacy, "empty site")
        return empty
    _check_files(site)
    if not (site / ROLLOUT).exists():
        require(
            allow_legacy
            and not (site / STATE / "receipts").exists()
            and not (site / "staging").exists()
            and not (site / STATE / "staging").exists(),
            "missing rollout",
        )
        for suite in SUITES - {"staging"}:
            _check_ci(site, suite, [], first[suite])
        return empty
    stored = builder._read(site / ROLLOUT)
    check_boundaries(stored)
    require(stored == first, "rollout changed")
    result = {"staging": staging_state(site, first)[0]}
    for suite in SUITES - {"staging"}:
        rows = _read_receipt(site, suite, first)
        _check_ci(site, suite, rows, first[suite])
        result[suite] = rows
    return result
