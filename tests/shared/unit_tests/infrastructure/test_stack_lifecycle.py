"""Exercise checkout ownership and parallel stack checks without a Docker daemon."""

import pytest

from .shell import checkout, run_bash, stub

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]

STACK = "scripts/infrastructure/local_stack.sh"


def test_named_configuration_is_local_and_exclusive(tmp_path):
    root = checkout(tmp_path)
    (root / ".env.example").write_text("DB_PORT=3306\n", newline="\n")
    command = (
        f"STACK_ID=second WP_PORT=8181 MYSQL_HOST_PORT=3311 bash {STACK} configure"
    )
    result = run_bash(root, "-c", command)
    assert result.returncode == 0, result.stderr
    settings = (root / ".env").read_text()
    assert "DB_PORT=3311\n" in settings
    assert "COMPOSE_PROJECT_NAME=wc-testing-woocommerce-api-second\n" in settings
    assert "STACK_BIND_PREFIX=127.0.0.1:\n" in settings
    assert run_bash(root, "-c", command).returncode == 2
    assert (root / ".env").read_text() == settings
    assert run_bash(root, STACK, "status").returncode == 0


@pytest.mark.parametrize("exit_code", [0, 7])
def test_lock_held_for_child_and_released_after_exit(tmp_path, exit_code):
    """Use a competing status check inside the child, avoiding timing races."""
    root = checkout(tmp_path)
    stub(root / "bin/docker", "exit 0")
    stub(
        root / "bin/child",
        """
set -eu
grep -Fqx "token=$WC_STACK_LOCK_TOKEN" "$WC_STACK_LOCK_OWNER"
grep -Fqx "checkout=$PWD" "$WC_STACK_LOCK_OWNER"
if bash scripts/infrastructure/local_stack.sh status; then exit 90; fi
echo "$COMPOSE_PROJECT_NAME"
exit "$1"
""",
    )
    result = run_bash(root, STACK, "run", "child", str(exit_code))
    assert result.returncode == exit_code, result.stderr
    assert "An execution owns" in result.stderr
    assert result.stdout.strip() == "wc-testing-woocommerce-api"
    assert run_bash(root, STACK, "status").returncode == 0


def test_foreign_project_blocks_teardown(tmp_path):
    root = checkout(tmp_path)
    stub(
        root / "bin/docker",
        """
case "$*" in
    *"ps --all --quiet") echo container ;;
    "ps -a"*) exit 0 ;;
    "inspect "*) echo /different/checkout ;;
    *) exit 99 ;;
esac
""",
    )
    result = run_bash(root, STACK, "down", "touch", "destroyed")
    assert result.returncode == 2
    assert "already belongs to" in result.stderr
    assert not (root / "destroyed").exists()
    assert run_bash(root, STACK, "status").returncode == 0


def test_unresolved_journal_requires_locked_recovery(tmp_path):
    """Use only the sibling implementation for recovery under the existing lock."""
    root = checkout(tmp_path)
    (root / ".env.wp-url-recovery").touch()
    stub(root / "bin/docker", "exit 0")
    stub(
        root / "scripts/infrastructure/wordpress_urls.sh",
        """
[[ "$1" == restore && -f "$WC_STACK_LOCK_OWNER" ]] || exit 99
echo restoring
exit 8
""",
    )
    blocked = run_bash(root, STACK, "run", "true")
    assert blocked.returncode == 2
    assert "Unresolved WordPress URLs" in blocked.stderr
    result = run_bash(root, STACK, "recover-urls")
    assert result.returncode == 8, result.stderr
    assert result.stdout.strip() == "restoring"
    assert run_bash(root, STACK, "status").returncode == 0


@pytest.mark.parametrize(
    "other_db,second_exit,expected",
    [("second", 0, 0), ("second", 7, 7), ("first", 0, 1)],
)
def test_parallel_checks_require_distinct_databases(
    tmp_path, other_db, second_exit, expected
):
    """Simulate two already provisioned checkouts without creating worktrees."""
    first = checkout(tmp_path)
    second = tmp_path / "second checkout"
    second.mkdir()
    (first / "database").write_text("first")
    (second / "database").write_text(other_db)
    (second / "exit_code").write_text(str(second_exit))
    stub(first / "bin/docker", "cat database")
    stub(
        first / "bin/make",
        """
case "$*" in
    "guard-test-lock") exit 0 ;;
    "guard-test-lock COMPOSE_PROJECT_NAME=invalid-project-override") exit 2 ;;
    "test-docker DOCKER_INFRA=reuse "*) touch ran ;;
    *) exit 99 ;;
esac
if [[ -f exit_code ]]; then exit "$(cat exit_code)"; fi
""",
    )
    result = run_bash(
        first, "scripts/infrastructure/check_parallel_stacks.sh", "../second checkout"
    )
    assert result.returncode == expected, result.stderr
    for directory in (first, second):
        assert (directory / "ran").exists() == (other_db != "first")
