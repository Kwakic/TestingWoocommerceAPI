# 🧪 Test Data Architecture

## 📖 Overview

The `test_data` package is the dedicated test-data preparation layer of the
EcommerceAPI framework.

Its purpose is to make test data:

- reusable
- readable
- isolated from network/database concerns
- customizable per scenario
- safe to provision and clean up
- reusable across REST API, GraphQL, and Playwright UI tests

In software testing, this style is commonly associated with the
**Object Mother** and **Test Data Factory / Builder** patterns.

The architecture used by this project goes a step further by separating
**data generation**, **scenario customization**, **system provisioning**,
**resource ownership**, and **pytest lifecycle management**.

The key principle is:

> **Tests should describe the data that matters to the scenario, while the
> test-data architecture supplies everything else.**

---

# 🎯 Why Do We Need a Test Data Layer?

Without a dedicated test-data architecture, tests quickly become filled with
large, repetitive payloads.

For example, a customer test should not normally need to contain all of this
just to test one business rule:

```python
customer = {
    "email": "john123@example.com",
    "password": "Password123!",
    "username": "john123",
    "first_name": "John",
    "last_name": "Smith",
    "billing": {
        "first_name": "John",
        "last_name": "Smith",
        "address_1": "123 Main Street",
        "city": "Madrid",
        "state": "M",
        "postcode": "28001",
        "country": "ES",
        "email": "john123@example.com",
        "phone": "612345678",
    },
    "shipping": {
        "first_name": "John",
        "last_name": "Smith",
        "address_1": "123 Main Street",
        "city": "Madrid",
        "state": "M",
        "postcode": "28001",
        "country": "ES",
    },
}
```

If 50 tests need customers, this approach creates large amounts of
duplicated setup code.

Instead, a test should express only what is relevant.

For a scenario that only needs a login-capable customer, the minimum payload is
already enough:

```python
customer = CustomerBuilder().build()
```

The Factory generates only the mandatory credentials for creating a customer:

```python
{
    "email": "...",
    "password": "...",
}
```

When the scenario needs additional customer state, the Builder adds it explicitly:

```python
customer = (
    CustomerBuilder()
    .with_name("John", "Smith")
    .without_billing()
    .build()
)
```

The resulting payload contains the mandatory credentials plus only the
scenario-specific fields requested by the test.

This follows the **"Only Care About What Matters"** principle:

> A test should explicitly define the data that is important to the scenario
> and allow the test-data layer to generate only the mandatory defaults while
> optional state is added explicitly when required.

---

# 🧱 Architectural Principles

The `test_data` architecture follows several important principles.

## 1. 🧪 Data generation is separate from system interaction

Factories and builders prepare data **in memory**.

They do not:

- make HTTP requests
- access WooCommerce
- access the database
- create pytest fixtures
- perform cleanup
- depend on test execution state

They produce a plain Python dictionary.

For example:

```python
dict[str, Any]
```

This is a **blueprint** for a resource, not the resource itself.

A useful mental model is:

> **Factory / Builder cook the recipe. Provisioner turns on the stove.**

---

## 2. 🧩 Domain models remain domain models

Pydantic models belong to their respective domain.

For example:

```text
EcommerceAPI/src/
└── customers/
    └── models/
        └── customer_model.py
```

`CustomerModel` represents the structure of a customer returned by the API.

It is not a replacement for the test-data factory.

The distinction is:

```text
CustomerModel
    ↓
"What does a valid Customer API object look like?"

CustomerFactory / CustomerBuilder
    ↓
"How do I generate data with which I can create a Customer?"
```

This prevents the test-data layer from creating competing versions of the
domain model.

---

# 🧪 Test Data Architecture

The architecture is composed of the following responsibilities:

| Component | Responsibility | Network Call? |
|---|---|---:|
| **Factory** | Generate valid default data | ❌ |
| **Builder** | Customize data for a scenario | ❌ |
| **Provisioner** | Create/update real system state | ✅ |
| **Ownership** | Track who owns a resource | ❌ |
| **Seeds** | Provide stable environment baseline | Usually setup-time |
| **Cleanup** | Remove only resources owned by the test | ✅ |
| **Fixtures** | Provide pytest-facing lifecycle/interface | Indirectly |
| **Helper/API** | Execute domain/system operations | ✅ |

The architecture is intentionally layered rather than placing all
responsibilities in one fixture or helper.

---

# The Complete Pipeline

At a high level, valid test-data creation follows this lifecycle:

```text
                         TEST
                           │
                           ▼
                       FIXTURE
                           │
                           ▼
                       BUILDER
                           │
                           ▼
                       FACTORY
                           │
                           ▼
                 In-memory test data
                    dict[str, Any]
                           │
                           ▼
                     PROVISIONER
                           │
                           ▼
                    DOMAIN HELPER
                           │
                           ▼
                      DOMAIN API
                           │
                           ▼
                       WOOCOMMERCE
                           │
                           ▼
                  Created server object
                           │
                           ▼
                 Ownership registration
                           │
                           ▼
                         TEST
                           │
                           ▼
                        CLEANUP
```

The important architectural boundary is between **data preparation** and
**real system state**.

The test-data layer prepares the data:

```text
Builder → Factory
```

The provisioning/API layer creates real state:

```text
Provisioner → Helper → API → WooCommerce
```

The pytest fixture connects these responsibilities and owns the setup
lifecycle:

```text
Fixture → Builder → Factory → Provisioner → Helper/API
                         ↓
                  validated response
                         ↓
                  ownership registration
                         ↓
                     clean dict
```

