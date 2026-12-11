# Engineering Guidelines — QA Automation Framework

## 1. Engineering principles

- Follow established enterprise engineering and SDET practices.
- Prioritize maintainability, reliability, scalability and simplicity.
- Respect the existing framework architecture and separation of responsibilities.
- Reuse existing components before introducing new ones.
- Avoid unnecessary abstractions, duplicated logic and unrelated refactoring.
- Investigate root causes rather than applying temporary workarounds.

## 2. Technology and development standards

- Use Python, pytest and Playwright for Python.
- Follow the existing project structure, naming conventions and coding standards.
- Reuse existing API clients, fixtures, builders, factories, provisioners and validators.
- Keep REST, GraphQL, UI and shared framework responsibilities clearly separated.
- Follow the configuration and dependency management defined in `pyproject.toml`.
- Respect the existing Black, Flake8 and pre-commit configuration.

## 3. Entity ownership and architecture

- Use `entity_metadata.py` as the authoritative registry for business entities, logical teams, criticality and PR dependencies.
- Keep business domains independent wherever possible.
- Do not introduce duplicate entity or ownership mappings.
- Regenerate CODEOWNERS from its authoritative metadata instead of editing the generated file manually.
- Preserve dynamic entity discovery and CI matrix generation.

## 4. Test development

- Write deterministic, independent and maintainable tests.
- Follow the existing pytest marker strategy.
- Include positive, negative and boundary scenarios where appropriate.
- Avoid hardcoded test data when existing builders and factories can provide it.
- Register dynamically created resources for cleanup.
- Never rely on test execution order.
- Preserve compatibility with parallel pytest execution.
- Avoid arbitrary sleeps and unnecessary retries that hide underlying problems.

## 5. Environment and infrastructure

- Respect the existing `API_ENV` configuration contract.
- Preserve separation between WAMP, host-based Docker, containerized Docker and GitHub Actions environments.
- Maintain independent virtual environments per worktree.
- Preserve infrastructure isolation for concurrent test execution.
- Respect managed and reuse Docker lifecycle modes.
- Never remove or modify infrastructure belonging to another execution environment.
- Do not expose credentials or sensitive configuration.

## 6. CI/CD and quality gates

- Preserve the existing `PR Quality Gate` check name and branch-protection contract.
- Maintain conservative PR change-impact selection.
- Preserve mandatory shared validation.
- Never allow uncertain change impact to silently reduce test coverage.
- Distinguish intentionally unselected jobs from unexpectedly skipped, failed or cancelled jobs.
- Keep manual, PR, post-merge and scheduled execution responsibilities separate.
- Do not weaken quality gates to make a failing pipeline pass.

## 7. Reporting and observability

- Reuse existing Allure, JUnit and structured logging mechanisms.
- Keep entity, owning team, criticality and test suite metadata distinct.
- Preserve Allure history and operational reporting trends.
- Keep PR and manual execution reports separate from published operational history.
- Report test execution and cleanup outcomes accurately.
- Clearly identify incomplete executions and missing results.

## 8. Validation strategy

- Run focused tests relevant to the implemented changes.
- Apply risk-based validation proportional to the scope of the task.
- Run broader regression suites when changes justify them.
- Do not repeat expensive validation without a technical reason.
- Never claim that unexecuted tests passed.
- Distinguish existing baseline failures from newly introduced regressions.
- Report outstanding validation and known limitations.

## 9. Documentation

- Update affected documentation when functionality changes.
- Use plain English suitable for both junior and experienced engineers.
- Include practical examples, tables and Mermaid diagrams where useful.
- Preserve existing documentation that remains accurate.
- Maintain one authoritative reference for each architectural or operational topic.
- Avoid unnecessary duplication and unrelated documentation rewrites.

## 10. Git and change management

- Respect the current branch and worktree.
- Preserve existing user changes.
- Keep changes focused on the requested task.
- Do not create additional branches or worktrees unless requested or necessary and agreed upon.
- Do not commit, push or merge automatically unless explicitly requested.
- Do not bypass pre-commit hooks, branch protection or mandatory quality checks.

## Source-code documentation and knowledge preservation

- Treat documentation, docstrings and meaningful comments as part of the implementation, not as optional additions.
- When refactoring, preserve useful explanations, examples, design decisions and implementation rationale. Update them to reflect the new behavior rather than removing them.
- Provide meaningful module, class, public method and fixture docstrings explaining purpose, responsibilities, parameters, return values, exceptions, lifecycle and usage where applicable.
- Explain non-obvious implementation decisions, particularly around authentication, retries, concurrency, resource ownership, cleanup, configuration and security.
- Use inline comments to explain why something is implemented in a particular way, not merely what the Python statement does.
- Write documentation that allows a junior engineer unfamiliar with the framework to understand, use, debug and extend it independently.
- Maintain practical, accurate examples, including normal usage, negative scenarios, debugging and configuration changes.
- When moving documentation to its authoritative location, preserve discoverability through clear references and working links.
- Do not interpret avoiding duplication or keeping responses concise as permission to remove valuable technical documentation.
- Avoid excessive comments, decorative boilerplate and explanations of trivial code. Prioritize educational value, accuracy and maintainability.
- Clearly distinguish currently implemented functionality, transitional compatibility and planned functionality.
- During review, compare affected source and guides with their previous Git versions. Verify examples against the actual fixture signatures, return types and configuration defaults, and use placeholders for credentials.
