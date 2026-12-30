"""Rehearse one Staging report locally from reviewed, original Actions archives.

Run from the repository root with python -m scripts.build_staging_history.
No downloads, Pages checkout, portal writes or workflow dispatches occur.
"""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from scripts import staging_history as policy
from scripts.staging_allure import STATUSES
from scripts.staging_history import HistoryError, require
from scripts.staging_validation import ROOT
from scripts.verify_staging_artifacts import (
    MAX_BYTES,
    VerificationError,
    verified_bundle,
)

# The existing standalone publisher lives outside the application package.
sys.path.insert(0, str(ROOT / ".github/portal"))
import allure_results as publisher  # noqa: E402

REPORTS = ROOT / "reports"


def _plain(path):
    require(not path.is_symlink() and not path.is_junction(), "linked path blocked")


def _read(path):
    _plain(path)
    require(
        path.is_file() and path.stat().st_size <= MAX_BYTES,
        "missing or oversized state",
    )

    def unique(pairs):
        values = dict(pairs)
        require(len(values) == len(pairs))
        return values

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def _write(path, value):
    body = json.dumps(value, sort_keys=True, indent=2).encode() + b"\n"
    require(len(body) <= MAX_BYTES, "oversized state")
    path.write_bytes(body)


def _check_tree(folder):
    """Refuse redirects before reading, copying or retiring a local report."""
    _plain(folder)
    for path in folder.rglob("*"):
        _plain(path)
        require(path.is_file() or path.is_dir())


def _load(folder, synthetic, checkpoint=None):
    """Validate local history or a site with a separately stored checkpoint."""
    _plain(folder)
    if not folder.exists():
        require(checkpoint is None or not checkpoint.exists())
        return [], None, {}, {}
    _check_tree(folder)
    require(
        {p.name for p in folder.iterdir()}
        == ({"release"} if checkpoint else {"release", "before.json"}),
        "unexpected Staging workspace",
    )
    report = folder / "release"
    data = _read(report / "publication.json")
    before = _read(checkpoint or folder / "before.json")
    history = {}
    if data["points"]:
        source = report / "history"
        files = list(source.iterdir())
        require({p.name for p in files} == set(policy.NAMES))
        require(sum(p.stat().st_size for p in files) <= MAX_BYTES, "oversized history")
        history = {p.name: _read(p) for p in files}
        require(
            all((report / f).is_file() for f in ("index.html", "app.js", "styles.css"))
        )
    else:
        require({p.name for p in report.iterdir()} == {"publication.json"})
    points, latest = policy.check_ledger(data, history, before, synthetic)
    policy.check_history(history, points, publisher.HISTORY_LIMIT)
    policy.check_history(before, points[:-1], publisher.HISTORY_LIMIT)
    if points:
        for name in policy.TRENDS:
            require(
                history[name][1:]
                == before.get(name, [])[: publisher.HISTORY_LIMIT - 1],
                "checkpoint disagrees with report",
            )
    return points, latest, history, before


def _check_cli():
    cli = shutil.which("allure")
    require(cli, "Allure CLI missing")
    result = subprocess.run(
        [cli, "--version"], capture_output=True, text=True, timeout=30
    )
    require(
        result.returncode == 0 and result.stdout.strip() == policy.CLI_VERSION,
        f"Allure {policy.CLI_VERSION} required",
    )


def _render(bundle, points, history, output, scratch):
    """Render only checked in-memory bytes. Validate IDs, status and retained points."""
    run = bundle.record
    require(bundle.complete is True and run["complete"] is True)
    inputs = scratch / str(run["run_number"])
    inputs.mkdir()
    expected = {}
    for name, body in bundle.files.items():
        if name == "executor.json":
            executor = json.loads(body)
            require(executor["buildOrder"] == run["run_number"])
            executor["reportName"] = policy.title(run)
            body = json.dumps(executor).encode()
        elif name.endswith("-result.json"):
            case = json.loads(body)
            expected[case["historyId"]] = case["status"]
        (inputs / name).write_bytes(body)
    updated = publisher.render_report(
        {"source_run_id": run["run_id"], "run_number": run["run_number"]},
        history,
        [inputs],
        output,
    )
    _check_tree(output)
    policy.check_history(updated, points, publisher.HISTORY_LIMIT)
    counts = {name: bundle.outcomes[key] for key, name in STATUSES.items()} | {
        "unknown": 0
    }
    require(publisher.read_summary(output).counts == counts)
    require(publisher.reported_run_ids(output) == {run["run_id"]})
    require(_read(output / "widgets/executors.json") == [executor])
    require(
        updated["history-trend.json"][0]["data"] == counts | {"total": len(expected)}
    )
    actual = {}
    for path in (output / "data/test-cases").glob("*.json"):
        item = _read(path)
        identity = item["historyId"]
        require(identity not in actual)
        actual[identity] = item["status"]
        items = updated["history.json"][identity]["items"]
        require(items[0]["status"] == item["status"] and items[0]["uid"] == item["uid"])
        prior = history.get("history.json", {}).get(identity, {}).get("items", [])
        require(items[1:] == prior[: publisher.HISTORY_LIMIT - 1])
    require(actual == expected, "generated cases disagree with evidence")
    return updated


