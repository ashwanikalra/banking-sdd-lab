# LB-CR-001: Debit Card Replacement Technical Plan

**Status:** Ready for implementation
**Implements:** `specs/changes/LB-CR-001/spec.md` (status: Ready for planning; content hash `e154724e43ac275f2fd220a2a1d86f00034339c8`)
**Governing standards:** `enterprise-standards.md`

AC, BR, and OD IDs refer to the LB-CR-001 spec unless prefixed "baseline". Technical assumptions are marked **[Assumption]**.

---

## 1. Technical Approach

A new feature package, `app/replacements/`, follows the existing router → service → repository pattern and owns the replacement request table. It reaches cards and customers only through their services (B8). It adds three endpoints: replacement eligibility for a card, replacement options (the information reviewed before submission), and submission.

One function decides eligibility for all three endpoints, so what is offered, shown, and enforced cannot differ. Submission writes the request and the card status in one transaction. A partial unique index and the existing conditional status update guard against concurrent changes.

The `Card` response shape and `available_actions` do not change, except that `status` can now be `REPLACED`. The idempotent init script also upgrades existing databases. The UI gains one page for the flow. There are no new dependencies and no architecture change.

## 2. Affected Components

**New**

| File | Purpose |
|---|---|
| `app/replacements/__init__.py`, `models.py`, `schemas.py`, `repository.py`, `service.py`, `router.py` | The replacement feature |
| `app/core/clock.py` | `utc_now()`, the only source of the current time for this change, so that tests can control it (E3) |
| `app/static/replace-card.html`, `app/static/js/replace-card.js` | Replacement flow |
| `tests/test_replacements_api.py`, `tests/test_replacements_service.py`, `tests/test_init_db_upgrade.py` | Tests (section 9) |

**Changed**

| File | Change |
|---|---|
| `app/cards/models.py` | Add `CardStatus.REPLACED`. Do not add to `CardAction`. |
| `app/cards/service.py` | Add `set_status_if_current(db, card, expected, new) -> bool`, which wraps the existing repository update and does not commit. The caller owns the transaction. `_TRANSITIONS` is unchanged, so `REPLACED` already gives no actions and a 409 on block and unblock. |
| `app/customers/models.py`, `repository.py`, `service.py` | Add the `MailingAddress` model, its lookup, and `get_owned_mailing_address(db, authenticated_id, customer_id)`, which returns `None` when the customer has no address. `CustomerResponse` is unchanged (AC-32). |
| `app/core/database.py` | Pass `hide_parameters=True` to `create_engine`, so that database errors never put address values or other bound data in logs (spec 2.7) |
| `app/main.py` | Include the replacements router. Serve `/replace-card.html` by an explicit route, like the other pages. |
| `scripts/init_db.py` | Upgrade step, seed addresses, backfill, and a warning for customers without an address |
| `app/static/cards.html`, `js/card.js` | Replace control and replacement messages |
| `app/static/js/common.js` | `REPLACED` label, `details` on `ApiError`, timestamp date helper |
| `app/static/css/styles.css` | `badge-replaced`, flow form styles |

**Existing behavior at risk**

- Baseline tests assert the exact `Card` fields and `available_actions`. Keep both unchanged.
- `no_cards_customer` in `tests/conftest.py` creates a customer with no address, which is valid data (AC-49). Addresses are therefore in their own table, not in required columns on `customers`.
- The table rebuild must preserve every card row, its primary key, its constraints, and its index.

## 3. API Contract

All paths are under `/api/v1/customers/{customer_id}/cards/{card_id}`. All bodies are Pydantic models (B4).

| Method | Path suffix | Success | Response |
|---|---|---|---|
| GET | `/replacement-eligibility` | 200 | `ReplacementEligibility` |
| GET | `/replacement-options` | 200 | `ReplacementOptions` |
| POST | `/replacement-requests` | 201 | `ReplacementConfirmation` |

There is no GET for requests. `GET /replacement-requests` returns 405 `METHOD_NOT_ALLOWED`, and `GET /replacement-requests/{reference}` returns 404 `NOT_FOUND` as an unknown route (AC-23).

**`ReplacementEligibility`** always returns 200 for an own card, eligible or not.

