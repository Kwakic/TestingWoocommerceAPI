"""Run the repository's pre-commit checks as a mandatory CI validation.

Called by the ``Static checks`` job in ``pr-validation.yml`` on each PR run,
not by the local Git pre-commit hook. Run from the repository root with
PyYAML and pre-commit installed in the active Python environment.

Local commits normally validate staged files. CI checks all applicable
tracked files, using the same pinned hooks as ``.pre-commit-config.yaml``.
Two hooks need extra arguments in a clean checkout: large-file checking
must include existing files, and conflict-marker detection must work even
when Git is not in the middle of a merge.

The script creates a temporary configuration, preserves the original YAML,
executes pre-commit and returns its exit status to GitHub Actions. A hook
failure or automatic formatting change fails the static job. No fixes are
committed or pushed by this script.

Local reproduction (from the repository root)::

    python .github/scripts/ci/ci_static_checks.py

This command can modify tracked files through auto-fixing hooks. Review the
Git diff before staging any fixes. No pytest, Docker or WooCommerce is needed.
"""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml


def main() -> int:
    """Run the configured hooks with CI-specific overrides.

    Returns:
        int: The pre-commit process exit code (0 for success, nonzero for
            failure). Configuration or subprocess errors can also terminate
            the script unsuccessfully.
    """
    # Read the shared configuration into memory; do not edit the source YAML.
    config = yaml.safe_load(Path(".pre-commit-config.yaml").read_text(encoding="utf-8"))
    # A checkout has neither staged additions nor an in-progress merge. Without
    # these flags the hooks can pass without checking any files, even with -a.
    flags = {
        "check-added-large-files": "--enforce-all",
        "check-merge-conflict": "--assume-in-merge",
    }
    # Preserve all existing arguments and append only the CI-specific flag
    # to the matching hooks. For example, an existing size limit stays intact.
    for repo in config["repos"]:
        for hook in repo["hooks"]:
            if hook["id"] in flags:
                hook.setdefault("args", []).append(flags[hook["id"]])

    # Keep the generated config outside the checkout and remove it when done.
    # This avoids adding a second permanent hook configuration to maintain.
    with TemporaryDirectory() as directory:
        path = Path(directory) / "ci-hooks.yaml"
        path.write_text(yaml.safe_dump(config), encoding="utf-8")
        # Use the current Python interpreter (the active venv, if any).
        # --all-files selects tracked files subject to each hook's filters;
        # --config selects the temporary copy. Stream hook output to CI logs.
        return subprocess.call(
            [sys.executable, "-m", "pre_commit", "run", "--all-files", "--config", path]
        )


# Expose the process exit code to the shell and therefore the GitHub job.
if __name__ == "__main__":
    sys.exit(main())
