"""
Unified Logging Module for API Test Framework (logging engine)
==============================================================

This module configures two complementary logging targets:

1. Human-readable console output
   - Rich formatting (nodeid, env, emojis unless disabled)
   - Redaction of sensitive fields
   - No file-based .log output for human logs (console via pytest live-logging is the human surface)

2. Optional structured JSONL file logging (CI-friendly, opt-in)
   - One compact JSON object per line, isolated by run and process/worker
   - Redaction of sensitive fields
   - Optional payload inclusion (env or runtime toggle)
   - Includes CI metadata (ci_provider, job_id), git metadata (branch, commit),
    session_id, test_name, status_code, duration_ms, url, env, etc.
   - If enabled, retains complete runs according to KEEP_STRUCTURED_RUNS (default: 1)


        logging_plugin.py
                │
                ▼
        custom_logger.py
                │
      ┌─────────┴─────────┐
      ▼                   ▼
 Console logs       Structured JSONL

The pytest lifecycle is handled by logging_plugin.py.

This module only implements logging behaviour.


Environment variables
---------------------
REDACT_SENSITIVE_FIELDS   (default: on)
LOG_PAYLOADS              (default: off)
ENABLE_STRUCTURED_LOGS    (default: off)  # structured JSONL writing is opt-in
ENABLE_JSON_PRETTY        (compatibility flag; JSONL event files remain compact)
DISABLE_LOG_EMOJIS        (disable emojis in console)
LOG_DIR                   (override logs directory)
KEEP_STRUCTURED_RUNS      (complete runs to keep, default 1; applies only when structured logging is enabled)

Runtime toggles
---------------
set_redaction(bool)
set_include_payloads(bool)

Security
--------
Redaction occurs in:
  - Console formatter (CustomFormatter)
  - JSONFormatter (structured JSONL)

Redaction covers:
  - password, token, api_key, client_secret, bearer, private_key, etc.
  - quoted and unquoted patterns
  - "Authorization: Bearer <token>"

"""

import os
import sys
import re
import json
import logging
import uuid
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Iterable, Optional, Dict, TextIO

from EcommerceAPI.src.utils import log_context
from EcommerceAPI.src.configs.runtime_config import get_config
from EcommerceAPI.src.utils.date_timestamp_utils import to_iso_utc
from EcommerceAPI.src.utils.entity_discovery import extract_entity_from_nodeid

# Module logger — used for internal debug messages in this module.
log = logging.getLogger(__name__)

# ==============================================================================================
# Shared logging state for external consumers (conftest / CI glue)
# ==============================================================================================
# LAST_STRUCTURED_LOG: when configure_logging() creates a structured JSONL file, this is set to its path.
LAST_STRUCTURED_LOG: Optional[str] = None

# GLOBAL_METADATA: dictionary injected by conftest at startup containing env/session/git/CI info.
GLOBAL_METADATA: Dict[str, Any] = {}


def attach_global_logging_metadata(
    env: str,
    session_id: str,
    ci_info: dict,
    git_info: dict,
    run_id: Optional[str] = None,
    process_id: Optional[str] = None,
    worker_id: Optional[str] = None,
) -> None:
    """
    Store metadata that will be included in every structured log entry.

    This information describes the current test session rather than an
    individual log message.

    Typical examples include:

    - environment
    - session ID
    - Git commit
    - Git branch
    - CI provider

    The pytest logging plugin calls this function once during startup.
    """
    metadata = {
        "env": env,
        "session_id": session_id,
        **ci_info,
        **git_info,
    }
    for key, value in (
        ("run_id", run_id),
        ("process_id", process_id),
        ("worker_id", worker_id),
    ):
        if value is None:
            GLOBAL_METADATA.pop(key, None)
        else:
            metadata[key] = value
    GLOBAL_METADATA.update(metadata)


# ----------------------------------------------------------------------
# Module environment toggles - (import-time defaults, adjustable at runtime)
# ----------------------------------------------------------------------
_REDACT_ENABLED = os.getenv("REDACT_SENSITIVE_FIELDS", "1").lower() in (
    "1",
    "true",
    "yes",
    "on",
)
_INCLUDE_PAYLOADS = os.getenv("LOG_PAYLOADS", "").lower() in ("1", "true", "yes", "on")


def set_redaction(enabled: bool) -> None:
    """Enable or disable automatic redaction at runtime."""
    global _REDACT_ENABLED
    _REDACT_ENABLED = bool(enabled)


