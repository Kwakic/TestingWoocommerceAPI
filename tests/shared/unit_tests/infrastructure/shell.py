"""Run the infrastructure scripts in a private checkout with fake commands."""

import os
from pathlib import Path
import shutil
import subprocess

from tests.shared.unit_tests.paths import ROOT

SCRIPTS = [
    "local_stack.sh",
    "setup.sh",
    "wordpress_urls.sh",
    "write_env_credentials.sh",
    "check_parallel_stacks.sh",
]


def bash_executable():
    """Use Git for Windows' Bash from either a native terminal or a Git Bash hook."""
    if os.name != "nt":
        return "bash"

    git = shutil.which("git")
    if git:
        # Native terminals usually find cmd/git.exe, Git Bash finds mingw64/bin/git.exe.
        for directory in Path(git).resolve().parents:
            # The launcher sets up Git's PATH when pytest starts in PowerShell.
            bash = directory / "bin/bash.exe"
            if bash.is_file():
                return str(bash)
    raise FileNotFoundError("Git for Windows with Bash is required for these tests.")


def stub(path: Path, body: str) -> None:
    """Write an executable Bash stand-in with Linux line endings."""
    path.write_text(
        "#!/usr/bin/env bash\n" + body + "\n", encoding="utf-8", newline="\n"
    )
    path.chmod(0o700)


def checkout(tmp_path: Path) -> Path:
    """Mirror only the launchers and implementations, never the developer's .env."""
    root = tmp_path / "QA checkout"
    (root / "scripts/infrastructure").mkdir(parents=True)
    for folder in ("scripts", "scripts/infrastructure"):
        for name in SCRIPTS:
            shutil.copyfile(ROOT / folder / name, root / folder / name)
    (root / "bin").mkdir()
    for tool in ("docker", "make", "curl"):
        stub(root / "bin" / tool, 'echo "Unexpected $0" >&2; exit 99')
    # Keep the shared lock directory inside this test on Linux and Git Bash.
    stub(root / "bin/cygpath", 'echo "$2"')
    return root


def run_bash(root: Path, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
    """Run Bash using fixture commands and checkout settings on both platforms."""
    return subprocess.run(
        [
            bash_executable(),
            "-c",
            'export PATH="$PWD/bin:/usr/bin:/bin" PUBLIC="$PWD"; '
            "unset COMPOSE_PROJECT_NAME STACK_ID WP_PORT MYSQL_HOST_PORT STACK_BIND_PREFIX; "
            'exec "$BASH" "$@"',
            "bash",
            *args,
        ],
        cwd=root,
        input=stdin,
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=30,
    )
