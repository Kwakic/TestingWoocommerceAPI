"""
Select PR matrix entries from a complete merge-base-to-head diff.

The script analyses which files have changed in the PR and determines
which entities require validation and whether the application image must be built.



"""

import argparse
import html
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def changed_paths(base: str, head: str) -> list[str]:
    if not all(re.fullmatch(r"[a-f0-9]{40}", sha) for sha in (base, head)):
        raise ValueError("PR base and head must both be full commit SHAs.")
    bases = subprocess.check_output(["git", "merge-base", "--all", base, head]).split()
    if len(bases) != 1:
        raise ValueError("Could not establish a unique PR merge base.")
    # Disabling rename detection makes every move contribute both its old and
    # new path, independent of similarity thresholds or Git's rename limit.
    raw = subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            bases[0].decode(),
            head,
            "--",
        ]
    )
    return [os.fsdecode(path) for path in raw.split(b"\0") if path]


def documentation(path: PurePosixPath, entities: set[str]) -> bool:
    if path.suffix != ".md":
        return False
    if path.parts[0] == "docs" or str(path) in {"README.md", "CHANGELOG.md"}:
        return True
    # Repository guides alongside code. Markdown at unfamiliar paths can be
    # runtime input (e.g. a test fixture), so an extension alone is insufficient.
    if str(path) in {
        "EcommerceAPI/README.md",
        "EcommerceAPI/plugins/README_plugins.md",
        "tests/README.md",
        "tests/shared/preflight/README_PREFLIGHT.md",
        "tests/ui/README.md",
        "tests/ui/tests/auth/README Playwright Authentication & Page Object Architecture.md",
    }:
        return True
    match path.parts:
        case ("tests", entity, "configs", "Entity_Configuration_Guide.md"):
            return entity in entities
    return False


def domain_for(path: PurePosixPath, entities: set[str]) -> str | None:
    if path.suffix != ".py":
        return None
    match path.parts:
        case (
            "tests",
            entity,
            "api" | "graphql" | "performance",
            *_,
        ) if entity in entities:
            return entity
        case ("tests", entity, name) if entity in entities and (
            name in {"__init__.py", "conftest.py"} or name.startswith("test_")
        ):
            return entity
        case ("EcommerceAPI", "src", "entities", entity, *_) if entity in entities:
            return entity
        case ("EcommerceAPI", "plugins", "api", _) if path.stem in entities:
            return path.stem
    return None


@dataclass
class Impact:
    """Keep the application build decision independent of the entity matrix."""

    mode: str
    matrix: dict
    paths: dict[str, str]
    reasons: list[str]

    @property
    def application_required(self) -> bool:
        """Build for packaging, bootstrap, workflow or unclassified changes.

        The QA code and its QA Dockerfile cannot enter the application's
        allowlisted Docker context. An empty diff still requires verification.
        """
        return not self.paths or any(
            classification == "full selection"
            and not name.startswith(("tests/", "EcommerceAPI/"))
            and name not in {"docker/qa/Dockerfile", "conftest.py", "pytest.ini"}
            for name, classification in self.paths.items()
        )


def select(paths: list[str], entries: list[dict], metadata: dict) -> Impact:
    entities = {entry["entity"] for entry in entries}
    if not entities or len(entities) != len(entries):
        raise ValueError("Discovery must supply a nonempty matrix of unique entities.")

    dependents = {entity: [] for entity in entities}
    for entity in sorted(entities):
        deps = metadata[entity].get("pr_dependencies")
        if not isinstance(deps, (list, tuple)) or not set(deps) <= entities:
            raise ValueError(f"Declare valid pr_dependencies for {entity}.")
        for provider in deps:
            dependents[provider].append(entity)

    selected = set()
    classified = {}
    full = not paths
    reasons = [] if paths else ["Empty PR diff. All entities are required."]
    for name in paths:
        path = PurePosixPath(name)
        if documentation(path, entities):
            classified[name] = "documentation"
        elif entity := domain_for(path, entities):
            classified[name] = entity
            selected.add(entity)
        else:
            if not full:
                reasons.append(
                    f"Shared or unclassified path requires all entities: {name!r}"
                )
            full = True
            classified[name] = "full selection"

    if full:
        return Impact("full", {"include": entries}, classified, reasons)

    pending = sorted(selected)
    while pending:
        provider = pending.pop()
        for consumer in dependents[provider]:
            reasons.append(f"{consumer} tests depend on {provider}.")
            if consumer not in selected:
                selected.add(consumer)
                pending.append(consumer)

    matrix = {"include": [entry for entry in entries if entry["entity"] in selected]}
    if not selected:
        reasons.append("Every changed path is recognized documentation.")
    return Impact("affected" if selected else "docs", matrix, classified, reasons)


def summary(impact: Impact) -> str:
    selected = (
        ", ".join(
            f"{row['entity']} ({html.escape(row['team'])})"
            for row in impact.matrix["include"]
        )
        or "none"
    )
    lines = [
        "## PR change impact",
        "",
        f"- Selection mode: {impact.mode}",
        f"- Application build and readiness: {'required' if impact.application_required else 'unselected'}",
        f"- Selected entities: {selected}",
        f"- Full selection triggered: {'yes' if impact.mode == 'full' else 'no'}",
        *(f"- {html.escape(reason)}" for reason in impact.reasons),
        "",
        f"Changed paths ({len(impact.paths)}), with their impact:",
        "",
    ]
    for name, reason in list(impact.paths.items())[:60]:
        lines.append(f"- <code>{html.escape(ascii(name))}</code> — {reason}")
    if len(impact.paths) > 60:
        lines.append(
            f"- {len(impact.paths) - 60} more paths evaluated. See the PR's Files changed tab."
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    from EcommerceAPI.plugins.entities import build_entity_matrix
    from EcommerceAPI.src.metadata.entity_metadata import ENTITY_METADATA

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", help="PR base commit SHA")
    parser.add_argument("head", help="PR head commit SHA")
    args = parser.parse_args()
    impact = select(
        changed_paths(args.base, args.head),
        build_entity_matrix()["include"],
        ENTITY_METADATA,
    )
    report = summary(impact)
    if destination := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(destination, "a", encoding="utf-8") as stream:
            stream.write(report)
    else:
        print(report)
    if destination := os.getenv("GITHUB_OUTPUT"):
        with open(destination, "a", encoding="utf-8") as stream:
            print(f"mode={impact.mode}", file=stream)
            print(
                f"application={str(impact.application_required).lower()}", file=stream
            )
            print(f"matrix={json.dumps(impact.matrix)}", file=stream)


if __name__ == "__main__":
    main()