def is_redaction_enabled() -> bool:
    """Return whether automatic redaction is currently enabled."""
    return bool(_REDACT_ENABLED)


def set_include_payloads(enabled: bool) -> None:
    """Control whether structured logs include request/response payloads."""
    global _INCLUDE_PAYLOADS
    _INCLUDE_PAYLOADS = bool(enabled)


def is_include_payloads() -> bool:
    """Return whether payload inclusion in structured logs is enabled."""
    return bool(_INCLUDE_PAYLOADS)


# ----------------------------------------------------------------------
# Sensible default sensitive keys (extend if your app has more secrets)
# ----------------------------------------------------------------------
DEFAULT_SENSITIVE_KEYS = {
    "password",
    "user_pass",
    "user_activation_key",
    "secret",
    "token",
    "token_secret",
    "api_key",
    "apikey",
    "pwd",
    "authorization",
    "bearer",
    "access_token",
    "client_secret",
    "private_key",
    "oauth_consumer_key",
    "oauth_signature",
    "oauth_token",
    "wc_key",
    "wc_secret",
    "consumer_key",
    "consumer_secret",
    "wp_admin_app_password",
    "application_password",
    "refresh_token",
    "cookie",
    "set-cookie",
    "proxy-authorization",
    "x-api-key",
}


# ----------------------------------------------------------------------
# Sensitive data redaction
# ----------------------------------------------------------------------
def redact_obj(
    obj: Any, sensitive_keys: Optional[Iterable[str]] = None, *, force: bool = False
) -> Any:
    """
    Remove sensitive information from objects before they are logged.

    The function works with dictionaries, lists, tuples and strings.

    Examples of values that are automatically hidden include:

    - passwords
    - API keys
    - OAuth tokens
    - Bearer tokens

    force=True also masks nested values when general logging redaction is
    disabled. The REST client uses this before adding an optional payload
    to the log record, which other logging handlers may also receive.
    """
    if not force and not is_redaction_enabled():
        return obj

    if sensitive_keys is None:
        sensitive_keys = DEFAULT_SENSITIVE_KEYS

    # sensitive_keys = sensitive_keys or DEFAULT_SENSITIVE_KEYS (the same as above)

    try:
        # Dict: redact keys and recurse on values
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                try:
                    if isinstance(k, str) and k.lower() in sensitive_keys:
                        out[k] = "***"
                    else:
                        out[k] = redact_obj(v, sensitive_keys, force=force)
                except (TypeError, ValueError, AttributeError):
                    # Best-effort fallback: stringify then redact
                    try:
                        out[k] = redact_obj(str(v), sensitive_keys, force=force)
                    except (TypeError, ValueError):
                        out[k] = "***"
            return out

        # List / tuple
        if isinstance(obj, (list, tuple)):
            seq = []
            for v in obj:
                try:
                    seq.append(redact_obj(v, sensitive_keys, force=force))
                except (TypeError, ValueError, AttributeError):
                    try:
                        seq.append(redact_obj(str(v), sensitive_keys, force=force))
                    except (TypeError, ValueError):
                        seq.append("***")
            return seq if isinstance(obj, list) else tuple(seq)

        # String: regex-based redaction
        if isinstance(obj, str):
            s = obj
            lower = s.lower()
            # Fast path: if none of the keys appear in the lower-cased string, skip regex.
            if not any(k in lower for k in sensitive_keys):
                return s

            keys_re = "|".join(re.escape(k) for k in sensitive_keys)
            # Header credentials and cookie strings can contain whitespace and commas.
            # Mask the whole field before attempting single-value substitutions.
            s = re.sub(
                r"(?im)\b(authorization|proxy-authorization|set-cookie|cookie)[\"\']?\s*[:=]\s*[^\r\n]*",
                r"\1: ***",
                s,
            )
            # Pattern: "key": "value" OR 'key': 'value'
            s = re.sub(
                rf'(?i)(["\']?)\b({keys_re})\1\s*[:=]\s*(["\'])(.*?)\3',
                lambda m: f"{m.group(1)}{m.group(2)}{m.group(1)}: {m.group(3)}***{m.group(3)}",
                s,
            )
            # Pattern: key = value (unquoted)
            s = re.sub(
                rf'(?i)\b({keys_re})\b\s*[:=]\s*([^\s,"\']+)',
                lambda m: f"{m.group(1)}=***",
                s,
            )
            # Pattern: Authorization: Bearer <token>
            s = re.sub(r"(?i)(authorization\s*:\s*bearer\s+)[^\s,]+", r"\1***", s)
            return s

        # Non-container, non-string types -> return as-is
        return obj
    except (TypeError, ValueError, AttributeError):
        # Fallback to string-level redaction if expected errors occur
        try:
            return redact_obj(str(obj), sensitive_keys, force=force)
        except (TypeError, ValueError):
            return "***"


