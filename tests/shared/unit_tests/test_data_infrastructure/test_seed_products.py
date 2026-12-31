"""Protect the three persistent UI products and their repository-backed media."""

import pytest

from tests.shared.unit_tests.infrastructure.shell import stub

from .seeding import IMAGES, run_seed, seed_checkout

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
SCRIPT = "seed_test_products.sh"
PRODUCTS = {"album": "15.00", "beanie": "18.00", "hoodie": "45.00"}

# A separate process handles each Compose invocation. Persist the SKU's ID
# so the next command can validate which product it received.
WP = r"""
case "$1 $2" in
    "wc product")
        if [[ "$3" == "$FAULT" ]]; then exit 17; fi
        case "$3" in
            list)
                case "$4" in
                    --sku=ui-seed-album) echo 21 > id ;;
                    --sku=ui-seed-beanie) echo 22 > id ;;
                    --sku=ui-seed-hoodie) echo 23 > id ;;
                    *) exit 91 ;;
                esac
                if [[ "$STATE" != new ]]; then cat id; fi ;;
            create) cat id ;;
            update) [[ "$4" == "$(cat id)" ]] ;;
            *) exit 92 ;;
        esac ;;
    "post meta")
        if [[ "$5" == _thumbnail_id ]]; then
            [[ "$4" == "$(cat id)" ]]
            if [[ "$STATE" != new && "$STATE" != missing ]]; then echo 42; fi
        elif [[ "$STATE" != metadata ]]; then
            echo uploads-file.jpg
        fi ;;
    "eval "*) if [[ "$STATE" == valid ]]; then echo 1; else echo 0; fi ;;
    "media import") if [[ "$FAULT" == import ]]; then exit 17; fi ;;
    *) exit 93 ;;
esac
"""


def products(root, monkeypatch, state, fault="none", **kwargs):
    """Choose whether each SKU is new or has an existing image in a given state."""
    monkeypatch.setenv("STATE", state)
    monkeypatch.setenv("FAULT", fault)
    return run_seed(root, SCRIPT, WP, **kwargs)


@pytest.mark.parametrize("state", ["new", "valid", "missing", "metadata", "file"])
def test_products_and_featured_image_repair(tmp_path, monkeypatch, state):
    """Preserve existing identities and repair only absent or broken images."""
    root = seed_checkout(tmp_path)
    result = products(root, monkeypatch, state)
    assert result.returncode == 0, result.stderr
    calls = (root / "calls").read_text()
    assert calls.count("wc product list") == 3
    assert calls.count("wc product create") == (3 if state == "new" else 0)
    assert calls.count("wc product update") == (0 if state == "new" else 3)
    for number, (slug, price) in enumerate(PRODUCTS.items(), 21):
        name = f"UI Seed - {slug.title()}"
        assert f"wc product list --sku=ui-seed-{slug} " in calls
        assert (
            f"--description=Test product: {name} --short_description=Test product: {name}"
            in calls
        )
        if state == "new":
            assert f"--sku=ui-seed-{slug} --regular_price={price} " in calls
        else:
            assert f"wc product update {number} " in calls
        if state != "valid":
            assert (
                f"media import /seed-images/ui-seed-{slug}.jpg --post_id={number} "
                in calls
            )
    assert calls.count("--featured_image") == (0 if state == "valid" else 3)
    if state == "valid":
        assert not (root / "mounts").exists()
    else:
        mounts = (root / "mounts").read_text().splitlines()
        assert len(mounts) == 3
        assert all(
            mount.replace("\\", "/").endswith("/tests/ui/data/images:/seed-images:ro")
            for mount in mounts
        )


def test_git_bash_mount_preserves_windows_path_and_custom_port(tmp_path, monkeypatch):
    """Exercise cygpath even on Linux, with spaces in the host path."""
    root = seed_checkout(tmp_path)
    monkeypatch.setenv("OSTYPE", "msys")
    stub(
        root / "bin/cygpath",
        r"""[[ $1 == -w && -d "$2" ]] || exit 9
echo 'C:/Seed checkout/tests/ui/data/images'""",
    )
    result = products(root, monkeypatch, "new", port="39001")
    assert result.returncode == 0, result.stderr
    assert (root / "mounts").read_text().splitlines() == [
        "C:/Seed checkout/tests/ui/data/images:/seed-images:ro"
    ] * 3


@pytest.mark.parametrize("slug", PRODUCTS)
def test_missing_image_stops_before_docker(tmp_path, monkeypatch, slug):
    root = seed_checkout(tmp_path)
    (root / IMAGES / f"ui-seed-{slug}.jpg").unlink()
    result = products(root, monkeypatch, "new")
    assert result.returncode == 1
    assert f"ui-seed-{slug}.jpg" in result.stderr
    assert not (root / "calls").exists()


@pytest.mark.parametrize("fault", ["list", "create", "update", "import"])
def test_product_command_failure_stops_seeding(tmp_path, monkeypatch, fault):
    root = seed_checkout(tmp_path)
    result = products(root, monkeypatch, "valid" if fault == "update" else "new", fault)
    assert result.returncode == 17, result.stderr
    assert "ui-seed-beanie" not in (root / "calls").read_text()