def render_preview(bundle, site: Path, scratch: Path):
    """Render a fresh single-point preview. Keep private inputs outside the site."""
    run = bundle.record
    policy.check_source(run, False)
    require(
        bundle.complete and not site.exists(),
        "complete results and fresh site required",
    )
    _check_cli()
    report = site / "staging/release"
    report.mkdir(parents=True)
    history = _render(bundle, [run], {}, report, scratch)
    _write(report / "publication.json", policy.ledger([run], run, history, {}, False))


def _swap(stage, destination, backup):
    """Keep the original on the same volume until both Windows renames succeed."""
    if destination.exists():
        destination.rename(backup)
    try:
        stage.rename(destination)
    except BaseException:
        if backup.exists():
            backup.rename(destination)
        raise
    if backup.exists():
        try:
            shutil.rmtree(backup)
        except OSError:
            # The replacement is already committed locally. A remaining backup
            # blocks the next writer until it has been inspected.
            print("Updated report. Inspect .staging-previous before the next build.")


def _update(bundle, replay, folder, backup, scratch, synthetic):
    points, latest, history, before = _load(folder, synthetic)
    run = bundle.record
    operation = policy.action(points, latest, run)
    if operation in ("unchanged", "partial-unchanged"):
        return operation
    if not latest or policy.key(run) > policy.key(latest):
        latest = run
    stage = scratch / "staging"
    report = stage / "release"
    report.mkdir(parents=True)
    if operation == "partial" and folder.exists():
        # A partial changes one metadata file, never HTML or the checkpoint.
        receipt = report / "publication.json"
        _write(receipt, policy.ledger(points, latest, history, before, synthetic))
        receipt.replace(folder / "release/publication.json")
        return operation
    if operation != "partial":
        _check_cli()
        pending = [bundle]
        if operation in ("replace", "insert"):
            previous = points.pop()
            history = before
            if operation == "insert":
                # Only one point can follow a late insertion. Regenerate it
                # from the original verified ZIPs, never from HTML or JUnit.
                restored = replay(previous)
                require(restored.record == previous, "replay source mismatch")
                pending.append(restored)
        for source in pending:
            before = history
            points.append(source.record)
            history = _render(source, points, before, report, scratch)
    _write(stage / "before.json", before)
    _write(
        report / "publication.json",
        policy.ledger(points, latest, history, before, synthetic),
    )
    _load(stage, synthetic)
    _swap(stage, folder, backup)
    return operation


CHECKPOINT = Path("publication-state/staging/release/before.json")


def load_site(site):
    """Check both halves of a staged report before using the history."""
    return _load(site / "staging", False, site / CHECKPOINT)


def update_site(site, bundle, replay, scratch):
    """Apply the local history rules to a disposable copy of the Pages site.

    The caller discards the whole copy on failure. Only approved report files
    and the replay checkpoint can remain when this function returns.
    """
    policy.check_source(bundle.record, False)
    folder = site / "staging"
    checkpoint = site / CHECKPOINT
    if folder.exists():
        checkpoint.rename(folder / "before.json")
    operation = _update(bundle, replay, folder, scratch / "backup", scratch, False)
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    (folder / "before.json").rename(checkpoint)
    return operation


def build(record: Path, artifacts: Path, *, synthetic=False) -> str:
    """Verify one attempt and safely update the fixed local destination.

    Synthetic fixtures require both an explicit marker and the separate sandbox.
    Returns the ledger operation. A rejected input never authorizes rendering.
    """
    bundle = verified_bundle(record, artifacts)
    policy.check_source(bundle.record, synthetic)
    _plain(REPORTS)
    REPORTS.mkdir(exist_ok=True)
    parent = REPORTS
    if synthetic:
        parent = REPORTS / "synthetic"
        _plain(parent)
        parent.mkdir(exist_ok=True)
    folder = parent / "staging"
    backup = parent / ".staging-previous"
    lock = parent / ".staging-lock"
    _plain(backup)
    lock.mkdir()
    try:
        require(not backup.exists(), "inspect previous interrupted swap")
        with TemporaryDirectory(dir=parent, prefix=".staging-build-") as work:
            return _update(
                bundle,
                lambda prior: verified_bundle(prior, artifacts),
                folder,
                backup,
                Path(work),
                synthetic,
            )
    finally:
        lock.rmdir()


def main(argv=None):
    """Exit 0 for a complete operation, 2 for partial diagnostics, 1 on rejection."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", required=True, type=Path)
    parser.add_argument("--artifacts", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        operation = build(args.record, args.artifacts)
    except (HistoryError, VerificationError) as error:
        print(f"REJECTED - {error}")
        return 1
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        print("REJECTED - check local state, lock, Java and Allure generation")
        return 1
    print(f"Staging history - {operation} | reports/staging/release/publication.json")
    return 2 if operation.startswith("partial") else 0


if __name__ == "__main__":
    raise SystemExit(main())