# ----------------------------------------------------------------------
# Human log format (Console logging format) uses nodeid_block and env_block computed by CustomFormatter
# ----------------------------------------------------------------------

LOG_FORMAT = (
    "[%(asctime)s] [%(levelname)-8s] "
    "%(worker_block)s%(nodeid_block)s%(correlation_block)s%(env_block)s%(message)s"
)

# LOG_FORMAT = "[%(asctime)s] [%(levelname)-8s] %(nodeid_block)s%(env_block)s%(message)s"
# LOG_FORMAT = "[%(asctime)s] [%(levelname)-8s] [🧪 %(nodeid)s] [🔗 %(correlation_id)s] %(message)s"
LOG_DATEFMT = "%H:%M:%S"


# ----------------------------------------------------------------------
# 🖌 Custom human formatter (respects explicit LogRecord attributes; builds nodeid & env blocks)
# ----------------------------------------------------------------------
class CustomFormatter(logging.Formatter):
    """
    Format log messages for humans.

    This formatter prepares console output shown during local test
    execution.

    It automatically adds useful context such as:

    - test name
    - environment
    - correlation ID

    It also performs message redaction and can optionally remove emojis
    for environments that do not display Unicode well.
    """

    SENSITIVE_KEYS = DEFAULT_SENSITIVE_KEYS

    def __init__(self, fmt=None, datefmt=None, style="%", use_emojis=True):
        super().__init__(fmt, datefmt, style)
        env_disable = os.getenv("DISABLE_LOG_EMOJIS", "").lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        self.use_emojis = use_emojis and not env_disable

    @staticmethod
    def remove_emojis(msg: str) -> str:
        emoji_pattern = re.compile(
            "["
            "\U0001F600-\U0001F64F"
            "\U0001F300-\U0001F5FF"
            "\U0001F680-\U0001F6FF"
            "\U0001F1E0-\U0001F1FF"
            "\U00002702-\U000027B0"
            "\U000024C2-\U0001F251"
            "]+",
            flags=re.UNICODE,
        )
        return emoji_pattern.sub("", msg)

    def format(self, record):
        """
        Build nodeid_block, correlation_block, and env_block for human display.

        Rules:
        - Use the current test context when the record has no explicit value.
        - Omit test and correlation blocks for session-level records.
        """

        # ------------------------------------------------------------
        # nodeid_block (suppressible)
        # ------------------------------------------------------------
        if getattr(record, "suppress_nodeid", False):
            record.nodeid_block = ""
        else:
            existing_nodeid = getattr(record, "nodeid", None)
            if existing_nodeid not in (None, "", "unknown"):
                nodeid_val = existing_nodeid
            else:
                nodeid_val = None
                nodeid_var = getattr(log_context, "test_nodeid", None)
                if nodeid_var is not None:
                    try:
                        nodeid_val = nodeid_var.get()
                    except LookupError:
                        nodeid_val = None

            record.nodeid_block = f"[🧪 {nodeid_val}] " if nodeid_val else ""

        # ------------------------------------------------------------
        # env_block (always safe to show when present)
        # ------------------------------------------------------------
        env_val = getattr(record, "env", None)
        record.env_block = f"[ENV: {env_val}] " if env_val else ""

        # ------------------------------------------------------------
        # correlation_id fallback (populate record.correlation_id)
        # ------------------------------------------------------------
        existing_corr = getattr(record, "correlation_id", None)
        if existing_corr not in (None, ""):
            # keep record-provided value (including "-")
            pass
        else:
            corr_var = getattr(log_context, "correlation_id", None)
            if corr_var is None:
                record.correlation_id = None
            else:
                try:
                    record.correlation_id = corr_var.get()
                except LookupError:
                    record.correlation_id = None

        # ------------------------------------------------------------
        # correlation_block (human display only)
        # ------------------------------------------------------------
        corr_val = getattr(record, "correlation_id", None)
        if corr_val not in (None, "", "-"):
            record.correlation_block = f"[🔗 {corr_val}] "
        else:
            record.correlation_block = ""

        worker_val = getattr(record, "worker_id", None)
        if worker_val in (None, "", "unknown"):
            try:
                worker_val = log_context.worker_id.get()
            except LookupError:
                worker_val = None
        record.worker_block = f"[worker={worker_val}] " if worker_val else ""

        # ------------------------------------------------------------
        # Message redaction + optional emoji stripping
        # ------------------------------------------------------------
        if is_redaction_enabled():
            try:
                raw = record.getMessage()
                redacted = redact_obj(raw, self.SENSITIVE_KEYS)
                if not isinstance(redacted, str):
                    redacted = str(redacted)
                if not self.use_emojis:
                    redacted = self.remove_emojis(redacted)
                record.msg = redacted
                record.args = ()
            except (TypeError, ValueError, AttributeError):
                pass  # leave the original message intact

            # logging.Formatter appends exc_text after formatting the message.
            # Another handler may already have cached the traceback on this record.
            if record.exc_info or record.exc_text:
                traceback_text = record.exc_text or self.formatException(
                    record.exc_info
                )
                record.exc_text = redact_obj(traceback_text, self.SENSITIVE_KEYS)

        return super().format(record)


