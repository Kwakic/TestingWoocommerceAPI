# 🧾 Logging Guide — EcommerceAPI

This document explains the logging configuration used by the test suite, how to control verbosity and structure, and
recommended settings for local development and CI.

See [custom_logger.py](../../EcommerceAPI/src/utils/custom_logger.py) for the authoritative implementation.

---

🔎 Overview
--------
The framework exposes two complementary logging surfaces:

- **Console** (human)
  - Pytest's live-logging is the single console emitter during test runs.
  - Console formatting is readable and includes worker and test context (nodeid, correlation_id) when a test is active.
  - The framework console formatter masks recognized credential fields in messages and appended exception text, including previously formatted tracebacks. Keep credentials out of log calls and exceptions because other handlers can observe the original record.
  - xdist worker stdout/stderr is not forwarded to the controller terminal; use the worker files for full details.

- **Structured JSONL file output** (optional, CI-friendly)
  - Opt-in: enabled by setting `ENABLE_STRUCTURED_LOGS=true`.
  - Produces compact, one-record-per-line JSONL with run ID, process/worker ID, nodeid, correlation ID, and session/git/CI metadata.
  - Each process writes its own file under the run ID, avoiding concurrent worker writes to the same file.
  - A run manifest lists the process log files and final run status.
  - The controller prunes complete runs according to `KEEP_STRUCTURED_RUNS`, keeping all worker files and the manifest for each retained run across every team/environment folder.
  - Redaction is applied to structured output as well.
  - There are no human rotating “.log” files produced by the framework — structured JSONL is the only on-disk log artifact the logger may write.

---

## 🏗️ Logging Architecture

The logging system is intentionally split into two layers.

### `plugins/logging_plugin.py`

Responsible for integrating logging with the pytest lifecycle.

Responsibilities include:

- loading `.env`
- configuring runtime logging options
- installing the custom `LogRecord` factory
- attaching ContextVar metadata (nodeid, correlation_id, environment)
- sharing the run ID across xdist workers and carrying correlation IDs in test reports
- configuring pytest console logging
- collecting Git / CI / session metadata
- emitting session lifecycle events
- restoring logging state after the test session

🔴 This module **does not implement logging**.

🟢 It orchestrates logging for a pytest execution.

---

### `src/utils/custom_logger.py`

Responsible for the logging implementation itself.

Responsibilities include:

- console formatting
- JSON formatter
- structured JSONL logging
- payload redaction
- emoji handling
- log routing
- structured log retention
- run-scoped, process-specific file routing
- logging handlers
- runtime logging configuration

This module is framework-agnostic and can be reused outside pytest.

---

🎯 Design goals
------------
- Keep console output concise and useful for developers (pytest live-logging).
- Provide machine-readable artifacts for CI when explicitly requested.
- Avoid leaking secrets by applying redaction early (record factory) and in formatters.
- Avoid duplicate console output by relying on pytest live-logging rather than adding extra StreamHandlers during test runs.

---

## 🏛️ Logging Philosophy

The framework intentionally separates logging into two audiences:

### 1. Human logs (console)

The console is optimized for developers reading test output.

Human logs should answer:

- What test is running?
- What business action is happening?
- Did it succeed?
- If it failed, why?

Console output should remain concise and avoid implementation details that do not help diagnose a failing test.

Typical examples include:

- Session startup
- Framework configuration summary
- HTTP request summaries
- Business validation results
- Cleanup summary
- Final test outcome

---

### 2. Machine logs (structured JSONL)

Structured logs exist for automation rather than people.

When `ENABLE_STRUCTURED_LOGS=true`, the framework records detailed execution metadata, including request payloads (when enabled), timing information, CI metadata, Git metadata, and runtime context.

These logs are intended for:

- CI artifact analysis
- Post-mortem debugging
- Automated log processing
- Long-term observability

---

### Design Principle

The console should tell the story.