| Field | Type |
|---|---|
| `eligible` | bool |
| `unavailable_cause` | `"ALREADY_REQUESTED"` \| `"CARD_STATUS"` \| `"CARD_EXPIRED"` \| `"NO_ELIGIBLE_ADDRESS"` \| null. Null exactly when `eligible` is true. |
| `active_request` | `{reference: string, reason: Reason, submitted_at: datetime}` \| null |

**`ReplacementOptions`**

| Field | Type |
|---|---|
| `card` | `{card_id, product_name, masked_number, last_four, status}` |
| `reasons` | list of `{reason: Reason, fee: Fee, card_effect: CardEffect}`, in the order LOST, STOLEN, DAMAGED |
| `mailing_address` | `{line1, line2: string \| null, city, province, postal_code, country}` |
| `delivery_estimate` | `{min_business_days: 5, max_business_days: 7}` |

**Submission request**

| Field | Type | Rule |
|---|---|---|
| `reason` | `"LOST"` \| `"STOLEN"` \| `"DAMAGED"` | Required |
| `confirmed` | bool | Required, and must be JSON `true`. Use `StrictBool` with a validator: `Literal[True]` was checked and also accepts `1`. |

Unknown fields are ignored, so a supplied address has no effect (AC-34).

**`ReplacementConfirmation`**

| Field | Type |
|---|---|
| `reference` | string, `RPL-` and 8 characters |
| `status` | `"SUBMITTED"` |
| `reason` | Reason |
| `submitted_at` | datetime, UTC, with `Z` |
| `fee` | Fee |
| `card_status` | CardStatus after submission |
| `delivery_estimate` | as above |

**Shared types**

- `Fee`: `{amount: string, currency: "CAD"}`. The amount always has two decimals, for example `"0.00"`.
- `CardEffect`: `"DISABLED_AT_SUBMISSION"` (Lost, Stolen) or `"DEACTIVATED_ON_REPLACEMENT_ACTIVATION"` (Damaged).

**Order of checks** (the first failure wins)

1. Identity: 401.
2. Customer in the path: 404.
3. Card in the path: 404.
4. Request body (POST only): 422.
5. Active request: 409.
6. Card status: 409.
7. Expiry: 409.
8. Eligible registered address: 409.

Steps 5 to 8 refuse on options and submission only; eligibility reports them as `unavailable_cause`. FastAPI resolves dependencies before it reports body errors, so the POST route gets a router dependency that calls `card_service.get_card`. This makes steps 1 to 3 run before step 4. The service repeats the ownership check (C3). The one exception is a body that is not valid JSON, which FastAPI rejects with 422 before any dependency runs. That response reveals nothing about the customer or card.

**Errors**

| HTTP | Code | `details` | Condition |
|---|---|---|---|
| 401 | `NOT_AUTHENTICATED` | `[]` | Existing |
| 404 | `CUSTOMER_NOT_FOUND` | `[]` | Existing |
| 404 | `CARD_NOT_FOUND` | `[]` | Existing |
| 422 | `VALIDATION_ERROR` | Existing shape | Missing or invalid `reason` or `confirmed` |
| 409 | `REPLACEMENT_ALREADY_REQUESTED` (new) | `[{"reference", "submitted_at"}]` | Active request exists |
| 409 | `CARD_NOT_ELIGIBLE_FOR_REPLACEMENT` (new) | `[{"cause": "CARD_STATUS", "current_status"}]` or `[{"cause": "CARD_EXPIRED"}]` | Status or expiry |
| 409 | `NO_ELIGIBLE_ADDRESS` (new) | `[]` | No registered address, or its country is not Canada. The response is identical in both cases (AC-47). The message directs the customer to the bank's address-update process. |
| 500 | `INTERNAL_ERROR` | `[]` | Existing |

`submitted_at` has the same string format in `details` as in response models.

**Changes to existing contracts:** `Card.status` can be `REPLACED`, and `current_status` in `INVALID_CARD_STATUS_TRANSITION` can be `REPLACED`. The only consumer is the portal UI, which is updated in this change.

## 4. Data and Persistence

**`debit_cards`:** the `ck_debit_cards_status` CHECK also allows `REPLACED`. Nothing else changes.

**`mailing_addresses`** (owned by customers):

