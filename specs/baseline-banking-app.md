# Baseline Banking App Specification

**Status:** Approved
**Governing standards:** `enterprise-standards.md` (section references such as `A1` and `C3` point to that file)

Statements marked **[Assumption]** were not given in the request. They are reasonable defaults and can be changed before approval.

---

## 1. Purpose and Scope

A small, fictional digital banking portal that runs locally. It is the existing codebase that later SDD change requests will modify.

A single simulated customer can:

- View their profile on a dashboard.
- View their debit cards, with masked card numbers and statuses.
- Open the details of an individual card.
- Temporarily block an ACTIVE card and unblock a BLOCKED card.

All data is fictional (C1). There is no real authentication, payment processing, or banking integration.

---

## 2. Functional Behavior

### 2.1 Simulated customer identity

- The "authenticated" customer is set by the server-side environment variable `SIMULATED_CUSTOMER_ID`, which holds a customer's public ID. It is read through the settings module (C5).
- This is a development-only simulation for local use. It is not real authentication.
- The identity is resolved in one FastAPI dependency. That dependency is the only place that knows identity is simulated, so real authentication can replace it later without changing services.
- The client never supplies its own identity. A customer ID in a URL path identifies the *requested* resource and is checked against the authenticated identity (C4).
- If `SIMULATED_CUSTOMER_ID` is unset or does not match an existing customer, every customer endpoint returns `401 NOT_AUTHENTICATED`.

### 2.2 Identifiers

- Customers and cards are exposed through opaque public IDs (UUID strings). Database primary keys are never exposed (B5). **[Assumption]**
- Seed data uses fixed UUIDs so that tests and demos are deterministic.

### 2.3 API

All endpoints are under `/api/v1`. They take no request body and return JSON defined by explicit Pydantic models (B4).

| Method | Path | Purpose | Success |
|---|---|---|---|
| GET | `/api/v1/customers/me` | Profile of the authenticated customer | 200 `Customer` |
| GET | `/api/v1/customers/{customer_id}` | Customer profile | 200 `Customer` |
| GET | `/api/v1/customers/{customer_id}/cards` | Customer's debit cards | 200 `CardList` |
| GET | `/api/v1/customers/{customer_id}/cards/{card_id}` | One card's details | 200 `Card` |
| POST | `/api/v1/customers/{customer_id}/cards/{card_id}/block` | Block a card | 200 `Card` |
| POST | `/api/v1/customers/{customer_id}/cards/{card_id}/unblock` | Unblock a card | 200 `Card` |

The frontend calls `/customers/me` to learn the customer's `customer_id` and then uses it in the other paths. The `/me` route must be registered before `/{customer_id}`.

**Response models**

`Customer`:

| Field | Type | Example |
|---|---|---|
| `customer_id` | string (UUID) | `"3f6c…"` |
| `full_name` | string | `"Jordan Avery"` |
| `email` | string | `"jordan.avery@example.com"` |
| `customer_since` | date (ISO 8601) | `"2019-04-12"` |

`Card`:

| Field | Type | Example |
|---|---|---|
| `card_id` | string (UUID) | `"9b1e…"` |
| `product_name` | string | `"Everyday Debit"` |
| `masked_number` | string | `"**** **** **** 4821"` |
| `last_four` | string, 4 digits | `"4821"` |
| `status` | `"ACTIVE"` \| `"BLOCKED"` \| `"INACTIVE"` | `"ACTIVE"` |
| `expiry_month` | int, 1–12 | `8` |
| `expiry_year` | int, 4 digits | `2029` |
| `available_actions` | list of `"BLOCK"` \| `"UNBLOCK"` | `["BLOCK"]` |

`CardList`: `{"cards": [Card, ...]}`, in the order the cards were created. An empty list is valid.

`available_actions` is computed by the service layer from the business rules in section 3. The UI shows controls based on this field and does not re-derive the rules (A2). **[Assumption]**

### 2.4 Request processing order

For each customer endpoint, checks run in this order, and the first failure determines the response:

1. Resolve the authenticated identity. Failure returns `401 NOT_AUTHENTICATED`.
2. The path `customer_id` must equal the authenticated customer. Failure returns `404 CUSTOMER_NOT_FOUND`, the same response as for an unknown customer (C3).
3. The `card_id`, if present, must exist and belong to that customer. Failure returns `404 CARD_NOT_FOUND`, the same response as for an unknown card (C3).
4. For block and unblock, the status transition must be allowed. Failure returns `409 INVALID_CARD_STATUS_TRANSITION`.

Ownership checks run in the service layer (C3).

### 2.5 Errors

All errors use the standard shape (B6):

```json
{"error": {"code": "CARD_NOT_FOUND", "message": "Card not found.", "details": []}}
```

| HTTP | Code | When |
|---|---|---|
| 401 | `NOT_AUTHENTICATED` | Simulated identity missing or unknown |
| 404 | `CUSTOMER_NOT_FOUND` | Customer unknown, or not the authenticated customer |
| 404 | `CARD_NOT_FOUND` | Card unknown, or not owned by the customer in the path |
| 404 | `NOT_FOUND` | Unknown route |
| 405 | `METHOD_NOT_ALLOWED` | Wrong HTTP method on a known route |
| 409 | `INVALID_CARD_STATUS_TRANSITION` | Block or unblock not allowed from the card's current status |
| 422 | `VALIDATION_ERROR` | Malformed request input |
| 500 | `INTERNAL_ERROR` | Unexpected error. The message is generic (B7). |

- Domain exceptions are mapped to these responses in one central handler (D6). Framework-generated errors are converted to the same shape.
- For `409 INVALID_CARD_STATUS_TRANSITION`, `details` contains `{"current_status": "<STATUS>", "action": "BLOCK" | "UNBLOCK"}`.

---

## 3. Business Rules and Validations

### 3.1 Card statuses

| Status | Meaning |
|---|---|
| `ACTIVE` | Usable card |
| `BLOCKED` | Temporarily blocked by the customer. It stays blocked until the customer unblocks it; there is no automatic expiry. **[Assumption]** |
| `INACTIVE` | Not usable, for example not yet activated or closed. Managed outside the portal. **[Assumption]** |

### 3.2 Allowed transitions

| Action | From `ACTIVE` | From `BLOCKED` | From `INACTIVE` |
|---|---|---|---|
| Block | becomes `BLOCKED` | no change, 200 (idempotent) | 409 |
| Unblock | no change, 200 (idempotent) | becomes `ACTIVE` | 409 |

- A card is eligible to be blocked only if it is `ACTIVE`, and eligible to be unblocked only if it is `BLOCKED`. Status is the only eligibility criterion; expiry date does not affect eligibility. **[Assumption]**
- Block and unblock are idempotent (B9). Repeating a request that asks for the state the card is already in returns `200` with the unchanged card and writes nothing.
- `available_actions` is `["BLOCK"]` for an `ACTIVE` card, `["UNBLOCK"]` for a `BLOCKED` card, and `[]` for an `INACTIVE` card.
- No operation in this baseline changes a card to or from `INACTIVE`.
- A status change is checked and written in one database transaction, so concurrent requests cannot produce a status outside the allowed transitions.

### 3.3 Data and privacy

- Cards store only `last_four` (exactly 4 digits). No full card number, CVV, PIN, or credential is stored, logged, or transmitted (C2).
- `masked_number` is built by the server from `last_four`.
- Successful status changes are logged at INFO with the customer and card public IDs, the old and new status, and a request identifier. Card numbers are never logged (D5).
- All names, emails, and card digits are fictional. Emails use the `example.com` domain.

### 3.4 Seed data **[Assumption]**

An idempotent init script (D8) creates the schema and inserts the following data only if the database is empty.

| Customer | Cards |
|---|---|
| Jordan Avery, `jordan.avery@example.com`, customer since 2019-04-12 (the default simulated customer) | Everyday Debit `4821` ACTIVE, exp 08/2029; Travel Debit `7730` BLOCKED, exp 03/2028; Everyday Debit `1056` INACTIVE, exp 11/2027 |
| Sam Rivera, `sam.rivera@example.com`, customer since 2021-09-30 | Everyday Debit `3392` ACTIVE, exp 05/2030 |

