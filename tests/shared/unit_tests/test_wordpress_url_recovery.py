"""Exercise the real journal script with a local stand-in for WP-CLI and Docker."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]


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


def test_url_recovery_preserves_ownership_and_distinct_urls(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[3] / "scripts" / "wordpress_urls.sh"
    bash = bash_executable()
    shutil.copyfile(script, tmp_path / "urls.sh")
    (tmp_path / "docker").write_text(
        """#!/usr/bin/env bash
case "$*" in
    *'ps -q db') echo "${DB_ID:-db-id}";;
    *'ps -q wordpress') echo wp-id;;
    'network ls'*) echo net;;
    'network inspect'*) printf '%s\\n' db-id wp-id "${EXTRA_PEER:-}";;
    *'wp option get '*) tail -n1 "${@: -2:1}";;
    *'wp option update '*)
        [[ ${FAIL_WRITE:-} != "${@: -3:1}" ]] || exit 1
        printf '%s\\n' "${@: -2:1}" > "${@: -3:1}";;
    *) exit 9;;
esac
""",
        encoding="utf-8",
        newline="\n",
    )
    (tmp_path / "docker").chmod(0o700)
    (tmp_path / "home").write_text("http://localhost:8181")
    (tmp_path / "siteurl").write_text("http://localhost:8181/wp")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "qa-b")

    def invoke(op, **extra):
        return subprocess.run(
            [
                bash,
                "-c",
                'export PATH="$PWD:/usr/bin:/bin:$PATH" WC_STACK_LOCK_TOKEN=owner WC_STACK_LOCK_OWNER=owner.txt; '
                'printf "token=owner\\ncheckout=%s\\n" "$PWD" >owner.txt; bash urls.sh "$1"',
                "bash",
                op,
            ],
            cwd=tmp_path,
            env={**os.environ, **extra},
            capture_output=True,
        )

    journal = tmp_path / ".env.wp-url-recovery"
    assert invoke("save").returncode == 0
    original = journal.read_bytes()
    assert invoke("save").returncode != 0
    (tmp_path / "home").write_text("http://wordpress")
    (tmp_path / "siteurl").write_text("http://wordpress")
    for wrong in (
        {"DB_ID": "other"},
        {"COMPOSE_PROJECT_NAME": "other"},
        {"EXTRA_PEER": "runner"},
    ):
        assert invoke("restore", **wrong).returncode != 0
        assert (tmp_path / "home").read_text() == "http://wordpress"
    assert invoke("restore", FAIL_WRITE="siteurl").returncode != 0
    assert journal.read_bytes() == original
    assert invoke("restore").returncode == 0
    assert (tmp_path / "home").read_text().strip() == "http://localhost:8181"
    assert (tmp_path / "siteurl").read_text().strip() == "http://localhost:8181/wp"
    assert not journal.exists()


@pytest.mark.parametrize("prefix", ["0.0.0.0:", "", "[::]:"])
def test_named_stack_refuses_conflicting_bind_before_docker(
    tmp_path, monkeypatch, prefix
):
    script = Path(__file__).resolve().parents[3] / "scripts" / "local_stack.sh"
    shutil.copyfile(script, tmp_path / "stack.sh")
    (tmp_path / ".env").write_text(
        "COMPOSE_PROJECT_NAME=qa-b\nWP_PORT=8181\nMYSQL_HOST_PORT=3311\nSTACK_BIND_PREFIX=127.0.0.1:\n"
    )
    for key in ("COMPOSE_PROJECT_NAME", "WP_PORT", "MYSQL_HOST_PORT", "STACK_ID"):
        monkeypatch.delenv(key, raising=False)
    result = subprocess.run(
        [
            bash_executable(),
            "-c",
            # Windows may drop empty inherited variables. Set the test value
            # in Bash and reuse that executable for the stack guard.
            'export STACK_BIND_PREFIX="$1"; exec "$BASH" stack.sh status',
            "bash",
            prefix,
        ],
        cwd=tmp_path,
        capture_output=True,
    )
    assert result.returncode == 2
    assert b"Named stacks require STACK_BIND_PREFIX" in result.stderr
