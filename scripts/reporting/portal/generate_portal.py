#!/usr/bin/env python3
"""Build the static QA report index from the assembled GitHub Pages site."""

import argparse
import html
import json
import re
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from EcommerceAPI.src.metadata.entity_metadata import (
    DEFAULT_ENTITY_METADATA,
    ENTITY_METADATA,
    PLATFORM_TEAM,
)

PUBLIC_SUITES = ("smoke", "integration", "regression", "performance")
REPOSITORY = "https://github.com/Kwakic/TestingWoocommerceAPI"
ACTIONS = f"{REPOSITORY}/actions"
PUBLISHER = f"{ACTIONS}/workflows/dashboard-publisher.yml"
STYLESHEET = Path(__file__).with_name("style.css")
RESULT_FIELDS = ("passed", "failed", "broken", "skipped", "unknown")
# Match the daily and weekly workflow schedules. Push/dispatch suites have no
# age-based deadline. The grace period covers the suite and publication jobs.
REPORT_GRACE = timedelta(hours=2)
SCHEDULES = {"regression": (2, None), "performance": (4, 6)}


@dataclass(frozen=True)
class ReportSummary:
    started: datetime
    counts: dict[str, int]

    @property
    def outcome(self) -> str:
        if self.counts["failed"] or self.counts["broken"]:
            return "Failed"
        if self.counts["unknown"]:
            return "Incomplete"
        return "Passed" if self.counts["passed"] else "Skipped"


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_summary(folder: Path) -> ReportSummary | None:
    data = read_json(folder / "widgets/summary.json")
    try:
        counts = {name: data["statistic"][name] for name in RESULT_FIELDS}
        total = data["statistic"]["total"]
        start = data["time"]["start"]
        if (
            any(type(value) is not int or value < 0 for value in counts.values())
            or type(total) is not int
            or total <= 0
            or total != sum(counts.values())
            or type(start) is not int
            or start <= 0
        ):
            return None
        return ReportSummary(datetime.fromtimestamp(start / 1000, UTC), counts)
    except (KeyError, TypeError, OverflowError, OSError, ValueError):
        return None


def reported_run_ids(folder: Path) -> set[str]:
    run_ids = set()
    items = read_json(folder / "widgets/environment.json")
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and item.get("name") == "ci_job_id":
                values = item.get("values")
                if isinstance(values, list):
                    run_ids.update(str(value) for value in values)
    return run_ids


def publication(folder: Path) -> tuple[str, datetime | None]:
    data = read_json(folder / "publication.json")
    if not isinstance(data, dict):
        run_ids = reported_run_ids(folder)
        return (run_ids.pop() if len(run_ids) == 1 else ""), None
    raw = data.get("published_at")
    try:
        published = datetime.fromisoformat(raw)
        if published.tzinfo is None:
            published = None
    except (TypeError, ValueError):
        published = None
    return str(data.get("source_run_id", "")), published


def freshness_deadline(suite: str, started: datetime) -> datetime | None:
    if suite not in SCHEDULES:
        return None
    hour, weekday = SCHEDULES[suite]
    slot = started.replace(hour=hour, minute=0, second=0, microsecond=0)
    if weekday is None:
        if slot <= started:
            slot += timedelta(days=1)
    else:
        slot += timedelta(days=(weekday - slot.weekday()) % 7)
        if slot <= started:
            slot += timedelta(weeks=1)
    return slot + REPORT_GRACE


def timestamp(value: datetime | None) -> str:
    if value is None:
        return '<span class="muted">Unavailable</span>'
    madrid = value.astimezone(ZoneInfo("Europe/Madrid"))
    utc = value.astimezone(UTC).isoformat(timespec="seconds")
    return f'<time datetime="{utc}">{madrid:%d/%m/%Y · %H:%M}</time>'


def report_row(
    site: Path,
    path: str,
    suite: str,
    now: datetime,
    group: str,
) -> str:
    folder = site / path
    exists = (folder / "index.html").is_file()
    result = read_summary(folder) if exists else None
    outcome = result.outcome if result else "Unavailable"
    count_text = "No published results" if not exists else "Result counts unavailable"
    freshness = ""
    if result:
        parts = [
            f"{count} {key}"
            for key, count in result.counts.items()
            if count or key == "passed"
        ]
        count_text = " · ".join(parts)
        if deadline := freshness_deadline(suite, result.started):
            stale = now >= deadline
            freshness = (
                f'<span class="badge overdue" data-overdue="{deadline.isoformat()}"'
                f'{" hidden" if not stale else ""}>Stale</span>'
            )

    run_id, published = publication(folder) if exists else ("", None)
    actions = (
        f'<a href="{ACTIONS}/runs/{run_id}">Source run</a>'
        if re.fullmatch(r"[0-9]+", run_id)
        else f'<a href="{ACTIONS}/workflows/{suite}.yml">Workflow runs</a>'
    )
    allure = f'<a href="./{html.escape(path)}/">Allure</a>' if exists else ""
    label = "Browser validation" if suite == "ui" else suite.title()
    return f"""
        <tr>
          <th scope="row">{label}</th>
          <td><span class="badge status-{outcome.lower()}">{outcome}</span>{freshness}
            <small>{count_text}</small></td>
          <td data-label="Executed">{timestamp(result.started if result else None)}</td>
          <td data-label="Published">{timestamp(published)}</td>
          <td class="links" aria-label="{html.escape(group)} {label} report links">{allure}{actions}</td>
        </tr>"""


