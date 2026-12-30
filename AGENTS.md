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
- Follow established naming conventions and coding standards. Apply the repository organization rules below when choosing file locations.
- Reuse existing API clients, fixtures, builders, factories, provisioners and validators.
- Keep REST, GraphQL, UI and shared framework responsibilities clearly separated.
- Follow the configuration and dependency management defined in `pyproject.toml`.
- Respect the existing Black, Flake8 and pre-commit configuration.

## 3. Repository structure and file organization

- Treat repository organization and discoverability as part of software quality and maintainability.
- Before creating or moving a file, inspect the current structure and identify its responsibility, architectural layer, ownership and intended consumers.
- Place files in directories representing their actual responsibilities. Reuse an appropriate existing subdirectory instead of defaulting to the parent directory.
- Avoid accumulating unrelated modules, scripts or tests in flat directories. Do not treat an existing poorly organized directory as justification for adding more unrelated files.
- Introduce meaningful subdirectories when files represent a distinct component or responsibility. Avoid arbitrary nesting, empty directories, or subdivisions without a clear architectural purpose.
- Keep reusable framework logic, operational tooling, CI/CD orchestration and test implementations separate.
- Maintain clear separation between DEV, QA, DevOps and shared infrastructure responsibilities.
- Use `docs/project-structure/README_project_navigation.md` as the authoritative reference for repository organization. Check it against the actual tree and update it when responsibilities or paths change.
- If the appropriate location is ambiguous or a change introduces a new architectural boundary, explain the proposed placement and obtain agreement before significant restructuring.
- Do not perform unrelated structural refactoring without the user's approval.

### Responsibility boundaries

| Location | Responsibility |
| --- | --- |
| `EcommerceAPI/src/` | Reusable QA framework implementation |
| `EcommerceAPI/plugins/` | Pytest plugins and framework integration |
| `tests/` | Test implementations and test-specific resources |
| `scripts/` | Project operational tooling reusable locally and/or in CI |
| `.github/scripts/` | GitHub-specific CI/CD automation |
| `.github/actions/` | Reusable GitHub composite actions |
| `.github/workflows/` | GitHub Actions pipeline orchestration |
| `docker/` | DEV, QA, DevOps and shared container infrastructure |
| `docs/` | Architecture, onboarding, development and operational documentation |

- Organize operational scripts by responsibility, such as reporting, Staging, infrastructure, data provisioning and analysis. Organize CI-specific scripts by responsibilities such as CI validation, release management and registry operations when justified by the existing implementation.
- Keep shared implementation logic reusable rather than duplicating it in local and CI entry points.
- When moving files, identify all affected imports, package boundaries, CLI commands, scripts, Makefile targets, CI/CD workflows and composite actions, Docker configuration, pytest selectors, CODEOWNERS rules, documentation links and other path-based consumers.
- Preserve intentional compatibility entry points and wrappers until their consumers are migrated or their removal is explicitly approved. Do not change execution behavior solely to make a directory restructure easier.

## 4. Entity ownership and architecture

- Use `entity_metadata.py` as the authoritative registry for business entities, logical teams, criticality and PR dependencies.
- Keep business domains independent wherever possible.
- Do not introduce duplicate entity or ownership mappings.
- Regenerate CODEOWNERS from its authoritative metadata instead of editing the generated file manually.
- Preserve dynamic entity discovery and CI matrix generation.

## 5. Test development

- Write deterministic, independent and maintainable tests.
- Follow the existing pytest marker strategy.
- Include positive, negative and boundary scenarios where appropriate.
- Avoid hardcoded test data when existing builders and factories can provide it.
- Register dynamically created resources for cleanup.
- Never rely on test execution order.
- Preserve compatibility with parallel pytest execution.
- Avoid arbitrary sleeps and unnecessary retries that hide underlying problems.

### Test organization and discoverability

- Organize tests by business domain, testing layer and the component or responsibility being validated.
- Place entity-specific tests within their respective business domain directories. Keep shared and cross-domain tests separate from entity-specific tests.
- Place unit tests in meaningful subdirectories corresponding to the components or responsibilities they validate, such as clients, transports, CI, infrastructure, Staging and reporting.
- Reuse an existing appropriate test subdirectory before creating a new one. Do not place new test modules in a parent directory simply because unrelated tests already exist there.
- Keep unit, integration, contract, security, performance, preflight and UI testing responsibilities distinct while preserving the existing marker strategy and discovery architecture.
- Ensure a developer can intuitively identify where to find and add tests for a particular component.
- When moving tests, preserve pytest discovery, fixture scope and availability, markers, parameterization, CI selection and reporting behavior. Account for intentional changes to path-based test identifiers and any effect on Allure history.
- For structural test refactoring, compare baseline and post-change test collection using the relevant existing selection commands, accounting for expected path changes.

## 6. Environment and infrastructure

- Respect the existing `API_ENV` configuration contract.
- Preserve separation between WAMP, host-based Docker, containerized Docker and GitHub Actions environments.
- Maintain independent virtual environments per worktree.
- Preserve infrastructure isolation for concurrent test execution.
- Respect managed and reuse Docker lifecycle modes.
- Never remove or modify infrastructure belonging to another execution environment.
- Do not expose credentials or sensitive configuration.

## 7. CI/CD and quality gates