# ----------------------------------------------------------------------
# Structured JSON formatter (includes env and session_id if set)
# ----------------------------------------------------------------------
class JSONFormatter(logging.Formatter):
    """
    Format log records as structured JSON.

    Unlike the console formatter, this formatter is intended for tools
    rather than people.

    Each log message becomes one JSON object containing information such
    as:

    - timestamp
    - log level
    - test name
    - correlation ID
    - environment
    - CI metadata

    These logs are useful for CI pipelines, debugging and automated
    analysis.
    """

    def __init__(
        self, pretty: bool = False, sensitive_keys: Optional[Iterable[str]] = None
    ):
        super().__init__()
        self.pretty = pretty
        self.sensitive_keys = sensitive_keys or DEFAULT_SENSITIVE_KEYS

    def _redact_for_json(self, val: Any) -> Any:
        """
        Return a json-serializable redacted value (best-effort).
        - If redaction disabled -> try to return val if serializable else str(val).
        - If redaction enabled -> redact then ensure serializability; fall back to strings or
          '<unserializable>' placeholder.
        """
        if not is_redaction_enabled():
            try:
                json.dumps(val)
                return val
            except (TypeError, ValueError):
                try:
                    return str(val)
                except (TypeError, ValueError, AttributeError):
                    return "<unserializable>"

        # Redaction path: redact first, then ensure serializability with safe fallbacks to a string representation.
        try:
            redacted = redact_obj(val, self.sensitive_keys)
            try:
                json.dumps(redacted)
                return redacted
            except (TypeError, ValueError):
                # Try stringifying the redacted object and re-redacting it.
                try:
                    redacted_str = redact_obj(str(redacted), self.sensitive_keys)
                    # If the re-redacted string is still JSON-serializable, return it; else return its str.
                    try:
                        json.dumps(redacted_str)
                        return redacted_str
                    except (TypeError, ValueError):
                        return str(redacted_str)
                except (TypeError, ValueError, AttributeError):
                    try:
                        return str(redacted)
                    except (TypeError, ValueError, AttributeError):
                        return "<unserializable>"
        except (TypeError, ValueError, AttributeError):
            # Final fallback: attempt to redact stringified original value
            try:
                return redact_obj(str(val), self.sensitive_keys)
            except (TypeError, ValueError, AttributeError):
                return "<unserializable>"

    def format(self, record: logging.LogRecord) -> str:
        """
        Format a LogRecord into a JSON string.

        - Uses to_iso_utc for stable, microsecond-stripped UTC timestamps with 'Z'.
        - Injects GLOBAL_METADATA (CI/git/session) into every record.
        - Includes nodeid/correlation_id only when meaningful to avoid noise.
        - Redacts extras and falls back to safe string forms on serialization errors.
        """
        # timestamp (robust to odd underlying values)
        try:
            record_time = to_iso_utc(
                datetime.fromtimestamp(record.created, timezone.utc)
            )
        except (OverflowError, OSError, ValueError):
            # Fallback that still produces a stable UTC string with 'Z'
            # Use timezone-aware now instead of deprecated datetime.utcnow()
            record_time = to_iso_utc(datetime.now(timezone.utc))

        # Main message (redacted and normalized)
        raw_message = record.getMessage()
        message = self._redact_for_json(raw_message)
        if not isinstance(message, str):
            message = str(message)

        # Base object
        obj: Dict[str, Any] = {
            "timestamp": record_time,
            "level": record.levelname,
            "logger": record.name,
            "message": message,
        }

        # Inject shared metadata (ci/git/session/env etc.)
        if GLOBAL_METADATA:
            # Do not overwrite core keys if GLOBAL_METADATA contains them unintentionally.
            for k, v in GLOBAL_METADATA.items():
                if k not in obj:  # prevent overwriting reserved keys
                    obj[k] = v

        # include nodeid/correlation_id only when present (do not treat "unknown" specially)
        nodeid_val = getattr(record, "nodeid", None)
        if nodeid_val not in (None, ""):
            obj["nodeid"] = nodeid_val

        corr_val = getattr(record, "correlation_id", None)
        if corr_val is not None:
            obj["correlation_id"] = corr_val

        # Extras: include known extras; omit payload when payloads are disabled
        extras_keys = (
            "run_id",
            "process_id",
            "worker_id",
            "method",
            "endpoint",
            "status",
            "duration",
            "duration_ms",
            "event",
            "payload",
            "env",
            "session_id",
            "url",
            "test_name",
        )
        for key in extras_keys:
            if key == "payload" and not is_include_payloads():
                continue
            if hasattr(record, key):
                val = getattr(record, key)
                try:
                    obj[key] = self._redact_for_json(val)
                except (TypeError, ValueError, AttributeError):
                    obj[key] = "<unserializable>"

        # Include exception info if present (narrow exceptions only)
        if record.exc_info:
            try:
                obj["exc_info"] = self._redact_for_json(
                    self.formatException(record.exc_info)
                )
            except (TypeError, ValueError, AttributeError) as e:
                # Formatting failed in an expected way — include a placeholder and a short debug note.
                obj["exc_info"] = "<exc_format_error>"
                log.debug("JSONFormatter: failed formatting exc_info: %s", e)

        # Serialize to JSON (preserve Unicode)
        return (
            json.dumps(obj, indent=2, ensure_ascii=False)
            if self.pretty
            else json.dumps(obj, ensure_ascii=False)
        )