- `id` (PK), `customer_id` (FK, unique, not null), `line1`, `line2` (nullable), `city`, `province`, `postal_code`, `country`. All are strings, and not null except `line2`.
- A customer has no row or one row. No constraint requires a row or restricts `country`: both cases are valid data, and eligibility handles them (spec 2.8).

**`replacement_requests`** (owned by replacements):

| Column | Notes |
|---|---|
| `id` | PK, never exposed |
| `reference` | String(12), unique |
| `customer_id`, `card_id` | FKs, not null |
| `reason`, `status` | Constrained enums, as in `debit_cards.status`. `status` allows only `SUBMITTED`. |
| `fee_cents`, `fee_currency` | Integer with CHECK `>= 0`, and String(3). No floating point. |
| `card_status_before`, `card_status_after` | Constrained `CardStatus` enums. Give each CHECK its own name. |
| `submitted_at` | UTC. SQLite drops the time zone, so store naive UTC and attach UTC when serializing. |

Partial unique index `uq_replacement_requests_active_card` on `card_id` where `status = 'SUBMITTED'` (BR-007).

**Submission transaction** (`replacements.service.submit_request`), for at most 5 attempts:

1. Load the own card and evaluate eligibility, including the registered address. Raise the matching error if it is not eligible.
2. Insert the request with a new reference, the fee for the reason, and the card status before and after. Flush.
3. Call `card_service.set_status_if_current(card, before, after)`. For Damaged, `after` equals `before`, which still proves that the recorded status is current.
4. Commit, then log, then return the confirmation. Build it from values already in memory, so that no read after the commit can fail.

If step 2 raises `IntegrityError` or step 3 returns false, roll back and start the next attempt, which evaluates eligibility again. A competing submission is then reported as already requested, a concurrent block or unblock is picked up, and a reference collision gets a new reference. If every attempt fails, raise an unexpected error (500). Any other exception propagates, and closing the session rolls back the transaction (AC-44).

`change_status` needs no edit for concurrency: its conditional update cannot overwrite `REPLACED`.

**Upgrading existing databases:** `init_db(engine)` runs these steps and keeps its return value (true only when it seeded an empty database).

1. If `debit_cards` exists and its stored definition in `sqlite_master` does not contain `REPLACED`, rebuild it. In one explicit `BEGIN IMMEDIATE` transaction: create `debit_cards_new` with the current constraints, copy all rows with their IDs, compare row counts, drop the old table, rename the new one, recreate `ix_debit_cards_customer_id`, run `PRAGMA foreign_key_check`, and commit. Any failure rolls back. The explicit `BEGIN` is required because the SQLite driver does not open a transaction for DDL. This must run before step 2, while no table references `debit_cards`.
2. `create_all` adds the new tables and indexes.
3. If there are no customers, seed as today, plus the section 2.8 addresses.
4. Otherwise, insert the seed address for each seed customer (matched by `public_id`) that has none. Never overwrite an existing address.
5. If any customer still has no address, log one WARNING that lists only their public IDs, and complete normally (AC-50). No address is invented, and the exit code is 0.

A second run changes no data, and repeats the warning while it still applies. To upgrade: stop the app, copy the database file, run `python -m scripts.init_db`, and start the new version. After a card becomes `REPLACED`, the previous app version cannot read it, so going back means restoring the copy.

## 5. Security

- **Authentication:** the existing identity dependency, on all three endpoints.
- **Ownership:** every replacement service function calls `card_service.get_card`, which checks the customer and then the card (C3, C4).
- **Address exposure:** the address is read only after the ownership, active-request, status, and expiry checks pass. It appears only in `ReplacementOptions`, and never in a refusal, including `NO_ELIGIBLE_ADDRESS` (BR-012, AC-33, AC-47).
- **Delivery restriction:** the shared eligibility function in the replacement service requires a registered address whose `country` is `Canada` (BR-009). Options and submission therefore enforce it on the server, and submission evaluates it again.
- **References:** generated with `secrets.choice` over `A-Z0-9`.
- **Logging:** one INFO line after the commit, with the reference, customer and card public IDs, reason, and old and new status. The existing filter adds the request ID. No masked number, last four digits, or address.
- **Frontend:** `textContent` and DOM APIs only (C8).