The second customer exists so that ownership checks can be demonstrated and tested.

### 3.5 Data model

- `customers`: `id` (integer PK, internal), `public_id` (UUID, unique), `full_name`, `email`, `customer_since`.
- `debit_cards`: `id` (integer PK, internal), `public_id` (UUID, unique), `customer_id` (FK to `customers.id`), `product_name`, `last_four`, `expiry_month`, `expiry_year`, `status`.
- `status` is limited to the three values by a CHECK constraint, and `last_four` to four digits.
- Each feature owns its tables (B8). The cards service resolves customers through the customers service and does not query `customers` directly.

---

## 4. UI Expectations

- The UI is static HTML, CSS, and vanilla JavaScript with no framework, served by the FastAPI app from the same origin. **[Assumption]**
- The brand name is "Lumen Bank", and a persistent banner marks the site as a demo that uses fictional data. **[Assumption]**

### 4.1 Dashboard (`/`)

- A header shows the bank name and the customer's full name.
- A profile panel shows the full name, email, and customer-since date.
- A "Debit cards" section has one tile per card, showing the product name, masked number, expiry (MM/YY), and status badge.
- Each tile links to the card details screen.
- When the customer has no cards, the section shows "You have no debit cards."

### 4.2 Card details (`/cards.html?card_id=<id>`)

- The screen shows all `Card` fields except `card_id` and `available_actions`, and has a link back to the dashboard.
- A **Block card** button is shown only when `available_actions` contains `BLOCK`, and an **Unblock card** button only when it contains `UNBLOCK`. An `INACTIVE` card shows "This card is inactive and cannot be changed here." and no action buttons.
- Clicking an action asks for confirmation first, for example "Block card ending 4821?". Cancelling sends no request.
- While a request is in flight, the action button is disabled and shows a busy state.
- On success, the screen shows a message such as "Card ending 4821 is now blocked." or "Card ending 4821 is now active." and re-renders the card from the response.
- On error, the screen shows the API's `message` in an error banner. A network failure shows "Unable to reach the server. Please try again."

### 4.3 General

- Status badges use both text and color (ACTIVE green, BLOCKED amber, INACTIVE grey), so status does not rely on color alone.
- Success and error messages are announced through an `aria-live` region. All controls are keyboard-operable.
- The layout is responsive: a single column below 640 px wide, and a card grid at wider sizes.
- API data is inserted with `textContent` or DOM APIs, never `innerHTML` (C8).
- If the dashboard's initial data load fails, an error banner replaces the content.

---

## 5. Technical Constraints

- **Stack:** Python with FastAPI, SQLAlchemy (ORM query API only, C7), Pydantic, SQLite, pytest with FastAPI `TestClient`, and Ruff for lint and formatting.
- **Python:** 3.13, pinned in the project configuration. **[Assumption]**
- **Dependencies:** declared with bounded versions in `pyproject.toml` (D3).
- **Settings:** one settings module reads configuration with the standard library `os.environ`. No settings library is added, and no `.env` file is loaded automatically.
- **Layering:** routers → services → repositories (A1). Code is organized by feature (A3):

  ```
  app/
    core/        config, database session, error handling, simulated identity
    customers/   router, service, repository, models, schemas
    cards/       router, service, repository, models, schemas
    static/      index.html, cards.html, css/, js/
  scripts/       init_db.py (idempotent schema creation and seeding)
  tests/
  ```

- **Configuration (environment variables):** `DATABASE_URL` (default `sqlite:///./banking.db`), `SIMULATED_CUSTOMER_ID`, and `LOG_LEVEL`. A `.env.example` file documents them with placeholder values. `.env` and `*.db` are listed in `.gitignore` (C6).
- **Execution:** local only, using `uvicorn`.
- **Tests:** each test uses its own temporary SQLite database with fictional fixtures (E3). Identity is set by overriding the identity dependency. Tests include unit tests for services and API tests for every endpoint (E1). Test names or docstrings reference acceptance-criterion IDs (E5).
- **No added abstractions** such as generic repositories or base services (A4), and no additional infrastructure (A5).