# ==============================================================================================
# Per-team structured logging
# ==============================================================================================
class TeamRoutingJSONLHandler(logging.Handler):
    """
    Write structured logs into team-specific files.

    Instead of sending every structured log to a single file, this handler
    creates one JSONL file per team.

    Example:

    reports/
        customers/
            local/
                test_debug_structured_....

        products/
            local/
                test_debug_structured_....

    This keeps logs organised and allows teams to analyse only the
    information relevant to them.
    """

    def __init__(self, base_dir: Path, formatter: logging.Formatter):
        super().__init__()
        self.base_dir = base_dir
        self.formatter = formatter
        self._streams: Dict[str, TextIO] = {}
        self.run_id = _safe_log_component(os.getenv("E2E_RUN_ID") or uuid.uuid4().hex)
        self.process_id = _safe_log_component(
            os.getenv("PYTEST_XDIST_WORKER") or "master"
        )

    def emit(self, record: logging.LogRecord) -> None:
        """
        Emit a record to the per-team JSONL file.

        Error handling:
          - Expected errors (I/O and formatting) are handled explicitly so structured logging
            never breaks test execution.
          - Unexpected exceptions are caught at the end, logged to module logger and handled via
            Handler.handleError to preserve the library contract (do not raise from emit).
        """
        team = None
        try:
            nodeid = getattr(record, "nodeid", None)
            team = extract_entity_from_nodeid(nodeid) if nodeid else None
            if not team:
                team = "session"

            stream = self._get_stream(team)
            stream.write(self.format(record) + "\n")
            stream.flush()
        except (OSError, IOError) as e:
            # I/O errors are the most commonly expected failure (disk full, permission, transient NFS).
            # Do not raise; log and let logging's handleError produce diagnostics.
            log.debug(
                "Structured JSONL I/O error for team '%s': %s", team, e, exc_info=True
            )
            self.handleError(record)
        except (TypeError, ValueError) as e:
            # Formatting/serialization errors while producing the line — handle gracefully.
            log.debug(
                "Structured JSONL formatting error for team '%s': %s",
                team,
                e,
                exc_info=True,
            )
            self.handleError(record)
        except Exception as e:
            # Last-resort catch: we still must not interrupt test execution, but surface details to the module logger.
            log.exception(
                "Unexpected error in TeamRoutingJSONLHandler.emit (team=%s): %s",
                team,
                e,
            )
            self.handleError(record)

    def _get_stream(self, team: str) -> TextIO:
        """
        Lazily create and cache one file stream per team.

        File layout:
          reports/
            logs/
              <team>/
                  <ENV>/  # dynamic environment (test/dev/staging/prod)
                    test_debug_structured_<run-id>_<process-id>.jsonl

        Each process writes to its own run-scoped file. The controller applies
        retention once after the run, so workers never prune one another's logs.
        """
        global LAST_STRUCTURED_LOG

        env = get_config().ENV

        if team not in self._streams:
            logs_dir = (
                self.base_dir
                # / "logs"
                / team
                # / "logs"
                / env  # ✅ dynamic environment folder
            )

            # Ensure directory exists
            logs_dir.mkdir(parents=True, exist_ok=True)

            path = logs_dir / (
                f"test_debug_structured_{self.run_id}_{self.process_id}.jsonl"
            )

            try:
                self._streams[team] = path.open("a", encoding="utf-8")
                # Expose the first-created structured log path for tooling/CI consumers.
                LAST_STRUCTURED_LOG = str(path.resolve())
            except (OSError, IOError) as e:
                log.debug(
                    "Failed to open structured log file %s: %s", path, e, exc_info=True
                )
                raise

        return self._streams[team]

    def close(self) -> None:
        """
        Close all open streams and clear the cache. This prevents leaking file handles in long-lived processes.
        """
        for name, stream in list(self._streams.items()):
            try:
                stream.close()
            except Exception as e:
                # Closing should not interrupt shutdown; just log debug info.
                log.debug("Error closing stream for %s: %s", name, e, exc_info=True)
        self._streams.clear()
        super().close()


