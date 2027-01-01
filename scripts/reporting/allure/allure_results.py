"""Read immutable source artifacts and generate one operational Allure 2 report."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.reporting.portal.generate_portal import (
    ACTIONS,
    PUBLIC_SUITES,
    read_summary,
    reported_run_ids,
)
from EcommerceAPI.src.metadata.entity_metadata import ENTITY_METADATA


HISTORY_LIMIT = 20  # Allure 2's native trend window.


def group_artifacts(inventory: list, suite: str) -> dict[Path, list[dict]]:
    """Use raw uploads as inputs, including runs whose preview HTML job failed."""
    groups = {}
    previews = set()
    seen = set()
    for artifact in inventory:
        name, artifact_id = artifact["name"], artifact["id"]
        if name in seen or type(artifact_id) is not int or artifact_id <= 0:
            raise ValueError(f"Invalid or duplicate artifact: {name}")
        seen.add(name)
        preview = name.startswith("report-")
        if not preview and not name.endswith("-allure-results"):
            raise ValueError(f"Unexpected report input: {name}")
        stem = name[7:] if preview else name.removesuffix("-allure-results")
        if suite == "ui":
            pattern = "ui" if preview else r"ui-[a-zA-Z0-9_-]+"
            if not re.fullmatch(pattern, stem):
                raise ValueError(f"Unexpected UI artifact: {name}")
            target = Path("ui")
        else:
            entity, _, suffix = stem.rpartition("-")
            if (
                suffix != suite
                or entity.casefold() in {"staging", "publication-state"}
                or suite not in PUBLIC_SUITES
                or not (
                    entity in ENTITY_METADATA or (entity, suite) == ("shared", "smoke")
                )
            ):
                raise ValueError(f"Unexpected {suite} artifact: {name}")
            target = Path(entity, suite)
        if preview:
            previews.add(target)
        else:
            groups.setdefault(target, []).append(artifact)
    if not groups or previews.difference(groups):
        raise ValueError("Missing source Allure results for the publication inventory.")
    return groups


def gh_api(endpoint, **kwargs):
    return subprocess.run(
        ["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{endpoint}"],
        check=True,
        **kwargs,
    )


def extract_results(archive: Path, folder: Path, source_id: str) -> None:
    # pytest writes flat result, container, attachment and environment files.
    # History and executor metadata come exclusively from the publisher.
    with ZipFile(archive) as inputs:
        for name in inputs.namelist():
            if Path(name).name != name or name in (".", "..") or "\\" in name:
                raise ValueError(f"Unexpected path in Allure archive: {name!r}")
            inputs.extract(name, folder)
    results = list(folder.glob("*-result.json"))
    if not results:
        raise ValueError(f"No test results in artifact from run {source_id}")
    for path in results + list(folder.glob("*-container.json")):
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict) or not data.get("uuid"):
            raise ValueError(f"Invalid Allure input: {path.name}")
        validate_attachments(data, folder)
    environment = folder / "environment.properties"
    if environment.is_file():
        ids = re.findall(r"^ci_job_id=(.*)$", environment.read_text("utf-8"), re.M)
        if ids and set(ids) != {source_id}:
            raise ValueError(f"Artifact environment does not match run {source_id}")


def validate_attachments(node, folder):
    if isinstance(node, dict):
        for attachment in node.get("attachments", []):
            source = attachment["source"]
            if Path(source).name != source or not (folder / source).is_file():
                raise ValueError(f"Invalid Allure attachment: {source!r}")
        for value in node.values():
            validate_attachments(value, folder)
    elif isinstance(node, list):
        for value in node:
            validate_attachments(value, folder)


def run_allure(inputs: list[Path], output: Path) -> None:
    """Render without forwarding the API token or Actions command file paths."""
    private = {
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "GITHUB_OUTPUT",
        "GITHUB_ENV",
        "GITHUB_PATH",
        "GITHUB_STEP_SUMMARY",
        "GITHUB_STATE",
    }
    subprocess.run(
        [
            shutil.which("allure") or "allure",
            "generate",
            *inputs,
            "-o",
            output,
            "--clean",
        ],
        check=True,
        env={k: v for k, v in os.environ.items() if k not in private},
    )


def generate_report(run: dict, history: dict, output: Path, work: Path) -> dict:
    run_id = run["source_run_id"]
    executor = {
        "name": "GitHub Actions",
        "type": "github",
        "buildOrder": run["run_number"],
        "buildName": f"Run #{run['run_number']}",
        "buildUrl": f"{ACTIONS}/runs/{run_id}",
    }
    with TemporaryDirectory(dir=work) as scratch:
        inputs = []
        for artifact in run["artifacts"]:
            artifact_id = int(artifact["id"])
            archive = Path(scratch) / f"{artifact_id}.zip"
            print(f"Reading source run {run_id}, artifact {artifact_id}", flush=True)
            with archive.open("w+b") as stream:
                gh_api(f"actions/artifacts/{artifact_id}/zip", stdout=stream)
                if expected_digest := artifact.get("digest"):
                    stream.seek(0)
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                    if expected_digest != f"sha256:{digest}":
                        raise ValueError(
                            f"Digest mismatch for artifact {artifact_id} from {run_id}"
                        )
            folder = Path(scratch) / str(artifact_id)
            extract_results(archive, folder, run_id)
            source_record = folder / "publication-source.json"
            if artifact.get("requires_source_record") or source_record.exists():
                expected = {
                    "source_run_id": run_id,
                    "source_attempt": artifact["source_attempt"],
                }
                if (
                    not source_record.is_file()
                    or json.loads(source_record.read_bytes()) != expected
                ):
                    raise ValueError(
                        f"Attempt provenance mismatch for artifact {artifact_id}"
                    )
            (folder / "executor.json").write_text(json.dumps(executor), "utf-8")
            inputs.append(folder)
        return render_report(run, history, inputs, output)


def render_report(run: dict, history: dict, inputs: list[Path], output: Path) -> dict:
    """Render prepared inputs and check that Allure retained the expected trend.

    Callers own source validation, destination isolation and the scratch inputs.
    Only pass trusted history filenames. The CLI cleans the output directory.
    """
    run_id = run["source_run_id"]
    if history:
        # A restored checkpoint is data. Never let a key choose a destination
        # outside Allure's history directory, even during a late CI replay.
        if not isinstance(history, dict) or not all(
            re.fullmatch(r"[a-z0-9-]+\.json", name) for name in history
        ):
            raise ValueError("Invalid Allure history filename")
        restored = inputs[0] / "history"
        restored.mkdir()
        for filename, data in history.items():
            (restored / filename).write_text(json.dumps(data), "utf-8")
    run_allure(inputs, output)
    if (
        not all(
            (output / name).is_file() and (output / name).stat().st_size
            for name in ("index.html", "app.js", "styles.css")
        )
        or read_summary(output) is None
    ):
        raise ValueError(f"Incomplete generated Allure report for {run_id}")
    ids = reported_run_ids(output)
    if ids and ids != {run_id}:
        raise ValueError(f"Generated report contains unexpected source run IDs: {ids}")
    updated = read_history(output)
    trend = updated["history-trend.json"]
    if (
        trend[0].get("buildOrder") != run["run_number"]
        or trend[1:] != history.get("history-trend.json", [])[: HISTORY_LIMIT - 1]
    ):
        raise ValueError(
            f"Generated trend for {run_id} does not match the source and retained history"
        )
    return updated


def read_history(report: Path) -> dict:
    history = {
        p.name: json.loads(p.read_bytes()) for p in (report / "history").glob("*.json")
    }
    for name in ("history-trend", "duration-trend", "categories-trend", "retry-trend"):
        if not isinstance(history.get(f"{name}.json"), list):
            raise ValueError(f"Invalid or missing {name} in {report}")
    if (
        not isinstance(history.get("history.json"), dict)
        or not history["history-trend.json"]
    ):
        raise ValueError(f"Invalid test history in {report}")
    return history