The structured logs should provide sufficient diagnostic evidence without exposing credentials or unnecessary personal data.


---

### Console Log Categories

| Category | Purpose                                              | Console |
|----------|------------------------------------------------------|:-------:|
| Framework | Session startup, configuration, environment          | ✅ |
| Business | Creating customers/products..., validations, cleanup | ✅ |
| Transport | HTTP request summaries and response timings          | ✅ |
| Diagnostics | Payloads, retries, helper internals                  | ⚙️ Structured logs / Debug Mode |

```
pytest
   │
   ▼
logging_plugin.py
   │
   ├── installs LogRecord factory
   ├── loads the selected profile file (.env or .env.wamp)
   ├── attaches ContextVars
   ├── configures logging
   │
   ▼
custom_logger.py
   │
   ├── Console formatter
   ├── JSON formatter
   ├── Structured handler
   ├── Redaction
   ├── Routing
   │
   ▼
Console        JSONL
```


---

## 🔊 Logging Modes

The framework is designed around three logging modes.

### 1. Developer Mode (default)

Console output is concise and focused on the business workflow.

Typical output includes:

- session startup
- framework configuration
- API request summaries
- business validations
- cleanup summary

---

### 2. Debug Mode

Used while developing the framework.

In addition to Developer Mode it may include:

- helper decisions
- validator internals
- retry information
- payload previews
- troubleshooting diagnostics

---

### 3. CI Mode

Uses the same readable console output as Developer Mode while additionally producing structured JSONL logs.

This mode is intended for:

- build artifacts
- post-mortem debugging
- machine-readable diagnostics


---

⚙️ Key environment variables
-------------------------
Set these in CI or a local `.env` file as needed.

### Core toggles
- `ENABLE_STRUCTURED_LOGS=false`
  - When `true` the framework writes structured JSONL files for the run and each process/worker.
- `ENABLE_JSON_PRETTY=false`
  - Compatibility setting only; machine-readable JSONL stays compact with one event per line.
- `LOG_DIR` (optional)
  - Base directory for structured files when enabled (defaults to `<pytest root>/reports/logs`).
- `KEEP_STRUCTURED_RUNS=1`
  - Number of complete runs to keep globally across all team/environment folders (pruning applies only when structured logging is enabled). Increase this temporarily when you need more local history for debugging. The CLI option `--keep-structured-runs COUNT` overrides the environment setting.
  - The previous `KEEP_STRUCTURED_LOGS` name is no longer read; update it in a local `.env` file if present.

### Security / payloads
- `REDACT_SENSITIVE_FIELDS=true`
  - Automatic redaction of known sensitive keys (default: enabled). Keep enabled in CI.
  - This includes the WordPress `user_activation_key` in customer database rows, even when the row was rendered as text. Redaction happens when the log is written. Restrict access to earlier artifacts containing an exposed value, including any report attachments copied from them.
- `LOG_PAYLOADS=false`
  - Controls whether request/response payloads are included in structured logs (masked when redaction enabled). Use with caution in CI.

---

⏳ Runtime API (programmatic toggles)
----------------------------------
- `set_redaction(bool)` / `is_redaction_enabled()`
  - Toggle or query redaction at runtime.
- `set_include_payloads(bool)` / `is_include_payloads()`
  - Toggle whether payloads are included in structured output.

---

⚠️ Important behavior notes
------------------------
- Early redaction: conftest installs a `LogRecord` factory that calls the redactor on the fully rendered message before any handler sees it. This reduces exposure through message rendering, but redaction is not a guarantee against arbitrary secret formats, other handlers or unredacted attachments.
- Structured JSONL is created only when `ENABLE_STRUCTURED_LOGS` is truthy.
- The JSON formatter attempts safe redaction and serialization; un-serializable extras fall back to string representations or a `<unserializable>` marker.
- Console handlers are not added by the logging initializer when pytest is present; pytest provides live logging. The module will only add a console StreamHandler outside pytest contexts.

