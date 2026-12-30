"""Exercise the proposed Staging export check with disposable synthetic data."""

import base64
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote_plus

import pytest

from scripts import check_allure_sanitization as guard
from scripts.staging_validation import RUNTIME_IDENTITY, SECRETS

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.fixture
def runtime():
    """Never use developer credentials or a running Staging environment."""
    return {
        key: f"synthetic-{index}+example/value" for index, key in enumerate(SECRETS)
    }


@pytest.fixture
def raw(tmp_path):
    """Create a flat Allure export with harmless security-related terminology."""
    folder = tmp_path / "allure"
    folder.mkdir()
    result = {"uuid": "case", "name": "test_authorization_rejects_invalid_password"}
    (folder / "case-result.json").write_text(json.dumps(result), encoding="utf-8")
    return folder


def test_safe_files_are_unchanged(raw, runtime):
    """Field names and test descriptions alone must not trigger the guard."""
    files = {
        "environment.properties": "ENV=staging",
        "executor.json": '{"name":"GitHub Actions"}',
        "setup-container.json": '{"uuid":"setup"}',
        "log-attachment.txt": "Authorization: [REDACTED]",
        "body-attachment.json": '{"consumer_secret":"[REDACTED]"}',
    }
    for name, text in files.items():
        (raw / name).write_text(text, encoding="utf-8")
    before = {path.name: path.read_bytes() for path in raw.iterdir()}
    assert guard.check_allure_results(raw, runtime) == len(before)
    assert {path.name: path.read_bytes() for path in raw.iterdir()} == before


@pytest.mark.parametrize("name", SECRETS)
def test_each_runtime_value_is_required_and_detected(raw, runtime, name):
    """Even a single missing credential makes a clean verdict unreliable."""
    value = runtime.pop(name)
    with pytest.raises(guard.UnsafeReport, match="Incomplete"):
        guard.check_allure_results(raw, runtime)
    runtime[name] = value
    (raw / "orphan-attachment.txt").write_text(f"payload={value}", encoding="utf-8")
    with pytest.raises(guard.UnsafeReport, match="Credential detected") as error:
        guard.check_allure_results(raw, runtime)
    assert value not in str(error.value)


@pytest.mark.parametrize(
    "name",
    [
        "case-result.json",
        "setup-container.json",
        "executor.json",
        "environment.properties",
        "payload-attachment.json",
    ],
)
def test_nested_and_encoded_data(raw, runtime, name):
    value = runtime["WC_SECRET"]
    text = json.dumps({"uuid": "id", "steps": [{"value": value}]}).replace(
        "+", r"\u002b"
    )
    if name == "environment.properties":
        text = f"url=https://example.invalid/?key={quote_plus(value)}"
    (raw / name).write_text(text, encoding="utf-8")
    with pytest.raises(guard.UnsafeReport, match="Credential detected"):
        guard.check_allure_results(raw, runtime)


@pytest.mark.parametrize(
    "user,secret",
    [
        ("WC_KEY", "WC_SECRET"),
        ("WP_ADMIN_USER", "WP_ADMIN_APP_PASSWORD"),
        ("UI_ADMIN_USERNAME", "UI_ADMIN_PASSWORD"),
    ],
)
def test_basic_auth_tokens(raw, runtime, user, secret):
    pair = f"{(RUNTIME_IDENTITY | runtime)[user]}:{runtime[secret]}"
    token = base64.b64encode(pair.encode()).decode()
    (raw / "trace-attachment.txt").write_text(f"Basic {token}", encoding="utf-8")
    with pytest.raises(guard.UnsafeReport, match="Credential detected"):
        guard.check_allure_results(raw, runtime)


@pytest.mark.parametrize(
    "file,content",
    [
        ("trace-attachment.zip", b"archive"),
        ("image-attachment.png", b"image"),
        ("links-attachment.html", b"<html>"),
        ("log-attachment.txt", b"\xff"),
        ("log-attachment.txt", b"a\x00b"),
        ("data-attachment.json", b"{bad"),
        ("case-result.json", b"{}"),
    ],
)
def test_uninspectable_or_invalid_file_blocks_whole_export(raw, runtime, file, content):
    (raw / file).write_bytes(content)
    with pytest.raises(guard.UnsafeReport):
        guard.check_allure_results(raw, runtime)