## 6. Integration Boundaries

| Boundary | Status |
|---|---|
| Eligibility, options, request record, disabling lost and stolen cards | Inside the application |
| Identity | Simulated, unchanged |
| Card production, mailing, fee collection, address updates, card renewal, replacement-card activation, damaged-card deactivation | External or manual. No interface exists, and this change builds none. |

Request records are the only output that the bank's operations can use, and this change defines no export or access for them. The spec's implementation assumption that an external process might later set a damaged card to `REPLACED` is not a dependency. If it happened, the portal would show the stored status without code changes.

## 7. UI Approach

**Card details (`card.js`):** after the card loads, call `replacement-eligibility` and render from its result:

- Show the **Replace card** link only when `eligible` is true. It opens `/replace-card.html?card_id=<id>`.
- Show the pending-request message when `active_request` is present.
- Show the renewal message when the cause is `CARD_EXPIRED`.
- Show the address-update message (spec 4.1) when the cause is `NO_ELIGIBLE_ADDRESS`.
- Show the disabled message when the card status is `REPLACED`. This can appear together with the pending-request message.

If the eligibility call fails, keep the card and its block and unblock controls visible, hide the Replace control, and show the error. Block and unblock do not affect eligibility or the address, so it is not reloaded after them.

**Replacement flow (`replace-card.js`):** one page with three sections (reason, review, confirmation), with one visible at a time. Focus moves to the section heading on each step.

- Load `/customers/me`, then `replacement-options`. On a 409, show the matching message from the error's `code` and `details`, with a link back to the card. For `NO_ELIGIBLE_ADDRESS`, this is the address-update message, and no step of the flow is shown.
- Reason: a `fieldset` of radio buttons, with none selected.
- Review: the fee is displayed as `CAD $<amount>`. The existing-card wording is chosen from `card_effect` and `card.status`. The confirmation checkbox is cleared each time the step opens, and Submit stays disabled until it is checked.
- Submit: controls are disabled and show a busy state, as in `setBusy`. A 409 replaces the flow with its message. After any other error, the customer can try again from the review step. If the first attempt did succeed, the retry reports the existing reference.
- Confirmation: rendered from the POST response, plus the address and card effect already loaded.

Fees, eligibility, and effects always come from the server (A2).

## 8. Decisions and Assumptions

| Decision | Source |
|---|---|
| Replacement availability has its own endpoint, and the `Card` fields and `available_actions` do not change. All baseline tests pass unmodified. | User, 2026-12-13 |
| Existing databases are upgraded by extending `init_db`, including the `debit_cards` rebuild, with no migration library. | User, 2026-12-13 |
| `debit_cards` is changed only through the cards service, and the replacement service owns the transaction that covers both tables. | B8, spec 2.3 |
| Three new 409 codes, separate from `INVALID_CARD_STATUS_TRANSITION`, because the outcomes and details differ. The address has its own code because the cause is the customer's address, not the card. | B3, B6 |
| The upgrade does not fail for customers without an address. Eligibility handles them when a replacement is requested. | User, 2026-12-13; spec 2.8 |
| `replacement-eligibility` is a singular path, like the existing `/me` and `/block`, because each card has exactly one. | Existing pattern |
| Fees are constants in the replacement service, keyed by reason. Options and submission read the same values. | BR-013, BR-014 |

- **[Assumption]** Five submission attempts are enough, because SQLite serializes writers and each retry evaluates the state again.
- **[Assumption]** The address is not locked between the eligibility check and the commit, because nothing in the portal writes addresses.

## 9. Verification Strategy

**Starting state (2026-12-13):** `python -m pytest` gives 72 passed, 0 failed. Ruff check and format are clean.

**Identifying criteria:** baseline tests already use `test_acN_...`. Tests for this change are named `test_lbcr001_acN_...`.

| File | Covers |
|---|---|
| `tests/test_replacements_service.py` | Unit tests: eligibility and precedence, expiry, fees, reference format, retries, ownership |
| `tests/test_replacements_api.py` | API tests for the three endpoints, REPLACED with block and unblock, privacy, logs, pages |
| `tests/test_init_db_upgrade.py` | Upgrade of a baseline-schema database |

**Special control**

