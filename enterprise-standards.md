# Enterprise Engineering Standards

> **Fictional client standards.** These standards belong to a fictional financial-services client and exist for the `banking-sdd-lab` learning repository. They do not represent any real organization's policy and impose no regulatory or compliance obligations.

These standards apply to every change in this repository. **MUST** is mandatory. **SHOULD** is expected unless there is a stated reason to deviate. **MAY** is optional. Any deviation from a MUST requires explicit approval and a note in the relevant spec or change description.

---

## 1. Architecture

- **A1.** The application MUST keep three layers with one-way dependencies: **API (routers) → services (business logic) → data access (repositories/DB)**. Routers MUST NOT query the database directly, and data-access code MUST NOT contain business rules.
- **A2.** The frontend MUST talk to the backend only through its documented REST API. It MUST NOT duplicate business rules beyond input convenience checks, which the server repeats.
- **A3.** Code SHOULD be organized by feature or domain (for example, accounts and cards), with shared infrastructure (config, DB session, error handling) in one common location.
- **A4.** New abstractions (base classes, interfaces, factories, generic repositories, plugin mechanisms) MUST NOT be introduced until at least two real use cases need them. Prefer plain functions and simple classes.
- **A5.** New frameworks, services, or infrastructure components (queues, caches, ORMs, build tools) MUST NOT be added without explicit approval.
- **A6.** Changes SHOULD follow existing patterns in the codebase. Inconsistencies found SHOULD be raised, not silently "fixed" outside the change's scope.

## 2. API and Integration

- **B1.** Endpoints MUST use resource-oriented, plural, lowercase paths (for example, `/api/v1/accounts/{account_id}/cards`) under a versioned prefix `/api/v1`.
- **B2.** HTTP methods MUST match semantics: `GET` read (no side effects), `POST` create or action, `PUT`/`PATCH` update, `DELETE` remove.
- **B3.** Status codes MUST be used consistently: `200` OK, `201` created, `204` no content, `400`/`422` invalid input, `401` unauthenticated, `403` forbidden action, `404` not found **or not owned by the caller**, `409` state conflict, `500` unexpected error.
- **B4.** Every request body, query parameter, and response MUST be defined with explicit Pydantic models. Endpoints MUST NOT accept or return untyped dictionaries or ORM objects directly.
- **B5.** Response models MUST expose only the fields the client needs. Internal identifiers, audit fields, and sensitive values MUST NOT leak through serialization.
- **B6.** All errors MUST use a single JSON error shape: `{"error": {"code": "<MACHINE_CODE>", "message": "<human-readable>", "details": [...]}}`. Error codes MUST be stable, UPPER_SNAKE_CASE strings documented in the relevant technical plan or API contract.
- **B7.** Error responses MUST NOT expose stack traces, SQL, file paths, or internal exception messages.
- **B8.** Each service module MUST own its data. Other features access that data through the owning service, not by querying its tables directly.
- **B9.** State-changing operations SHOULD be idempotent where the spec allows it (for example, repeating a request that sets a resource to a state it is already in returns its current state rather than an error), and the spec MUST state the intended behavior.

## 3. Security and Privacy

- **C1.** All data in code, fixtures, seed scripts, tests, and screenshots MUST be clearly fictional. Real customer data MUST NOT be used.
- **C2.** The system MUST NOT store, log, or transmit full card numbers (PAN), CVV/CVC, PINs, or plaintext passwords or other credentials. Cards MAY be represented by a masked number (last four digits only) and an internal identifier.
- **C3.** Every operation on a customer-owned resource MUST verify, in the service layer, that the resource belongs to the authenticated customer. Resources not owned by the caller MUST return `404`, so their existence is not revealed.
- **C4.** Authorization checks MUST be server-side. Client-supplied customer identifiers MUST NOT be trusted in place of the authenticated identity.
- **C5.** Configuration MUST be loaded from environment variables (optionally via a local `.env` file) through one settings module. Secrets MUST NOT be hard-coded.
- **C6.** `.env`, local database files, and any file containing secrets MUST be listed in `.gitignore` and MUST NOT be committed. A `.env.example` with placeholder values SHOULD document the required variables.
- **C7.** SQL MUST use parameterized queries or the ORM's query API. String-built SQL from user input is prohibited.
- **C8.** Frontend code MUST NOT insert untrusted data as HTML (for example, through `innerHTML`). Use `textContent` or safe DOM APIs.

## 4. Engineering

- **D1.** Python code MUST target the version pinned in the project configuration and follow PEP 8. It MUST pass the configured linter and formatter (Ruff is the default unless the project states otherwise).
- **D2.** Public functions and methods MUST have type hints. Modules SHOULD include a short docstring when their purpose is not obvious from their name.
- **D3.** Dependencies MUST be declared in the project's dependency file with pinned or bounded versions. New runtime dependencies require justification in the change description. Prefer the standard library and existing dependencies.
- **D4.** Environment-specific values (DB path, log level, ports, feature flags) MUST come from configuration, never from literals scattered through the code.
- **D5.** The application MUST use the standard `logging` module, not `print`. Logs SHOULD include a request or correlation identifier where available, and MUST NOT include the sensitive data listed in C2.
- **D6.** Expected business failures MUST be raised as domain-specific exceptions and mapped to the standard error shape (B6) in one central handler. Broad `except Exception` blocks MUST NOT swallow errors. If one is used, it MUST log and re-raise or translate the error.
- **D7.** Code SHOULD favor clarity over cleverness: small functions, descriptive names, no dead code or commented-out blocks, and comments that explain *why* rather than *what*.
- **D8.** Database schema changes MUST be applied through a repeatable, versioned mechanism (a migration or an idempotent init script) and MUST NOT require manual edits to the database.

## 5. Quality and Verification

- **E1.** Every change MUST include automated tests: **unit tests** for service-layer logic and **API tests** (via FastAPI's `TestClient` with pytest) for each new or changed endpoint.
- **E2.** Tests MUST cover the expected (positive) scenarios and the relevant negative ones: invalid input, missing resources, ownership violations, and invalid state transitions.
- **E3.** Tests MUST be deterministic and isolated. Each test run uses its own temporary or in-memory database with fictional fixtures, with no reliance on test ordering, network access, or the wall clock unless the clock is controlled.
- **E4.** The full existing test suite MUST pass before a change is considered complete. Tests MUST NOT be deleted, skipped, or weakened to make a change pass without explicit approval.
- **E5.** Each acceptance criterion in the governing spec SHOULD be traceable to at least one test (for example, by referencing the criterion in the test name or docstring).
- **E6.** A bug fix MUST include a regression test that fails without the fix.
- **E7.** Verification reports MUST state what was run (command and scope), the actual pass/fail counts, and any failures or skipped steps. Untested areas MUST be called out explicitly. Success MUST NOT be reported without evidence.