def test_no_results_cannot_pass(tmp_path, runtime):
    directory = tmp_path / "missing"
    with pytest.raises(guard.UnsafeReport):
        guard.check_allure_results(directory, runtime)
    directory.mkdir()
    with pytest.raises(guard.UnsafeReport, match="Missing"):
        guard.check_allure_results(directory, runtime)


def test_reject_links_without_reading_target(raw, runtime, monkeypatch):
    """Simulate a link without requiring Windows symlink creation privileges."""
    monkeypatch.setattr(Path, "is_symlink", lambda path: path.parent == raw)
    with pytest.raises(guard.UnsafeReport, match="Unsupported entry"):
        guard.check_allure_results(raw, runtime)


def test_command_never_prints_value_or_filename(raw, runtime, monkeypatch, capsys):
    for name in SECRETS:
        runtime[name] = f"synthetic-{name}-123"
        monkeypatch.setenv(name, runtime[name])
    (raw / f"{runtime['WC_KEY']}-attachment.txt").write_text("ok", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["check_allure_sanitization", str(raw)])
    assert guard.main() == 1
    assert (
        capsys.readouterr().out
        == "Credential detected in Allure output. Export blocked.\n"
        "Files inspected: 2. Rejections: {'credential': 1}\n"
    )


def test_real_allure_adapter_in_isolated_process(tmp_path, runtime):
    """Check actual pytest adapter output without loading repository reporting hooks."""
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "test_check.py").write_text(
        "import allure\n"
        "def test_authorization():\n"
        "    allure.attach('consumer_secret redacted', attachment_type=allure.attachment_type.TEXT)\n",
        encoding="utf-8",
    )
    # Keep application credentials and the parent job's output paths out.
    env = {
        name: os.environ[name]
        for name in (
            "PATH",
            "SYSTEMROOT",
            "TEMP",
            "TMP",
            "TMPDIR",
            "HOME",
            "USERPROFILE",
        )
        if name in os.environ
    }
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--noconftest",
            "-p",
            "allure_pytest.plugin",
            "--alluredir=raw",
            "test_check.py",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=True,
        timeout=30,
    )
    folder = tmp_path / "raw"
    assert guard.check_allure_results(folder, runtime) >= 2
    (attachment,) = folder.glob("*-attachment.txt")
    attachment.write_text(runtime["WC_KEY"], encoding="utf-8")
    with pytest.raises(guard.UnsafeReport, match="Credential detected"):
        guard.check_allure_results(folder, runtime)


@pytest.mark.parametrize(
    "payload,category",
    [
        ("Authorization: Bearer synthetic", "authorization"),
        ("Bearer synthetic-token", "authorization"),
        ("cookie: session_id=synthetic", "cookie"),
        ("Set-Cookie: login=synthetic; Secure", "cookie"),
        ("eyJhbGciOiJub25lIn0.eyJpZCI6MX0.signature", "jwt"),
        ("?consumer_key=unknown", "woocommerce"),
        ("?x=1&consumer_secret=unknown", "woocommerce"),
        ("X-WP-Nonce: unknown", "nonce"),
        ("?_wpnonce=unknown", "nonce"),
        ("mysql+pymysql://user:unknown@db/shop", "dsn"),
    ],
)
def test_dynamic_credentials(raw, runtime, payload, category):
    """Unknown dynamic values must be rejected even in encoded URLs."""
    (raw / "a-attachment.txt").write_text(payload, encoding="utf-8")
    (raw / "b-attachment.txt").write_text(quote_plus(payload), encoding="utf-8")
    with pytest.raises(guard.UnsafeReport) as caught:
        guard.check_allure_results(raw, runtime)
    assert caught.value.categories == {category: 2}
    assert caught.value.inspected == 3
    assert payload not in str(caught.value)


def test_json_headers_and_redactions(raw, runtime):
    file = raw / "headers-attachment.json"
    file.write_text(json.dumps({"Cookie": "[REDACTED]", "test_invalid_password": "ok"}))
    assert guard.check_allure_results(raw, runtime) == 2
    file.write_text(r'{"headers":{"X-WP-\u004eonce":"unknown"}}')
    with pytest.raises(guard.UnsafeReport) as caught:
        guard.check_allure_results(raw, runtime)
    assert caught.value.categories == {"nonce": 1}