- **Time:** an autouse fixture in the replacement test files replaces `app.core.clock.utc_now` with a fixed time. Tests for the last day of the expiry month and the day after set their own.
- **REPLACED with no request:** set the status directly in the test database.
- **No eligible address (AC-46 to AC-49):** delete the customer's address row, or set its `country` to a fictional non-Canadian value, in the test database. For AC-47, also change it between the options call and the submission. Combine it with each other cause to prove precedence (AC-48).
- **Concurrency (AC-19):** two threads, each with its own session on the same file database, released by a barrier. Run it for Lost and for Damaged. Assert one success, one refusal, and one record, and do not assert which thread wins. Add a deterministic unit test that commits a competing request between the eligibility check and the insert, and one that changes the card status before the conditional update.
- **Reference collision:** patch the generator to return an existing reference and then a new one.
- **Failure (AC-44):** patch the status update to raise after the insert, with `raise_server_exceptions=False`. Assert 500, no record, unchanged status, and no reference in the response.
- **Upgrade (AC-45):** build the database from a frozen copy of the baseline DDL in the test file, not from the current models. Include a changed card status. Compare all rows before and after, check constraints and index, run it twice, and inject a failure during the rebuild to prove rollback. For AC-50, add a fictional customer who is not in the seed data, and assert completion, the other customers' addresses, no row for this customer, and a warning that contains the public ID but no name or email.

**Regression scope:** the whole baseline suite, with no edits to existing tests (AC-27).

**Commands:** `.venv/Scripts/python -m pytest`, `.venv/Scripts/ruff check .`, `.venv/Scripts/ruff format --check .`

**Manual:** AC-28 to AC-31, AC-37, AC-38, AC-39 (screens), AC-41, AC-43, and AC-51, in a browser against a temporary database (`DATABASE_URL`), at 375 px and 1280 px, with keyboard only for one full run. For expired, `REPLACED`, and `INACTIVE` cards, and for a customer with no address, edit the temporary database. For network errors, stop the server during the flow. Record each result under T8.

## 10. Implementation Tasks

- [x] **T1: `REPLACED` status exists in new and upgraded databases** (AC-25, AC-45)
  - Change: `app/cards/models.py`; rebuild step in `scripts/init_db.py`; `tests/test_init_db_upgrade.py`; block and unblock tests for `REPLACED` in `tests/test_replacements_api.py`
  - Verify: upgrade tests (rows preserved, `REPLACED` accepted, unknown status rejected, second run unchanged, rollback on failure); block and unblock on `REPLACED` return 409 with `current_status: REPLACED`; full suite passes
  - Result: 2026-12-13: `python -m pytest` → 92 passed, 0 failed (72 baseline, 20 new); Ruff check and format check clean. The addresses in AC-45 remain for T2.
- [x] **T2: Customers can have a registered mailing address** (AC-32, AC-35, AC-45, AC-49, AC-50)
  - Change: `app/customers/models.py`, `repository.py`, `service.py`; seed, backfill, and missing-address warning in `scripts/init_db.py`; `hide_parameters` in `app/core/database.py`
  - Verify: fresh seed and repeat run; backfill of a baseline database; existing address not overwritten; upgrade that completes with a warning when a customer has no known address; ownership and no-address unit tests; profile response has no address; profile, card list, block, and unblock work for a customer without an address
  - Depends on: T1
  - Result: 2026-12-13: `python -m pytest` → 107 passed, 0 failed (72 baseline, 35 new for T1 and T2); Ruff check and format check clean. `python -m scripts.init_db` run twice on a copy of `banking.db` → exit 0, both addresses added, existing rows unchanged.
- [x] **T3: The API reports replacement eligibility for a card** (AC-7, AC-8, AC-9, AC-20, AC-21, AC-22, AC-48)
  - Change: `app/core/clock.py`; `app/replacements/` (model, repository, eligibility function, schema, router); `app/main.py`; model import in `scripts/init_db.py`
  - Verify: unit tests for each cause, precedence, and expiry boundary; API tests for each status, and for 401 and 404 outcomes; constraint test for the partial unique index
  - Depends on: T1, T2
  - Result: 2026-12-13: `python -m pytest` → 139 passed, 0 failed (72 baseline, 67 new for T1 to T3); Ruff check and format check clean. `python -m scripts.init_db` on a new temporary database creates `replacement_requests` with its partial unique index.