---

📌 Where structured logs are written
-------------------------------
- `{LOG_DIR or default}/<team>/<ENV>/test_debug_structured_<RUN_ID>_<PROCESS_ID>.jsonl`
  - Default base: `<pytest root>/reports/logs/`.
  - The run manifest is written beside the team folders as `run_manifest_<RUN_ID>.json`.
  - Retention counts unique run IDs globally, so all logs and the matching manifest from each retained run are kept or removed together.

---

## Correlating synchronous and asynchronous API tests

Both execution modes use the shared protocol logging path. Concurrent async
requests within a test can interleave and complete in a different order from
submission. Use the run ID, worker/process ID, test node ID and correlation ID
rather than assuming adjacent log lines belong to the same test. A test's
correlation ID groups its request events; it is not a unique identifier for
each concurrent request.

JUnit properties `ecommerce_correlation_id` and `ecommerce_worker_id` allow
matching a test to its worker JSONL events. Ordinary Allure captured logs may
omit those fields. Inspect the structured artifact for machine correlation.
When comparing separate validation runs, choose separate log directories or
increase `KEEP_STRUCTURED_RUNS` before running them. For example, with the
Docker environment already prepared:

```bash
API_ENV=test ENABLE_STRUCTURED_LOGS=true LOG_DIR=reports/async-check/logs python -m pytest -v -n 2 tests/shared/contracts/rest/test_async_rest.py
```

Keep redaction enabled and do not log complete response bodies, signed headers,
cookies, proxy URLs with credentials, database rows or GraphQL variables unless
explicitly sanitized. A formatter fix only protects subsequently written logs;
restrict access to any previously exposed artifacts and their copies.

---

🤔 How to run locally
------------------
- Normal test run (recommended):
  - `pytest -q`  (pytest live-logging is the human surface)
- Extra console verbosity:
  - `pytest -q -o log_cli=true -o log_cli_level=DEBUG`
- Enable structured JSONL (example):
  - `ENABLE_STRUCTURED_LOGS=true pytest -q`
  - Inspect the produced JSONL at `LOG_DIR` for artifact export.

---

🛠️ Troubleshooting
---------------
- No structured files despite `ENABLE_STRUCTURED_LOGS=true`:
  - Confirm `LOG_DIR` (or default) is writable by the process.
  - Check CI job env: your runner may override envs or mount different workspaces.
- Sensitive data appears in logs:
  - Ensure `REDACT_SENSITIVE_FIELDS=true` in the environment before pytest starts (conftest applies this early).
  - If you need deeper debugging and temporarily set redaction off, be careful to avoid uploading artifacts containing secrets.
- Duplicate console lines:
  - Ensure no extra StreamHandler is added elsewhere in tests or helpers. The framework avoids adding a console handler while pytest is active.
---

🕵 Quick handler-inspection helper
-------------------------------
Add a small debug test to list active handlers:

```python
def test_dump_handlers():
    import logging, pprint
    pprint.pprint(
        [(type(h).__name__, getattr(h, "name", None), getattr(h, "stream", None), h.level)
         for h in logging.getLogger().handlers]
    )
```
---

🎯 Best practices
--------------
- Keep `REDACT_SENSITIVE_FIELDS=true` in CI.
- API protocol events omit query strings, credential headers and remote error bodies. Enabling REST payload logging still masks recognized credential fields recursively. Allure attaches the structured log file only when redaction is enabled.
- Only enable `LOG_PAYLOADS=true` for targeted debugging runs and prefer to enable it for failed-run artifact collection only.
- Use `ENABLE_STRUCTURED_LOGS=true` in CI to retain machine-readable artifacts and upload them as build artifacts for post-mortem analysis.

---

📚 Reference
---------
See [custom_logger.py](../../EcommerceAPI/src/utils/custom_logger.py) for the implementation details and the exact list of redacted keys and JSON extras.
