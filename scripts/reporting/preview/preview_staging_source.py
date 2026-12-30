"""Replay a sanitized API snapshot locally. This command cannot publish to Pages."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.publisher.publisher_sources import source, verify_staging
from scripts.reporting.allure.staging_history import HistoryError
from scripts.reporting.verification.verify_staging_artifacts import VerificationError


class PartialPreview(Exception):
    """The evidence is valid but must stay out of complete history."""


def read_snapshot(item, metadata, directory):
    """Resolve reviewed archive IDs to local downloads without using URLs."""

    def local_archive(artifact_id):
        # Browser downloads have the original artifact name. Never use a
        # download URL or an arbitrary path supplied in a metadata snapshot.
        (artifact,) = (a for a in metadata["artifacts"] if a["id"] == artifact_id)
        name = artifact["name"]
        if Path(name).name != name or "\\" in name:
            raise VerificationError("artifact path")
        return directory / f"{name}.zip"

    return verify_staging(
        item, metadata["run"], metadata["jobs"], metadata["artifacts"], local_archive
    )


def preview(metadata: dict, directory: Path, *, publish=False) -> Path | None:
    """Verify local downloads and package generated files for inspection only.

    A snapshot can model the read job but cannot authorize a write. The
    hosted adapter must acquire fresh metadata directly from GitHub.
    """
    if publish is not False:
        raise VerificationError("publishing disabled")
    run = metadata["run"]
    item = source(run)
    if run.get("conclusion") == "cancelled":
        return None
    if not item or item.suite != "staging":
        raise VerificationError("ineligible source")
    bundle = read_snapshot(item, metadata, directory)
    if not bundle.complete:
        raise PartialPreview
    output = builder.REPORTS / "staging-previews"
    if any(p.is_symlink() or p.is_junction() for p in (builder.REPORTS, output)):
        raise VerificationError("linked preview directory")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as temp:
        scratch = Path(temp)
        site = scratch / "site"
        builder.render_preview(bundle, site, scratch)
        # Keep the generated tree separate from the renderer inputs. A failed
        # generation cannot replace the last preview or any persistent history.
        archive = Path(shutil.make_archive(str(scratch / "preview"), "zip", site))
        return archive.replace(output / f"preview-{item.run_id}-{item.attempt}.zip")


def main(argv=None):
    """Return 0 for preview or cancellation, 2 for partial, 1 for invalid input."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata", required=True, type=Path)
    parser.add_argument("--artifacts", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        path = preview(json.loads(args.metadata.read_bytes()), args.artifacts)
    except PartialPreview:
        print("NO SITE - partial diagnostics only")
        return 2
    except VerificationError as error:
        print(f"NO SITE - {error}")
        return 1
    except HistoryError as error:
        print(f"REJECTED - {error}")
        return 1
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        AttributeError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        print("REJECTED - invalid metadata or local generation failed")
        return 1
    print(f"Local preview only - {path.name}" if path else "Cancelled - no publication")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