def _safe_log_component(value: str) -> str:
    """Return a filesystem-safe identifier for a log path component."""
    safe_value = re.sub(r"[^A-Za-z0-9.-]+", "-", value).strip(".-")
    return safe_value or "run"


def prune_structured_logs(base_dir: Path, keep: int, current_run_id: str) -> None:
    """Keep the newest complete runs globally across teams and environments.

    A run is identified by its run ID. Its worker/controller files and manifest
    are retained or pruned together, so runs that did not produce logs for a
    particular team do not leave unrelated historical files behind.
    """
    root = base_dir.resolve()
    if not root.is_dir():
        return

    keep = max(1, int(keep))
    active_run_id = _safe_log_component(current_run_id)
    resolved_root = root.resolve(strict=True)
    files_by_run: Dict[str, list[Path]] = {}
    manifests_by_run: Dict[str, Path] = {}
    modified_by_run: Dict[str, float] = {}

    def record_run_activity(run_id: str, modified_time: float) -> None:
        modified_by_run[run_id] = max(modified_by_run.get(run_id, 0.0), modified_time)

    # Gather logs from every team/environment first; retention is applied to
    # this combined set rather than independently to each directory.
    for team_dir in root.iterdir():
        if team_dir.is_symlink() or not team_dir.is_dir():
            continue

        for env_dir in team_dir.iterdir():
            if env_dir.is_symlink() or not env_dir.is_dir():
                continue

            try:
                resolved_team_dir = team_dir.resolve(strict=True)
                resolved_env_dir = env_dir.resolve(strict=True)
                if (
                    resolved_team_dir.parent != resolved_root
                    or resolved_env_dir.parent != resolved_team_dir
                ):
                    continue

                for path in env_dir.glob("test_debug_structured_*.jsonl"):
                    if path.is_symlink() or not path.is_file():
                        continue

                    match = re.match(
                        r"^test_debug_structured_([A-Za-z0-9.-]+)_"
                        r"([A-Za-z0-9.-]+)\.jsonl$",
                        path.name,
                    )
                    if not match:
                        # Older releases wrote one timestamp-named JSONL per run.
                        legacy_match = re.match(
                            r"^test_debug_structured_([A-Za-z0-9.-]+)\.jsonl$",
                            path.name,
                        )
                        if not legacy_match:
                            # Leave files from unknown naming schemes alone.
                            continue
                        run_id = legacy_match.group(1)
                    else:
                        run_id = match.group(1)

                    resolved_path = path.resolve(strict=True)
                    if resolved_path.parent != resolved_env_dir:
                        continue
                    files_by_run.setdefault(run_id, []).append(path)
                    record_run_activity(run_id, path.stat().st_mtime)
            except (OSError, ValueError) as prune_err:
                log.debug(
                    "Could not apply structured-log retention in %s: %s",
                    env_dir,
                    prune_err,
                    exc_info=True,
                )

    # Manifests participate in the same global retention decision as logs.
    try:
        for path in root.glob("run_manifest_*.json"):
            if path.is_symlink() or not path.is_file():
                continue
            match = re.match(r"^run_manifest_([A-Za-z0-9.-]+)\.json$", path.name)
            if not match:
                continue
            run_id = match.group(1)
            if path.resolve(strict=True).parent != root:
                continue
            manifests_by_run[run_id] = path
            record_run_activity(run_id, path.stat().st_mtime)
    except (OSError, ValueError) as prune_err:
        log.debug(
            "Could not inspect run manifests in %s: %s",
            root,
            prune_err,
            exc_info=True,
        )

    # A historical run is retainable only when its manifest exists and indexes
    # exactly the files still on disk. This also cleans up orphaned files left
    # by older per-team retention behavior.
    complete_run_ids = set()
    for run_id, manifest_path in manifests_by_run.items():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            indexed_files = manifest.get("structured_log_files")
            if manifest.get("run_id") != run_id or not isinstance(indexed_files, list):
                continue

            actual_files = {
                path.resolve(strict=True) for path in files_by_run.get(run_id, [])
            }
            manifest_files = set()
            manifest_is_valid = True
            for relative_path in indexed_files:
                if not isinstance(relative_path, str):
                    manifest_is_valid = False
                    break
                indexed_path = Path(relative_path)
                if indexed_path.is_absolute():
                    manifest_is_valid = False
                    break
                resolved_path = (root / indexed_path).resolve(strict=True)
                if (
                    root not in resolved_path.parents
                    or not resolved_path.is_file()
                    or resolved_path not in actual_files
                ):
                    manifest_is_valid = False
                    break
                manifest_files.add(resolved_path)

            if manifest_is_valid and manifest_files == actual_files:
                complete_run_ids.add(run_id)
        except (OSError, ValueError, TypeError) as manifest_err:
            log.debug(
                "Could not validate run manifest %s: %s",
                manifest_path,
                manifest_err,
                exc_info=True,
            )

    # Keep the active run even if it has no files yet, then fill the remaining
    # slots with the most recently modified complete historical run IDs.
    retained_run_ids = {active_run_id}
    other_run_ids = sorted(
        (run_id for run_id in complete_run_ids if run_id != active_run_id),
        key=lambda run_id: (modified_by_run[run_id], run_id),
        reverse=True,
    )
    retained_run_ids.update(other_run_ids[: max(0, keep - 1)])

    for run_id, paths in files_by_run.items():
        if run_id in retained_run_ids:
            continue
        for path in paths:
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                if path.resolve(strict=True).parent.parent.parent == root:
                    path.unlink()
            except (OSError, ValueError) as prune_err:
                log.debug(
                    "Could not prune structured log %s: %s",
                    path,
                    prune_err,
                    exc_info=True,
                )

    for run_id, path in manifests_by_run.items():
        if run_id in retained_run_ids:
            continue
        try:
            if (
                not path.is_symlink()
                and path.is_file()
                and path.resolve(strict=True).parent == root
            ):
                path.unlink()
        except (OSError, ValueError) as prune_err:
            log.debug(
                "Could not prune run manifest %s: %s",
                path,
                prune_err,
                exc_info=True,
            )


