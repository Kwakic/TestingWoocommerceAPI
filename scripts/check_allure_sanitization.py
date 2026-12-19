"""Read-only, offline credential check for proposed Staging Allure exports.

Call check_allure_results on a finished, private raw-results directory while
the deployment still owns its runtime. Never pass secrets as command arguments.
No workflow invokes this module yet. A pass is only one prerequisite for export.
"""

import argparse
import base64
from collections.abc import Mapping
import json
import os
from pathlib import Path
from urllib.parse import unquote_plus

from scripts.staging_validation import RUNTIME_IDENTITY, SECRETS


class UnsafeReport(ValueError):
    """Reject the entire export without including file names, content or secrets."""


def _credential_forms(runtime: Mapping[str, str]) -> set[str]:
    """Cover the release runner's credentials and common HTTP Basic combinations."""
    values = set()
    for name in SECRETS:
        value = runtime.get(name)
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            raise UnsafeReport("Incomplete Staging credentials. Export blocked.")
        values.add(value)

    pairs = (
        (runtime["WC_KEY"], runtime["WC_SECRET"]),
        (RUNTIME_IDENTITY["WP_ADMIN_USER"], runtime["WP_ADMIN_APP_PASSWORD"]),
        (RUNTIME_IDENTITY["UI_ADMIN_USERNAME"], runtime["UI_ADMIN_PASSWORD"]),
    )
    encoded = values | {f"{user}:{password}" for user, password in pairs}
    return values | {
        base64.b64encode(value.encode()).decode().rstrip("=") for value in encoded
    }


def _check_text(text: str, forms: set[str]) -> None:
    """Compare literal and URL-decoded values, never generic field names."""
    if "\0" in text:
        raise UnsafeReport("Unsupported binary content. Export blocked.")
    decoded = unquote_plus(text)
    if any(value in text or value in decoded for value in forms):
        raise UnsafeReport("Credential detected in Allure output. Export blocked.")


def _check_json(node, forms: set[str]) -> None:
    """Check decoded JSON keys and strings, including escaped characters."""
    if isinstance(node, str):
        _check_text(node, forms)
    elif isinstance(node, list):
        for item in node:
            _check_json(item, forms)
    elif isinstance(node, dict):
        for key, value in node.items():
            _check_text(key, forms)
            _check_json(value, forms)


def check_allure_results(directory: Path, runtime: Mapping[str, str]) -> int:
    """Return the number of scanned files or raise UnsafeReport on any uncertainty.

    Only flat UTF-8 result files and text/JSON attachments are candidates for
    export. Inspect every file, including unreferenced attachments. Do not
    follow links, edit files, start a shop or generate a public report.
    """
    try:
        forms = _credential_forms(runtime)
        if directory.is_symlink() or directory.is_junction() or not directory.is_dir():
            raise UnsafeReport("Invalid results directory. Export blocked.")
        count = results = 0
        for path in directory.iterdir():
            _check_text(path.name, forms)
            if path.is_symlink() or path.is_junction() or not path.is_file():
                raise UnsafeReport(
                    "Unsupported entry in Allure output. Export blocked."
                )
            if path.name not in {
                "environment.properties",
                "executor.json",
            } and not path.name.endswith(
                (
                    "-result.json",
                    "-container.json",
                    "-attachment.txt",
                    "-attachment.json",
                )
            ):
                raise UnsafeReport("Unsupported Allure file. Export blocked.")
            text = path.read_text(encoding="utf-8-sig")
            _check_text(text, forms)
            if path.suffix == ".json":
                data = json.loads(text)
                _check_json(data, forms)
                if path.name.endswith(("-result.json", "-container.json")):
                    if not isinstance(data, dict) or not data.get("uuid"):
                        raise UnsafeReport("Invalid Allure record. Export blocked.")
                    results += int(path.name.endswith("-result.json"))
            count += 1
        if not results:
            raise UnsafeReport("Missing Allure results. Export blocked.")
        return count
    except UnsafeReport:
        raise
    except (OSError, ValueError, RecursionError):
        # Decoder errors and OS exceptions can contain the leaked data itself.
        raise UnsafeReport("Unreadable Allure output. Export blocked.") from None


def main() -> int:
    """Read temporary values only from the caller's environment and fail closed."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        count = check_allure_results(args.directory, os.environ)
    except UnsafeReport as error:
        print(error)
        return 1
    print(f"Checked {count} Allure files for known Staging credentials.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
