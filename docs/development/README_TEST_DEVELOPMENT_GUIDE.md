# 🧪 Test Development Guide — TestEcommerceAPI

**How to write API tests in this framework — what to use, where to use it, and why.**

This guide explains how to build API tests using the framework's existing layers: fixtures, Builders, Factories, Provisioners, Helpers, `HttpResponse` and Validators. It focuses on **test development**, not on the internal implementation of the HTTP client.

**Audience:** QA engineers, developers adding API tests, and contributors who need to understand the framework's testing patterns.

> **Prerequisite:** Be familiar with the repository structure and local setup. If you are new to the project, start with `README_QA_DEVELOPER_ONBOARDING.md`.

### Related guides

- **Environment configuration:** `docs/framework/README_ENVIRONMENT_CONFIG_GUIDE.md`
- **Playwright / UI testing:** `docs/development/README_UI_TESTING_GUIDE.md`
- **HTTP client internals:** `README_API_CLIENT.md`

---

## 📋 Contents

1. Quick Start — the test interfaces
2. Core Philosophy
3. Architecture & Layer Responsibilities
4. Writing Tests (including [asynchronous API tests](#48-writing-asynchronous-api-tests))
5. Which Interface to Use for Each HTTP Method
6. Inspecting HTTP diagnostics
7. Core Rules
8. Fixtures — Test Data Lifecycle
9. Validators
10. Helpers
11. Test Structure & Organization
12. Marker Strategy
13. CI Strategy
14. Shared Test Suites (Framework-Level Tests)
15. Cleanup, Observability, Retry & Timeout
16. What NOT to Do
17. Golden Rules

---

## 1. 🚀 Quick Start — The 3 Test Levels

There are **three ways to interact with the API from a test**. Start with the simplest one that gives you what the test needs.

The levels are not "junior", "senior", "simple", or "advanced" versions of testing. They describe **how much of the framework you need to expose to the test**.

---
⚠️ **Note**: The test owns the HTTP status of the operation it is testing. The Validator owns the response/error body

---

### 🔹Level 1 — Happy path / valid test data

**Use this for most normal tests.**

When a test needs a valid customer, product, coupon, etc. as a **precondition**, use the corresponding domain fixture:

```python
def test_get_customer_by_id(customer_helper, create_valid_customer):

    # ARRANGE
    # Create valid test data.
    # The fixture builds the payload, provisions the customer through the
    # Provisioner → Helper/API path, validates the expected 201 response
    # and response body, and registers cleanup.
    customer = create_valid_customer()

    # ACT
    # Perform the GET operation that this test is actually testing.
    customer_data = customer_helper.get_customer_by_id(customer["id"])

    # ASSERT
    # Assert the behaviour/data that matters to this test.
    assert customer_data["id"] == customer["id"]
    assert customer_data["email"] == customer["email"]
```

The important point is that the fixture does **more than create data**. It
connects test-data preparation with real system provisioning and owns the
pytest lifecycle for the resource.

Its current internal flow is:

```text
create_valid_customer()
        │
        ▼
CustomerBuilder
        │
        ▼
CustomerFactory
        │
        ▼
prepared in-memory data
        │
        ▼
CustomerProvisioner
        │
        ▼
CustomersHelper / CustomersApi
        │
        ▼
   WooCommerce
        │
        ▼
  HttpResponse
        │
        ├── validate expected HTTP status (for example 201)
        │
        ▼
   response.json
        │
        ▼
 Pydantic / domain validation
        │
        ▼
 ownership registration
        │
        ▼
 clean validated dict
        │
        ▼
       Test
```

The Factory and Builder prepare data without network calls. The Provisioner
takes that prepared data across the system boundary. The Helper/API performs
the domain operation. The fixture validates the setup contract, registers
ownership, and exposes only the clean data to the consuming test.

So when the test receives:

```python
customer = create_valid_customer()
```

it can trust the fixture contract:

- the creation request succeeded;
- the expected HTTP status was received;
- the response body was validated;
- the data is valid;
- cleanup has been registered;
- the test receives a `dict`, **not** an `HttpResponse`.

**Level 1 is therefore the normal starting point for valid setup data.**

---

### 🔹 Level 2 — You need the HTTP response

Use **Helper response mode** when the test needs to inspect the actual HTTP response of the operation being tested.

**⚠️ Status-code rule:** the test that owns the API operation validates its expected HTTP status code. Validators validate the response body/data contract; they do not normally own the HTTP status assertion.

The main exception is the `create_valid_<entity>()` fixture: it validates the `POST` status used to create valid setup data because that POST belongs to the fixture's setup contract.

```python
response = customer_helper.get_customer_by_id(
    customer["id"],
    return_http_response=True,
)

assert response.status_code == 200

customer_data = response.json
assert customer_data["id"] == customer["id"]
```

With:

```python
return_http_response=True
```

the Helper returns the framework's `HttpResponse` object:

```text
HttpResponse
├── status_code
├── headers
├── elapsed
├── text
└── json   ← response body
```

**It does not make another HTTP request.**

The response body is already part of the `HttpResponse`:

```python
response.json
```

So the two Helper modes mean:

```text
return_http_response=False  (default)
        │
        ▼
   parsed response body
        │
        ▼
       dict


return_http_response=True
        │
        ▼
    HttpResponse
    ├── status_code
    ├── headers
    ├── elapsed
    ├── text
    └── json  ← body
```

Use `True` when the test needs things such as:

- HTTP status code;
- response headers;
- elapsed/request timing;
- response text;
- an error payload;
- transport metadata;
- a response Validator that expects an `HttpResponse`.

A positive test can therefore use Level 2. **"Positive" does not automatically mean Level 1.**

For example, this is a positive GET test:

```python
def test_get_customer_by_id(customer_helper, create_valid_customer):

    # ARRANGE
    customer = create_valid_customer()

    # ACT
    # We need the HTTP response because this test verifies the GET response.
    response = customer_helper.get_customer_by_id(
        customer["id"],
        return_http_response=True,
    )

    # ASSERT — transport
    assert response.status_code == 200, (
        f"Expected 200, got {response.status_code}. "
        f"Elapsed {response.elapsed:.3f}s"
    )

    # ASSERT — response body
    customer_model = assert_valid_customer_response(response.json)

    # Business/identity assertion.
    assert_customer_identity(
        customer_model,
        customer["id"],
        customer["email"],
    )
```

Here the creation of the customer is setup, so the fixture handles it. The **GET is the operation under test**, so the test receives its `HttpResponse`.

---

### Level 2 also covers negative tests

A negative test normally needs the HTTP response because the expected error status and error payload are part of what the test verifies.

```python
def test_get_customer_by_id_not_found(customer_helper):

    # ARRANGE
    # Deliberately use an ID that should not exist.
    non_existing_id = 999999

    # ACT
    # Response mode is required because the expected 404 is part of the test.
    response = customer_helper.get_customer_by_id(
        non_existing_id,
        return_http_response=True,
    )

    # ASSERT
    assert response.status_code == 404

    # The error body is already inside the HttpResponse.
    error = response.json

    # Reusable Validator checks the error contract.
    assert_customer_not_found_error(error)
```

The principle is:

> **If the test needs to inspect the HTTP response of the operation under test, use `return_http_response=True`.**

---

### 🔹 Level 3 — Direct API diagnostics

A direct fixture such as `product_api_raw` exposes the configured `APIClient`. Its verb methods skip product provisioning and return `HttpResponse`. Inspect the status and parsed data in memory. Record only the route path, status, duration and correlation ID when sharing evidence.

```python
response = api_client.request("GET", "customers", params={"per_page": 1})
assert response.status_code == 200
assert isinstance(response.json, list)
```

See the [buffered response guide](README_API_CLIENT.md#inspecting-buffered-responses).

### Quick decision table

| What do you need? | Use |
|---|---|
| A valid resource for test setup | **Level 1 — fixture** |
| Clean validated API data | **Level 1 — Helper default return** |
| Status code of the operation under test | **Level 2 — `return_http_response=True`** |
| Headers / elapsed time / response text | **Level 2 — `return_http_response=True`** |
| Error response | **Level 2 — `return_http_response=True`** |

**Start at Level 1. Move to Level 2 when the test needs the response itself. Use Level 3 only for low-level debugging.**

---

## 2. 🧠 Core Philosophy

Tests should be:

- ✅ Readable and focused on the behaviour being verified
- ✅ Stable in CI
- ✅ Responsible for the test data they create, while delegating data preparation and provisioning to the framework
- ✅ Focused on business behaviour rather than framework internals
- ✅ Built from the framework's existing fixtures, Builders, Factories, Provisioners, Helpers, and Validators

Tests should **not**:

- ❌ Orchestrate complex workflows that belong in Helpers
- ❌ Reimplement reusable response validation
- ❌ Call low-level transport code directly during normal test execution
- ❌ Query unrelated or shared test data when the test can create its own data

And the framework layers have clear responsibilities:

- ✅ Factories generate valid default test data in memory
- ✅ Builders customize creation data for a specific scenario
- ✅ State Builders prepare partial state changes for existing resources
- ✅ Provisioners create real system state from already-prepared creation data
- ✅ State Provisioners apply already-prepared state to existing resources
- ✅ Fixtures provide the pytest lifecycle, validate setup, register ownership, and return clean data
- ❌ `HttpxSyncTransport` / `APIClient` / API layers do not perform business validation
- ✅ `HttpResponse` provides the normalized HTTP response to the layers that need it
- ✅ Validators validate response/data contracts; they do not fetch data or own HTTP status assertions
- ✅ Helpers orchestrate API/domain workflows; they do not generate test data or assert
- ✅ Tests verify the behaviour and business outcome

### 🎯 Generic test data vs scenario-specific data

Not every value used by a test belongs in a Factory or Builder.

Use the test-data layer when the value represents **reusable resource data**:

- common valid defaults;
- reusable creation fields;
- reusable partial state for an existing resource;
- data that would otherwise be generated repeatedly across many tests.

Keep values in the **test** when they exist only to express that test's scenario:

- pagination-specific identifiers such as a `test_run_id`;
- intentionally invalid values;
- boundary values;
- IDs that deliberately must not exist;
- one-off business inputs used only to exercise a particular behaviour.

For example, a pagination test may create a controlled set with a test-local identifier:

```python
test_run_id = generate_random_string()

customer = create_valid_customer(
    email=f"test_{test_run_id}_{index}@example.com"
)
```

The important distinction is:

```text
Reusable resource data
    → Factory / Builder

Scenario-specific input
    → Test

Existing-resource prerequisite state
    → State Builder / State Provisioner
```

Do not move every random string, payload, or test-specific value into the Factory just to make the test look "cleaner". The goal is **clear ownership of responsibility**, not maximum abstraction.

---

## 2.5 🚨 Environment Gate (Session-Level Safety Check — Separate from Preflight)

The framework includes a **session-scoped environment validation gate**
implemented in the shared `api_client` fixture. This is separate from the
`preflight` test suite: **Preflight does not call live APIs**, while this gate
performs the live API/authentication check required before environment-dependent tests.

This gate runs on first use of the session fixture in each worker and checks:

- API is reachable
- Authentication is valid
- The target environment is correctly configured

If validation fails, the test session is **terminated immediately** using `pytest.exit()`.

#### ⚠️ Important

- This is **NOT a test failure**
- This is an **infrastructure failure**
- No tests are executed after this point

#### 💡 Why this exists

Without this gate:

- All tests would fail with the same error (e.g. 401)
- Test output becomes noisy and misleading
- Debugging becomes harder
- e.g. missing credentials → tests keep running → pagination loops → massive output

#### 👉 Example output

```text
WooCommerce REST readiness failed (system_status HTTP 401)
```

#### Design principle

- Fail fast
- Fail once
- Fail clearly

**💡 Note:**

Pagination is additionally protected at runtime to prevent incomplete datasets.
See the framework architecture documentation for *Failure Handling & Data Integrity Layers*.

---

## 3. 🧱 Architecture & Layer Responsibilities

```text
Test
  │
  ▼
Fixture
  │
  ├── Builder → Factory → prepared data
  │
  └── Provisioner → Helper → API → HttpResponse
                                      │
                                      ▼
                                  WooCommerce
```

| Layer | Responsibility |
|---|---|
| `Factory` | Generates the minimum valid default creation data in memory; no network, DB, pytest, or cleanup |
| `Builder` | Adds scenario-specific creation fields to the Factory defaults; no network, DB, pytest, or cleanup |
| `State Builder` | Prepares partial state changes for an existing resource; no network, DB, pytest, or cleanup |
| `Provisioner` | Takes already-prepared creation data and creates real system state through the domain Helper/API |
| `State Provisioner` | Applies already-prepared state to an existing resource through the domain Helper/API |
| `HttpxSyncTransport` | Prepares requests, owns its pool and timeouts, and executes eligible retries |
| `APIClient` | Builds REST contexts, supplies the identity and retry policy, logs the result and returns `HttpResponse` |
| `HttpResponse` | Parsed and normalized HTTP response object, including response metadata and body |
| API layer | Endpoint mapping — thin, no business logic |
| Helper | Calls the API layer and orchestrates workflows; does not generate test data or assert |
| Validator | Validates response/data structure, business rules, and DB consistency; does not own HTTP status assertions |
| Fixture | Connects Builder/Factory to Provisioner, validates setup, registers ownership, and returns clean validated data |
| Test | Arranges data, performs the operation under test, and asserts behaviour |

### Test-data preparation vs system provisioning

These responsibilities are intentionally separate:

```text
Need a new valid resource
    ↓
Factory
    ↓
Builder (when creation customization is needed)
    ↓
creation data

Need an existing resource in a specific state
    ↓
State Builder
    ↓
partial state/change data

Need creation data to exist in WooCommerce
    ↓
Provisioner
    ↓
Helper / API
    ↓
WooCommerce

Need prepared state applied to an existing resource
    ↓
State Provisioner
    ↓
Helper / API
    ↓
WooCommerce
```

The Factory and Builder never call the API. The Provisioner never generates
random data. The Helper no longer acts as a test-data factory.

For Customer specifically, the default creation payload is intentionally minimal:

```python
CustomerBuilder().build()
```

produces only:

```python
{
    "email": "...",
    "password": "...",
}
```

Optional fields such as `username`, `first_name`, `last_name`, `billing`, and
`shipping` are added through `CustomerBuilder` only when the scenario requires
them. This keeps prerequisite data minimal and makes scenario dependencies
visible in the test.

The standard valid-creation setup path is therefore:

```text
Fixture
  ↓
Builder
  ↓
Factory
  ↓
Provisioner
  ↓
Helper / API
  ↓
HttpResponse
  ↓
fixture validates setup
  ↓
ownership registration
  ↓
clean dict
  ↓
Test
```

### Current domain implementations

The test-data architecture is currently applied differently across the implemented
domains. This is intentional: the framework does **not** require every entity to
have the same set of test-data components.

```text
Customer → Factory + Builder + State Builder
         → Provisioner + State Provisioner

Product  → Factory + Builder
         → Provisioner

Coupon   → Factory + Builder + State Builder
         → Provisioner + State Provisioner
```

The difference reflects the scenarios each domain currently needs:

- **Customer** has creation and existing-resource state preparation.
- **Product** has creation customization and provisioning, but does not currently
  require a separate State Builder / State Provisioner path.
- **Coupon** has creation customization and existing-resource state preparation.

Therefore, when adding a new domain, do not copy the Customer architecture
mechanically. First identify whether the tests actually need creation
customization, prerequisite state changes, or both.

For an existing resource that must be placed into a specific state before the
operation under test:

```text
Test / Fixture
  ↓
State Builder
  ↓
partial state
  ↓
State Provisioner
  ↓
Helper / API
  ↓
existing resource updated
  ↓
operation under test
```

The state-preparation path must remain separate from the operation under test.
If the test is specifically testing a PUT/update operation, that PUT should
remain visible in the test rather than being hidden inside the state provisioner.

*(Full internals of `HttpxSyncTransport` / `APIClient` / `HttpResponse` live in `README_API_CLIENT.md`.)*

### How a normal test uses the layers

```text
ARRANGE
   │
   └── Fixture
          │
          ├── Builder → Factory
          │
          └── Provisioner → Helper → API → HttpResponse
                                             │
                                             ▼
                                      validated setup dict
ACT
   │
   └── Helper → API → HttpResponse
                         │
                         ▼
ASSERT
   │
   ├── transport validation, when required
   ├── response/body validation
   └── business assertions
```

The test does not need to know how `HttpxSyncTransport` performs retries, timeouts, authentication, or request construction. Those responsibilities belong to the framework layers below the test.

---

## Customer State Preparation

Creation data and existing-resource state are deliberately different concepts.

For example, a UI test that only needs a customer capable of logging in can use:

```python
customer_data = CustomerBuilder().build()
```

This creates only the mandatory `email` and `password` data. The UI can then
create the shipping address if creating that address is the behaviour under test.
If an address is a prerequisite instead, add/provision that state before the UI
operation rather than hiding it inside the UI test.

Use `CustomerBuilder` when the test needs a **new customer**.
The Builder starts with the minimum valid `email` + `password` payload and adds
scenario-specific fields only when required:

```python
# Minimum customer — email + password
customer_data = CustomerBuilder().build()

# Customer with scenario-specific data
customer_data = (
    CustomerBuilder()
    .with_email("known@example.com")
    .with_name("John", "Smith")
    .build()
)
```

Use `CustomerStateBuilder` when an **existing customer** needs a specific
partial state:

```python
customer_state = (
    CustomerStateBuilder()
    .with_first_name("QAUpdated")
    .with_email("updated@example.com")
    .build()
)
```

The state builder returns only the fields that should change:

```python
{
    "first_name": "QAUpdated",
    "email": "updated@example.com",
}
```

It does not call the API, generate unrelated customer fields, or create a new
customer.

When that state must be applied to an existing customer, use
`CustomerStateProvisioner`:

```text
CustomerStateBuilder
        ↓
partial state
        ↓
CustomerStateProvisioner
        ↓
CustomersHelper
        ↓
CustomersApi
        ↓
existing customer state
```

### Important testing rule

Do not use `CustomerStateProvisioner` to hide the operation that the test is
supposed to verify.

If the test is specifically verifying `PUT /customers/{id}`, the PUT remains
the **Act** step:

```python
customer = create_valid_customer()

customer_state = (
    CustomerStateBuilder()
    .with_first_name("QAUpdated")
    .with_email("updated@example.com")
    .build()
)

# ACT — this is the operation under test.
response = customer_helper.update_customer(
    customer["id"],
    payload=customer_state,
    return_http_response=True,
)
```

Use the State Provisioner when another test needs to **establish a prerequisite
state** on an existing resource before exercising a different operation.

### 🧭 Final Customer state-setup pattern

The Customer implementation now provides two deliberately separate paths:

```text
NEW CUSTOMER
    ↓
CustomerBuilder
    ↓
CustomerFactory
    ↓
CustomerProvisioner
    ↓
real Customer
```

and:

```text
EXISTING CUSTOMER
    ↓
CustomerStateBuilder
    ↓
CustomerStateProvisioner
    ↓
existing Customer in required state
```

The second path is **not** a replacement for the first. It solves a different problem:
creation data describes a new resource, while state data describes a change or prerequisite
state for a resource that already exists.

Use the State Builder/Provisioner only when the state needs to be established **before**
the operation under test. If the state-changing API call is itself what the test verifies,
keep that call in the test's **Act** step.

This remains the clearest Customer reference pattern for existing-resource state
preparation. Product and Coupon use the same architectural principles where their
current scenarios require them, but they do not need to expose identical layers.

Future entities should introduce State Builder / State Provisioner only when the
test scenarios demonstrate a real need for prerequisite state preparation.

---

## 4. 🧪 Writing Tests

### 4.0 Example — update an existing customer

When the test itself is verifying a customer update, use
`CustomerStateBuilder` to keep the update payload readable, but call the
Helper directly for the operation under test.

```python
def test_update_customer_first_name(
    customer_helper,
    create_valid_customer,
):

    # ARRANGE
    customer = create_valid_customer()

    customer_state = (
        CustomerStateBuilder()
        .with_first_name("QAUpdated")
        .with_email("updated@example.com")
        .build()
    )

    # ACT — PUT /customers/{id} is the operation under test.
    response = customer_helper.update_customer(
        customer["id"],
        payload=customer_state,
        return_http_response=True,
    )

    # ASSERT
    assert response.status_code == 200

    customer_model = assert_valid_customer_response(response.json)

    assert customer_model.first_name == customer_state["first_name"]
    assert customer_model.email == customer_state["email"]
```

The Builder prepares the data; the test still performs and verifies the update.

### 4.1 Arrange → Act → Assert — what each part means

All API tests should normally follow **Arrange → Act → Assert (AAA)**.

The three parts have different purposes:

#### Arrange — prepare everything the test needs

This includes:

- creating valid test data with fixtures;
- defining IDs, codes, emails, or other inputs;
- preparing an invalid value for a negative test;
- setting up any required preconditions.

**Arrange should not perform the behaviour that the test is supposed to verify.**

Example:

```python
# ARRANGE
# We need an existing customer so that we can test GET /customers/{id}.
customer = create_valid_customer()
customer_id = customer["id"]
```

#### Act — perform the operation being tested

This is the actual API action whose behaviour the test is verifying.

```python
# ACT
response = customer_helper.get_customer_by_id(
    customer_id,
    return_http_response=True,
)
```

#### Assert — verify the expected result

This can include:

- HTTP status;
- response contract;
- Pydantic validation;
- business rules;
- identity;
- database consistency when the test is an integration test.

```python
# ASSERT
customer_model = assert_customer_retrieved_successfully(response)

assert_customer_identity(
    customer_model,
    customer_id,
    customer["email"],
)
```

### 4.2 Complete example — GET by ID

```python
def test_get_customer_by_id(customer_helper, create_valid_customer):

    # ============================================================
    # ARRANGE
    # Create valid setup data.
    #
    # The fixture builds and provisions the customer through the
    # Builder → Factory → Provisioner path, validates the expected
    # 201 response and response body, registers ownership, and
    # returns only a clean customer dict.
    # ============================================================
    customer = create_valid_customer()

    # ============================================================
    # ACT
    # GET is the operation under test.
    #
    # We use response mode because we want the HttpResponse for
    # the GET operation, not just its parsed body.
    # ============================================================
    response = customer_helper.get_customer_by_id(
        customer["id"],
        return_http_response=True,
    )

    # ============================================================
    # ASSERT — transport
    # The test owns the HTTP status of the GET operation.
    # ============================================================
    assert response.status_code == 200, (
        f"Expected 200, got {response.status_code}. "
        f"Elapsed {response.elapsed:.3f}s"
    )

    # ASSERT — response body
    customer_model = assert_valid_customer_response(response.json)

    # Business/identity assertion.
    assert_customer_identity(
        customer_model,
        customer["id"],
        customer["email"],
    )
```

Notice the important distinction:

```text
POST /customers
    ↓
fixture setup
    ↓
Builder → Factory → Provisioner → Helper/API
    ↓
status + body validation happens inside fixture
    ↓
ownership registration
    ↓
clean customer dict
    ↓
GET /customers/{id}
    ↓
operation under test
    ↓
HttpResponse
    ↓
status/body validation
    ↓
business assertions
```

The test does **not** need to validate the POST status again because the POST is only test-data setup.

---

### 4.3 `return_http_response=False` vs `True`

The Helper normally returns parsed JSON:

```python
# Default: return_http_response=False
customer = customer_helper.get_customer_by_id(customer_id)

# customer is the parsed response body, normally a dict.
assert customer["id"] == customer_id
```

When the test needs the actual response:

```python
# Response mode
response = customer_helper.get_customer_by_id(
    customer_id,
    return_http_response=True,
)

# response is an HttpResponse object.
assert response.status_code == 200

# The body is already inside that same response.
customer = response.json

assert customer["id"] == customer_id
```

There is **no second API request** between `response` and `response.json`.

Think of it this way:

```text
return_http_response=False
    API request
        ↓
    HttpResponse
        ↓
    response.json
        ↓
    return dict


return_http_response=True
    API request
        ↓
    HttpResponse
        ↓
    return HttpResponse
        │
        ├── status_code
        ├── headers
        ├── elapsed
        ├── text
        └── json  ← body
```

### 4.4 Where should HTTP status validation live?

There are two different response-mode situations:

- **Test operation:** the test requests `return_http_response=True` from the Helper
  when it needs to inspect the operation's HTTP response.
- **Valid setup fixture:** the fixture receives the `HttpResponse` from the
  Provisioner. The fixture does not need to request response mode from the
  Helper directly because provisioning already returns the response needed to
  validate the setup contract.

Use one consistent rule:

> **The test validates the HTTP status of the API operation it is testing. Validators validate the response body/data contract.**

For example:

```python
# ACT
response = customer_helper.get_customer_by_id(
    customer_id,
    return_http_response=True,
)

# ASSERT — transport
assert response.status_code == 200, (
    f"Expected 200, got {response.status_code}. "
    f"Elapsed {response.elapsed:.3f}s"
)

# ASSERT — response data
customer = assert_valid_customer_response(response.json)

# ASSERT — business behaviour
assert_customer_identity(customer, customer_id, customer_email)
```

This keeps responsibilities clear:

```text
API operation under test
        │
        ├── HTTP status       ← TEST
        │
        └── response body     ← VALIDATOR
```

A Validator such as `assert_valid_customer_response()` should validate the supplied
response data. It should not need to know whether the HTTP request returned `200`,
`201`, `400`, `404`, etc.

The exception is the valid-data creation fixture:

```text
create_valid_customer()
        │
        └── POST /customers
              │
              ├── assert 201       ← FIXTURE validates its setup contract
              ├── validate body   ← VALIDATOR
              ├── cleanup
              └── return dict
```

The POST above is not the operation being tested by the consuming test. It is the
fixture's responsibility to guarantee that valid test data was created successfully.

Therefore:

```text
Fixture:
    Builder → Factory → Provisioner → POST setup
    → assert expected 201 → validate body → register ownership → return dict

Test:
    GET/PUT/DELETE/POST under test → assert expected status → validate body
```

For a negative scenario:

```python
# ACT
response = customer_helper.update_customer(
    customer_id,
    invalid_payload,
    return_http_response=True,
)

# ASSERT — transport
assert response.status_code == 400, (
    f"Expected 400, got {response.status_code}. "
    f"Elapsed {response.elapsed:.3f}s"
)

# ASSERT — error contract
assert_customer_error_response(response.json)
```

The important point is that **status validation stays with the test that owns the
operation**. This avoids having some status codes asserted in tests and others hidden
inside data validators.

### 4.5 Positive tests

A positive test can use either Level 1 or Level 2.

#### Level 1 — data is all the test needs

```python
def test_get_customer_by_id(customer_helper, create_valid_customer):

    # ARRANGE
    customer = create_valid_customer()

    # ACT
    customer_data = customer_helper.get_customer_by_id(customer["id"])

    # ASSERT
    assert customer_data["id"] == customer["id"]
```

#### Level 2 — the HTTP response is part of the assertion

```python
def test_get_customer_by_id_returns_200(
    customer_helper,
    create_valid_customer,
):

    # ARRANGE
    customer = create_valid_customer()

    # ACT
    response = customer_helper.get_customer_by_id(
        customer["id"],
        return_http_response=True,
    )

    # ASSERT
    assert response.status_code == 200

    customer_data = response.json
    assert customer_data["id"] == customer["id"]
```

Both are valid. The second exposes the HTTP layer because the status code is explicitly part of what the test verifies.

---

### 4.6 Negative tests

Negative tests normally use Level 2 because the expected error response is part of the behaviour being tested.

```python
def test_get_customer_by_id_not_found(customer_helper):

    # ARRANGE
    # Deliberately choose an ID that should not exist.
    non_existing_id = 999999

    # ACT
    response = customer_helper.get_customer_by_id(
        non_existing_id,
        return_http_response=True,
    )

    # ASSERT — transport
    assert response.status_code == 404, (
        f"Expected 404, got {response.status_code}. "
        f"Elapsed {response.elapsed:.3f}s"
    )

    # ASSERT — error body
    error = response.json
    assert_customer_not_found_error(error)
```

Do not use a valid-resource fixture for the invalid operation itself. A fixture such as `create_valid_customer` is designed to create **valid** state.

If a negative test needs valid setup as well as an invalid operation, it can still use a fixture:

```text
ARRANGE
    ↓
create valid resource (fixture)
    ↓
prepare invalid input
    ↓
ACT
    ↓
perform invalid operation (Helper, response=True)
    ↓
ASSERT
    ↓
expected status + error contract
```

---

### 4.7 Level 3 — when normal test layers are not enough

A direct fixture such as `product_api_raw` exposes the configured `APIClient`. Its verb methods skip product provisioning and return `HttpResponse`. Inspect the status and parsed data in memory. Record only the route path, status, duration and correlation ID when sharing evidence.

```python
response = api_client.request("GET", "customers", params={"per_page": 1})
assert response.status_code == 200
assert isinstance(response.json, list)
```

See the [buffered response guide](README_API_CLIENT.md#inspecting-buffered-responses).

---

### 4.8 Writing asynchronous API tests

#### When to use async

The framework supports HTTPX in both synchronous and asynchronous modes. The
existing three test levels still describe how much of the domain abstraction a
test needs. Async is an execution choice, not a fourth test level.

| Scenario | Approach |
|---|---|
| One CRUD operation or a sequence of dependent operations | Prefer the existing synchronous test unless async behavior is the subject |
| Several independent network reads in one scenario | Consider concurrent async requests |
| Simultaneous updates, duplicate creation or other race conditions | Concurrent requests when required by the business behavior |
| Validate async authentication, cancellation, retries or write lifecycle | Async client even if the operations are sequential |
| Generate payloads or validate Python data | Keep normal synchronous factories, builders and validators |
| Execute many separate tests | Use pytest-xdist; async alone does not parallelize pytest tests |

Do not convert existing tests merely because `httpx.AsyncClient` is available.
Start with a scenario that benefits from overlapping I/O or exercising a
concurrency-related behavior.

#### Understand `async def`, `await` and `TaskGroup`

`async def` defines a coroutine function. Calling it creates a coroutine; it does
not execute the function body immediately. `await` runs or waits for an
awaitable and allows the event loop to schedule other ready tasks during
nonblocking I/O. The `pytest.mark.asyncio` marker enables pytest-asyncio to run
an async test on its event loop.

```python
import pytest


@pytest.mark.asyncio
async def test_read_products(async_api_client):
    response = await async_api_client.get("products", {"per_page": 1})
    assert response.status_code == 200
    assert isinstance(response.json, list)
```

This is asynchronous but not concurrent. The operation must finish before the
assertions. Two consecutive `await` calls also execute sequentially unless other
tasks have already been scheduled.

#### Example: retrieve owned customers concurrently

This proposed domain test uses the existing synchronous provisioning path for
setup. The operation under test is concurrent customer retrieval, not customer
creation. The setup fixture executes before the async test begins.

```python
import asyncio
import pytest


pytestmark = [pytest.mark.customers, pytest.mark.integration, pytest.mark.regression]


@pytest.fixture
def owned_customers(create_valid_customer):
    return [create_valid_customer() for _ in range(3)]


@pytest.mark.asyncio
async def test_retrieve_customers_concurrently(async_api_client, owned_customers):
    # ACT: schedule independent reads and join all tasks.
    async with asyncio.TaskGroup() as group:
        tasks = [
            group.create_task(async_api_client.get(f"customers/{customer['id']}"))
            for customer in owned_customers
        ]

    # ASSERT: no response may be mixed up with another customer.
    for customer, task in zip(owned_customers, tasks):
        response = task.result()
        assert response.status_code == 200
        assert response.json["id"] == customer["id"]
        assert response.json["email"] == customer["email"]
```

`TaskGroup` waits for its tasks before leaving the block. If a task raises an
exception, it cancels remaining tasks and waits for them to finish before
propagating the failure. Keep assertions after the reads when practical.
Existing teardown owns the three customers, including when a test fails.

The example is illustrative, not an additional test file shipped by this guide.
It uses the lower-level async client deliberately; synchronous domain helpers
are not awaitable. Do not call blocking provisioning or DAO methods inside a
concurrent task and expect them to become nonblocking.

#### Async writes and dependent operations

A create followed by a read or delete depends on the returned resource ID.
Those operations must be awaited in order. The existing
[`test_async_product_lifecycle.py`](../../tests/products/api/test_async_product_lifecycle.py)
checks async creation, explicit deletion and ownership handling, not parallel
request speed. Register every newly created resource with
`shared_api_resources["register_resource"]` as soon as its ID is available,
before further assertions that could fail. After verifying explicit deletion,
call `mark_resource_deleted` using the existing ownership interface.

For concurrent writes, prepare unique payloads with the existing data layer,
register successful IDs inside each creation task, and join all tasks before
teardown. Never rely on a response being returned after cancellation. A lost
create response before registration or a killed worker remains a cleanup limit.
Only introduce reusable async domain provisioners when multiple scenarios
justify them. Keep POST retries disabled by default; do not blindly repeat a
potentially successful mutation.

For concurrency behavior, such as duplicate-email creation, use deliberate
shared scenario data and verify the application's documented invariant (for
example, at most one account for that email). Do not assume the precise order
of responses or that client-side concurrency guarantees overlapping execution
at the server. Strong race-condition reproduction may require server-side
coordination. Do not impose arbitrary timing assertions on functional tests.

#### Async GraphQL

```python
import pytest


@pytest.mark.asyncio
async def test_async_viewer_identity(async_graphql_client):
    result = await async_graphql_client.execute(
        "query Identity { viewer { databaseId } }"
    )
    assert result.status_code == 200
    assert not result.errors
    assert result.data["viewer"]["databaseId"] > 0
```

The GraphQL envelope can contain errors even when HTTP status is 200. Assert
both the envelope and the required data. GraphQL uses its independently
resolved identity and one POST attempt by default.

#### Concurrency, lifecycle and execution

Async client fixtures own a pool on the current test's event loop. Do not reuse
that pool across loops or identities, and do not close a fixture-owned client
from the test. The transport limits active attempts to four per pool by
default. With two workers each executing one such pool, up to eight async
attempts can overlap; additional pools or sync operations can increase total
load. The queue before a pool slot is available is outside the HTTPX pool
timeout. Use `asyncio.timeout()` when a scenario needs a separate overall
deadline; cancellation does not guarantee rollback on the server.

With the Docker environment provisioned and the development environment active:

```bash
API_ENV=test python -m pytest -v tests/shared/contracts/rest/test_async_rest.py tests/shared/contracts/graphql/test_async_graphql.py tests/products/api/test_async_product_lifecycle.py
```

Add `-n 2` to check two-worker execution. The asyncio marker does not replace
business-domain, suite, tier or PR-selection markers. Follow the established
marker strategy rather than automatically adding new tests to every PR gate.
For offline transport validation, run `tests/shared/unit_tests/transports/test_async_transport.py`.
See the [API client guide](README_API_CLIENT.md) for pool injection, retry,
proxy and TLS policies, and the [Logging Guide](../framework/README_LOGGING_ARCHITECTURE.md)
for worker/test correlation and log retention.

---

## 5. 🧭 Which Interface to Use for Each HTTP Method

The framework uses the **create fixture primarily for POST/create operations**.

This distinction is important:

> **The fixture creates valid test data. It is not the mechanism used to test GET, PUT, or DELETE.**

A test for GET, PUT, or DELETE may still *use* the fixture during **Arrange** to create the resource it needs. In that case, the fixture is only preparing valid test data; the operation under test is still the GET, PUT, or DELETE call.

### Method-by-method guide

| Operation | Real example | Where is HTTP status validated? |
|---|---|---|
| **POST — valid setup** | `customer = create_valid_customer()` | **Inside the fixture** |
| **POST — valid creation under test** | `response = customer_helper.create_customer(..., return_http_response=True)` | **Inside the test** |
| **POST — negative** | `response = customer_api_raw.post(...)` | **Inside the test** |
| **GET — by ID** | `response = customer_helper.get_customer_by_id(id, return_http_response=True)` | **Inside the test** |
| **GET — list/filter/email** | `response = customer_helper.get_customer_by_email(email, return_http_response=True)` | **Inside the test** |
| **PUT — valid update** | `response = customer_helper.update_customer(id, payload, return_http_response=True)` | **Inside the test** |
| **PUT — negative** | `response = customer_helper.update_customer(id, invalid_payload, return_http_response=True)` | **Inside the test** |
| **DELETE — valid deletion** | `response = customer_helper.delete_customer(id, return_http_response=True)` | **Inside the test** |
| **DELETE — negative** | `response = customer_helper.delete_customer(invalid_id, return_http_response=True)` | **Inside the test** |

The key rule is deliberately simple:

> **If the test is testing the API operation, the test validates that operation's HTTP status code.**

The `create_valid_<entity>()` fixture is the setup exception because its purpose is to
create valid test state. It validates the `POST → 201` contract before returning the
clean `dict` used by the test.

### POST — valid setup

```python
# ARRANGE
# Fixture owns the POST setup and validates 201.
customer = create_valid_customer()

customer_id = customer["id"]
```

The fixture performs:

```text
create_valid_customer()
        │
        ├── Builder → Factory
        │      ↓
        │   prepared data
        │      ↓
        │   Provisioner → Helper/API
        │      ↓
        └── POST /customers
              │
              ├── assert 201       ← FIXTURE
              ├── validate body    ← VALIDATOR
              ├── register ownership
              └── return dict
```

The consuming test does not need to see or re-check that setup response.

### GET — operation under test

```python
# ARRANGE
customer = create_valid_customer()

# ACT
response = customer_helper.get_customer_by_id(
    customer["id"],
    return_http_response=True,
)

# ASSERT — transport
assert response.status_code == 200, (
    f"Expected 200, got {response.status_code}. "
    f"Elapsed {response.elapsed:.3f}s"
)

# ASSERT — body
customer_model = assert_valid_customer_response(response.json)

# ASSERT — business behaviour
assert_customer_identity(
    customer_model,
    customer["id"],
    customer["email"],
)
```

The fixture creates the precondition. The test owns the GET and therefore owns the
`200` assertion.

### PUT — operation under test

```python
def test_update_customer(customer_helper, create_valid_customer):

    # ARRANGE
    customer = create_valid_customer()

    # ACT
    response = customer_helper.update_customer(
        customer["id"],
        payload={"first_name": "Updated"},
        return_http_response=True,
    )

    # ASSERT — transport
    assert response.status_code == 200

    # ASSERT — body
    updated_customer = assert_valid_customer_response(response.json)

    # ASSERT — business behaviour
    assert updated_customer.first_name == "Updated"
```

The `PUT → 200` status belongs to the test because PUT is the operation being tested. This follows the current Customer update pattern.

### DELETE — operation under test

```python
def test_delete_customer(customer_helper, create_valid_customer):

    # ARRANGE
    customer = create_valid_customer()

    # ACT
    delete_response = customer_helper.delete_customer(
        customer["id"],
        return_http_response=True,
    )

    # ASSERT — transport
    assert delete_response.status_code == 200

    # ASSERT — body
    delete_data = delete_response.json
    assert delete_data["id"] == customer["id"]
```

Again, the fixture owns the POST setup, while the test owns the DELETE status. This follows the current Customer deletion pattern.

### Negative operation

```python
def test_update_customer_invalid_data(customer_helper, create_valid_customer):

    # ARRANGE
    customer = create_valid_customer()
    invalid_payload = {"email": "not-an-email"}

    # ACT
    response = customer_helper.update_customer(
        customer["id"],
        payload=invalid_payload,
        return_http_response=True,
    )

    # ASSERT — transport
    assert response.status_code == 400

    # ASSERT — error body
    assert_customer_error_response(response.json)
```

The same pattern applies to negative POST, GET, PUT, and DELETE tests:

```text
ACT
    ↓
API operation
    ↓
HttpResponse
    ↓
assert expected HTTP status       ← TEST
    ↓
validate response/error body      ← VALIDATOR
```

### Why we do not hide status validation inside normal response-data Validators

A data Validator should answer questions such as:

```text
Is this a valid Customer?
Does this error have the expected structure?
Does this response contain the expected customer?
Does the returned data satisfy the business rules?
```

The test should answer:

```text
Did the API operation return the HTTP status expected by this scenario?
```

Keeping these responsibilities separate gives us one predictable rule across the framework:

```text
POST / setup fixture
    → fixture validates 201
    → validator validates body
    → clean dict

POST / GET / PUT / DELETE under test
    → test validates HTTP status
    → validator validates body
    → test validates business behaviour

Negative operation
    → test validates error status
    → validator validates error body
```

### The rule to remember

> **The fixture owns valid POST setup. The test owns the HTTP status of the operation it is actually testing. Validators validate the response body/data contract.**



## 6. Inspecting HTTP diagnostics

Use `api_client.request()` or the normal verb methods to inspect `status_code`, `elapsed`, `json`, `text` and `content`. Keep raw credential-bearing headers and bodies out of reports. See the [buffered response example](README_API_CLIENT.md#inspecting-buffered-responses).

## 7. ⚠️ Core Rules

### Rule 1 — Use Arrange → Act → Assert

- **Arrange:** prepare valid state and test inputs.
- **Act:** perform the operation under test.
- **Assert:** verify transport, response data, business behaviour, and DB state where applicable.

### Rule 2 — Fixtures are strict

Fixtures like `create_valid_customer`:

- ALWAYS return a `dict`
- ALWAYS return valid data
- ALWAYS prepare data through the Builder/Factory path
- ALWAYS provision through the Provisioner path
- ALWAYS validate the expected creation status before returning
- ALWAYS register ownership for created test resources
- NEVER return an `HttpResponse`
- NEVER return invalid objects

### Rule 3 — `return_http_response` controls the interface, not whether the body exists

```text
False → return parsed body (dict)
True  → return HttpResponse containing metadata + body
```

`True` does **not** cause a second request. The body is already available through:

```python
response.json
```

### Rule 4 — Validate transport before validating the response body

When a test receives an `HttpResponse`, the logical validation order is:

1. Transport status validation
2. JSON extraction
3. Structure validation (Pydantic model)
4. Business validation
5. Database validation, when applicable

The test performs the HTTP status assertion; the Validator then validates the response body/data.

### Rule 5 — Use the right interface for the test's intent

| Test need | Use |
|---|---|
| Valid resource as setup/precondition | Level 1 — fixture |
| Clean validated data | Level 1 — Helper default return |
| Inspect status / headers / timing | Level 2 — Helper response mode |
| Inspect an error response | Level 2 — Helper response mode |

### Rule 6 — Don't mix abstraction levels

❌ Wrong:

```python
customer = create_valid_customer()

# Fixture returns a dict, not an HttpResponse.
assert customer.status_code == 201
```

The fixture already validated the creation status before returning.

✅ Correct when testing fixture setup data:

```python
customer = create_valid_customer()

assert customer["id"]
assert customer["email"]
```

✅ Correct when testing the GET operation itself:

```python
response = customer_helper.get_customer_by_id(
    customer["id"],
    return_http_response=True,
)

customer_model = assert_customer_retrieved_successfully(response)
```

### Rule 7 — Keep responsibilities separate

- Factories generate valid data; they do not make network calls.
- Builders customize data; they do not make network calls or own lifecycle.
- Provisioners create real system state from prepared data.
- Helpers orchestrate; they do not generate test data or assert.
- Validators validate data; they do not fetch it.
- Fixtures connect the test-data and provisioning layers, validate setup, register ownership, and return clean data.
- Tests verify behaviour and business outcomes.

---

## 8. 📦 Fixtures — Test Data Lifecycle

Fixtures act as **pytest-facing gatekeepers for test data and lifecycle**.

A fixture that creates a valid resource should:

1. Prepare data through the Builder/Factory path
2. Pass the prepared data to the Provisioner
3. Receive the `HttpResponse` produced by provisioning
4. Validate the expected transport status
5. Extract JSON
6. Validate the response structure/domain rules
7. Register ownership for cleanup
8. Return a clean `dict`

The fixture is the connection point between **test-data preparation** and
**real system provisioning**.

The concrete fixture implementation is domain-specific, but the lifecycle contract
is shared: prepare valid data through the domain's available Factory/Builder layers,
provision it through the domain Provisioner, validate the setup response, register
ownership, and return clean validated data.

For Customer, Product, and Coupon, the exact Builder/Factory/Provisioner combination
depends on the domain's current test-data architecture.

Example flow:

```text
fixture
   │
   ▼
Builder
   │
   ▼
Factory
   │
   ▼
prepared data
   │
   ▼
Provisioner
   │
   ▼
Helper / API
   │
   ▼
HttpResponse
   │
   ├── expected status
   │
   ▼
response.json
   │
   ▼
Pydantic / domain validation
   │
   ▼
ownership registration
   │
   ▼
clean dict
```

The test therefore does not need to inspect the HTTP response used to create its setup data.

The fixture's contract is:

```text
ALWAYS → valid data
ALWAYS → clean dict
ALWAYS → register ownership for created test resources
NEVER  → HttpResponse to the consuming test
NEVER  → invalid data
```

The fixture also does **not** become the test-data generator itself. Data
generation/customization belongs to the Factory/Builder layer; real resource
creation belongs to the Provisioner.

This does not mean fixtures are only for "simple" or "junior" tests. They are the standard way to prepare valid test state.

**Structure validation uses Pydantic models:**

```python
customer_model = CustomerModel(**customer)
```

Pydantic provides strict typing, clearer validation errors, easier debugging, and better IDE support.

---

## 9. 🔍 Validators

Validators are responsible for:

- Validating response structure
- Validating business rules
- Validating DB consistency when required
- Providing reusable response/data contracts

Validators must **not** fetch data themselves. The pattern is always:

```text
fetch → validate
```

A Test or Fixture fetches the data (via a Helper), then hands it to a Validator.

A Validator may receive an `HttpResponse` so it can extract or validate the response
body, but the HTTP status assertion belongs to the test.

For example:

```python
assert response.status_code == 200
customer_model = assert_valid_customer_response(response.json)
```

Other Validators receive already-parsed data:

```python
customer_model = assert_single_customer_by_email(
    customers,
    email,
)
```

The important distinction is:

- **Response/data Validator:** validates the supplied response content.
- **Business Validator:** validates business rules and expectations.
- **DB Validator:** validates consistency with persisted data.
- **HTTP status assertion:** belongs to the test, except for the valid-creation fixture's own setup contract.

💡 If a test's validation touches the database, mark it `@pytest.mark.integration`.

---

## 10. 🧠 Helpers

Helpers are responsible for:

- Calling APIs
- Orchestrating domain workflows
- Combining API + DAO/DB logic where needed
- Providing either a clean parsed result or the `HttpResponse`, depending on `return_http_response`

Helpers must **not**:

- generate random test data;
- decide test-data ownership;
- manage pytest lifecycle;
- assert test expectations.

Test data is prepared by the Factory/Builder layer and real system state is
created by the Provisioner. The Helper remains the domain/API orchestration
layer.

For example:

```python
# Clean data mode
customer = customer_helper.get_customer_by_id(customer_id)

# Response mode
response = customer_helper.get_customer_by_id(
    customer_id,
    return_http_response=True,
)
```

The Helper decides which representation to return; the test or Validator decides how the returned data should be validated.

For valid test-data setup, the Provisioner calls the Helper in response mode
and returns the resulting `HttpResponse` to the fixture. The fixture owns the
setup-status assertion and ownership registration. For the operation under
test, the test may request `return_http_response=True` directly from the
Helper.

## 11. 📁 Test Structure & Organization (MANDATORY)

```
tests/
   customers/
   orders/
   products/
   coupons/
   shared/
```

- ✅ Domain-driven — matches the entity boundaries
- ✅ Routes entity tests, pytest plugins and test-data components to their registered domain team. [Ownership and review rules](../framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews)
- ✅ Scales easily as new entities are added
- ❌ Do **not** reorganize by smoke/regression folders

> Each business entity owns its entity-specific smoke, integration, regression, and performance tests. `tests/shared/` is reserved for framework-level suites that validate common behavior across the framework (see §14).

**Arrange → Act → Assert** is the required structure within a test (see the example in §4).

---

## 12. 🏷️ Marker Strategy

To run existing tests by marker, see the [test commands and marker reference](../getting-started/README_TEST_EXECUTION_GUIDE.md).

Markers are labels pytest uses to select tests. They describe different
dimensions, so combine them when each label is useful:

1. **Domain** (auto-applied via `conftest.py`; do not add manually):
   `customers`, `orders`, `products`, `coupons`, `shared`.
2. **Test type** (what the test exercises): `unit`, `integration`,
   `contract`, `ui`, `performance`.
3. **Execution or scenario labels** (which run can select it, or what the case
   covers): `pr`, `smoke`, `sanity`, `regression`, `negative`, `e2e`,
   `graphql`, `security`, `preflight`, `bulk`.

Use the same pytest paths and marker expressions with either host pytest or
the Docker runner. For example, `make test-docker PYTEST_ARGS='-m "orders and
smoke" -n auto'` runs the Orders smoke selection in the container. The
[Test Suite README](../../tests/README.md#-running-tests) compares local run
modes; the [Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md#run-it-with-make)
documents runner lifecycle and artifact handling.

### What `pr` does

`pr` is an execution-selection label. It opts a test into a focused PR lane
when that lane's pytest expression includes `pr`. It is not a test type, it
does not replace `unit`, `smoke`, or `integration`, and it does not by itself
create a GitHub check or block a merge.

The current PR selectors are:

| Lane | Pytest marker expression |
|---|---|
| Unit | `unit and pr` |
| Preflight | `preflight and pr` |
| Shared Contract | `contract and pr` |
| Smoke | `smoke and pr` |
| Curated Integration | `integration and pr and not smoke` |

Pytest treats these as boolean filters. For example, `integration and pr and
not smoke` means a test must have both `integration` and `pr`, and must not
have `smoke`. A test with `pr` alone does not match that expression. The
Integration PR lane excludes smoke-marked cases because the Smoke lane
validates those separately.

### ⚖️ Deciding whether to add `pr`

Add `pr` when the test catches a meaningful merge-time risk, is reliable and
repeatable, owns and cleans up its test data, and gives enough additional
coverage to justify running it on every PR. Consider its runtime and required
services too. A slow test can still be a good PR case if its risk coverage is
important enough; make that cost a deliberate choice.

Leave `pr` off broad, expensive, flaky, or redundant cases that are better
suited to the broader Integration, Regression, or manual run. Do not mark an
entire module unless every test in it belongs in the PR selection. Use a
function-level `@pytest.mark.pr` when only selected cases qualify.

Example: the module-level markers classify every case as Orders Integration;
only the first case is opted into the PR subset:

```python
import pytest

pytestmark = pytest.mark.integration


@pytest.mark.pr
def test_create_order_persists_order(order_factory):
    ...


def test_large_order_with_many_line_items():
    ...
```

Preview a selection without executing the tests:

```bash
pytest --collect-only -q tests/orders -m "integration and pr and not smoke"
```

Only workflows whose filters include `pr` use this marker. For example, the
Contract workflow selects `contract`; adding `pr` to a Contract test does not
change that workflow's selection. GitHub branch protection decides which
workflow status is required. In this repository, the target policy is one
central `PR Quality Gate` requiring impact analysis, static checks, Unit, Preflight, Smoke, focused shared Contract and curated Integration. Full Contract and UI workflows remain informational.

For the newcomer checklist and fuller examples, see
[`tests/README.md`](../../tests/README.md). Marker names and descriptions are
registered in `pytest.ini`, and strict marker validation catches typos.

---

## 13. 🤖 CI Strategy

The central `pr-validation.yml` workflow runs these mandatory selections and
aggregates their results in `PR Quality Gate`. Unit and Preflight run
independently; neither waits for the other:

| PR lane | Command / marker expression |
|---|---|
| Unit | `pytest tests/shared/unit_tests -m "unit and pr"` |
| Preflight | `pytest tests/shared -m "preflight and pr"` |
| Shared Contract | `pytest tests/shared -m "contract and pr"` |
| Smoke | `pytest -m "smoke and pr"` |
| Curated Integration | `pytest tests/orders -m "integration and pr and not smoke"` (Orders example) |

The workflow scopes entity suites to the discovered domain and shared suites
to `tests/shared/`. The Smoke lane includes both the entity Smoke matrix and a
separate Shared Smoke job. The Integration PR lane is entity-scoped and uses the
curated `integration and pr and not smoke` selection. Full Contract and UI run in
separate informational workflows. The broader Integration workflow continues
to provide the full entity Integration selection on its configured non-PR
triggers. See §14 for the shared-suite responsibilities.

The shared CI runner passes `-n auto` to every workflow. The
`pytest-xdist[psutil]` development dependency chooses the available physical
CPU cores, so tests may execute in any order and on different workers.

Every test that creates or changes application data must own that data, use
unique identifiers where needed, and register the resource for cleanup. Do not
use a shared mutable seed, a fixed customer, or state created by another test
as a normal prerequisite.

---

## 14. 🧪 Shared Test Suites (Framework-Level Tests)

The framework also contains shared tests for isolated framework logic, API
contracts, security, and environment behavior. These suites execute once for
the whole framework rather than being collected separately under each entity.
A shared test can still use entity discovery and parametrization internally to
exercise every supported entity.

The PR workflow separates test collection from test classification:
- `scope: shared` makes the reusable runner collect from `tests/shared/`.
- `scope: entity` makes it collect from a discovered `tests/<entity>/` folder.
- The pytest marker expression filters the tests collected from that scope.

The central PR workflow runs Unit and Preflight independently, runs entity
Smoke through a matrix, runs Shared Smoke once, and runs the curated entity
Integration matrix. Shared Smoke also unlocks the focused shared Contract job. Full Contract and UI remain separate informational workflows.

```
tests/shared/
    unit_tests/
        clients/
            test_api_client_retries.py
        test_data_infrastructure/
            test_product_factory.py
            test_resource_ownership.py
    preflight/
        test_logging_globals.py
    security/
        test_authentication_matrix.py
        test_authentication_success.py
    contracts/
           rest/
              test_api_connectivity.py
              test_response_format.py
           graphql/
              test_graphql_connectivity.py
              test_product_mutation_schema.py
```

Use the [shared unit test guide](../../tests/shared/unit_tests/README.md) to
choose a component. A retry decision belongs in `clients/`, while a test of
the HTTP sender belongs in `transports/`. Selection comparisons belong in
`analysis/`. For a test that opens a workflow or script, import `ROOT` from
`tests.shared.unit_tests.paths`. Keep related helpers local to the component
and avoid importing another test module.

**Unit** — verifies isolated framework logic such as API client retry behavior,
test-data factories, and resource ownership. These tests do not use live APIs,
WooCommerce, or the database. Run them with:

```bash
pytest tests/shared/unit_tests -m unit -v
```

In PR validation, Unit and Preflight are independent jobs. The Quality Gate
waits for both and requires both to succeed.

**Preflight** — verifies the test harness itself before the full suite runs:
logging configuration, correlation/nodeid propagation, structured logging,
pytest configuration, markers, CLI flags, and other framework-level checks.
Preflight must **not** call live APIs or require Docker, OAuth credentials,
WooCommerce, or a database.

**Shared Smoke** — currently represented by
`tests/shared/security/test_authentication_success.py`. It discovers all
supported entities, sends an authenticated GET request to each collection
endpoint, and checks for HTTP 200 with a JSON list. It validates the common
authenticated read path once as a shared test; it is not a copy or mixture
of all entity Smoke tests.

Its module markers include `security`, `smoke`, `shared`, and `pr`. The
Shared Smoke job runs the shared scope with `smoke and pr`; entity Smoke
jobs use the same marker expression but collect from each entity directory.

**Contract** — validates API contracts and transport behavior:
connectivity, HTTP status, response format, content-type, schema,
serialization, and GraphQL schema/transport contracts. The shared REST
connectivity and response-format tests carry both `contract` and `integration`
markers because they call a live API. They run through the Contract workflow,
which selects the shared scope with the `contract` marker. A marker does not
route a test to a workflow by itself. Entities are discovered automatically
where applicable.

GraphQL contract tests therefore belong to the shared Contract suite,
while GraphQL business behavior remains under the corresponding entity's
`graphql/` directory.


**Security** — validates framework-level authentication: successful auth, invalid OAuth credential rejection, an authentication matrix across all entities, GET/POST/PUT/DELETE coverage, and error schema/response validation. Entities are discovered automatically.

**Performance** — the one exception: entity-specific, not shared, because every API has different performance expectations. Each entity owns its own benchmark scenarios, request parameters, thresholds, and iteration counts under e.g. `tests/customers/performance/`. The shared framework only provides reusable timing/benchmark utilities.

**Workflow mapping:**

| Workflow | Type | Scope | Public report |
|---|---|---|:---:|
| [Manual Entity Tests](../ci/README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand) | Entity | Selected suite for one or all business entities | Actions artifacts only |
| Unit + Preflight | Shared | Framework (independent PR jobs; both required by PR Quality Gate) | ❌ |
| Contract | Shared | Focused PR subset required, full workflow informational | ❌ |
| Security | Shared | Framework | ❌ |
| Smoke | Entity + Shared | Entity matrix plus one Shared Smoke job | Entity reports; Shared Smoke report policy is workflow-specific |
| Integration | Entity | Customers / Orders / ... | ✅ |
| Regression | Entity | Customers / Orders / ... | ✅ |
| Performance | Entity | Customers / Orders / ... | ✅ |

---

## 15. 🧼 Framework Runtime Features (Cleanup, Observability, Retry & Timeout)

**Cleanup** — automatic via fixtures. Avoid leftover data between tests.

**Infrastructure vs. resource cleanup:** `DOCKER_INFRA=reuse` keeps the
provisioned WordPress/MySQL stack running; it does **not** preserve all records
created by tests. Fixture teardown and resource-ownership tracking may remove
test-created entities in both sequential and `pytest-xdist` runs. Conversely,
resources created without ownership registration or after an interrupted run
may remain. Seeded baseline data is intended to be reusable; tests should not
delete or mutate it unless the scenario explicitly requires that behavior.
See the [Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md)
for the persistence comparison and browser access.

**Observability** — already included: structured logging, request duration, error logging. No need for a separate metrics system.

**Retry & timeout** — The REST clients select the policy, `RetryPolicy` computes the delay, and the HTTPX transports own network timeouts and waiting. Async waits are cancellable and release their attempt slot before backoff. GraphQL uses one POST attempt by default. Per-operation timeouts are not a whole-test deadline; see the API client guide when testing latency or cancellation.

---

## 16. 🚫 What NOT to Do

- ❌ No `ResponseAdapter`
- ❌ No extra metrics layer
- ❌ No extra abstraction beyond the layers in §3
- ❌ No folder restructuring — domain-driven `tests/<entity>/` is mandatory (§11)
- ❌ No over-tagging — 2–3 markers max, excluding domain (§12)

---

## 17. 🎯 Golden Rules

1. Factories generate valid reusable test data; Builders customize it for scenarios
2. State Builders prepare partial state for existing resources; they do not create resources
3. Provisioners create real system state from already-prepared data
4. State Provisioners establish prerequisite state on existing resources; they do not hide the operation under test
5. Scenario-specific inputs stay in the test when they are not reusable test-data concerns
6. Fixtures connect test-data preparation to provisioning, validate setup, register ownership, and return validated data
7. Helpers orchestrate — they don't generate test data or assert
8. Validators validate response/data — they don't fetch data or own HTTP status assertions
9. Tests validate the HTTP status of the operation under test and verify business logic
10. Keep tests simple

Before adding anything new, ask: **"Does this help me write better tests, faster?"** If not, skip it.

```
Factory              → generate valid reusable data
Builder              → customize creation data
State Builder        → prepare partial state for an existing resource
Provisioner           → create real system state
State Provisioner     → establish prerequisite state on an existing resource
Scenario-specific     → stay in the test when not reusable
HTTPX sync/async transport → network I/O and pool lifecycle
Protocol clients      → orchestrate REST/GraphQL requests
HttpResponse          → normalized response
Helper                → domain/API workflow
Validator             → checks
Fixture               → lifecycle + validated setup
Test                  → assert operation behaviour
```

The Customer test-data architecture remains the clearest complete reference implementation,
while Product and Coupon now provide additional concrete examples of applying the
same principles with different layer requirements.

Use the existing Customer, Product, and Coupon implementations as references, but
investigate each entity's actual test-data needs before introducing matching layers.
Do not add a Factory, Builder, State Builder, Provisioner, or State Provisioner merely
for architectural symmetry. Focus on writing tests and introducing only the layers
that make the test-data lifecycle clearer and more reusable.


---

**End of Document**