---

## 6. Acceptance Criteria

These IDs exist only for test traceability (E5).

**Customer**

- **AC-1** `GET /customers/me` returns 200 with the authenticated customer's profile.
- **AC-2** `GET /customers/{own id}` returns 200 with the same profile.
- **AC-3** `GET /customers/{unknown id}` returns 404 `CUSTOMER_NOT_FOUND`.
- **AC-4** `GET /customers/{another existing customer's id}` returns 404 `CUSTOMER_NOT_FOUND`, identical to AC-3.
- **AC-5** With `SIMULATED_CUSTOMER_ID` unset or unknown, every customer endpoint returns 401 `NOT_AUTHENTICATED`.

**Cards: read**

- **AC-6** `GET /customers/{own id}/cards` returns 200 with only that customer's cards, in creation order.
- **AC-7** Each card contains the `Card` fields only. `masked_number` is `**** **** **** ` followed by `last_four`. No response contains a field holding a full card number, CVV, or internal integer ID.
- **AC-8** `GET /customers/{own id}/cards/{own card}` returns 200 with the correct `available_actions` for each of the three statuses.
- **AC-9** `GET /customers/{other or unknown customer}/cards` and `/cards/{card}` return 404 `CUSTOMER_NOT_FOUND`.
- **AC-10** A card that is unknown, or that belongs to another customer, returns 404 `CARD_NOT_FOUND` under the caller's own path, with an identical response in both cases.
- **AC-11** A customer with no cards gets 200 with `{"cards": []}`.

**Cards: status changes**

- **AC-12** Block on an `ACTIVE` card returns 200 with status `BLOCKED` and `available_actions` `["UNBLOCK"]`, and the change is persisted.
- **AC-13** Unblock on a `BLOCKED` card returns 200 with status `ACTIVE` and `available_actions` `["BLOCK"]`, and the change is persisted.
- **AC-14** Block on a `BLOCKED` card, and unblock on an `ACTIVE` card, return 200 with the unchanged card.
- **AC-15** Block or unblock on an `INACTIVE` card returns 409 `INVALID_CARD_STATUS_TRANSITION` with `current_status` and `action` in `details`, and the status is unchanged.
- **AC-16** Block or unblock on another customer's card returns 404 and leaves that card's status unchanged.
- **AC-17** `GET` on block or unblock returns 405 `METHOD_NOT_ALLOWED` in the standard shape.

**Errors and security**

- **AC-18** Every error response matches the B6 shape and contains no stack trace, SQL, or file path. A forced unexpected exception returns 500 `INTERNAL_ERROR` with a generic message.
- **AC-19** The database schema has no column for a full card number, CVV, or PIN, and log output from a block request identifies the card by its public ID, not by its masked number or `last_four`.

**Data and setup**

- **AC-20** Running the init script on an empty database creates the section 3.4 seed data. Running it again changes nothing.

**UI** (verified manually; no automated browser tests in the baseline **[Assumption]**)

- **AC-21** The dashboard shows the profile and all of the customer's cards with masked numbers and status badges, and each card links to its details.
- **AC-22** The card details screen shows only the actions in `available_actions`, asks for confirmation, and shows a success message and updated status after the action.
- **AC-23** API errors and network failures show a readable error message, and the UI does not break.
- **AC-24** The layout is usable at 375 px and 1280 px widths.

---

## 7. Explicit Exclusions

The following are out of scope for this baseline:

- Debit-card replacement, including replacement requests, eligibility checks, APIs, database tables, and UI. It will be added by a separate change request.
- Real authentication, login, sessions, or switching customers in the UI.
- Payment processing, transactions, balances, and accounts.
- Card activation, deactivation, or any transition to or from `INACTIVE`.
- Real banking or card-network integrations.
- Audit history tables. Status changes are logged only (section 3.3).
- Automated browser or end-to-end UI tests.
- Cloud deployment, containers, and CI.
