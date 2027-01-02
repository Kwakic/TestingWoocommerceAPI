"""Reusable synthetic archives, fixed report times and local Allure output for publisher tests."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import shutil
from zipfile import ZipFile

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.allure import staging_history as policy

STARTED = datetime(2026, 12, 1, 13, 30, tzinfo=UTC)
PUBLISHED = STARTED + timedelta(minutes=45)


def report(folder, *, started=STARTED, run_id="42", **counts):
    """Write the minimal CI site files consumed by the portal."""
    folder.mkdir(parents=True)
    for name in ("index.html", "app.js", "styles.css"):
        (folder / name).write_text("Report content", encoding="utf-8")
    widgets = folder / "widgets"
    widgets.mkdir()
    stats = dict(passed=1, failed=0, broken=0, skipped=0, unknown=0) | counts
    (widgets / "summary.json").write_text(
        json.dumps(
            {
                "statistic": {**stats, "total": sum(stats.values())},
                "time": {"start": int(started.timestamp() * 1000)},
            }
        ),
        encoding="utf-8",
    )
    (widgets / "environment.json").write_text(
        json.dumps([{"name": "ci_job_id", "values": [run_id]}]), encoding="utf-8"
    )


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


def read(path):
    """Load JSON from a generated site file."""
    return json.loads(path.read_bytes())


def snapshot(root):
    """Capture every relative file and byte for whole-site comparisons."""
    return {f.relative_to(root): f.read_bytes() for f in root.rglob("*") if f.is_file()}


def simulate(inputs, out):
    """Stand in only for Java. Keep executor, IDs, timings and trend retention observable."""
    (folder,) = inputs
    run = read(folder / "executor.json")
    number = run["buildOrder"]
    if out.exists():
        shutil.rmtree(out)
    for path in ("history", "widgets", "data/test-cases"):
        (out / path).mkdir(parents=True)
    for name in ("index.html", "app.js", "styles.css"):
        (out / name).write_text(str(number))
    write = builder._write
    write(out / "widgets/executors.json", [run])
    write(
        out / "widgets/environment.json",
        [{"name": "ci_job_id", "values": [run["buildUrl"].split("/")[-1]]}],
    )
    history = {p.name: read(p) for p in (folder / "history").glob("*.json")}
    cases = history.get("history.json", {})
    counts = dict.fromkeys(policy.COUNT_KEYS, 0)
    by_suite = {}
    for i, path in enumerate(folder.glob("*-result.json")):
        result = read(path)
        suite = next(
            label["value"] for label in result["labels"] if label["name"] == "suite"
        )
        per_suite = by_suite.setdefault(suite, dict.fromkeys(policy.COUNT_KEYS, 0))
        key, status = result["historyId"], result["status"]
        uid = f"{number:08x}{i:08x}"
        write(
            out / f"data/test-cases/{uid}.json",
            dict(historyId=key, uid=uid, status=status),
        )
        item = dict(uid=uid, status=status, time=dict(start=1, stop=25, duration=24))
        if "statusDetails" in result:
            item["statusDetails"] = result["statusDetails"]["message"]
        case = cases.setdefault(
            key, dict(items=[], statistic=dict.fromkeys(policy.COUNT_KEYS, 0))
        )
        case["items"] = [item, *case["items"][:19]]
        for k in (status, "total"):
            case["statistic"][k] += 1
            counts[k] += 1
            per_suite[k] += 1
    items = [dict(name=s, statistic=by_suite[s]) for s in sorted(by_suite)]
    write(out / "widgets/suites.json", dict(total=len(items), items=items))
    write(out / "widgets/summary.json", dict(statistic=counts, time={"start": 1}))
    write(out / "history/history.json", cases)
    stats = (
        counts,
        {"duration": 24},
        {"Product defects": 1} if counts["failed"] else {},
        {"run": counts["total"], "retry": 0},
    )
    for name, data in zip(policy.TRENDS, stats):
        entry = dict(buildOrder=number, reportName=run["reportName"], data=data)
        write(out / "history" / name, [entry, *history.get(name, [])[:19]])