- [x] **T4: The API gives the replacement options** (AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-17, AC-20, AC-21, AC-22, AC-24, AC-33, AC-36, AC-42, AC-46, AC-47, AC-48)
  - Change: options function, fee table, errors, and schemas in `app/replacements/`
  - Verify: API tests for `ACTIVE` and `BLOCKED` cards, both customers' addresses and fees, each 409 with its `details`, no address in any refusal, and no internal identifiers; identical refusals for a missing and a non-Canadian address
  - Depends on: T2, T3
  - Result: 2026-12-13: `python -m pytest` → 154 passed, 0 failed (72 baseline, 82 new for T1 to T4); Ruff check and format check clean.
- [x] **T5: The API accepts a replacement request** (AC-6, AC-7, AC-10, AC-11, AC-12, AC-13, AC-14, AC-15, AC-16, AC-17, AC-18, AC-19, AC-20, AC-21, AC-22, AC-23, AC-24, AC-26, AC-34, AC-36, AC-39, AC-40, AC-42, AC-44, AC-46, AC-47, AC-48)
  - Change: `submit_request`, reference generator, and POST route with its ownership dependency in `app/replacements/`; `set_status_if_current` in `app/cards/service.py`
  - Verify: API and unit tests for each listed AC, including the concurrency, collision, failure, and log tests in section 9; `confirmed` values `false`, `1`, `"true"`, and missing return 422; an invalid body for another customer's card returns 404; an address that stops being eligible after the options call is refused at submission
  - Depends on: T4
  - Result: 2026-12-13: `python -m pytest` → 223 passed, 0 failed (72 baseline, 151 new for T1 to T5); Ruff check and format check clean. The concurrency tests passed 25 repeated runs, and fail when the unique index or the conditional status update is removed. The screens in AC-39 remain for T7.
- [x] **T6: Card details and the dashboard show replacement state** (AC-28, AC-31, AC-51)
  - Change: `app/static/cards.html`, `js/card.js`, `js/common.js`, `css/styles.css`
  - Verify: existing page-serving test passes; manual check of the six card states (eligible, pending, expired, no eligible address, `INACTIVE`, `REPLACED`), the dashboard badge, and block and unblock
  - Depends on: T3
  - Result: 2026-12-13: page-serving test passes. Browser check in headless Chrome on a temporary database → 20 of 20 checks passed: the six card states, the dashboard badge, block and unblock, a failed eligibility call, and 375 px width.
- [x] **T7: Customers can complete the replacement flow** (AC-29, AC-30, AC-31, AC-37, AC-38, AC-39, AC-41, AC-43, AC-51)
  - Change: `app/static/replace-card.html`, `js/replace-card.js`, `css/styles.css`; page route in `app/main.py`
  - Verify: automated test that the page and script are served; manual run of all three reasons, Damaged on both `ACTIVE` and `BLOCKED`, cancel and back, duplicate, ineligible, no eligible address, and network errors
  - Depends on: T5, T6
  - Result: 2026-12-13: `python -m pytest` → 224 passed, 0 failed, including the page and script test. Browser run in headless Chrome on a temporary database → 77 of 77 checks passed, covering every case under Verify.
- [x] **T8: Full regression and recorded manual checks** (AC-27, and the manual ACs in section 9)
  - Change: none, except recording results here
  - Verify: full suite, Ruff check, and format check pass, with no baseline test edited (`git diff` against `4361406`); upgrade run on a copy of an existing `banking.db`; manual results recorded per AC (E7)
  - Depends on: T1 to T7
  - Result: 2026-12-13: `python -m pytest` → 224 passed, 0 failed; Ruff check and format check clean; no baseline test changed since `4361406`. `python -m scripts.init_db` run twice on a copy of `banking.db` → exit 0, both addresses added, existing rows unchanged, second run no change.
  - Result (manual ACs): observed by Claude in headless Chrome at 1280 px and 375 px, with one keyboard-only run: AC-28, AC-29, AC-30, AC-31, AC-37, AC-38, AC-39, AC-41, AC-43, AC-51 → all passed (97 checks and screenshots). Not checked with a screen reader or another browser.