def report_table(rows: str, group: str) -> str:
    return f"""
    <div class="table-wrap" role="region" aria-label="{html.escape(group)} reports" tabindex="0">
      <table>
        <thead><tr><th scope="col">Suite</th><th scope="col">Published result</th>
          <th scope="col">Executed</th><th scope="col">Published</th><th scope="col">Evidence</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>"""


def ci_build_time(site: Path) -> datetime:
    """Keep schedule badges reproducible in both jobs, even on Staging-only updates.

    Before the first CI publication there is no CI clock. The browser still
    evaluates deadlines at viewing time for migrated reports.
    """
    build = read_json(site / "build.json")
    if not build or "published_at" not in build:
        return datetime.fromtimestamp(0, UTC)
    published = datetime.fromisoformat(build["published_at"])
    if not published.tzinfo:
        raise ValueError("Missing CI publication timezone")
    return published


def build_html(site: Path, now: datetime) -> str:
    """Render a static index after all inputs for this publication are available."""
    # Receipt validation itself uses the CI summary reader defined above.
    from scripts.reporting.portal.staging_release import staging_section

    api = []
    for domain, metadata in sorted(ENTITY_METADATA.items()):
        tier = metadata.get("tier", DEFAULT_ENTITY_METADATA["tier"])
        tier = tier.lower().removeprefix("tier:").strip()
        title = domain.replace("-", " ").title()
        badge = (
            f'<span class="tier tier-{tier}">Tier: {tier.title()}</span>'
            if tier in {"critical", "high", "medium", "low"}
            else ""
        )
        rows = "".join(
            report_row(site, f"{domain}/{suite}", suite, now, title)
            for suite in PUBLIC_SUITES
        )
        api.append(
            f"""<article class="card">
              <header class="card-header">
                <div><h3>{html.escape(title)}</h3><p>{html.escape(metadata['team'])}</p></div>
                {badge}
              </header>
              {report_table(rows, title)}
            </article>"""
        )
    ui = report_table(report_row(site, "ui", "ui", now, "Playwright"), "Playwright")
    shared = report_table(
        report_row(site, "shared/smoke", "smoke", now, "Shared framework"),
        "Shared framework",
    )
    shared_links = "".join(
        f'<a href="{ACTIONS}/workflows/{workflow}.yml">{label}</a>'
        for workflow, label in (
            ("pr-validation", "PR validation"),
            ("preflight", "Unit &amp; Preflight"),
            ("contract", "Contract"),
            ("security", "Security"),
        )
    )
    return f"""<!doctype html>
<html lang="en-GB">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>QA Report Index · TestEcommerceAPI</title>
  <link rel="stylesheet" href="./style.css">
</head>
<body>
  <header class="topbar">
    <div class="wrap topbar-inner">
      <a class="brand" href="./">TestEcommerceAPI</a>
      <nav aria-label="Project links">
        <a href="{ACTIONS}">GitHub Actions</a>
        <a href="{REPOSITORY}/blob/main/README.md">Documentation</a>
      </nav>
    </div>
  </header>
  <main class="wrap">
    <header class="page-header">
      <div>
        <h1>QA Report Index</h1>
        <p>Published WooCommerce test evidence. Dates are DD/MM/YYYY, times are 24-hour Europe/Madrid.</p>
      </div>
      <a class="publisher" href="{PUBLISHER}">
        <span>Publication runs</span>
        <img src="{PUBLISHER}/badge.svg?branch=main" alt="Publisher workflow status"
          hidden onload="this.hidden = false">
      </a>
    </header>
    <nav class="sections" aria-label="Report groups">
      <a href="#staging">Staging release</a>
      <a href="#api">API Quality</a><a href="#ui">UI Quality</a><a href="#shared">Shared Framework Quality</a>
    </nav>
    {staging_section(site)}
    <section id="api" aria-labelledby="api-heading">
      <p class="environment">Continuous integration</p>
      <h2 id="api-heading">API Quality</h2>
      {''.join(api)}
      <p class="note">Stale indicates a missed scheduled report after a two-hour allowance.
        Smoke, Integration and UI run on events. See their workflow runs for newer executions.</p>
    </section>
    <section id="ui" aria-labelledby="ui-heading">
      <h2 id="ui-heading">UI Quality</h2>
      <article class="card">
        <header class="card-header"><div><h3>Playwright</h3><p>{html.escape(PLATFORM_TEAM)}</p></div>
          <a href="{ACTIONS}/workflows/ui.yml">UI workflow runs</a></header>
        {ui}
      </article>
    </section>
    <section id="shared" aria-labelledby="shared-heading">
      <h2 id="shared-heading">Shared Framework Quality</h2>
      <article class="card">
        <header class="card-header"><div><h3>Shared checks</h3><p>{html.escape(PLATFORM_TEAM)}</p></div></header>
        {shared}
        <nav class="workflow-links" aria-label="Shared workflow evidence">{shared_links}</nav>
      </article>
    </section>
  </main>
  <script>
    for (const badge of document.querySelectorAll("[data-overdue]")) {{
      badge.hidden = Date.now() < Date.parse(badge.dataset.overdue);
    }}
  </script>
</body>
</html>
"""


def write_portal(site: Path, now: datetime) -> None:
    site.mkdir(parents=True, exist_ok=True)
    content = build_html(site, now)
    shutil.copy2(STYLESHEET, site / "style.css")
    (site / "index.html").write_bytes(content.encode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=Path("site"))
    args = parser.parse_args()
    write_portal(args.site, datetime.now(UTC))


if __name__ == "__main__":
    main()
