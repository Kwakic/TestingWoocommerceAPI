# 🌳 Git Worktree Guide for QA Engineers and SDETs

A practical, beginner-friendly guide to working on multiple Git branches at the same time, setting up independent Python environments and running tests without interfering with other development tasks.

**Prerequisites:** basic Git branching, commits and Pull Requests (PRs); Python for host-based testing; Docker and Docker Compose for container-based testing. See the [Git Workflow Handbook](../ci/README_GIT_WORKFLOW_HANDBOOK.md) for the standard branch-to-PR workflow.

Examples use `main`, `origin`, and Bash (Linux/WSL or Git Bash). Windows-specific Python commands are included. Replace illustrative branch names, paths, dependency installation commands and environment variables with the ones supported by your repository. Docker service names and ports in this guide are examples, not assumptions about any particular framework.

## 📚 Contents

1. [What is a Git worktree?](#1-what-is-a-git-worktree)
2. [When should you use it?](#2-when-should-you-use-it)
3. [What is created and what is shared?](#3-what-is-created-and-what-is-shared)
4. [Step-by-step worktree workflow](#4-step-by-step-worktree-workflow)
5. [A — Independent Python virtual environment](#5-a--independent-python-virtual-environment)
6. [B — Reuse an existing virtual environment](#6-b--reuse-an-existing-virtual-environment)
7. [C — Containerized test execution](#7-c--containerized-test-execution)
8. [Enterprise practices for concurrent test runs](#8-enterprise-practices-for-concurrent-test-runs)
9. [Finish the task and clean up](#9-finish-the-task-and-clean-up)
10. [Troubleshooting](#10-troubleshooting)
11. [Command reference and daily checklist](#11-command-reference-and-daily-checklist)

---

<a id="1-what-is-a-git-worktree"></a>
## 🌳 1. What is a Git worktree?

A Git worktree is a working directory associated with a Git repository. The directory you get when you clone a repository is already its main worktree. `git worktree add` creates an additional, linked working directory using the same repository.

Normally, `git switch` changes the branch checked out in your current directory. With a linked worktree, you can have two branches checked out in different directories at the same time.

### 🧠 Mental model

```text
Without linked worktrees:

  ecommerce-tests/   (one working directory)
        |
        +-- git switch feature/checkout-tests
        +-- git switch hotfix/QA-456
             Same directory, different files after switching.

With linked worktrees:

  Shared Git repository (objects, history, branch refs)
         |                           |
  ecommerce-tests/            ecommerce-hotfix/
  feature/checkout-tests      hotfix/QA-456
         |                           |
  Working files A             Working files B
  Staging area A              Staging area B
  HEAD A                      HEAD B
```

You can edit, stage, commit, test and push in either directory. The other directory retains its own checked-out files and unfinished edits. The Git objects and most references are shared, so the commits are available to both directories without cloning the repository again.

**Important:** a worktree is not a new repository, a new remote, a Python virtual environment, or a Docker container. It isolates the source-code checkout and index, not your complete runtime environment.

---

<a id="2-when-should-you-use-it"></a>
## 🎯 2. When should you use it?

| Situation | Useful approach |
| --- | --- |
| Start a new independent ticket while another is unfinished | Create another worktree. |
| Fix an urgent CI failure or production bug | Create a hotfix worktree from the approved base. |
| Review a teammate's PR without disturbing local changes | Check out their branch in a worktree, or inspect a detached revision. |
| Compare test behavior on two commits | Create a detached worktree for the other revision. |
| Investigate a regression with `git bisect` | Use a dedicated checkout to avoid interrupting normal work. |
| Make a quick branch switch for a few minutes | Stash or commit and switch may be simpler. |
| Need different remotes, repository settings, or stronger separation of Git metadata | Consider an independent clone. |

### Worktree vs stash vs clone

| | Worktree | Stash | Separate clone |
| --- | --- | --- | --- |
| Separate checkout directories | Yes | No | Yes |
| Shared repository objects and refs | Yes | Same repository | No, normally |
| Keep both tasks open in IDEs | Yes | No | Yes |
| New download of full history required | Normally no | No | Normally yes |
| Runtime and test-data isolation | Must be configured | Must be configured | Must be configured |

💡 Example: you are halfway through adding checkout tests, but a critical customer validation issue needs attention. Rather than stashing your checkout work and switching branches, create a hotfix worktree. You can return to your original task immediately, even while the hotfix PR is under review.

---

<a id="3-what-is-created-and-what-is-shared"></a>
## 📦 3. What is created and what is shared?

### Does Git copy everything except ignored files?

Not quite. Git checks out the **tracked files at the chosen revision**. It does not duplicate the original directory as a filesystem copy.

| File or resource | New worktree behavior |
| --- | --- |
| Tracked source code, tests, docs and configuration | Checked out from the selected commit. |
| Tracked `.gitignore`, `pyproject.toml`, `Dockerfile`, Compose files | Checked out if present at that revision. |
| Tracked `.env.example` | Checked out; use it as a configuration template. |
| Uncommitted tracked edits, including staged edits | Not transferred. |
| Untracked new files, even if not ignored | Not transferred. |
| Untracked `.env`, `.venv/`, local IDE files, caches, reports | Not transferred. |
| Previously tracked file now matching `.gitignore` | Still checked out if present in the selected commit. |
| Running containers, databases, external services | Not recreated or duplicated. |
| Git objects, tags, most refs and remotes | Shared by the linked worktrees. |
| Stash list, ordinary repository configuration and hooks | Normally shared; not independently scoped to each worktree. |
| HEAD, index, checked-out files and certain operation state | Independent per worktree. |

Submodules, Git LFS and sparse-checkout configurations may need additional checkout or initialization steps under the repository's policy. Do not assume every dependency has been provisioned merely because the files appeared.

### Example directory structure

```text
workspace/
├── ecommerce-tests/                # original directory
│   ├── .git/                       # main repository metadata
│   ├── .venv/                      # created locally, not committed
│   ├── .env                        # local config, not committed
│   ├── tests/
│   ├── reports/
│   └── pyproject.toml
└── ecommerce-hotfix/               # linked worktree
    ├── .git                        # file pointing to Git metadata
    ├── tests/
    └── pyproject.toml
```

After bootstrapping the linked directory, it can have its own `.venv`, `.env` and reports. Git does not create these automatically.

Inspect the structure using read-only commands:

```bash
git rev-parse --show-toplevel
git rev-parse --git-dir
git rev-parse --git-common-dir
git status --short --ignored
```

In a linked worktree `.git` is usually a **file**, not a directory. Use Git commands rather than manually editing its metadata. Scripts that assume `.git/` exists as a directory should use Git's path-discovery commands instead.

⚠️ Most Git refs are shared. If one worktree fetches, the updated `origin/main` is visible in the others, but their checked-out files do not change automatically. A commit made in one worktree updates its branch; it does not merge into other branches. Stashes are also shared: always identify the correct stash before applying or dropping it.

---

<a id="4-step-by-step-worktree-workflow"></a>
## 🛠️ 4. Step-by-step worktree workflow

**Scenario:** You are developing checkout tests on `feature/checkout-tests`. A critical bug QA-456 is reported, and you need to create a fix independently from the latest `main`.

### Step 1 — Inspect the current workspace

Run in the original repository:

```bash
pwd
git status
git branch --show-current
git worktree list
```

Expected branch: `feature/checkout-tests`. It is fine to have unfinished edits there. No stash or temporary commit is necessary solely to create a worktree on a different branch.

### Step 2 — Fetch the latest base

```bash
git fetch origin
git log -1 --oneline origin/main
```

This updates remote-tracking refs without changing your current files. You do not need to switch to local `main` or pull it first when creating directly from the fetched `origin/main`.

For a production hotfix, confirm the actual release base with the team. `origin/main` is correct only when main is the intended integration or release base.

### Step 3 — Create the new worktree and branch

```bash
git worktree add --no-track -b hotfix/QA-456 ../ecommerce-hotfix origin/main
```

| Argument | Meaning |
| --- | --- |
| `worktree add` | Create a linked working directory. |
| `--no-track` | Do not set `origin/main` as the new hotfix branch's upstream. |
| `-b hotfix/QA-456` | Create a new local branch. |
| `../ecommerce-hotfix` | Sibling directory outside the original checkout. |
| `origin/main` | Start at the fetched remote main commit. |

Using a sibling directory avoids nesting Git checkouts inside one another. The first push will set the new branch's own upstream.

### Step 4 — Enter the worktree and verify it

```bash
cd ../ecommerce-hotfix
pwd
git status
git branch --show-current
git log -1 --oneline
git worktree list
git branch -vv
```

Example output of `git worktree list` (paths and hashes are illustrative):

```text
/workspace/ecommerce-tests    a12bc34 [feature/checkout-tests]
/workspace/ecommerce-hotfix   d56ef78 [hotfix/QA-456]
```

The original directory still contains its unfinished edits. Open the new directory as a separate IDE project/window. Select the interpreter created in Section 5 or the appropriate container interpreter.

### Step 5 — Provision the runtime and configuration

**TestEcommerceAPI with parallel-stack support.** If your first checkout already owns the default WooCommerce stack, leave it running. In a fresh second worktree, configure its own stack **before** copying a template or running any command that creates `.env` or `wp-data/`. Both checkouts need the parallel-stack Makefile for concurrent runs. Use two free host ports. For example, from the root of the second worktree in Git Bash:

```bash
make configure-stack STACK_ID=qa-b WP_PORT=8081 MYSQL_HOST_PORT=3307
make up && make setup
make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='tests/orders/api -m smoke -n 2'
```

The first command writes the worktree's local settings. The second starts and provisions its site. Repeat the third command with any selection while the site is running. In this example, the second site is at `http://localhost:8081`. The named runner builds from this worktree. See [After Phase 3.1 — TestEcommerceAPI in practice](#after-phase-31) in Section 8 for both worktrees, and the [Test Execution Guide](../getting-started/README_TEST_EXECUTION_GUIDE.md) for host, Docker and CI commands.

**Other repositories.** Follow their documented setup. A common template-based workflow is described below.

Choose a runtime approach from Sections 5–7. Obtain approved test credentials and configure the intended test environment. If the framework uses a sanitized template, initialize a local configuration file:

```bash
# Only if .env.example is tracked and .env does not already exist:
cp -n .env.example .env
```

Complete required values using the approved secrets mechanism. `cp -n` is a Bash example; do not overwrite existing configuration. A Compose `.env` used for interpolation is not automatically the same as variables exported to a Python process. Follow the framework's configuration contract. Never source an untrusted `.env` as shell code.

Inspect ignored paths and the intended target before running tests:

```bash
git check-ignore -v .env .venv/
git status --short
```

### Step 6 — Implement, validate and publish

Make the fix and add or update the regression test. Run the affected tests first, then the required smoke/integration suite. Use the independent Python or Docker runner established below.

```bash
git status
git diff
git add -p
# Stage any intended new files explicitly, too.
git diff --staged
git commit -m "fix: resolve QA-456 customer validation issue"
git push -u origin hotfix/QA-456
```

Create a PR targeting the approved base (here `main`), follow required review and CI policies, and verify deployment when applicable. `git worktree` does not bypass any quality gate or change how PRs work.

### Step 7 — Continue the original task

In another terminal, enter the original checkout. If you have an active virtual environment from the hotfix, deactivate it before changing runtime or use a fresh terminal.

```bash
cd ../ecommerce-tests
git status
git branch --show-current
```

Your original files and staged changes are still there. There is no `git stash pop` to run for this workflow. When the hotfix is merged, commit or stash your current edits as appropriate, fetch and integrate the updated main according to team policy; retest afterward.

### 🔀 Other ways to create a worktree

Choose the command matching your situation. Use distinct directories and branches; these are alternatives, not steps to execute together.

**Existing local branch (not checked out anywhere else):**

```bash
git worktree add ../ecommerce-review feature/QA-789
```

**Existing remote branch, no local branch yet:**

```bash
git fetch origin
git worktree add --track -b feature/QA-789 ../ecommerce-review origin/feature/QA-789
```

**Read-only inspection of a specific commit or main without claiming the branch:**

```bash
git fetch origin
git worktree add --detach ../ecommerce-baseline origin/main
```

Detached HEAD is useful for comparisons and regression diagnosis. You can run tests there. If you decide to keep new commits, create a branch before leaving that state:

```bash
git switch -c fix/QA-789-investigation
```

Git normally refuses to check out the same local branch in multiple worktrees. Do not bypass this safeguard with `--force` as a routine workflow. Use a distinct branch or a detached checkout for inspection.

---

<a id="5-a--independent-python-virtual-environment"></a>
## 🐍 5. A — Independent Python virtual environment

**Recommended default for host-based development.** Each worktree has its own installed dependencies and can use a different approved Python version if necessary.

### 🧠 How independent virtual environments work

Suppose you have two worktrees with independently created Python virtual
environments:

```text
TestEcommerceAPI/                 TestEcommerceAPI-isolation/
    |                                       |
    .venv/                                  .venv/
    Python environment A                    Python environment B
    Own dependencies                        Own dependencies
    Own editable installation               Own editable installation
```

Both folders are called `.venv`, but they are separate environments in separate
directories. Git does not create or copy them when you create a worktree.

Once both environments have been created and their dependencies installed,
open a separate terminal for each worktree. For example, in Windows Git Bash:

**Terminal A — Original project:**

```bash
cd ~/TestEcommerceAPI
source .venv/Scripts/activate
```

**Terminal B — Linked worktree:**

```bash
cd ~/TestEcommerceAPI-isolation
source .venv/Scripts/activate
```

You execute exactly the same activation command in both directories, but each
activates its own environment. The reason is that `.venv/Scripts/activate` is
a relative path: it refers to the `.venv` inside the current directory.

Activation does not create a new environment or change the other terminal.
It adjusts the current terminal's `PATH` so commands such as `python` use the
selected environment. Both terminals may display `(.venv)` even though their
Python environments are different.

To verify which environment is active, run this in either terminal:

```bash
python -c "import sys; print(sys.executable)"
```

| Terminal | Expected interpreter (path suffix) |
| --- | --- |
| A | `TestEcommerceAPI/.venv/Scripts/python.exe` |
| B | `TestEcommerceAPI-isolation/.venv/Scripts/python.exe` |

Installing or upgrading a dependency in B's independent environment does not
change A's installed packages. Each editable installation should also point
to its own checkout.

**Important:** `cd` alone does not switch or deactivate a Python virtual
environment. When moving between worktrees in the same terminal, run
`deactivate` if an environment is active, enter the other worktree, and
activate its own environment. Alternatively, keep a separate terminal for
each worktree.

If you only run tests inside Docker, the test runner uses its own container
runtime rather than the host `.venv`. Host-side tools and pre-commit hooks
that run Python may still require a correctly prepared host environment.

### Step 1 — Check the Python version and create a fresh environment

Open a new terminal in `ecommerce-hotfix`. If another environment is active, deactivate it first.

Linux / WSL / macOS (Bash):

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
```

Windows Git Bash (native Windows Python):

```bash
py -3 --version
py -3 -m venv .venv
source .venv/Scripts/activate
```

Windows PowerShell (native Windows Python):

```powershell
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Use the team's required interpreter, e.g. `python3.13` or `py -3.13`, instead of the default when necessary. If WSL lacks the venv module, install the matching OS package through the approved package-management process. Do not share a Windows-created `.venv` with WSL Linux or vice versa.

### Step 2 — Verify the interpreter

```bash
python -c "import sys; print(sys.executable); print(sys.prefix); print(sys.base_prefix)"
python -m pip --version
```

The interpreter and pip should point to the new worktree's `.venv`, not the original repository. In a normal virtual environment `sys.prefix` differs from `sys.base_prefix`.

Activation is convenient but not required. You can run the exact interpreter directly:

```bash
# Linux / WSL / macOS
.venv/bin/python -m pytest --version
# Windows Git Bash (native Windows Python)
.venv/Scripts/python.exe -m pytest --version
```

### Step 3 — Install dependencies from this branch

Use the repository's documented bootstrap command and pinned/locked dependency specification. Choose the appropriate example, not all of them:

```bash
# If requirements.txt is the documented dependency source:
python -m pip install -r requirements.txt

# OR if the root pyproject.toml defines a dev extra:
# python -m pip install -e ".[dev]"

# OR if the installable project is in an EcommerceAPI subdirectory:
# python -m pip install -e "./EcommerceAPI[dev]"
```

The third example applies only to a repository with that package layout and extra. Projects using uv, Poetry or another tool should use their documented lockfile synchronization commands. A fresh `.venv` alone does not guarantee reproducibility: use approved Python versions, resolved dependency versions and the same dependency policy in CI.

For a Python Playwright project, install the required browsers if they are missing or incompatible with the installed Playwright version:

```bash
python -m playwright install chromium
```

Browser binaries may use a shared versioned cache. The test processes, browser contexts, profiles, traces and results must still be independent. OS dependencies may require separate installation; follow the repository's setup instructions.

### Step 4 — Verify the installed code and test collection

```bash
python -m pip check
python -m pytest --version
python -m pytest --collect-only -q
```

Collection can execute plugin/fixture setup code; make sure configuration is safe first. For editable packages, check the installed package location using the actual distribution or import name. For example, where the package is named `ecommerceapi`:

```bash
python -m pip show ecommerceapi
```

Check the editable project location points to the new worktree. A Python import path check can also be used for the actual importable module.

Git hooks normally share repository-level installation/configuration. Some hook launchers, including generated pre-commit hooks, may reference an interpreter in a particular environment. Do not blindly reinstall shared hooks from every temporary worktree. Use a team-managed stable hook environment or supported configuration, and check that hooks remain usable after removing a worktree. Versioned hook configuration is checked out per branch. CI should independently enforce the required checks.

### Step 5 — Run tests using this environment

```bash
python -m pytest -m smoke
```

This assumes a configured `smoke` marker and a correctly provisioned target. A separate `.venv` does not create an API server, database, isolated account or test-data namespace.

### Step 6 — Reuse the same worktree's own environment later

When returning to the worktree, activate its existing `.venv`; do not recreate it every time.

```bash
# Linux / WSL / macOS
source .venv/bin/activate

# OR Windows Git Bash (native Windows Python)
# source .venv/Scripts/activate

python -m pip check
```

Re-sync dependencies when the branch's dependency specification changes. Recreate the environment when changing its underlying Python version, moving directories, or when its state is no longer trustworthy. Python environments generally contain absolute paths; avoid copying or moving `.venv` between worktrees. The shared pip download cache can reduce setup time without sharing installed packages.

✅ Result: independent dependency installations, safe editable-install paths, fast IDE debugging. External services still need separate isolation (Section 8).

---

<a id="6-b--reuse-an-existing-virtual-environment"></a>
## 🔄 6. B — Reuse an existing virtual environment

Technically possible, but not the normal default for independent Python worktrees.

If both worktrees are siblings and the original environment was created using the same OS, you could use its interpreter explicitly from the new checkout:

```bash
# Linux / WSL / macOS
../ecommerce-tests/.venv/bin/python -m pytest --version

# Windows Git Bash (native Windows Python)
../ecommerce-tests/.venv/Scripts/python.exe -m pytest --version
```

Or activate that same environment in a fresh terminal:

```bash
source ../ecommerce-tests/.venv/bin/activate
# On Windows Git Bash, use .venv/Scripts/activate instead.
```

In PowerShell the equivalent is `..\ecommerce-tests\.venv\Scripts\Activate.ps1`.

### ⚠️ Why this can produce incorrect results

Imagine:

```text
Worktree A requires library version 1.x
Worktree B requires library version 2.x
Both use the same installed site-packages directory.
```

Installing B's requirements may change A's dependencies. Even if versions match, an editable installation may still import code from A instead of B. Reinstalling the project from B could redirect A's imports to B. Both are especially problematic if tests run simultaneously.

A shared environment may be acceptable for short, controlled, read-only inspection using a stable set of tools, if dependency and import compatibility are verified and nobody modifies the environment during use. Do not assume tests are executing the desired source just because the current directory is correct.

Never copy the original `.venv` into another worktree or run concurrent package installations into a shared environment. Prefer sharing downloaded wheels, versioned tool caches or immutable build artifacts instead of mutable installed dependencies.

✅ Practical distinction: reuse **your own worktree's** `.venv` across sessions; avoid reusing **another worktree's** `.venv` across independent development tasks.

---

<a id="7-c--containerized-test-execution"></a>
## 🐳 7. C — Containerized test execution

A container can provide the Python interpreter, dependencies, OS libraries and test tools needed for a run. It is especially useful for reproducible integration testing and CI. A host `.venv` is optional if all work takes place inside a suitable development container.

### Step 1 — Understand the two different environments

```text
Host-based testing:
  worktree -> .venv -> test process -> isolated application/database

Container-based testing:
  worktree -> build image -> runner container -> isolated application/database
```

A test-runner container and the application under test are different responsibilities. A separate runner container does not guarantee that the application or its database is separate.

### Step 2 — Check the Docker configuration

From the worktree:

```bash
docker version
docker compose version
docker compose ls
```

Use a unique Compose project name per concurrent stack (and, where necessary, per run). Keep it consistent for all commands operating on that stack. Example names: `qa-123` and `qa-456`. Do not assume the names are available on a shared host; include a developer or run identifier where necessary.

The Compose file must be designed for multiple instances: avoid globally fixed container names, explicit shared volume names, shared writable bind mounts and fixed mutable image tags. Assign distinct host ports when publishing services. A project name alone cannot solve these conflicts.

### Step 3 — Understand the Compose design

Illustrative `compose.yaml` excerpt for a generic application and test runner. This is a design pattern, not a complete runnable Compose file: it assumes appropriate Dockerfiles, a database service, application configuration, readiness checks and dependency setup exist in the repository.

```yaml
services:
  app:
    build:
      context: ./app
    ports:
      - "127.0.0.1:${APP_PORT:?Set APP_PORT}:8080"
    # Configure the application to use db, its own project-local database.

  test-runner:
    build:
      context: ../ci
      dockerfile: Dockerfile.tests
    environment:
      API_BASE_URL: http://app:8080
    volumes:
      - ./reports:/app/reports
      - ./test-results:/app/test-results
    # Configure the working directory, test tools and output paths in the image.

  # db:
  #   Define the database image, approved test credentials and healthcheck.
  #   Mount db-data at the database's actual data directory.

volumes:
  db-data:
```

`API_BASE_URL` is an example of a framework-supported setting; adapt it to the real configuration contract. The database service must actually use the declared volume for isolation to take effect. Normally Compose prefixes managed named volumes and networks with the project name. External volumes, explicit `name:` values and absolute bind mounts can defeat that separation.

Inside the project network, the runner connects to the service name `app:8080`. `localhost` inside a container refers to that container, not the application container or the host. A host runner instead uses the published host address, such as `http://127.0.0.1:18080`.

If only containers need to access a service, it usually does not need a published host port. Use the internal service port, which can be identical across isolated networks. For host access, bind distinct ports or use dynamically assigned ports and discover them with `docker compose port app 8080`.

### Step 4 — Build and start the dedicated stack

The commands below assume the real Compose project has services named `app`, `db` and `test-runner`, and a configured `APP_PORT` variable. Replace them with actual names and configuration. Run these commands in the hotfix worktree, in Bash:

```bash
export APP_PORT=28080
# Review the resolved configuration locally; it may contain secrets.
docker compose -p qa-456 config --quiet
docker compose -p qa-456 build app test-runner
docker compose -p qa-456 up -d --wait db app
docker compose -p qa-456 ps
docker compose -p qa-456 port app 8080
```

`--wait` waits for running/healthy services on supporting Compose versions; meaningful healthchecks and application-specific provisioning/seed steps are still necessary before tests start. Use the documented setup procedure and fail if readiness validation does not pass. Do not use a fixed sleep as the only readiness strategy.

By default, locally built Compose service images are tagged using the project and service names. Avoid a fixed shared mutable tag for branch-specific source images. If you use an explicit tag, include the appropriate revision/run identity; reuse immutable images or build caches when safe. If a Dockerfile copies source into the image, rebuild after code changes. A bind-mounted source workflow is different and must mount the correct worktree, not the original checkout.

### Step 5 — Run the tests

Assuming the test-runner image accepts the Python command and does not have a conflicting entrypoint:

```bash
docker compose -p qa-456 run --rm --no-deps test-runner python -m pytest -m smoke
```

`run` creates a one-off container, `--rm` removes it afterward, and `--no-deps` assumes its dependencies were already started and verified. Preserve the test exit status in automation and export reports before teardown. For a repository with a Makefile or dedicated runner script, use the supported entry point instead when it implements the same isolation contract.

### Step 6 — Inspect reports and stop only the owned stack

```bash
docker compose -p qa-456 ps
docker compose -p qa-456 logs --tail=100 app
# After collecting reports and confirming ownership:
docker compose -p qa-456 down
```

`down` stops/removes the project's ordinary containers and networks; managed named volumes are normally retained. Use `down --volumes` only if the disposable volumes belong exclusively to this task and the data is no longer needed. Do not run broad `docker system prune`, `docker volume prune`, or stop a different project's containers as routine worktree cleanup.

For more details, see [Docker infrastructure](../ci/README_DOCKER_INFRASTRUCTURE.md).

<a id="8-enterprise-practices-for-concurrent-test-runs"></a>
## 🏗️ 8. Enterprise practices for concurrent test runs

### Which is better: `.venv` or Docker?

They solve different problems. A virtual environment isolates installed Python packages. A container provides a separate process/filesystem/network context and a controlled runtime including OS-level dependencies. Neither automatically isolates the external system under test.

| Criterion | A. Independent `.venv` | B. Shared `.venv` | C. Docker runner |
| --- | --- | --- | --- |
| Python package isolation | Yes | No | Yes, with independent containers |
| Editable-install isolation | Yes | No | Yes, with correct source/image |
| OS dependency isolation | No | No | Stronger, shared host kernel |
| IDE and interactive debugging | Straightforward | Straightforward, but risky imports | Supported with appropriate tooling |
| Setup and resource cost | Low | Low | Higher |
| Reproducibility | Good with locked dependencies | Weak when mutable | Strong with controlled builds |
| Database and test-data isolation | Must be provisioned | Must be provisioned | Must be provisioned |
| Recommended use | Host-based development | Limited controlled inspection | Integration/regression and CI |

### ⭐ Recommended engineering standard

- Use an independent virtual environment per worktree for host-based development and debugging.
- Provide an independently built/configured containerized runner for repeatable integration and regression runs where useful.
- Use exclusive test environments or enforce explicit resource partitioning for simultaneous executions.
- Use pinned toolchains and resolved dependencies, independent CI checkouts/runners and versioned provisioning.
- If development is entirely containerized, there is no need to maintain a host `.venv` as well.

This is a recommended architecture, not a universal rule that every enterprise must use Docker. Some organizations provision ephemeral environments with Kubernetes, VM-based runners or internal environment platforms. The same isolation and reproducibility principles apply.

<a id="after-phase-31"></a>
### 🐳 After Phase 3.1 — TestEcommerceAPI in practice

Phase 3.1 introduces independently configured local Docker stacks. Two worktrees on the same machine can run tests at the same time, each against its own WooCommerce installation and MySQL database. Both checkouts must contain the parallel-stack implementation.

The following example uses two named stacks, `qa-a` and `qa-b`, with two pytest workers in each test session. The published ports shown in the diagram are **host ports**; inside Docker, each runner uses its own network and service endpoints.

```mermaid
flowchart TB
    G["Shared Git repository"] --> A["Worktree A"]
    G --> B["Worktree B"]
    subgraph EA["Environment A — Docker: qa-a"]
        direction TB
        LA["Environment A lock"] --> RA["Test runner A — 2 pytest workers"]
        RA --> WA["WordPress A — localhost:8080"]
        WA --> DA["MySQL A — localhost:3306"]
        RA --> OA["Own test data, logs and reports A"]
    end
    subgraph EB["Environment B — Docker: qa-b"]
        direction TB
        LB["Environment B lock"] --> RB["Test runner B — 2 pytest workers"]
        RB --> WB["WordPress B — localhost:8081"]
        WB --> DB["MySQL B — localhost:3307"]
        RB --> OB["Own test data, logs and reports B"]
    end
    A --> LA
    B --> LB
```

| Resource | Worktree A | Worktree B |
| --- | --- | --- |
| Example directory | `TestEcommerceAPI/` | `TestEcommerceAPI-isolation/` |
| Stack identity | `qa-a` | `qa-b` |
| WordPress (from host) | `http://localhost:8080` | `http://localhost:8081` |
| MySQL (from host) | `127.0.0.1:3306` | `127.0.0.1:3307` |
| Host pytest profile | `API_ENV=test` | `API_ENV=test` |
| Containerized pytest profile | `API_ENV=docker` (set by Make) | `API_ENV=docker` (set by Make) |
| Python environment for host development | Own `.venv` | Own `.venv` |
| Docker test runner | Built from checkout A | Built from checkout B |
| Parallel workers in this example | `-n 2` | `-n 2` |
| Lock | Protects environment A | Protects environment B |
| Network, database and test data | Independent | Independent |
| Logs, Allure results and UI artifacts | Local to checkout A | Local to checkout B |

#### Step 1 — Configure each fresh checkout once

Open a separate Git Bash terminal in each worktree. Check `pwd` and `git branch --show-current` before configuring it. Use free ports and unique stack identities. Configure fresh named stacks before any setup creates `.env` or `wp-data/`.

**Terminal A — original checkout, if fresh:**

```bash
cd ~/TestEcommerceAPI
make configure-stack STACK_ID=qa-a WP_PORT=8080 MYSQL_HOST_PORT=3306
```

**Terminal B — linked worktree:**

```bash
cd ~/TestEcommerceAPI-isolation
make configure-stack STACK_ID=qa-b WP_PORT=8081 MYSQL_HOST_PORT=3307
```

`make configure-stack` saves the local settings for that checkout. You do not need to repeat it for every test run. If A already has a provisioned default stack on ports 8080 and 3306, keep its existing identity and configure only B; the named `qa-a` example is for a fresh checkout. Do not reconfigure a running stack merely to rename it.

#### Step 2 — Choose how to execute tests

Run one of the following alternatives in each terminal, using that terminal's own checkout and configuration.

**Option 1: Dockerized runner — managed mode (default).** Start with no existing containers for the selected stack. No host `.venv` is required. Run the same command in both terminals:

```bash
make test-docker PYTEST_ARGS='-m regression -n 2'
```

Make provisions the selected stack, runs the tests using the appropriate checkout's runner image, preserves the reports and tears down its managed infrastructure. A managed run must not take over an already existing stack.

**Option 2: Dockerized runner — reuse mode.** Useful when repeatedly developing or debugging tests. In each checkout, prepare its stack once if it is not already provisioned:

```bash
make up && make setup
```

Then run tests in both terminals:

```bash
make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='-m regression -n 2'
```

The selected infrastructure remains running after the tests. Repeat the test command as needed. When finished, use `make down` from the checkout that owns that stack, after its tests have stopped and the data is no longer needed. Reuse retains infrastructure, not necessarily test-created records; normal fixture cleanup still applies.

**Option 3: Host-based pytest.** For local development, create or prepare the independent `.venv` in each worktree with `make install`. Start and provision that worktree's application with `make up && make setup` if needed. With its own `.venv` active (see Section 5), execute the same command in both terminals:

```bash
API_ENV=test python -m pytest -m regression -n 2
```

The local configuration determines the correct application and database ports. You can also use `make test` for a full host-based run against the prepared environment.

#### Step 3 — Understand how the correct worktree and stack are selected

**`API_ENV=test` and `API_ENV=TEST` do not select different worktrees or Docker stacks.** Following the Phase 3.1 lock correction, the two spellings are equivalent for host-based testing and must acquire the same lock when targeting the same environment. Use the lowercase `test` spelling consistently in commands and documentation.

| Setting or action | What it selects |
| --- | --- |
| Current directory (`cd` into a worktree) | Source code, local configuration and output paths |
| `STACK_ID=qa-a` / `STACK_ID=qa-b` during `make configure-stack` | Local Docker stack identity |
| `WP_PORT` and `MYSQL_HOST_PORT` | Published host ports for that stack |
| `API_ENV=test` | Host-based pytest against the configured Docker application |
| `API_ENV=docker` | Containerized pytest profile; Make sets it for `make test-docker` |
| `DOCKER_INFRA=managed` / `reuse` | Infrastructure lifecycle policy, not stack identity |
| `-m regression` | Tests to collect based on their markers |
| `-n 2` | Two pytest-xdist workers within one session |

For example, the identical `API_ENV=test python -m pytest -m regression -n 2` command in A and B targets different environments because each worktree has different saved stack settings, **not** because the profile name has changed.

The execution lock protects the actual target environment: conflicting sessions against the same environment must not run together, even if they originate from different worktrees or use different host-profile capitalization. Independent stacks can run concurrently. This is separate from pytest-xdist parallelism within each session. Named stacks also validate their expected routing and loopback bindings. Do not bypass these safeguards with arbitrary endpoint overrides or manually remove a lock while a runner is active. The local locking design is not a distributed lock across hosts; mixed Windows/WSL execution is subject to the documented coordination limitations.

See the [Test Execution Guide](../getting-started/README_TEST_EXECUTION_GUIDE.md) for all test selections and execution modes, and the [Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md) for stack lifecycle, locking and interrupted-run recovery.

> **Enterprise principle:** Choose the checkout by its directory, the application environment by its explicit stack configuration, and the tests by pytest selectors. Keep each of these decisions independent.

### 🧪 Generic example for other repositories: two tickets, two simultaneous test runs

The remainder of this example illustrates a generic Compose architecture. For TestEcommerceAPI, prefer the supported Makefile commands above rather than substituting these generic service names and variables.

```text
                    Shared Git object store and refs
                          /               \
                         /                 \
      ecommerce-tests/                     ecommerce-hotfix/
      feature/checkout-tests                hotfix/QA-456
             |                                     |
      Local .venv A                         Local .venv B
      (optional host runner)                (optional host runner)
             |                                     |
      Docker runner A                       Docker runner B
      image from revision A                 image from revision B
             |                                     |
      Compose project qa-123                Compose project qa-456
      app A + db A + network A              app B + db B + network B
      volume A                              volume B
      host port 18080                       host port 28080
             |                                     |
      reports A / run A                     reports B / run B
```

The local virtual environments are for development or alternative host execution; Docker runners do not need to use those host environments.

| Resource | Terminal A | Terminal B |
| --- | --- | --- |
| Working directory | `ecommerce-tests` | `ecommerce-hotfix` |
| Branch | `feature/checkout-tests` | `hotfix/QA-456` |
| Host Python interpreter | A's `.venv` | B's `.venv` |
| Compose project | `qa-123` | `qa-456` |
| Published application address | `127.0.0.1:18080` | `127.0.0.1:28080` |
| Address from inside each runner | `http://app:8080` | `http://app:8080` (different network) |
| Database | Project A's own database | Project B's own database |
| Writable volume | Project A's managed volume | Project B's managed volume |
| Test data | A-owned entities | B-owned entities |
| Reports | A's local `reports/` | B's local `reports/` |

### Step 1 — Open two independent terminals

Run Terminal A from the original directory. Run Terminal B from the linked worktree. Check `pwd` and `git branch --show-current` in both. For host runs, activate each directory's own `.venv` as shown in Section 5.

### Step 2 — Start each environment with unique identity

The following Bash examples assume the Compose design and service names described in Section 7. The host ports are examples and must be free. The first terminal runs:

```bash
# Terminal A: original worktree
export APP_PORT=18080
docker compose -p qa-123 build app test-runner
docker compose -p qa-123 up -d --wait db app
docker compose -p qa-123 ps
```

The second terminal runs:

```bash
# Terminal B: linked worktree
export APP_PORT=28080
docker compose -p qa-456 build app test-runner
docker compose -p qa-456 up -d --wait db app
docker compose -p qa-456 ps
```

Run the repository-specific provisioning, migrations and seed procedure independently in each project. Verify both stacks before launching tests. Use `docker compose ls` to check project identities.

### Step 3 — Run both test suites

Choose **either host-based or container-based execution for each environment**. The two examples below are alternatives, not instructions to run two suites against the same stack.

**Host-based execution** (assuming the framework reads `API_BASE_URL`; substitute the actual endpoint setting and URL path):

```bash
# Terminal A: with A's .venv active
API_BASE_URL=http://127.0.0.1:18080 python -m pytest -m smoke
```

```bash
# Terminal B: with B's .venv active
API_BASE_URL=http://127.0.0.1:28080 python -m pytest -m smoke
```

If host tests also access the database directly, configure distinct database endpoints/ports and credentials. Do not expose a database unnecessarily. Use the actual framework configuration keys, not arbitrary shell variables that the framework ignores.

**Container-based execution** (same assumptions as Section 7):

```bash
# Terminal A
docker compose -p qa-123 run --rm --no-deps test-runner python -m pytest -m smoke
```

```bash
# Terminal B
docker compose -p qa-456 run --rm --no-deps test-runner python -m pytest -m smoke
```

Each runner must resolve its own services. If using pytest-xdist (`-n auto`), remember it parallelizes tests *within* one run, not isolation between runs. On a shared machine, cap worker counts or apply resource budgets so that two suites do not exhaust CPU, RAM, browser processes or database connections.

### Step 4 — Verify ownership before teardown

Check the selected project, application endpoint, database, test-data namespace and report paths. Capture useful run metadata: commit SHA, run identifier, environment identity, test command, dependency/image identity and status. Never include secret values in logs.

Each terminal stops only its own stack after its own tests have completed and artifacts have been saved:

```bash
# Terminal A
docker compose -p qa-123 down
```

```bash
# Terminal B
docker compose -p qa-456 down
```

### ⚠️ What must actually be isolated?

| Layer | Failure if shared incorrectly | Mitigation |
| --- | --- | --- |
| Source code | Wrong branch is tested | Independent checkout; correct build context and mounts |
| Installed dependencies | Imports or versions change during tests | Per-worktree venv or controlled image |
| Compose identity | One run starts/stops another's stack | Unique project/run identity passed through all lifecycle commands |
| Host ports | Address already in use, or wrong service | Distinct/free ports, or no publication for internal-only services |
| Networks | Requests reach the wrong stack | Project-local networks; review shared/external networks |
| DB/storage | Tests overwrite or delete another run's data | Exclusive database/schema/tenant and volume ownership |
| External APIs, queues, caches | Cross-run collisions or side effects | Scoped accounts, namespaces, isolated services, quotas |
| Browser state | Tests share session data | Independent contexts/profiles and output directories |
| Reports/logs | Files overwrite or get cleaned by another run | Worktree- and run-specific directories, worker subdirectories |
| Secrets | Wrong credentials or access to production | Approved scoped non-production credentials and validated target |
| Host resources | Contention produces misleading performance results | Resource budgets; dedicated performance environment when needed |

A different Compose project name does not override explicit `container_name`, globally fixed volume names, `external: true` resources, fixed published ports or absolute bind mounts. Check the fully resolved configuration before starting a concurrent stack. Some caches can be safely shared as read-only or versioned resources; never share mutable state without an explicit coordination design.

### Managed vs reuse infrastructure

| Mode | Ownership contract |
| --- | --- |
| Managed | The run provisions its own environment and tears down only its owned resources, including failure paths. |
| Reuse | The run connects to an explicitly selected, already provisioned environment and leaves its lifecycle to the owner. |

Reuse can accelerate local iteration. However, two runners reusing one mutable environment are not isolated merely because they run in different worktrees or containers. Use resource partitioning, separate tenants/databases, or serialize access with a lock covering the actual shared resource. A lock stored separately in each worktree cannot coordinate both worktrees; a host-local lock also cannot coordinate independent CI machines without shared coordination.

### Enterprise CI/CD implications

CI systems often use fresh checkouts rather than developer-style Git worktrees. They commonly provision environments per job/run, use immutable or versioned images, enforce required checks, and publish run-specific reports. Where ephemeral stacks are too costly, shared environments need controlled access, explicit test-data ownership and lifecycle rules.

A mature automation framework should offer a documented setup/run/cleanup entry point with configurable environment identity, test selection, ports, credentials and output locations. It should reject unsafe target configurations and accidental takeover of another run's infrastructure. Do not assume that setting `COMPOSE_PROJECT_NAME` externally is sufficient if a wrapper or Makefile overrides it.

---

<a id="9-finish-the-task-and-clean-up"></a>
## 🧹 9. Finish the task and clean up

### Step 1 — Verify the task is complete

In the linked worktree, check the current branch and uncommitted work. Ensure the intended commits were pushed and that the PR was merged if the branch is no longer needed.

```bash
git status
git branch -vv
git fetch origin
git log --oneline origin/hotfix/QA-456..HEAD
```

The last command checks unpushed commits against the fetched remote hotfix branch **if that ref still exists**. If the remote branch was deleted after merge, inspect the merged PR, the local commits and the last published revision instead. Do not treat a squash merge as proof that any later local edits were included.

### Step 2 — Stop only the resources owned by the worktree

Stop ongoing tests and browsers. Save reports or other files you need outside the worktree. If this worktree owns a Compose project, shut it down using that project's name and original configuration while still in the directory. Do not shut down reused infrastructure you do not own.

For the TestEcommerceAPI reuse example in Step 5, run `make down` **in the second worktree** when you finish inspecting its site. This removes its containers and MySQL volume. Its host reports and `wp-data/` remain in that directory until you remove the worktree.

```bash
# Only if qa-456 was provisioned for this worktree:
docker compose -p qa-456 down
```

If a host virtual environment is active, run `deactivate`. Close the IDE and terminals that are using the directory if needed, especially on Windows.

### Step 3 — Inspect local files, including ignored ones

```bash
git status --short
git status --short --ignored
```

⚠️ **Important:** even a clean worktree can contain ignored local files such as `.venv`, `.env` and reports. `git worktree remove` removes the directory, including ignored content. Save anything important before removal. Recreate disposable dependencies later; do not copy credentials into insecure archives. Nonignored untracked files and tracked modifications generally cause removal to refuse. Git cannot recover ignored files it never tracked.

### Step 4 — Remove the linked worktree

Run from the original directory, not from the one being removed:

```bash
cd ../ecommerce-tests
git worktree list
git worktree remove ../ecommerce-hotfix
git worktree list
```

The linked checkout is removed; its branch and committed history remain. Do not use manual directory deletion as the usual workflow. Avoid `git worktree remove --force` unless all affected data has been inspected and intentionally discarded.

### Step 5 — Clean up the branch separately

Once the hotfix PR is verified as merged and no other worktree needs the branch:

```bash
git branch -d hotfix/QA-456
```

After a squash merge, `-d` may refuse because the original commit IDs are not ancestors of the checked branch or upstream. Verify the merged PR and preservation of all local work before considering `git branch -D`. Delete the remote branch through the PR interface or the normal approved Git workflow if it is still needed for cleanup, then fetch stale refs:

```bash
git fetch origin --prune
```

This is separate from pruning stale worktree metadata.

---

<a id="10-troubleshooting"></a>
## 🚨 10. Troubleshooting

### A. Git says the branch is already checked out

```bash
git worktree list
```

Find and enter the directory where that branch is already checked out. If you only need inspection, use a detached worktree at the desired revision. If developing a separate change, create a separate branch. Avoid forcing the same branch into multiple worktrees.

### B. Tests import the original repository instead of the new one

Symptoms: source edits in the new worktree have no effect, unexpected test behavior, or imports resolve to the original checkout.

```bash
pwd
python -c "import sys; print(sys.executable); print(sys.path)"
python -m pip --version
# Replace with the actual installed package name:
python -m pip show ecommerceapi
```

Inspect `PYTHONPATH`, IDE interpreter settings and editable-install location. Use the new worktree's own interpreter and reinstall from the correct checkout using the documented dependency procedure. Remove unintended path overrides in your environment; do not change another worktree's environment.

### C. The `.env` or `.venv` is missing

This is expected for untracked files. Create a fresh environment and obtain approved configuration from the template/secret store. Check ignore rules with `git check-ignore -v`. Do not solve this by committing credentials or copying virtual environments.

### D. Docker reports a port conflict or a test hits the wrong stack

```bash
docker compose ls
docker ps
docker compose -p qa-456 ps
docker compose -p qa-456 config --quiet
docker compose -p qa-456 port app 8080
```

Check project names, actual port mappings, service URLs, network membership and database targets. Inspect resolved configuration locally if necessary (it may contain secrets). Change the conflicting port/configuration through the supported interface; do not stop another developer's containers to free it without coordination.

### E. Tests in Docker still run old code

Check the build context, Dockerfile, image tag and any bind mounts. Rebuild the relevant service after modifying copied source, and recreate long-running services if necessary. A new one-off runner uses the rebuilt image, but an existing long-running container does not automatically change to that image. Check the commit/run metadata and ensure output was written to the intended worktree.

### F. Git refuses to remove the worktree

Inspect tracked modifications and untracked files. Commit/push wanted work or preserve it elsewhere. Ensure no tests, IDE processes or containers still use the directory. Review ignored files too before deletion. Do not automatically add `--force`.

### G. A worktree was deleted manually or moved

If it was deleted and you have verified it will not be recovered, inspect stale metadata before pruning:

```bash
git worktree list
git worktree prune --dry-run --verbose
# Only when the preview identifies obsolete entries:
git worktree prune
```

Pruning removes stale administrative references, not normal local branches. For a worktree on a temporarily disconnected disk, do not prune it; consider `git worktree lock` before disconnecting. For intentional relocation, prefer `git worktree move` where supported. If moved outside Git, consult `git worktree repair` to reconnect paths rather than editing `.git` by hand. Recreate path-dependent virtual environments after relocation.

---

<a id="11-command-reference-and-daily-checklist"></a>
## 📋 11. Command reference and daily checklist

| Git command | When to use |
| --- | --- |
| `git worktree list` | See all checked-out directories and branches. |
| `git worktree list --porcelain` | Machine-readable worktree information for scripts. |
| `git worktree add --no-track -b hotfix/QA-456 ../ecommerce-hotfix origin/main` | New independent branch from fetched main. |
| `git worktree add ../ecommerce-review feature/QA-789` | Check out an existing unused local branch. |
| `git worktree add --detach ../ecommerce-baseline origin/main` | Compare/test a revision without checking out its branch. |
| `git -C ../ecommerce-hotfix status` | Check another worktree without changing the current directory. |
| `git worktree remove ../ecommerce-hotfix` | Remove a finished linked checkout after saving files. |
| `git worktree prune --dry-run --verbose` | Preview stale metadata cleanup. |
| `git worktree prune` | Clean obsolete metadata after inspection. |
| `git worktree move` / `git worktree repair` | Relocate or repair links when necessary; see Git help. |

### ✅ Before concurrent test execution

- [ ] Correct branch and commit in each worktree.
- [ ] Independent interpreter/dependencies or correctly built runner image.
- [ ] Required local configuration obtained safely; no secrets tracked.
- [ ] Explicit environment identity and ownership mode (managed/reuse).
- [ ] Correct application endpoint and database target; no production target.
- [ ] Separate ports, networks and writable storage when using local stacks.
- [ ] Isolated test data, accounts, browser state, logs and reports.
- [ ] Provisioning and readiness checks passed.
- [ ] Sufficient CPU, RAM and service capacity for both runs.
- [ ] Cleanup removes only resources owned by this execution.

### 🧠 Key takeaway

```text
Git worktree       = source-code checkout isolation
Python .venv       = Python dependency isolation
Docker runner      = controlled container runtime
Test environment   = application, data and infrastructure isolation
```

These are complementary layers. For host-based development, maintain an independent virtual environment per worktree. For reproducible container-based testing, build/run from the correct worktree and isolate the infrastructure explicitly. Do not rely on Git, a virtual environment or a container alone to make concurrent integration tests safe.

### 📖 Related documentation and official references

- [Git Workflow Handbook](../ci/README_GIT_WORKFLOW_HANDBOOK.md)
- [Docker infrastructure](../ci/README_DOCKER_INFRASTRUCTURE.md)
- [QA developer onboarding](../getting-started/README_QA_DEVELOPER_ONBOARDING.md)
- [Test Execution Guide](../getting-started/README_TEST_EXECUTION_GUIDE.md)
- [Python packaging and project configuration](README_PYPROJECT.md)
- [Environment configuration](../framework/README_ENVIRONMENT_CONFIG_GUIDE.md)
- [Git worktree reference](https://git-scm.com/docs/git-worktree)
- [Python virtual environments](https://docs.python.org/3/library/venv.html)
- [pip local and editable installations](https://pip.pypa.io/en/stable/topics/local-project-installs/)
- [Docker Compose project names](https://docs.docker.com/compose/how-tos/project-name/)
- [Docker Compose networking](https://docs.docker.com/compose/how-tos/networking/)
- [Docker Compose volumes](https://docs.docker.com/reference/compose-file/volumes/)
- [Docker Compose build](https://docs.docker.com/reference/cli/docker/compose/build/)