---
# 🔄 The Core Creation Flow

For any supported domain, the fundamental creation flow can be understood as
three major responsibilities: data preparation, system provisioning, and pytest
lifecycle management. Customer is used below as the clearest concrete example.

| Layer | Responsibility | Network Call? | Output |
|---|---|---:|---|
| **1. Builder / Factory** | Generate and customize valid creation data | ❌ No | Python dictionary |
| **2. Provisioner → Helper / API** | Cross the system boundary and execute the request against WooCommerce | ✅ Yes | `HttpResponse` / API response |
| **3. Fixture** | Validate setup, register ownership, and expose clean data to the test | Indirectly | Verified Python dictionary |

```text
════════════════════════════════════════
        DATA PREPARATION WORLD
════════════════════════════════════════

Test
 ↓
Builder
 ↓
Factory
 ↓
Python dict in memory

════════════════════════════════════════
        SYSTEM / REAL WORLD
════════════════════════════════════════

Provisioner
 ↓
Helper
 ↓
API
 ↓
HTTP
 ↓
WooCommerce
```

### 🧠 The mental model
This boundary is one of the main reasons the architecture exists

**Factory**
>"Give me the minimum valid Customer creation data."

**Builder**
>"Start with the mandatory defaults and add what this scenario needs."

**Provisioner**
>"Take this prepared Customer and create it in the real system."

**StateBuilder**
>"I already have a Customer. Tell me only what should change."

**StateProvisioner**
>"Take those changes and apply them to this existing Customer."

**Ownership Registry**
>"Remember which real resources this test created and still owns."

---

### Layer 1 — Builder / Factory

Creates a payload entirely in memory.

Example:

```python
customer_data = (
    CustomerBuilder()
    .with_name("John", "Smith")
    .without_billing()
    .build()
)
```

No HTTP request occurs.

The result is simply data:

```python
{
    "email": "...",
    "password": "...",
    "first_name": "John",
    "last_name": "Smith",
    "billing": {},
}
```

### Layer 2 — Provisioner → Helper / API

The prepared data crosses the system boundary through the **Provisioner**.

The provisioner receives the Builder/Factory output, delegates the actual
domain operation to the existing Helper/API architecture, and returns the
resulting `HttpResponse` to the fixture.

Conceptually:

```python
customer_data = CustomerBuilder().build()
response = customer_provisioner.provision(customer_data)
```

Internally, the Provisioner delegates to the existing domain helper:

```python
response = customer_helper.create_customer(
    return_http_response=True,
    **customer_data,
)
```

This is where the physical network operation occurs.

### Layer 3 — Fixture

The pytest fixture acts as the test-facing gatekeeper.

It can:

1. build and provision the required valid data
2. verify the expected HTTP status
3. extract the response JSON
4. validate the resulting domain object
5. register the created resource for cleanup
6. return a clean object to the test

The test therefore does not need to understand raw HTTP response handling.

---

# 🏭 Factory

## Responsibility

The **Factory** generates the valid default data required to create a resource.

For the Customer domain, the Factory deliberately provides the **minimum valid
creation data**. Optional customer state is added by the Builder only when a
scenario requires it.

Its job is to answer:

> "Give me the minimum valid Customer creation data."

For example:

```python
customer = CustomerFactory().build()
```

returns the mandatory credentials:

```python
{
    "email": "...",
    "password": "...",
}
```

The same architectural principle applies to other domain factories, while the
exact mandatory fields are defined by each domain's API contract.

A factory should:

- generate valid defaults
- generate collision-resistant test data
- use shared generic data generators
- provide sensible mandatory domain defaults
- accept explicit overrides where appropriate
- return plain creation data
- remain independent from pytest
- remain independent from HTTP
- remain independent from the database
- remain independent from cleanup

A factory should **not**:

- call an API
- create database records
- delete resources
- access pytest fixtures
- register cleanup
- contain test lifecycle logic

Example:

```python
customer = CustomerFactory().build()
```

The result is data in memory.

### 🎯 Advantage:
>reusable, deterministic test-data generation.

It can be used by:

```text
REST
GraphQL
UI
```
without knowing about those technologies. Your CustomerFactory explicitly states this design goal.

---

# 🧩 Builder

## Responsibility

The **Builder** provides scenario-specific customization.

Its job is to answer:

> "Give me a customer with the mandatory defaults, then add the parts relevant to this scenario."

The CustomerBuilder starts with the minimum valid payload from CustomerFactory:

```python
CustomerBuilder().build()
```

which produces:

```python
{
    "email": "...",
    "password": "...",
}
```

Optional fields such as username, names, billing, and shipping are added only
when the scenario explicitly requests them.

Example:

```python
customer = (
    CustomerBuilder()
    .with_email("existing@example.com")
    .build()
)
```

Another example:

```python
customer = (
    CustomerBuilder()
    .with_name("John", "Smith")
    .without_billing()
    .build()
)
```

The builder collects overrides and delegates final data generation to the
factory.

This allows tests to remain expressive without manually constructing the
entire payload.

### 🎯 Advantage:
>tests stay readable.

Instead of:
```Python
{
    "email": "...",
    "password": "...",
    "username": "...",
    "first_name": "...",
    "last_name": "...",
    "billing": "...",
    "shipping": "..."
}
```
the test can say:

```Python
CustomerBuilder()
    .with_email("known@example.com")
    .without_billing()
    .build()
```

---

# 💭 StateBuilder
## Responsibility

The **StateBuilder** prepares a **partial state change for an existing resource**.

Its job is to answer:

> "I already have this resource. Which fields should change for my scenario?"