def write_run_manifest(
    base_dir: Path,
    run_id: str,
    process_id: str,
    exit_status: int,
) -> Optional[Path]:
    """Write an index of all structured files created by this pytest run."""
    root = base_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    safe_run_id = _safe_log_component(run_id)
    log_pattern = f"test_debug_structured_{safe_run_id}_*.jsonl"

    log_paths = []
    process_ids = set()
    for path in root.rglob(log_pattern):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            relative_path = path.resolve(strict=True).relative_to(root)
        except (OSError, ValueError):
            continue
        log_paths.append(relative_path.as_posix())
        process_ids.add(path.stem.removeprefix(f"test_debug_structured_{safe_run_id}_"))

    manifest = {
        "schema_version": 1,
        "run_id": safe_run_id,
        "controller_process_id": process_id,
        "exit_status": int(exit_status),
        "status": "passed" if exit_status == 0 else "failed",
        "finished_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "process_ids": sorted(process_ids),
        "structured_log_files": sorted(log_paths),
    }

    manifest_path = root / f"run_manifest_{safe_run_id}.json"
    temporary_path = root / f"run_manifest_{safe_run_id}.json.tmp"
    try:
        temporary_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary_path, manifest_path)
        return manifest_path
    except OSError:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


# ======================================================================================
# Helper: resolve the project root (try common repo markers, fallback to parents)
# ======================================================================================
def _resolve_project_root() -> Path:
    """
    Locate the repository root.

    The framework searches parent directories until it finds a recognised
    project marker such as:

    - .git
    - Entity_Configuration_Guide.md
    - setup.cfg

    The returned path is used as the base directory for generated reports.
    """
    p = Path(__file__).resolve()
    for parent in p.parents:
        if (
            (parent / ".git").exists()
            or (parent / "pyproject_root.toml").exists()
            or (parent / "setup.cfg").exists()
            or (parent / "Entity_Configuration_Guide.md").exists()
        ):
            return parent
    # fallback: try to move up 3 levels (typical layout: <repo>/EcommerceAPI/src/utils/...)
    try:
        return p.parents[3]
    except IndexError:
        return Path.cwd()


