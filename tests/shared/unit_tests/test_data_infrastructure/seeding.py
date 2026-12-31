"""Run real seed scripts against a private checkout and a simulated WP-CLI."""

from pathlib import Path
import shutil

from tests.shared.unit_tests.infrastructure.shell import run_bash, stub
from tests.shared.unit_tests.paths import ROOT

SEEDS = ("seed_test_products.sh", "seed_test_users.sh")
IMAGES = Path("tests/ui/data/images")


def seed_checkout(tmp_path):
    """Provide only the scripts and images needed by the seeders, without local state."""
    root = tmp_path / "Seed checkout"
    (root / "scripts/data").mkdir(parents=True)
    for name in SEEDS:
        for folder in ("scripts", "scripts/data"):
            shutil.copyfile(ROOT / folder / name, root / folder / name)
    shutil.copytree(ROOT / IMAGES, root / IMAGES)
    (root / "bin").mkdir()
    (root / ".env").write_text("UNTOUCHED=1\n")
    return root


def run_seed(root, name, response, *, port="", empty=""):
    """Run the seed with simulated WP-CLI responses and record synthetic commands."""
    stub(
        root / "bin/docker",
        r"""
set -eu
[[ "$1 $2 $3 $4 $5" == "compose -f docker-compose.wp.yml run --rm" ]]
[[ "$MSYS_NO_PATHCONV" == 1 ]]
shift 5
if [[ "$1" == -T ]]; then shift; fi
[[ "$1" == -e && "$2" == "HTTP_HOST=localhost:${WP_PORT:-8080}" ]]
shift 2
if [[ "$1" == -v ]]; then
    echo "$2" >> mounts
    shift 2
fi
[[ "$1 $2" == "wpcli wp" ]]
shift 2
echo "$*" >> calls
"""
        + response,
    )
    result = run_bash(
        root,
        "-c",
        'if [[ -n "$3" ]]; then export "$3="; fi; export WP_PORT="$1"; exec "$BASH" "$2"',
        "bash",
        port,
        f"scripts/{name}",
        empty,
    )
    assert (root / ".env").read_text() == "UNTOUCHED=1\n"
    return result
