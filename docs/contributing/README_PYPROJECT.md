# README — pyproject.toml (how we use them in this repo) 🧭

The framework's install settings live in [EcommerceAPI/pyproject.toml](../../EcommerceAPI/pyproject.toml). The repository's [pytest.ini](../../pytest.ini) controls test discovery, default arguments, markers and logging. Installing the package and selecting tests are separate operations.

Quick reference / commands ✅
- Install the framework in editable (recommended):
  ```bash
  # run from the repo root
  python -m pip install -e './EcommerceAPI[dev]'
  ```
  - Uses the `dev` extras declared in `EcommerceAPI/pyproject.toml`.
  - Make sure CI/docker scripts use the same extra name (`dev`) — keep extras consistent.

- Choose a runner, list markers or preview the tests collected using the [test commands and marker reference](../getting-started/README_TEST_EXECUTION_GUIDE.md).

### How setuptools finds this package

The packaging file sits **inside** the importable `EcommerceAPI/` directory, next to its `__init__.py`. Discovery paths are relative to that file. From there, `"."` starts one level too deep. It sees directories such as `plugins` and `src` whose names do not match `EcommerceAPI*`. Starting at `".."` lets setuptools see `EcommerceAPI` itself and its subpackages.

```toml
[tool.setuptools.packages.find]
where = [".."]
namespaces = false
include = ["EcommerceAPI*"]
```

`namespaces = false` limits discovery to regular Python packages containing `__init__.py`. A test launched from the repository root can import the source directly even when the installer discovered no packages. To verify the editable install independently of the current directory, activate the checkout’s virtual environment and run:

```bash
python -I -c "import EcommerceAPI; print(EcommerceAPI.__file__)"
```

The path should end in this checkout’s `EcommerceAPI/__init__.py`. If it points to another worktree, check the active interpreter and its editable installation.

Make extras consistent
- Your package declares `dev` extras. Make sure CI, Dockerfile and any `pip install` commands use `.[dev]`. Either:
  - Change `pip install -e './EcommerceAPI[test]'` → `pip install -e './EcommerceAPI[dev]'` everywhere; or
  - Add a `test` extras alias in package pyproject (less preferred).

Docker / CI notes
- Dockerfile must COPY package sources before running `pip install -e './EcommerceAPI[dev]'` in builder stage (so editable install works during image build).
- CI and Docker read the repository's pytest.ini when running the suite from the root.
- GitHub Actions matrix: discovery must emit a valid JSON array of quoted service names (e.g. `["customers","orders"]`) to use `fromJson()` correctly.
- GitLab dynamic-pipeline notes are legacy; the active CI workflows are in `.github/workflows/`.

> 💡 **Configuration note**
>
> The framework resolves API endpoints dynamically from `API_ENV`
> using the entity configuration files (`config_<entity>.py`).
>
> During the bootstrap process, WooCommerce generates a fresh pair of
> REST API credentials, which are injected separately into the runtime
> environment (or the Docker host-based `.env` during `make run`). WAMP REST
> credentials remain in `.env.wamp` and are not used by Docker bootstrap.
>
> As a result, endpoint URLs are **not** stored in `.env`.
> This separation keeps authentication independent from environment
> selection and ensures the same configuration model is used for local
> development, Docker, and GitHub Actions.


Troubleshooting — “0 tests collected” checklist 🧰
1. Don’t use filters while debugging (avoid `-m`, `-k`, `-q`).
   Run:
   ```bash
   pytest --collect-only -q tests/
   ```
2. Confirm pytest config used:
   ```bash
   pytest -o log_cli=false --trace-config
   ```
   (some logging plugins print early; disabling `log_cli` shows pytest’s config trace clearly)
3. Ensure your package is importable (editable install recommended):
   ```bash
   python -c "import EcommerceAPI; print(getattr(EcommerceAPI,'__file__','NOT IMPORTABLE'))"
   ```
   If it prints `NOT IMPORTABLE`, run:
   ```bash
   python -m pip install -e './EcommerceAPI[dev]'
   ```
4. Check for `-m` or `PYTEST_ADDOPTS` filtering:
   - Avoid `-m` unless you know tests exist with that marker.
   - Check `echo $PYTEST_ADDOPTS` or `echo $env:PYTEST_ADDOPTS` (PowerShell).
5. Search for code that modifies collection:
   ```bash
   # grep/PowerShell: find hooks like pytest_collection_modifyitems, collect_ignore, deselect
   ```
6. If a plugin is interfering, disable it when collecting:
   ```bash
   pytest --collect-only -q tests/ -p no:allure_pytest -p no:faker -p no:pytest_metadata
   ```

Suggested small edits you may want to make (quick list)
- Standardize extras name: use `dev` everywhere.
- Maintain project marker descriptions and default pytest options in the root `pytest.ini`.
- Add a `.dockerignore` to speed builds:
  ```
  .venv/
  __pycache__/
  .pytest_cache/
  reports/
  build/
  dist/
  .git
  ```
- Make Dockerfile copy package before `pip install -e './EcommerceAPI[dev]'`.

---

## 🧱 Step 1 — Identify ALL runtime dependencies for pyproject.toml

### ✅ Method 1 (fastest and accurate)

Run locally:


```Bash
#  list all currently installed packages and their exact versions
pip freeze
```

👉 Then filter mentally:

Keep only things your framework **actually imports**, e.g.:

* pydantic
* requests
* python-dotenv
* mysql connector (if used)
* etc.

---

## 🧱 Step 2 — Split dependencies correctly

### ✅ Runtime dependencies

These are required to RUN your framework:


```TOML
[project]
dependencies = [
  "pydantic>=2.0",
  "requests",
  "python-dotenv",
]

```

---

### ✅ Dev dependencies

These are for testing / tooling:


```TOML
[project.optional-dependencies]
dev = [
  "pytest",
  "allure-pytest",
]
```