Unlike the normal Builder, the StateBuilder does **not** create a complete resource payload and does not use the Factory.

For example:

```python
customer_state = (
    CustomerStateBuilder()
    .with_email("updated@example.com")
    .with_first_name("QAUpdated")
    .build()
)
```

The result contains **only the fields that the scenario wants to change**:

```python
{
    "email": "updated@example.com",
    "first_name": "QAUpdated",
}
```

It does not generate unrelated fields such as:

```text
password
username
last_name
billing
shipping
```

Those fields already belong to the existing customer and should remain untouched unless the scenario explicitly asks to change them.

### 🎯 Advantage

> **StateBuilder describes what should change without recreating the resource.**

This is important for update scenarios because it prevents accidental overwriting or regeneration of existing resource state.

The distinction is:

```text
CustomerBuilder
    ↓
Creation payload
    ↓
Create a NEW customer


CustomerStateBuilder
    ↓
Partial state change
    ↓
Update an EXISTING customer
```

## 🧩 Customer Builder vs Customer State Builder

The customer domain has two intentionally different builder concepts.

### `CustomerBuilder`

`CustomerBuilder` prepares **scenario-specific creation data for a new customer**.
It starts with the minimum valid customer data from `CustomerFactory` and adds optional fields only when the scenario requires them.

```python
customer_data = (
    CustomerBuilder()
    .with_email("known@example.com")
    .build()
)
```

```text
CustomerBuilder
      ↓
CustomerFactory
      ↓
final creation payload
      ↓
CustomerProvisioner
      ↓
new customer
```

### `CustomerStateBuilder`

`CustomerStateBuilder` prepares **partial state changes for an existing
customer**. It does not call a factory and does not generate unrelated fields.

```python
customer_state = (
    CustomerStateBuilder()
    .with_first_name("QAUpdated")
    .with_email("updated@example.com")
    .build()
)
```

Result:

```python
{
    "first_name": "QAUpdated",
    "email": "updated@example.com",
}
```

```text
CustomerStateBuilder
      ↓
partial state/change
      ↓
CustomerStateProvisioner
      ↓
existing customer
```

The distinction is deliberate:

> **CustomerBuilder answers: "What should this new customer look like?"**

> **CustomerStateBuilder answers: "What should change on this existing customer?"**

A state builder must not silently generate a complete customer or overwrite
fields that the scenario did not ask to change.


### 💡 Why use a Builder?

Imagine a test for duplicate email handling.

The important piece of data is the email:

```python
.with_email(existing_email)
```

The test should not have to manually construct unrelated fields such as:

- generated password
- username, unless the scenario needs a specific username
- first/last name, unless the scenario needs names
- billing address, unless the scenario needs billing state
- shipping address, unless the scenario needs shipping state

The mandatory credentials are supplied by the Factory, while optional customer
state is made explicit through the Builder when it matters to the scenario.

---

# 🎯 "Only Care About What Matters"

This is one of the most important principles in the architecture.

A test should make its intent visible.

### Bad

```python
customer = {
    "email": existing_email,
    "password": "Password123!",
    "username": "test_user_123",
    "first_name": "John",
    "last_name": "Smith",
    "billing": {...},
    "shipping": {...},
}
```

The reader has to determine which part matters.

### Better

```python
customer = (
    CustomerBuilder()
    .with_email(existing_email)
    .build()
)
```

The test communicates:

> "The email is the important part of this scenario."

Everything else is generated automatically.

This becomes especially valuable as the test suite grows.

---

# 🧰 Generic Data Utilities

Generic random-data generation belongs in the shared utility layer.

For example:

```text
EcommerceAPI/src/utils/
└── generic_utilities.py
```

The utility layer should provide **generic primitives**, such as:

```python
generate_random_email()
generate_random_password()
generate_random_first_name()
generate_random_last_name()
generate_random_username()
generate_random_phone()
generate_random_city()
generate_random_state_code()
generate_random_postcode()
generate_random_street_address()
generate_random_address()
```

It can also contain already-existing generators such as:

```python
generate_random_string()
generate_random_combination()
safe_product_name()
generate_random_coupon_code()
```

The important distinction is:

```text
Generic Utility
    ↓
"Generate a random city."

Customer Factory
    ↓
"Use that city as part of a WooCommerce customer address."

Product Factory
    ↓
"Use generic generators to construct a product."

Order Factory
    ↓
"Use generic generators to construct order-related data."
```

The utility layer should not become a collection of
`generate_random_customer()` or `generate_random_product()` functions.

That domain composition belongs in the factories.

---

# 🧩 Builder + Factory Relationship

The relationship can be visualized as:

```text
             Generic Utilities
                    │
                    ▼
             CustomerFactory
             ┌───────────────┐
             │ mandatory     │
             └───────┬───────┘
                     │
                     ▼
             CustomerBuilder
             ┌───────────────┐
             │ scenario      │
             │ additions     │
             └───────┬───────┘
                     │
                     ▼
              Customer Data
               dict[str, Any]
```

The builder should not duplicate the factory's generation logic.

The factory should not contain test-specific scenario logic.

This separation keeps both components reusable.

---

# 🚀 Provisioner

## Responsibility

The **Provisioner** crosses the boundary from prepared data to real system
state.

Its job is to answer:

> "Take this already-prepared test data and make it exist in the system in the required state."

For example:

```text
CustomerBuilder
      ↓
customer_data
      ↓
CustomerProvisioner
      ↓
CustomersHelper
      ↓
CustomersApi
      ↓
WooCommerce
```

The provisioner:

- accepts data already prepared by the Factory/Builder;
- delegates the creation operation to the existing domain Helper/API layers;
- returns the framework `HttpResponse` to the fixture;
- does not generate or customize test data;
- does not validate the HTTP status;
- does not validate the response schema;
- does not register cleanup;
- does not access pytest fixtures or the database.

The **fixture** remains the gatekeeper for setup validation and ownership
registration.

The Provisioner deliberately does not perform raw HTTP requests when the
domain Helper/API already provide that capability.

### 🎯 Advantage:
>separates test-data preparation from real system interaction.

The Factory can stay completely offline.

The Provisioner is the controlled point where we cross:
```
Python
  ↓
network
```

---


# 🌐 StateProvisioner
## Responsibility

The **StateProvisioner** takes the partial state prepared by a StateBuilder and
applies it to an **existing resource in the real system**.

Its job is to answer:

> "Take these requested changes and apply them to this existing resource."

For example:

```python
customer_state = (
    CustomerStateBuilder()
    .with_email("updated@example.com")
    .with_first_name("QAUpdated")
    .build()
)

response = customer_state_provisioner.provision(
    customer_id,
    customer_state,
)
```

The flow is:

```text
Existing Customer
       ↓
CustomerStateBuilder
       ↓
Partial state/change
       ↓
CustomerStateProvisioner
       ↓
CustomersHelper / API
       ↓
WooCommerce
```

The StateProvisioner does **not**:

- generate test data;
- create a new resource;
- decide which fields should change;
- perform scenario-specific customization;
- own cleanup;
- replace the operation under test.

The StateBuilder decides **what should change**.
The StateProvisioner decides **how to apply that prepared change to the real system**.

### 🎯 Advantage

> **StateProvisioner separates preparing an update from executing that update.**

This keeps the same architectural boundary used by the creation flow:

```text
Builder / Factory
    ↓
prepare data

Provisioner
    ↓
create real state


StateBuilder
    ↓
prepare state change

StateProvisioner
    ↓
apply change to real state
```

# 👤 Ownership

## Responsibility

Creating a resource is not enough.

The framework must also know:

> "Who created this resource, and who is responsible for removing it?"

This is the purpose of **Ownership**.

A resource created by a test should be considered **test-owned**.

A stable seed created during environment provisioning should generally not be
treated as a normal test-owned resource.

Conceptually:

```text
Seed Customer
    │
    └── Environment-owned
         └── Must survive normal test cleanup


Dynamic Customer
    │
    └── Test-owned
         └── Eligible for cleanup
```

Ownership is particularly important for:

- parallel test execution
- isolated test runs
- cross-domain resources
- UI/API combined tests
- preventing accidental deletion of seed data

### Parallel execution

The shared CI runner invokes pytest with `-n auto`, so any test can run beside
another test that targets the same application environment. A fresh factory or
builder payload must therefore become a test-owned resource when it is
provisioned, and its cleanup must use the recorded identity rather than a
shared name, fixed identifier, or broad search.

Stable seeds remain environment-owned. They provide a documented baseline but
must not be used as mutable working state for normal parallel tests.

### 🎯 Advantage:
>safe cleanup.

It prevents the dangerous concept of:
>"Delete every Customer we can find."

Instead:
>"Delete the Customers this test explicitly owns."


---

# 🧹 Cleanup

## Principle

Cleanup must remove **only resources owned by the test**.

This is a critical safety rule.

The framework should never blindly delete:

```text
"all customers created during setup"
```

or:

```text
"all customers matching a username pattern"
```

Instead, it should know which resources the current test created.

Conceptually:

```text
Test starts
    ↓
Create customer
    ↓
Register customer ID as owned
    ↓
Test runs
    ↓
Test finishes
    ↓
Cleanup owned customer
```

If the test creates:

```text
Customer A
Product B
Coupon C
```

the ownership registry should know that these resources belong to that test
and can therefore be cleaned up.

### Cleanup coverage and limits

The ownership registry holds explicitly supplied entity/ID pairs in memory. It deduplicates IDs and records a manual deletion only for an ID it already owns. The teardown helper sends a force DELETE for each remaining registered ID. WordPress products seeded by SKU and UI customer accounts seeded by username never enter the registry during setup. Reading a seed or logging in as a seeded customer also leaves it outside the registry. **The registry trusts the caller**: registering an existing seed ID by mistake makes it eligible for deletion. There is no seed-ID exclusion list, database rollback, or reset of edits to existing records.

The following paths matter when inspecting a reused database:

| Path | Records outside automatic cleanup |
|---|---|
| [GraphQL category filter](../../tests/products/graphql/test_filter_products.py) | The test registers its product, but creates a product category without registering or deleting the category. |
| [UI checkout](../../tests/ui/tests/shopping/checkout/test_customer_checkout.py) | Three checkouts place real orders. The API fixtures register the products and customers. The tests do not register the resulting order IDs. |
| [UI product reviews](../../tests/ui/tests/catalog/test_product_review.py) | The product is registered. Review/comment IDs are never registered or counted, so the fixture summary cannot verify any deletion WooCommerce or WordPress performs with the parent product. |
| [Customer deletion](../../tests/customers/api/test_customer_deletion.py), [GraphQL product deletion](../../tests/products/graphql/test_delete_product.py) and [GraphQL error handling](../../tests/products/graphql/test_product_error_handling.py) | These include cases that create a record and perform their own delete without a fallback registration. A failure before that delete can leave the record. Other customer deletion cases register first and mark deleted after the API confirms deletion. |
| [Raw duplicate coupon POST](../../tests/coupons/api/test_create_coupons.py) and other negative creation tests | The valid prerequisite is tracked when created through a fixture. The raw request expects rejection. An unexpected successful creation is outside the registry. |