- Preserve the existing `PR Quality Gate` check name and branch-protection contract.
- Maintain conservative PR change-impact selection.
- Preserve mandatory shared validation.
- Never allow uncertain change impact to silently reduce test coverage.
- Distinguish intentionally unselected jobs from unexpectedly skipped, failed or cancelled jobs.
- Keep manual, PR, post-merge and scheduled execution responsibilities separate.
- Do not weaken quality gates to make a failing pipeline pass.

## 8. Reporting and observability

- Reuse existing Allure, JUnit and structured logging mechanisms.
- Keep entity, owning team, criticality and test suite metadata distinct.
- Preserve Allure history and operational reporting trends.
- Keep PR and manual execution reports separate from published operational history.
- Report test execution and cleanup outcomes accurately.
- Clearly identify incomplete executions and missing results.

## 9. Validation strategy

- Run focused tests relevant to the implemented changes.
- Apply risk-based validation proportional to the scope of the task.
- Run broader regression suites when changes justify them.
- Do not repeat expensive validation without a technical reason.
- Never claim that unexecuted tests passed.
- Distinguish existing baseline failures from newly introduced regressions.
- Report outstanding validation and known limitations.
- For repository restructuring, validate affected references and entry points, compare relevant test collection before and after the move, and verify that CI change-impact analysis and quality-gate selection remain correct.
- Do not execute deployments or other unrelated expensive or state-changing procedures solely to validate a structural or documentation change.

## 10. Documentation standards

- Treat documentation as an integral part of implementation and developer onboarding.
- Write clear, professional, plain English suitable for both junior and experienced engineers.
- Explain unfamiliar technical concepts before introducing complex implementation details.
- Explain what a component does, why it exists, how it works, when to use it and how to extend it where relevant.
- Update affected documentation when functionality, architecture, configuration, commands or repository structure changes.
- Preserve existing documentation that remains accurate. Maintain one authoritative reference for each architectural or operational topic.
- Avoid unnecessary duplication and unrelated documentation rewrites.

### Documentation structure and presentation

- Use clear headings, meaningful subheadings, and a linked table of contents for long technical guides.
- Use numbered, step-by-step procedures for setup, execution, deployment, troubleshooting and other operational tasks.
- Include prerequisites, working commands, expected results and common failure scenarios where applicable. Identify the supported shell and execution environment; include Git Bash-compatible commands for Windows workflows where appropriate.
- Use directory trees when documenting project structure, component organization or file placement.
- Use the following presentation formats whenever the corresponding content warrants them. Do not replace a clearer table or diagram with a long wall of text.

| Format | Required for relevant content |
| --- | --- |
| Markdown table | Comparisons, configuration parameters and environment variables, command references, component responsibilities, test execution scenarios, CI/CD jobs and quality gates |
| Mermaid flowchart | Non-trivial pipelines, quality gates, decision processes, test selection and execution flows |
| Mermaid sequence diagram | Interactions between components, API and authentication lifecycles, and fixture or resource lifecycles where sequence matters |
| Architecture diagram | Non-trivial component relationships, infrastructure, deployment topology and dependencies |
| Directory tree | Repository navigation and file organization |
| Numbered steps and code blocks | Practical procedures and executable commands |

- Use GitHub-compatible Mermaid syntax for diagrams in Markdown documentation. Label relationships, decisions and relevant environment boundaries accurately.
- Do not add decorative diagrams or repetitive tables. A simple README does not need every presentation format.
- Before completing a substantial guide, check that a newcomer can follow the explanation without needing prior project knowledge. Add the relevant visual or structured explanation if the text alone is difficult to follow.

### Documentation accuracy and maintenance

- Verify that examples and diagrams match the actual implementation, supported commands, current architecture, configuration defaults and expected results.
- Clearly distinguish currently implemented functionality, transitional compatibility and planned functionality.
- Preserve valuable explanations, practical examples and design rationale.
- Maintain working links between related documents and update references after moving or renaming files.
- Use the project navigation guide to document significant structural changes and where developers should place new components.
- If affected documentation does not require updating, explain why in the completion summary when this is not obvious.

## 11. Source-code documentation and knowledge preservation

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

## 12. Git and change management

- Respect the current branch and worktree.
- Preserve existing user changes.
- Keep changes focused on the requested task.
- Do not create additional branches or worktrees unless requested or necessary and agreed upon.
- Do not commit, push or merge automatically unless explicitly requested.
- Do not bypass pre-commit hooks, branch protection or mandatory quality checks.

## 13. Definition of Done

Before reporting a task as complete, review the following checklist. Apply items relevant to the scope of the task; explain any outstanding or unverified requirement rather than claiming completion without evidence.

- [ ] New or moved files are located in the appropriate directories.
- [ ] Module and directory responsibilities remain clear.
- [ ] Existing components have been reused where appropriate, without unnecessary duplication or nesting.
- [ ] Tests are organized according to their responsibilities, and discovery and selection remain correct.
- [ ] Relevant tests and quality checks have been executed according to the risk-based validation strategy.
- [ ] Non-obvious implementation decisions are explained in meaningful docstrings or comments.
- [ ] Affected documentation, navigation guides, commands and links have been updated and checked.
- [ ] Non-trivial workflows and architecture have appropriate diagrams, tables or practical examples that help newcomers understand them.
- [ ] Existing CI/CD, infrastructure isolation, compatibility entry points and reporting behavior have been preserved unless an approved change explicitly requires otherwise.
- [ ] Outstanding validation, baseline failures, known limitations and significant decisions made during implementation are clearly reported.

Do not consider a task complete solely because its tests pass. Maintainability, organization, documentation accuracy and applicable compatibility requirements are also acceptance criteria.
