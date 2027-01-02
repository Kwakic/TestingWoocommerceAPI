"""Present the latest delivery separately from the retained complete Allure report."""

from pathlib import Path

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.allure.staging_history import require
from scripts.reporting.portal import generate_portal as portal
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.staging.allure_export import SUITES


def _attempt(number, run_id, attempt):
    """Link to the exact attempt even when the workflow has since been rerun."""
    return (
        f'<a href="{portal.ACTIONS}/runs/{run_id}/attempts/{attempt}">'
        f"#{number} · Attempt {attempt}</a>"
    )


def _record(run):
    if not run:
        return "None yet"
    return _attempt(run["run_number"], run["run_id"], run["attempt"])


def _suite_counts(report, totals):
    """Show only known suite names and counts that reconcile with the complete report."""
    widget = builder._read(report / "widgets/suites.json")
    require(
        isinstance(widget, dict)
        and widget.get("total") == len(SUITES)
        and isinstance(widget.get("items"), list)
        and len(widget["items"]) == len(SUITES),
        "unexpected Staging suites",
    )
    suites = {}
    for item in widget["items"]:
        require(
            isinstance(item, dict)
            and item.get("name") in SUITES
            and item["name"] not in suites
            and isinstance(item.get("statistic"), dict)
            and totals.keys() <= item["statistic"].keys(),
            "invalid Staging suite",
        )
        suites[item["name"]] = item["statistic"]
    for key, total in totals.items():
        values = [stats[key] for stats in suites.values()]
        require(
            all(type(v) is int and v >= 0 for v in values) and sum(values) == total,
            "Staging suite counts disagree",
        )
    cells = []
    for name in SUITES:
        stats = suites[name]
        require(0 < stats["total"] == sum(stats[k] for k in portal.RESULT_FIELDS))
        counts = " · ".join(f"{stats[k]} {k}" for k in portal.RESULT_FIELDS if stats[k])
        cells.append(f"<div><dt>{name}</dt><dd>{counts}</dd></div>")
    return '<dl class="release-suites">' + "".join(cells) + "</dl>"


def _report(site, complete, history):
    """Bind all counts, timing and the Allure link to the same complete point."""
    if not complete:
        return '<p class="release-empty">No complete Staging report yet.</p>'
    folder = site / "staging/release"
    summary = portal.read_summary(folder)
    stats = history["history-trend.json"][0]["data"]
    require(
        summary
        and summary.counts == {k: stats[k] for k in portal.RESULT_FIELDS}
        and portal.reported_run_ids(folder) == {complete["run_id"]},
        "Staging summary mismatch",
    )
    counts = " · ".join(f"{v} {k}" for k, v in summary.counts.items() if v)
    return f"""
      <div class="release-report">
        <div><h3>{stats['total']} tests <span>{counts}</span></h3>
          <p>Executed {portal.timestamp(summary.started)} · Serial validation on one image</p></div>
        <a class="release-open" href="./staging/release/">Open Staging Allure #{complete['run_number']}</a>
      </div>
      {_suite_counts(folder, stats)}"""


def _details(site):
    # A legacy CI-only tree has no rollout. Never infer a release from leftover HTML.
    if not (site / receipts.ROLLOUT).is_file():
        return '<p class="release-empty">No published Staging attempts yet.</p>'
    first = builder._read(site / receipts.ROLLOUT)
    receipts.check_boundaries(first)
    rows, points, latest, history = receipts.staging_state(site, first)
    if not rows:
        return '<p class="release-empty">No published Staging attempts yet.</p>'

    # The receipt can be newer than the last verified export, including on expiry.
    current = rows[-1]
    source = current["source"]
    status = current["status"]
    complete = points[-1] if points else None
    successful = next((p for p in reversed(points) if p["release"] == "PASS"), None)
    link = _attempt(source["number"], source["run_id"], source["attempt"])
    commit = source["commit"]
    image = ""
    if status in {"APPLIED", "PARTIAL"}:
        digest = latest["image"].split("@")[1]
        image = f' · Image <a href="./staging/release/publication.json" title="{digest}"><code>{digest[:19]}…</code></a>'
    if status == "APPLIED":
        outcome = "Passed" if latest["release"] == "PASS" else "Failed"
        badge = outcome.lower()
        warning = ""
    else:
        outcome, message = {
            "PARTIAL": (
                "Failed · Partial",
                "The release stopped before all suites completed.",
            ),
            "UNRESOLVED": (
                "Unresolved",
                "The publisher could not verify or generate this report.",
            ),
            "ABANDONED_EXPIRED": (
                "Expired",
                "The source artifacts expired before publication.",
            ),
        }[status]
        badge = "incomplete"
        if complete:
            message += " The results below belong to the previous complete attempt."
        warning = f'<p class="release-warning">{message}</p>'
    return f"""
      <header class="release-head">
        <div><h3>Latest attempt {link} <span class="badge status-{badge}">{outcome}</span></h3>
          <p>Commit <a href="{portal.REPOSITORY}/commit/{commit}"><code>{commit[:9]}</code></a>{image}</p></div>
        <dl class="release-history">
          <div><dt>Latest complete</dt><dd>{_record(complete)}</dd></div>
          <div><dt>Latest successful</dt><dd>{_record(successful)}</dd></div>
        </dl>
      </header>
      {warning}
      {_report(site, complete, history)}"""


def staging_section(site: Path) -> str:
    """Keep release validation and operational CI independently navigable."""
    return f"""
    <section id="staging" aria-labelledby="staging-heading">
      <div class="release-title">
        <h2 id="staging-heading">Staging release</h2>
        <a href="{portal.ACTIONS}/workflows/continuous-delivery.yml">Delivery runs</a>
      </div>
      <article class="card release-card">{_details(site)}</article>
    </section>"""