Even on the normal fixture path, WooCommerce can commit a record before its ID reaches the registry. For example, a response can be lost or validation can fail. UI customer registration has a similar window between submitting the form and resolving the new customer by its unique email.

With xdist each worker owns its own fixture instances and teardown. An assertion failure normally allows those fixtures to finish. A handled interrupt may also allow teardown. A killed process, lost worker or unavailable API may leave records behind. A replacement worker starts with an empty registry. Inspect the affected run and exact IDs before taking any cleanup action. See the [fixture scope and outcome table](../../tests/README.md#when-test-records-are-deleted).

The controller combines registered IDs and outcome counts from workers that finish teardown. This produces one session report for all entities. Deletion remains the responsibility of the API module and UI function fixtures.

---

# 🌱 Seeds

## Responsibility

**Seeds** provide the stable baseline required by the test environment.

The [baseline provisioning guide](../../scripts/data/README.md) lists the
WooCommerce product SKUs, customer roles and fields that setup refreshes.
Add environment-level provisioning scripts under `scripts/data/`. Keep the
records they create outside the per-test cleanup registry.

Examples include:

- predefined UI customer personas
- baseline products
- environment configuration data
- users required for authentication scenarios

Seeds are different from dynamic test data.

For example:

```text
Environment Setup
       │
       ├── UI_CUSTOMER_USERNAME
       ├── UI_CUSTOMER_NO_ADDRESS_USERNAME
       └── UI_CUSTOMER_PROFILE_USERNAME
```

These are stable personas used by UI scenarios.

They should survive normal test cleanup.

#### 🌱 Seed vs Dynamic Data

| Data | Purpose | Lifecycle |
|---|---|---|
| **Seed** | Stable environment baseline | Created by environment setup |
| **Factory data** | Fresh scenario data | Generated per test/use |
| **Provisioned data** | Real system state | Created by test/provisioner |
| **Owned data** | Resources created by a test | Eligible for cleanup |

This distinction prevents the cleanup layer from destroying the environment
that the UI suite depends on.

---

# 🧪 Fixtures

## Responsibility

Fixtures provide the **pytest-facing interface**.

They should hide infrastructure details from tests.

For example, a test should ideally be able to write:

```python
def test_customer_can_be_created(create_valid_customer):
    customer = create_valid_customer()
```

rather than manually handling:

```python
response = ...
assert response.status_code == 201
payload = response.json()
validate(...)
register_for_cleanup(...)
```

The fixture is the lifecycle boundary between pytest and the underlying
test-data architecture.

For the current customer implementation, `create_valid_customer` performs:

```text
Fixture
   ↓
CustomerBuilder
   ↓
CustomerFactory
   ↓
CustomerProvisioner
   ↓
CustomersHelper
   ↓
CustomersApi
   ↓
WooCommerce
   ↓
HttpResponse
   ↓
201 validation
   ↓
response-body/domain validation
   ↓
ownership registration
   ↓
validated customer dict
```

The fixture does not generate customer data itself and does not rely on
`CustomersHelper` to generate credentials.

---

# 🧪 Fixtures Are Not the Factory

A common architectural mistake is to put everything into `conftest.py`.

That eventually produces large fixtures containing:

- random data generation
- payload construction
- HTTP requests
- validation
- cleanup
- scenario-specific logic

This architecture intentionally avoids that.

Instead:

```text
Fixture
   │
   ├── lifecycle/interface
   │
   ▼
Provisioner
   │
   ├── system state
   │
   ▼
Helper/API
   │
   ├── HTTP
   │
   ▼
WooCommerce
```

while:

```text
Builder
   │
   ▼
Factory
   │
   ▼
Generic Utilities
```

remain responsible for data preparation.

---

# ❌ Negative Testing

The separation is especially valuable for negative tests.

A happy-path fixture may deliberately guarantee valid data.

A negative test often needs to violate one specific rule.

For example:

```python
customer_data = (
    CustomerBuilder()
    .with_email("not-an-email")
    .build()
)
```

The builder can prepare the scenario data without automatically provisioning
it.

The test can then send the intentionally invalid payload through the
appropriate lower-level API path.

This means the data-preparation architecture does not force every test through
a "valid customer" fixture.

---

# 🌐 Reuse Across REST, GraphQL and UI

One of the major benefits of keeping factories and builders independent from
the network is reuse.

The same customer blueprint can be used by:

```text
                 CustomerBuilder
                        │
              ┌─────────┼─────────┐
              │         │         │
              ▼         ▼         ▼
            REST     GraphQL     UI
              │         │         │
              ▼         ▼         ▼
          WooCommerce / WordPress
```

For example, the same builder can prepare:

```python
customer = (
    CustomerBuilder()
    .with_name("John", "Smith")
    .build()
)
```

REST can provision it through the API.

GraphQL can provision or manipulate it through GraphQL.

Playwright can use the same data to populate UI fields.

The builder does not care which system eventually consumes the data.

This is possible precisely because the builder does **not** contain network
logic.

---

# 🔄 Cross-System Test Data

This architecture also supports tests where one interface prepares the data
and another interface consumes it. This is a supported capability, not a
requirement that one transport must always provision another transport's tests.

For example:

```text
REST API
   │
   │ provision customer
   ▼
WooCommerce
   │
   │ customer now exists
   ▼
Playwright UI
   │
   │ log in / browse / checkout
   ▼
UI assertion
```

The test-data layer should make this possible without coupling the data
generation itself to either REST or UI.

---

# 👤 Example: Customer Creation

A simplified conceptual flow:

```python
customer_data = (
    CustomerBuilder()
    .with_name("John", "Smith")
    .without_billing()
    .build()
)

customer = customer_provisioner.provision(customer_data)
```

Internally:

```text
CustomerBuilder
      │
      ▼
CustomerFactory
      │
      ▼
generic_utilities
      │
      ▼
dict[str, Any]
      │
      ▼
CustomerProvisioner
      │
      ▼
CustomersHelper
      │
      ▼
CustomersApi
      │
      ▼
WooCommerce
```

After creation:

```text
WooCommerce
      │
      ▼
API response
      │
      ▼
CustomerModel / validators
      │
      ▼
ownership registration
      │
      ▼
test receives verified data
```

---

# 📁 Current Package Structure

The test-data package now contains the shared architecture plus the domain
components that have been justified by real test scenarios.

The current structure is:

```text
EcommerceAPI/src/test_data/
├── builders/
│   ├── customers/
│   │   ├── customer_builder.py
│   │   └── customer_state_builder.py
│   ├── products/
│   │   └── product_builder.py
│   └── coupons/
│       ├── coupon_builder.py
│       └── coupon_state_builder.py
│
├── factories/
│   ├── customers/
│   │   └── customer_factory.py
│   ├── products/
│   │   └── product_factory.py
│   └── coupons/
│       └── coupon_factory.py
│
├── ownership/
│   └── resource_ownership.py
│
├── provisioning/
│   ├── customers/
│   │   ├── customer_provisioner.py
│   │   └── customer_state_provisioner.py
│   ├── products/
│   │   └── product_provisioner.py
│   └── coupons/
│       ├── coupon_provisioner.py
│       └── coupon_state_provisioner.py
│
└── seeds/
```

Customer remains the **reference implementation**, especially for the
creation/state distinction and the state-preparation pattern.

Products and Coupons now demonstrate that the architecture is applied
incrementally rather than copied mechanically. Each domain receives only the
components justified by its real test-data requirements.

The current implementation status is therefore:

```text
Customer
    → Factory + Builder + State Builder
    → Provisioner + State Provisioner
    → fixture integration
    → ownership / cleanup
    → reference implementation

Product
    → Factory + Builder
    → Provisioner
    → fixture integration
    → ownership / cleanup
    → implemented creation-data pattern

Coupon
    → Factory + Builder + State Builder
    → Provisioner + State Provisioner
    → fixture integration
    → ownership / cleanup
    → implemented creation/state pattern

Order
    → not yet migrated
    → investigate when real test-data requirements justify it
```

This is an **implementation snapshot**, not a requirement that every future
domain must contain every component.

That distinction is intentional:

```text
Real domain requirements
          ↓
   Investigate the domain
          ↓
Add only justified components
          ↓
Keep the common architecture consistent
```

This keeps the test-data architecture consistent without creating speculative
abstractions.

---
# 🔗 GraphQL Test Data Strategy

The shared test-data architecture is deliberately **transport-independent**.

Factories and Builders prepare valid domain data in memory. They do not know
whether the data will eventually be consumed by REST, GraphQL, or Playwright.

For example:

```text
ProductBuilder
      ↓
ProductFactory
      ↓
in-memory Product data
      ↓
┌─────────────┬──────────────┬─────────────┐
│    REST     │   GraphQL    │     UI      │
└─────────────┴──────────────┴─────────────┘
```

This does **not** mean that every GraphQL test should provision its Product
through the REST Product Provisioner.

## Why GraphQL tests create Products through GraphQL

For the current Product GraphQL integration suite, when a Product is required
as a prerequisite and GraphQL can create it, the preferred approach is to use
the GraphQL `createProduct` mutation:

```text
GraphQL createProduct
        ↓
real WooCommerce Product
        ↓
GraphQL query / mutation under test
        ↓
assertions
```

This keeps the GraphQL scenario inside the GraphQL interface and avoids adding
an unnecessary REST dependency:

```text
REST Product Provisioner
        ↓
REST API
        ↓
WooCommerce
        ↓
GraphQL
```

The GraphQL test is therefore testing the GraphQL API as an integrated
interface rather than using REST as an unrelated setup mechanism.

This is particularly useful for the Product CRUD workflow:

```text
CREATE → READ
CREATE → UPDATE → READ
CREATE → DELETE → READ
```

The Product is created by the test itself, so the test remains independent of
arbitrary records already present in the database.

## The Factory/Builder is still reused

Choosing GraphQL for system provisioning does **not** require a separate
GraphQL-specific test-data hierarchy.

The existing domain Factory/Builder remains responsible for preparing data:

```text
ProductBuilder
      ↓
ProductFactory
      ↓
Product creation data
      ↓
GraphQL createProduct
```

The Factory and Builder do not make the GraphQL request. They simply provide
the data that the GraphQL operation needs.

Therefore, the framework does **not** need speculative components such as:

```text
GraphQLProductFactory
GraphQLProductBuilder
GraphQLProductProvisioner
```

unless a real future requirement justifies them.

## REST-to-GraphQL provisioning is still valid

The architecture also supports cross-interface tests:

```text
REST
  ↓
WooCommerce state
  ↓
GraphQL
  ↓
operation under test
```

This can be appropriate when:

- the required state cannot be created through GraphQL;
- the scenario intentionally verifies GraphQL against state created by REST;
- using REST provides a genuine isolation or setup benefit.

The decision is therefore based on the **purpose of the test**, not on a rule that
one transport must always provision another transport's tests.

> **Factory/Builder prepare domain data. The interface under test should normally
> establish its own prerequisite state when that gives the test meaningful
> integrated coverage. Cross-interface provisioning remains available when the
> scenario actually requires it.**

This preserves the reusable test-data architecture while keeping GraphQL tests
focused on GraphQL behavior.

# 🔌 Relationship With Domain Code

The test-data layer sits beside, rather than inside, the domain model layer.

```text
EcommerceAPI/src/
│
├── customers/
│   ├── api/
│   ├── dao/
│   ├── helpers/
│   ├── models/
│   └── validators/
│
├── products/
├── orders/
├── coupons/
│
├── test_data/
│   ├── builders/
│   ├── factories/
│   ├── ownership/
│   ├── provisioning/
│   └── seeds/
│
└── utils/
    └── generic_utilities.py
```

The responsibilities are deliberately different:

```text
Domain Layer
    → How the application/domain behaves and is represented.

Test Data Layer
    → How tests prepare the data and state they need.

Generic Utilities
    → How reusable primitive random values are generated.
```

---

# 🧠 Object Mother vs Factory + Builder

The terminology is worth understanding.

## 👩‍🔧 Object Mother

An **Object Mother** is a test-data pattern where reusable methods provide
preconfigured objects for common scenarios.

For example:

```python
customer = TestCustomers.standard_customer()
```

or:

```python
customer = TestCustomers.customer_without_address()
```

This can be very useful when a test suite has well-known personas.

## 🏭 Factory

A **Factory** focuses on creating valid objects/data.

```python
customer = CustomerFactory().build()
```

The factory usually owns the defaults and valid-data generation rules.

## 🧩 Builder

A **Builder** provides fluent or structured customization.

```python
customer = (
    CustomerBuilder()
    .with_email(existing_email)
    .without_billing()
    .build()
)
```

### This Project

This project is primarily using the:

> **Data Factory + Builder pattern**

with additional:

- Provisioner
- Ownership
- Seed
- Cleanup
- Fixture

layers.

Some stable personas may also resemble the Object Mother concept, especially
when the framework exposes predefined environment-level test identities.

The patterns are not mutually exclusive.

---

# 🚫 What Each Layer Must Not Do

Keeping boundaries explicit is important.

| Layer | Must Not |
|---|---|
| **Generic Utilities** | Know about customers, WooCommerce, pytest, or APIs |
| **Factory** | Make network/database calls or manage cleanup |
| **Builder** | Make network/database calls or own test lifecycle |
| **Provisioner** | Reimplement generic random-data generation |
| **Helper/API** | Become the test-data factory |
| **Ownership** | Generate test data |
| **Seeds** | Be treated as disposable test-owned resources |
| **Fixture** | Become a giant data-generation/HTTP implementation |
| **Domain Model** | Become a test-data factory |

These boundaries prevent responsibilities from slowly leaking between layers.

---

# 📐 Design Rules

The following rules should guide future development.

### Rule 1 — Tests express intent

Prefer:

```python
CustomerBuilder().with_email(existing_email).build()
```

over a large manually constructed payload when only the email matters.

### Rule 2 — Defaults are automatic

Tests should not have to specify irrelevant data.

### Rule 3 — Explicit overrides always win

If a test supplies a value, the factory must respect it.

### Rule 4 — Data preparation is pure

Factory and builder operations should prepare data in memory.

### Rule 5 — Network interaction belongs below the test-data preparation layer

Provisioning belongs to the provisioner/helper/API architecture.

### Rule 6 — Ownership is explicit

Only resources owned by a test should be eligible for normal cleanup.

### Rule 7 — Seeds are protected

Environment-level seed data must not be accidentally deleted by test cleanup.

### Rule 8 — Reuse generic generators

Do not introduce multiple random-data libraries for the same purpose.

Generic utilities should provide reusable primitives; factories should compose
them.

### Rule 9 — Do not over-generalize

Add a generic utility when a real reusable need exists.

Do not create abstractions merely because a future domain might need them.

### Rule 10 — Keep domain models canonical

Do not create competing Pydantic models inside `test_data` when an existing
domain model already represents the relevant API contract.

---

# 📊 Current Implementation Status

The **Customer domain is the reference implementation** for this architecture,
but the pattern is no longer Customer-only.

The following domains now have implemented test-data components:

| Domain | Factory | Builder | State Builder | Provisioner | State Provisioner | Fixture / Cleanup |
|---|---:|---:|---:|---:|---:|---:|
| **Customer** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Product** | ✅ | ✅ | — | ✅ | — | ✅ |
| **Coupon** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Order** | — | — | — | — | — | — |

The absence of a component is intentional. The architecture does not require
every domain to implement every pattern.

### Customer

Customer remains the strongest reference because it demonstrates both
creation and existing-resource state preparation:

```text
New Customer
    ↓
CustomerBuilder
    ↓
CustomerFactory
    ↓
CustomerProvisioner
    ↓
WooCommerce

Existing Customer
    ↓
CustomerStateBuilder
    ↓
CustomerStateProvisioner
    ↓
WooCommerce
```

The operation under test remains visible in the test. A State Provisioner is
used to establish prerequisite state, not to hide the API operation that the
test is actually verifying.

### Product

Product demonstrates the creation-data pattern:

```text
ProductBuilder
    ↓
ProductFactory
    ↓
ProductProvisioner
    ↓
WooCommerce
```

Its implementation is intentionally smaller than Customer because the current
Product test scenarios do not require a Product State Builder or State
Provisioner.

### Coupon

Coupon demonstrates both creation and existing-resource state preparation:

```text
New Coupon
    ↓
CouponBuilder
    ↓
CouponFactory
    ↓
CouponProvisioner
    ↓
WooCommerce

Existing Coupon
    ↓
CouponStateBuilder
    ↓
CouponStateProvisioner
    ↓
WooCommerce
```

The Coupon fixture follows the same lifecycle-gatekeeper principle established
by Customer and Product: the fixture receives the provisioning response,
validates setup, registers ownership, and returns clean validated data.

The public fixture contract remains simple:

```python
coupon = create_valid_coupon()
```

The important architectural rule is:

> **Reuse the established pattern where the domain needs it; do not add
> components merely to make domains structurally identical.**

# 🛣️ Development Strategy

The architecture is implemented incrementally.

The current progression is:

```text
1. Architecture contract                    ✅
       ↓
2. Customer Factory                         ✅
       ↓
3. Customer Builder                         ✅
       ↓
4. Customer Provisioner                     ✅
       ↓
5. Ownership / Cleanup integration          ✅
       ↓
6. Customer fixture integration             ✅
       ↓
7. CustomersHelper refactor                 ✅
       ↓
8. Customer State Builder                   ✅
       ↓
9. Customer State Provisioner               ✅
       ↓
10. First real Customer state-update test   ✅
       ↓
11. Product test-data investigation         ✅
       ↓
12. Product Factory / Builder / Provisioner  ✅
       ↓
13. Coupon test-data investigation           ✅
       ↓
14. Coupon Factory / Builder / Provisioner   ✅
       ↓
15. Coupon state preparation                 ✅
       ↓
16. Order test-data investigation            ← next
       ↓
17. Cross-domain / REST / GraphQL / UI work
```

The important lesson from the Customer, Product, and Coupon work is that the
architecture is a **decision framework**, not a fixed checklist.

Customer established the reference pattern. Product demonstrated that a domain
can use only the creation path when that is sufficient. Coupon demonstrated
that the state-preparation pattern can be reused where real scenarios require
it.

Future domains should therefore be investigated before their components are
designed.

The rule remains:

> **Do not create a Factory, Builder, State Builder, Provisioner, or State
> Provisioner merely because another domain has one. Create it when the domain's
> real test scenarios justify it.**

# 🧠 Example Mental Model for New Contributors

When deciding where new code belongs, ask:

### "I need a random value."

→ **Generic Utility**

```python
generate_random_phone()
```

### "I need a valid resource creation payload."

→ **Factory**

```python
CustomerFactory().build()
```

The same principle applies to `ProductFactory` and `CouponFactory`.

### "I need a resource payload with one special condition."

→ **Builder**

```python
CustomerBuilder().without_billing().build()
```

The Builder customizes creation data; it does not provision the resource.

### "I need to change specific fields on an existing resource."

→ **State Builder**, when that domain has a real state-preparation requirement.

```python
(
    CustomerStateBuilder()
    .with_first_name("QAUpdated")
    .with_email("updated@example.com")
    .build()
)
```

This produces only the state that should change. It does not generate a new
resource.

### "I need the prepared resource to actually exist in WooCommerce."

→ **Provisioner**

```python
customer_provisioner.provision(customer_data)
```

The same role is fulfilled by `ProductProvisioner` or `CouponProvisioner`
for their respective domains.

### "I need an existing resource to have prerequisite state."

→ **State Provisioner**, when that domain provides one.

```python
customer_state_provisioner.provision(
    customer_id,
    customer_state,
)
```

### "I need a valid resource through the normal pytest setup lifecycle."

→ **Domain fixture**

```python
customer = create_valid_customer()
```

For the Coupon domain, the equivalent contract is:

```python
coupon = create_valid_coupon()
```

The fixture remains the pytest-facing lifecycle gatekeeper.

### "I need to know whether the test is responsible for deleting it."

→ **Ownership**

```text
test-owned → cleanup eligible
seed-owned → protected
```

### "I need pytest to manage the lifecycle."

→ **Fixture**

```python
def test_something(create_valid_customer):
    ...
```

This mental model should make the architecture approachable for both
experienced engineers and newcomers.

---

# 📌 Summary

The `test_data` architecture exists to solve a fundamental automation problem:

> **Tests need realistic, isolated, maintainable data without becoming
> responsible for constructing and managing every detail themselves.**

The project separates this problem into explicit responsibilities:

```text
┌──────────────────────────────────────────────────────────┐
│                    TEST SCENARIO                         │
└──────────────────────────┬───────────────────────────────┘
                           │
                           ▼
                    ┌─────────────┐
                    │   Fixture   │
                    │ lifecycle   │
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │   Builder   │
                    │ customization│
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │   Factory   │
                    │ valid data  │
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │  Utilities  │
                    │ primitives  │
                    └─────────────┘

                           │
                           │ data
                           ▼

                    ┌─────────────┐
                    │Provisioner  │
                    │real state   │
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │Helper / API │
                    │HTTP         │
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │ WooCommerce │
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │ Ownership   │
                    │ + Cleanup   │
                    └─────────────┘
```

The result is a test-data system that is:

- readable
- reusable
- composable
- isolated
- maintainable
- safe for cleanup
- suitable for parallel execution
- reusable across REST, GraphQL, and UI automation
- understandable to new contributors

This document is intentionally a **living architecture document**. As the
test-data system evolves, examples, responsibilities, package structure, and
rules should be updated here so that the README remains the authoritative
guide for the `test_data` feature.