# ==============================================================================================
#  Main logging setup
# ==============================================================================================
def configure_logging() -> logging.Logger:
    """
    Configure the framework logging engine.

    This function prepares both logging outputs used by the framework:

    - human-readable console logging
    - structured JSON logging

    It is safe to call multiple times and creates only the logging
    components required by the current configuration.

    The pytest plugin calls this function during framework startup.
    """
    global LAST_STRUCTURED_LOG

    # ------------------------------------------------------------------
    # Re-apply env-driven toggles to runtime flags
    # ------------------------------------------------------------------
    re_redact = os.getenv("REDACT_SENSITIVE_FIELDS")
    if re_redact is not None:
        set_redaction(re_redact.lower() in ("1", "true", "yes", "on"))

    re_payloads = os.getenv("LOG_PAYLOADS")
    if re_payloads is not None:
        set_include_payloads(re_payloads.lower() in ("1", "true", "yes", "on"))

    # ------------------------------------------------------------------
    # Detect CI environment
    # ------------------------------------------------------------------
    is_ci = bool(
        os.getenv("GITHUB_ACTIONS")
        or os.getenv("GITLAB_CI")
        or os.getenv("JENKINS_HOME")
    )

    # ------------------------------------------------------------------
    # Feature flags
    # ------------------------------------------------------------------
    disable_emojis_env = os.getenv("DISABLE_LOG_EMOJIS", "").lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    enable_structured = os.getenv("ENABLE_STRUCTURED_LOGS", "").lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    enable_pretty = os.getenv("ENABLE_JSON_PRETTY", "").lower() in (
        "1",
        "true",
        "yes",
        "on",
    )

    use_emojis = (not is_ci) and (not disable_emojis_env)

    # ------------------------------------------------------------------
    # Prepare formatters
    # ------------------------------------------------------------------
    human_formatter = CustomFormatter(
        LOG_FORMAT,
        datefmt=LOG_DATEFMT,
        use_emojis=use_emojis,
    )
    if enable_pretty:
        log.debug(
            "ENABLE_JSON_PRETTY is ignored for JSONL event files; "
            "records stay compact and one-per-line."
        )
    json_formatter = JSONFormatter(pretty=False)

    # ------------------------------------------------------------------
    # Root logger
    # ------------------------------------------------------------------
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    # ==================================================================
    # Structured JSONL logging (PER-TEAM routing only)
    # ==================================================================
    if enable_structured:
        # #The handler owns the directory structure below the reports folder.
        override = os.getenv("LOG_DIR")
        if override and override.strip():
            base_dir = Path(override).resolve()
        else:
            project_root = _resolve_project_root()
            base_dir = project_root / "reports"

        handler_name = "EcommerceAPI_structured_team_jsonl"

        # Remove any stale handler (pytest process reuse safe)
        root.handlers = [
            h for h in root.handlers if getattr(h, "name", None) != handler_name
        ]

        handler = TeamRoutingJSONLHandler(
            base_dir=base_dir,
            formatter=json_formatter,
        )
        handler.setLevel(logging.DEBUG)
        handler.name = handler_name
        root.addHandler(handler)

        # Structured log files are created lazily when the first record for a team is written.
        LAST_STRUCTURED_LOG = None
    else:
        LAST_STRUCTURED_LOG = None

    # ==================================================================
    # Console logging (only outside pytest; pytest handles live logging)
    # ==================================================================
    if "pytest" not in sys.modules:
        if not any(
            isinstance(h, logging.StreamHandler)
            and getattr(h, "name", None) == "human_console"
            for h in root.handlers
        ):
            console = logging.StreamHandler(sys.stdout)
            console.setFormatter(human_formatter)
            console.setLevel(logging.INFO)
            console.name = "human_console"
            root.addHandler(console)

    # Capture stdlib warnings via logging
    logging.captureWarnings(True)

    return root
