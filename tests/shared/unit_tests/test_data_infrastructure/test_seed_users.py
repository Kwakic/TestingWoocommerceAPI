"""Verify customer provisioning with synthetic identities and no live accounts."""

import pytest

from .seeding import run_seed, seed_checkout

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
SCRIPT = "seed_test_users.sh"
PROFILES = ("UI_CUSTOMER", "UI_CUSTOMER_NO_ADDRESS", "UI_CUSTOMER_PROFILE")
CREDENTIALS = {}
for index, prefix in enumerate(PROFILES, 1):
    CREDENTIALS[f"{prefix}_USERNAME"] = f"synthetic{index}"
    CREDENTIALS[f"{prefix}_EMAIL"] = f"synthetic{index}@example.invalid"
    CREDENTIALS[f"{prefix}_PASSWORD"] = f"synthetic secret {index} *"

WP = r"""
case "$1" in
    user)
        if [[ "$2" == "$FAULT" ]]; then exit 18; fi
        if [[ "$2" == get ]]; then
            if [[ "$3" == synthetic1 && -f queried ]]; then
                if [[ "$FAULT" == lookup ]]; then exit 18; fi
                echo 101
            else
                touch queried
                if [[ "$STATE" == new ]]; then exit 1; fi
                echo "10${3: -1}"
            fi
        else
            # A password with spaces and a wildcard must stay one argument.
            [[ "$5" == "--user_pass=synthetic secret ${3: -1} *" ]]
        fi ;;
    eval) if [[ "$FAULT" == address ]]; then exit 18; fi ;;
    *) exit 92 ;;
esac
"""


@pytest.fixture
def shop(tmp_path, monkeypatch):
    """Override all customer values so the fake Docker log only sees test data."""
    for key, value in CREDENTIALS.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("STATE", "existing")
    monkeypatch.setenv("FAULT", "none")
    return seed_checkout(tmp_path)


@pytest.mark.parametrize("variable", CREDENTIALS)
@pytest.mark.parametrize("empty", [False, True], ids=["missing", "empty"])
def test_required_credentials_before_docker(shop, monkeypatch, variable, empty):
    monkeypatch.delenv(variable)
    # Set the empty value in Bash because Windows can drop empty variables.
    result = run_seed(shop, SCRIPT, WP, empty=variable if empty else "")
    assert result.returncode != 0
    assert f"{variable} is required" in result.stderr
    assert not (shop / "calls").exists()


@pytest.mark.parametrize("state", ["new", "existing"])
def test_customer_provisioning_and_checkout_address(shop, monkeypatch, state):
    """Reuse usernames, reconcile credentials and set only Customer A's address."""
    monkeypatch.setenv("STATE", state)
    result = run_seed(shop, SCRIPT, WP, port="39001")
    assert result.returncode == 0, result.stderr
    calls = (shop / "calls").read_text()
    assert calls.count("user create ") == (3 if state == "new" else 0)
    assert calls.count("user update ") == (0 if state == "new" else 3)
    for prefix in PROFILES:
        username, email, password = (
            CREDENTIALS[f"{prefix}_{field}"]
            for field in ("USERNAME", "EMAIL", "PASSWORD")
        )
        assert f"user get {username} --field=ID" in calls
        if state == "new":
            assert (
                f"user create {username} {email} --user_pass={password} --role=customer"
                in calls
            )
        else:
            assert (
                f"user update {username} --user_email={email} --user_pass={password}"
                in calls
            )
        assert password not in result.stdout + result.stderr
    assert calls.count("eval ") == 1
    assert 'new WC_Customer((int) "101")' in calls
    for kind in ("billing", "shipping"):
        assert f'set_{kind}_country("ES")' in calls
        assert f'set_{kind}_city("Madrid")' in calls
    assert "$customer->save();" in calls


@pytest.mark.parametrize("fault", ["create", "update", "lookup", "address"])
def test_customer_failure_stops_before_next_profile(shop, monkeypatch, fault):
    if fault == "create":
        monkeypatch.setenv("STATE", "new")
    monkeypatch.setenv("FAULT", fault)
    result = run_seed(shop, SCRIPT, WP)
    assert result.returncode == 18, result.stderr
    assert "synthetic2" not in (shop / "calls").read_text()
