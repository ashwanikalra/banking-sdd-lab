# LB-CR-001: Debit Card Replacement Specification

**Status:** Ready for planning (no unresolved decisions)
**Governing standards:** `enterprise-standards.md` (section references such as `B3` and `C3` point to that file)
**Modifies:** `specs/baseline-banking-app.md`: sections 3.1 and 3.2 (card statuses and transitions), 3.4 (seed data), 4.2 and 4.3 (UI), and section 7 (removes the exclusion of debit-card replacement). The change also extends the interface, errors, and data model described in sections 2.3 to 2.5 and 3.5, with the details to be set in technical planning. The baseline file itself is not edited: it describes the application before LB-CR-001.
**Inputs:** `specs/changes/LB-CR-001/request.md`; CDL Business Clarification Response, 2026-12-11; user decision on UD-001, 2026-12-11; simulated business approvals of the fee policy (OD-001), damaged-card deactivation (OD-002), and delivery (OD-003), received 2026-12-13; user clarification of the OD-003 address restriction, 2026-12-13

Statements marked **[Assumption]** were not given by the business. They are routine defaults and can be changed before approval. This spec defines what the change must do and why. How it is built belongs in technical planning.

---

## 1. Purpose and Scope

Lumen Bank customers currently have to contact customer support to replace a debit card. This change lets an authenticated customer request a replacement for one of their own eligible debit cards in the portal. The customer:

1. Chooses a card and a replacement reason: Lost, Stolen, or Damaged.
2. Reviews the applicable fee, their registered mailing address, the estimated delivery time, and what will happen to the existing card.
3. Explicitly confirms the request.
4. Receives a confirmation reference and an explanation of what happens next.

The bank keeps a record of each request for customer support and audit. Card blocking and unblocking keep working as specified in the baseline.

The new card is produced and mailed by the bank outside the portal. The initial release covers only the replacement experience described here, not broader card management.

---

## 2. Functional Behavior

### 2.1 Replacement eligibility

A card is **eligible for replacement** only when all of the following hold:

- It belongs to the authenticated customer (BR-001, C3).
- Its status is `ACTIVE` or `BLOCKED` (CDL §1).
- It is not expired (CDL §1). A card is valid through the last day of its expiry month. **[Assumption]** The check uses the current UTC date.
- It has no active replacement request (CDL §1).
- The customer has an **eligible registered address**: a registered mailing address whose country is Canada (BR-009, section 2.8).

`INACTIVE` and `REPLACED` cards are not eligible.

Eligibility is decided by the bank's system, not by the screens (A2). It is decided again at the moment of submission, so a card that stopped being eligible after the customer opened the flow is refused. The same applies if the customer no longer has an eligible registered address.

### 2.2 Replacement reasons and effect on the existing card

| Reason | Effect on the existing card when the request is submitted | Source |
|---|---|---|
| Lost | Permanently disabled at once: status becomes `REPLACED` | CDL §2, confirmed (BR-005) |
| Stolen | Permanently disabled at once: status becomes `REPLACED` | CDL §2, confirmed (BR-005) |
| Damaged | Status is unchanged. The existing card is permanently deactivated later, when the replacement card is activated. | CDL §2, OD-002, confirmed |

- `REPLACED` is a new, permanent card status. A `REPLACED` card cannot be blocked, unblocked, or replaced, and nothing in the portal moves a card out of `REPLACED`. **[Assumption]** It is a new status rather than a reuse of `INACTIVE`, because `INACTIVE` is managed outside the portal and is not permanent.
- A lost or stolen card that is `BLOCKED` also becomes `REPLACED`.
- A damaged card keeps its status and its baseline block and unblock behavior while the request is active (OD-002):
  - An `ACTIVE` card remains usable until the replacement card is activated, subject to existing restrictions such as blocking and expiry.
  - A `BLOCKED` card stays blocked unless the customer explicitly unblocks it.
- Replacement-card activation, and the deactivation of the damaged card that it triggers, happen outside the portal. This change neither performs nor detects them, so the portal shows the card's last recorded status. How, or whether, the deactivation is reflected in the portal is not an approved integration contract (see section 6, "To consider during technical planning").

### 2.3 Replacement request record

Each successful submission creates one replacement request record, which holds:

- The confirmation reference.
- The customer and card.
- The reason.
- The fee disclosed and applied, with its currency (BR-013), including a zero fee.
- The card's status before and after submission.
- The date and time of submission (UTC).
- The request status.

The following apply to every request:

- A new request has the status Submitted. Fulfilment (producing and mailing the card) happens outside the portal, and this change defines no later request status. A submitted request is an **active** replacement request. **[Assumption]**
- Only one active replacement request may exist per card (CDL §1), even when submissions are made at the same time.
- The confirmation reference (BR-004) is unique, does not reveal internal identifiers, and is shown to the customer as `RPL-` followed by 8 uppercase letters and digits, for example `RPL-7KQ2M9XA`. **[Assumption]**
- A submission succeeds or fails as a whole. The request is never recorded without the card change that goes with it, and the card is never changed without a recorded request.
- Requests are kept for support and audit purposes. Nothing in the portal edits or deletes them.

### 2.4 Information given to the customer

**Before submission**, for an eligible card, the customer receives:

- The card being replaced.
- The three reasons, in the order Lost, Stolen, Damaged, each with its fee in Canadian dollars (BR-013) and its effect on the existing card (section 2.2). A zero fee is stated, never omitted.
- Their registered mailing address (section 2.8).
- The delivery estimate (BR-010).

**To submit**, the customer must supply one of the three reasons and an explicit confirmation that they have reviewed the fee and the registered mailing address (BR-002, BR-003). A submission without either one is refused, however it reaches the bank's system.

**After a successful submission**, the customer receives:

- The confirmation reference, the reason, the request status, and the date and time of submission.
- The fee, which is the same as the fee disclosed before submission.
- The card's resulting status.
- The delivery estimate.

**[Assumption]** The delivery estimate is a fixed range. No delivery date is calculated, and the estimate is not part of the request record.

### 2.5 Information given about a card

In addition to the baseline card information:

- The status can be `REPLACED`.
- Replacement is offered as an action only when the card is eligible.
- When the card has an active request, its reference, reason, and date and time of submission are given.
- When replacement is not available, the cause is given. If more than one applies, the first in this order is given **[Assumption]**:
  1. A replacement has already been requested.
  2. The card's status does not allow replacement.
  3. The card has expired.
  4. The customer has no eligible registered address.

Actions offered by status:

| Status | Baseline actions | Replacement also offered when |
|---|---|---|
| `ACTIVE` | Block | Not expired, no active request, and an eligible registered address |
| `BLOCKED` | Unblock | Not expired, no active request, and an eligible registered address |
| `INACTIVE` | (none) | Never |
| `REPLACED` | (none) | Never |

### 2.6 Refused requests

These checks apply both to viewing the replacement information and to submitting a request, except that the invalid-input check applies only to submitting. A refused request creates no record and changes no card.

| Situation | Outcome |
|---|---|
| The customer is not authenticated | Refused as not authenticated. No card or customer information is given. |
| The customer is unknown, or is not the authenticated customer | Refused as customer not found, with the same outcome in both cases |
| The card is unknown, or belongs to another customer | Refused as card not found, with the same outcome in both cases, so the card's existence is not revealed (C3) |
| The reason is missing or not one of the three, or the explicit confirmation is missing or negative | Refused as invalid input |
| The card already has an active request | Refused as already requested. The customer is told that a request exists, with its reference and date and time of submission (CDL §1). |
| The card's status is not `ACTIVE` or `BLOCKED` | Refused as not eligible, giving the card's current status as the cause |
| The card has expired | Refused as not eligible, giving expiry as the cause |
| The customer has no registered mailing address, or its country is not Canada | Refused because there is no eligible registered address, with the same outcome in both cases. The customer is directed to the bank's existing address-update process. No address is given. |

When more than one of the last four situations applies, the customer gets the first one in the order listed. A card that became `REPLACED` through a lost or stolen request is therefore reported as already requested.

Baseline error behavior applies unchanged to everything else.

### 2.7 Operational traceability and privacy

Each successful submission is traceable in the operational logs by its confirmation reference, non-sensitive identifiers for the customer, the card, and the interaction that triggered it, the reason, and the old and new card status.

Card numbers, including masked numbers and last four digits, and the mailing address never appear in logs (C2, D5). **[Assumption]** Leaving the address out of logs is a privacy default.

### 2.8 Registered mailing address

The customer's information gains a read-only registered mailing address (UD-001, decided by the user).

- An address consists of a street line, an optional second line, a city, a province or territory, a postal code, and a country. **[Assumption]**
- A customer has at most one registered mailing address. Some customers may have none on file. Except for requesting a replacement, the portal works the same for them.
- **Business restriction (OD-003):** replacement cards are mailed only to the registered Canadian mailing address. This is an approved rule (BR-009) and does not depend on the seed data. A customer whose registered address is missing or is not in Canada therefore cannot proceed with a replacement, and is directed to the bank's existing address-update process (CDL §4).
- **Seed-data assumption:** the fictional customers below are all given Canadian addresses, so that the data fits the restriction. This describes the lab data only. It is not a business statement that every customer has a Canadian address.
- The address is visible only to the authenticated customer who owns it, and in this change only while they review a replacement for one of their own eligible cards. It is not added to the customer profile or the dashboard (B5). **[Assumption]**
- Nothing in the portal creates, changes, or deletes an address. A replacement request cannot supply a different address, and is mailed to the registered address on file. **[Assumption]** The request record does not keep a copy of the address.
- All address data is fictional (C1). The seed postal codes start with `Z`, which Canada Post does not use as a first letter, so they cannot match a real address. Seed data (it changes baseline section 3.4, and like the rest of the seed it is added only when there is no existing data) **[Assumption]**:

| Customer | Registered mailing address |
|---|---|
| Jordan Avery | 12 Harbour Lane, Apt 4B, Lumenville, ON, Z1A 2B3, Canada |
| Sam Rivera | 48 Orchard Road, (no line 2), Brightwater, BC, Z3B 9C4, Canada |

---

## 3. Business Rules and Constraints

| ID | Rule | Source |
|---|---|---|
| BR-001 | Replacements can be requested only for the customer's own debit cards. Any other card is treated as not found (C3, C4). | Request |
| BR-002 | A replacement reason (Lost, Stolen, or Damaged) is required. | Request |
| BR-003 | The customer must explicitly confirm before submission, and the bank's system enforces it, not only the screens. | Request |
| BR-004 | A successful submission gives the customer a unique confirmation reference. | Request |
| BR-005 | A lost or stolen card becomes `REPLACED` at submission and cannot be used or unblocked. | Request, CDL §2 |
| BR-006 | Only `ACTIVE` and `BLOCKED` cards that are not expired are eligible. Expired cards go through the existing card-renewal process. | CDL §1 |
| BR-007 | At most one active replacement request exists per card. A further attempt informs the customer that a request exists. | CDL §1 |
| BR-008 | The applicable fee is disclosed before the customer confirms. No online payment is required or taken; collection happens outside the portal through the bank's existing operational arrangements. | Request, CDL §3, OD-001 |
| BR-009 | The replacement is mailed to the registered Canadian mailing address. The customer reviews and confirms that address before submission and cannot change it in this flow. Without a registered Canadian mailing address, the customer cannot proceed and is directed to the bank's existing address-update process. | CDL §4, OD-003, user clarification 2026-12-13 |
| BR-010 | The estimated delivery time is 5 to 7 business days after successful submission of the replacement request, excluding weekends and Canadian statutory holidays. It is shown before submission and on the confirmation, and is always described as an estimate, not a guarantee. | OD-003 |
| BR-011 | Block and unblock behave as in the baseline for `ACTIVE`, `BLOCKED`, and `INACTIVE` cards. Both are refused for `REPLACED` cards. | Request, baseline §3.2 |
| BR-012 | The registered mailing address is read-only in the portal and visible only to the customer who owns it. | User decision UD-001 |
| BR-013 | The replacement fee depends only on the reason. Lost: CAD $10.00. Stolen: CAD $0.00. Damaged: CAD $5.00. | OD-001 |
| BR-014 | There are no additional exemptions and no discretionary waivers. | OD-001 |
| BR-015 | The fee is always displayed as an amount, including CAD $0.00, both before confirmation and on the confirmation. | OD-001 |
| BR-016 | A damaged card is not deactivated at submission. An `ACTIVE` card remains usable until the replacement card is activated, subject to existing restrictions, and a `BLOCKED` card stays blocked unless explicitly unblocked. | CDL §2, OD-002 |
| BR-017 | The existing damaged card is permanently deactivated when the replacement card is activated. Activation and fulfilment happen outside the portal. The customer is informed of this policy before submission. | OD-002 |

Further constraints:

- **Repeated submissions (B9):** submission is not idempotent. Repeating a submission for a card that now has an active request is refused as already requested, with the existing reference. It is not reported as a new success and creates no second record.
- **Security and privacy:** C1 to C4, C7, C8, D5. All address data in seeds and tests is fictional.
- **Existing data:** D8. Portals that already hold data, including customers who do not yet have an address, are brought up to date through the repeatable mechanism, with no manual edits. A customer whose address is not known does not stop the update: it completes, no address is invented, and the bank's operators are told which customers have none, without personal details.
- **Design and interface:** A1 to A6 and B1 to B8 constrain the technical design. They are not restated here.

---

## 4. UI Expectations

Baseline section 4.3 applies to accessibility, announcements, responsive layout, safe display of data (C8), and error messages.

### 4.1 Card details

- A **Replace card** control is shown only when replacement is offered for the card (section 2.5), and it starts the replacement flow.
- When the card has an active request, the screen shows "A replacement was requested on <date> (reference <ref>)." and no Replace control.
- When replacement is unavailable because the card has expired, the screen shows "This card has expired and can't be replaced here. Please use the card renewal process." **[Assumption]** This wording is replaceable.
- When replacement is unavailable because the customer has no eligible registered address, the screen shows "This card can't be replaced here because we don't have a registered Canadian mailing address for you. Please update your address through the bank's address-update process." The baseline block and unblock controls are unaffected. **[Assumption]** This wording is replaceable, and has no contact details, as in section 4.2.
- A `REPLACED` card shows "This card has been permanently disabled and replaced." and no actions.
- The status badge for `REPLACED` shows the text "Replaced" in a neutral color distinct from `INACTIVE`. **[Assumption]**

### 4.2 Replacement flow

1. **Reason:** shows the card (product name and masked number) and the three reasons as a required single choice. The customer cannot continue without choosing one.
2. **Review:** shows:
   - The card.
   - The chosen reason.
   - The fee for the chosen reason, as currency and amount: "CAD $10.00", "CAD $0.00", or "CAD $5.00" (BR-013, BR-015).
   - What happens to the existing card (BR-005, BR-016, BR-017):
     - Lost or stolen: "Your card ending NNNN will be permanently disabled as soon as you submit."
     - Damaged, card `ACTIVE`: "You can keep using your card ending NNNN until your replacement card is activated. It will then be permanently deactivated."
     - Damaged, card `BLOCKED`: "Your card ending NNNN will stay blocked unless you unblock it. It will be permanently deactivated when your replacement card is activated."
   - The registered mailing address, and "Your new card will be mailed to this address."
   - "If this address is incorrect, please update it through the bank's address-update process before requesting a replacement." **[Assumption]** This is generic wording with no contact details, because the process details were not provided.
   - The delivery estimate (BR-010): "Estimated delivery: 5–7 business days after you submit your request, excluding weekends and Canadian statutory holidays. This is an estimate, not a guarantee."
   - An explicit confirmation, not given by default: "I have reviewed the fee and confirm my mailing address is correct." The customer can submit only after giving it. Going back or cancelling submits nothing.
3. **Confirmation:** after a successful submission, shows:
   - "Your replacement request has been received."
   - The reference.
   - The reason and the applicable fee, including "CAD $0.00" (BR-015).
   - The card's resulting status.
   - "What happens next": the card will be mailed to the registered address, and how the existing card is treated, in line with the review step. It also shows "Estimated delivery: 5–7 business days from the date you submitted your request, excluding weekends and Canadian statutory holidays. This is an estimate, not a guarantee." For a non-zero fee, it also says that the fee is collected outside the portal.

The following apply throughout the flow:

- While a submission is in progress, the screen shows that it is busy and the customer cannot submit again.
- If a request already exists, the screen shows "A replacement has already been requested for this card (reference <ref>)."
- If the card is not eligible, the screen explains why, and gives the renewal guidance when the card has expired. If there is no eligible registered address, it shows the address-update message of section 4.1, and the customer cannot continue.
- Any other error shows a readable message, and a network failure shows the baseline network message.

### 4.3 Dashboard

Cards with the status `REPLACED` show the "Replaced" badge. Nothing else changes.

---

## 5. Acceptance Criteria

"Accepted" means that the customer receives a confirmation and the request is recorded. "Refused" means that no request is recorded and no card changes. The refusal outcomes are those of section 2.6. Unless marked as verified manually, each criterion must hold in the bank's system itself, not only on the screens.

**Eligibility and options**

Unless a criterion says otherwise, the customer has an eligible registered address (section 2.1).

- **AC-1** For an own `ACTIVE`, unexpired card with no active request, the customer can view the replacement information: the card, the three reasons in the order Lost, Stolen, Damaged, the registered mailing address, and the delivery estimate.
- **AC-2** The same information is available for an own `BLOCKED`, unexpired card with no active request.
- **AC-3** The replacement information states that the existing card is permanently disabled at submission for Lost and Stolen, and permanently deactivated when the replacement card is activated for Damaged. This holds for both an `ACTIVE` and a `BLOCKED` card.
- **AC-4** The replacement information gives a fee of CAD 10.00 for Lost, CAD 0.00 for Stolen, and CAD 5.00 for Damaged.
- **AC-5** The address given is the authenticated customer's registered mailing address (section 2.8). For example, Jordan Avery receives 12 Harbour Lane, Apt 4B, Lumenville, ON, Z1A 2B3, Canada.
- **AC-6** For an `INACTIVE` card, and for a `REPLACED` card with no active request (a test fixture), both viewing the replacement information and submitting are refused as not eligible, with the card's current status given as the cause.
- **AC-7** With the current date controlled, a card whose expiry month ended before that date is refused as not eligible, with expiry given as the cause. A card in its expiry month is still eligible on that month's last day.
- **AC-8** Replacement is offered for a card exactly when the card is eligible. For example: an `ACTIVE`, unexpired card with no active request offers Block and Replace; a `BLOCKED`, unexpired card with no active request offers Unblock and Replace; an expired `ACTIVE` card offers only Block; `INACTIVE` and `REPLACED` cards offer nothing.
- **AC-9** The card information gives no unavailability cause for an eligible card. Otherwise it gives exactly one: already requested, card status, expired, or no eligible registered address, in the order of precedence in section 2.5. The active request's reference, reason, and date and time of submission are given exactly when an active request exists.

**Submission**

- **AC-10** A confirmed Lost request on an own `ACTIVE` card is accepted. The customer receives a reference made of `RPL-` and 8 uppercase letters or digits, the request has the status Submitted, and the card is `REPLACED` with no actions offered. The request and the card's new status are still in place when looked up afterwards.
- **AC-11** A confirmed Stolen request on an own `BLOCKED` card is accepted, and the card becomes `REPLACED`.
- **AC-12** A confirmed Damaged request on an own `ACTIVE` card is accepted. The card stays `ACTIVE`, and the only action it offers is Block.
- **AC-13** The request record holds the reference, customer, card, reason, fee and currency, card status before and after, date and time of submission, and status Submitted. The recorded fee is CAD 10.00 for Lost, CAD 0.00 for Stolen, and CAD 5.00 for Damaged.
- **AC-14** For each of the three reasons, the fee given on confirmation equals the fee given for that reason before submission.
- **AC-15** References from multiple submissions are unique.

**Validation**

- **AC-16** A submission with no reason, with a reason other than Lost, Stolen, or Damaged (for example "Expired"), with no explicit confirmation, or with a negative confirmation is refused as invalid input. No request is recorded and no card changes.

**Duplicates and concurrency**

- **AC-17** A second submission for a damaged card that already has an active request is refused as already requested, and gives the existing request's reference and date and time of submission. No second request is recorded. Viewing the replacement information for that card gives the same outcome.
- **AC-18** A submission for a card that became `REPLACED` through an earlier lost or stolen request is refused as already requested, not as ineligible because of its status.
- **AC-19** When two submissions for the same eligible card are made at the same time, exactly one is accepted, the other is refused, and exactly one request is recorded.

**Ownership and security**

- **AC-20** A user whose identity is missing or unknown can neither view the replacement information nor submit a request. Both are refused as not authenticated.
- **AC-21** Viewing the replacement information or submitting a request on behalf of another customer, or of an unknown customer, is refused as customer not found.
- **AC-22** Viewing the replacement information or submitting a request for another customer's card is refused as card not found, with an outcome identical to that for a card that does not exist. The other customer's card is unchanged and no request is recorded.
- **AC-23** Only an explicit submission creates a request. An attempt to list or retrieve replacement requests is refused as unsupported, creates no request, and changes no card.
- **AC-24** Nothing given to the customer in the replacement flow contains internal identifiers or C2 data. The logs of a successful submission contain the reference and a non-sensitive identifier for the card, but not the masked number, the last four digits, or the mailing address.

**Interaction with block and unblock**

- **AC-25** Blocking or unblocking a `REPLACED` card is refused in the same way as the baseline refuses it for an `INACTIVE` card, with `REPLACED` given as the current status, and the status is unchanged.
- **AC-26** Block and unblock on a damaged card with an active request behave as in the baseline.
- **AC-27** The full baseline test suite still passes (E4).

**UI** (verified manually, as in the baseline)

- **AC-28** Card details shows **Replace card** only when replacement is offered for the card. It shows the pending-request message when there is an active request, the renewal message for expired cards, and the disabled message for `REPLACED` cards.
- **AC-29** The replacement flow requires a reason. Its review step shows the fee, the existing-card outcome, the registered address, and the incorrect-address guidance. The customer cannot submit until they give the explicit confirmation, and cancelling submits nothing.
- **AC-30** After submission, the confirmation screen shows the reference and "what happens next", including how the existing card is treated and the delivery estimate of AC-43.
- **AC-31** Duplicate, ineligible, unexpected, and network errors show a readable message, and the UI does not break.

**Registered mailing address**

- **AC-32** The customer profile contains only the baseline information and no address.
- **AC-33** Another customer's address is never given. Attempts to view the replacement information for another customer, or for another customer's card, are refused as in AC-21 and AC-22, and the outcome contains no address.
- **AC-34** A submission that also tries to supply an address, and is otherwise valid, is accepted against the registered address. The registered address is unchanged afterwards.
- **AC-35** Setting up the portal with no existing data gives both seed customers the addresses in section 2.8. Running the setup again changes nothing.

**Fees**

- **AC-36** The fee for a given reason is the same for every eligible card and customer. For example, Lost is CAD 10.00 for an `ACTIVE` card, a `BLOCKED` card, and another customer's own card (BR-014).
- **AC-37** The review step shows the fee for the chosen reason before the customer can submit: "CAD $10.00" for Lost, "CAD $0.00" for Stolen, and "CAD $5.00" for Damaged. (Verified manually)
- **AC-38** The confirmation screen shows the same fee as the review step, including "CAD $0.00" for Stolen. (Verified manually)
- **AC-39** For every reason, the request completes without asking for payment details or taking a payment, and for Lost and Damaged the confirmation says that the fee is collected outside the portal. (Screens verified manually)

**Damaged-card deactivation and delivery estimate**

- **AC-40** A confirmed Damaged request on an own `BLOCKED` card is accepted. The card stays `BLOCKED`, and the only action it offers is Unblock.
- **AC-41** For a damaged card, the review step says, before the customer can submit, that the card will be permanently deactivated when the replacement card is activated. It also says that an `ACTIVE` card can be used until then, or that a `BLOCKED` card stays blocked unless unblocked. (Verified manually)
- **AC-42** A delivery estimate of 5 to 7 business days is given both with the replacement information and on confirmation, for all three reasons.
- **AC-43** The review step, before the customer can submit, and the confirmation screen both show an estimated delivery of 5–7 business days, say that the period starts when the request is submitted, say that weekends and Canadian statutory holidays are excluded, and say that it is an estimate, not a guarantee. (Verified manually)

**Reliability and existing data**

- **AC-44** If a submission fails unexpectedly before it completes, no request is recorded, the card's status is unchanged, and the customer receives no reference.
- **AC-45** A portal that already holds the baseline seed data gains the section 2.8 addresses for the customers listed there through the repeatable setup, with no manual edits. Existing customers, cards, and card statuses are otherwise unchanged.
- **AC-50** Updating a portal that also holds a customer who has no address and is not listed in section 2.8 completes successfully. The listed customers gain their addresses, the other customer is left without one, and the operators are told which customer it is by a non-sensitive identifier only. Running the update again changes no data.

**No eligible registered address**

- **AC-46** For an `ACTIVE` and for a `BLOCKED` card that is otherwise eligible, when the customer has no registered mailing address, both viewing the replacement information and submitting are refused because there is no eligible registered address. No request is recorded and no card changes.
- **AC-47** When the customer's registered mailing address is not in Canada, viewing and submitting are refused with an outcome identical to AC-46, and the outcome contains no address. A customer whose address stops being eligible after they viewed the replacement information is refused in the same way at submission.
- **AC-48** For a customer with no eligible registered address, card information for an otherwise eligible card does not offer replacement and gives the missing eligible address as the cause. If the card also has an active request, a status that does not allow replacement, or has expired, that cause is given instead, when viewing, when submitting, and in the card information.
- **AC-49** A customer with no registered mailing address can still view their profile and cards, and block and unblock cards, as in the baseline.
- **AC-51** When there is no eligible registered address, card details shows the address-update message and no **Replace card** control. Opening the replacement flow directly shows the same message, and the customer cannot reach the review step or submit. (Verified manually)

---

## 6. Decisions and Assumptions

### Confirmed decisions

| Decision | Source |
|---|---|
| `ACTIVE` and `BLOCKED` cards are eligible. Expired cards are not; they go through the existing renewal process. | CDL §1 |
| One active replacement request per card. A further attempt informs the customer that a request exists. | CDL §1 |
| Lost and stolen cards are permanently disabled when the request is successfully submitted. | CDL §2 |
| OD-001 (resolved): replacement fees are CAD $10.00 for lost, CAD $0.00 for stolen, and CAD $5.00 for damaged cards, with no additional exemptions or discretionary waivers. The fee is disclosed before confirmation and displayed on the confirmation, including CAD $0.00. | Product and Pricing (simulated business approval for this fictional exercise), received 2026-12-13 |
| No payment collection in the portal. Any fee is disclosed before confirmation and collected through existing operational arrangements. | CDL §3 |
| Replacements are mailed to the registered mailing address, which the customer reviews and confirms. Address changes are out of scope, and customers with a wrong address are directed to the existing address-update process. | CDL §4, OD-003 |
| OD-003 (resolved): replacements are mailed to the registered Canadian mailing address. Estimated delivery is 5 to 7 business days after successful submission of the replacement request, excluding weekends and Canadian statutory holidays. The estimate is shown before submission and on the confirmation, and is stated to be an estimate, not a guarantee. This replaces the interim CDL §4 position that no timeframe is shown. | Simulated business approval for this fictional exercise, received 2026-12-13; starting point confirmed by the user, 2026-12-13 |
| Clarification of OD-003 and CDL §4, not a new policy: a replacement request requires a registered Canadian mailing address that the customer can review and confirm. If none is available, the customer cannot proceed and is directed to the bank's existing address-update process. Customers without an address do not stop existing portals from being updated. | User, 2026-12-13 |
| OD-002 (resolved): a damaged card is not deactivated at submission. `ACTIVE` cards remain usable until the replacement card is activated, subject to existing restrictions, and `BLOCKED` cards stay blocked unless explicitly unblocked. The existing card is permanently deactivated when the replacement card is activated. Customers are told this before submission. Activation and fulfilment are outside this change. | CDL §2; simulated business approval for this fictional exercise, received 2026-12-13 |
| UD-001 (resolved): add a read-only registered mailing address to the existing customer data model, with fictional seed data. It is visible only to the authenticated customer who owns it, and can be reviewed but not changed in the replacement flow. | User, 2026-12-11 |
| Authenticated customers only, own cards only. Cards they do not own are treated as not found. | Request §3, C3, C4, baseline §2.4 |

### Assumptions (routine)

- **[Assumption]** `REPLACED` is a new terminal card status, distinct from `INACTIVE` (section 2.2).
- **[Assumption]** Expiry: a card is valid through the last day of its expiry month, using the current UTC date.
- **[Assumption]** Request lifecycle in the portal ends at Submitted. Fulfilment and any later status are outside the portal.
- **[Assumption]** The reference format is `RPL-` followed by 8 uppercase letters and digits.
- **[Assumption]** Card information includes the active request and the cause when replacement is unavailable, in the order of precedence in section 2.5. The address cause comes last, so that customers are not sent to update an address for a card that could not be replaced anyway.
- **[Assumption]** The UI wording is replaceable, as long as it states the approved facts.
- **[Assumption]** The incorrect-address guidance is generic and has no contact details.
- **[Assumption]** The mailing address is not logged.
- **[Assumption]** Address fields, seed values, and visibility only during replacement review are as in section 2.8. Addresses are not copied onto request records.
- **[Assumption]** Seed data only: all fictional customers have Canadian addresses (section 2.8). This is separate from the approved delivery restriction in BR-009.
- **[Assumption]** The delivery estimate is shown as a fixed range counted from submission. The portal calculates no delivery date, so it needs no holiday calendar.
- **[Assumption]** No seed cards are added. Expired-card behavior is covered by tests with a controlled clock (E3).

### To consider during technical planning

- **[Implementation assumption, not an approved integration contract]** After the bank deactivates a damaged card outside the portal, an external process might update the original card's status to `REPLACED` in the portal's data. The business has approved the deactivation policy (OD-002), but no such process, interface, or status mapping. Technical planning must consider this assumption and must not treat it as a dependency that exists. Until the stored status is updated, the portal keeps showing the card's last stored status. No acceptance criterion depends on this assumption.
- **Interface contract and error codes:** this spec defines the distinct outcomes (section 2.6). The new interface contract, including its error codes, is to be documented in the technical/API contract section of `specs/changes/LB-CR-001/plan.md`, and not in the baseline specification (B6; user decision, 2026-12-13).

### Edge case to note (no approved policy)

A customer who has an active damaged-card request and then loses the card, or has it stolen, cannot submit a lost or stolen request, because of BR-007. They can still block the card temporarily and must contact the bank. This follows from the confirmed rules, and the OD-002 decision did not change it. The business has not approved a specific policy for this case, and this spec does not define one.

---

## 7. Explicit Exclusions

- Collecting fee payments, or debiting any account (CDL §3).
- Changing, adding, or maintaining a mailing address, and showing it on the dashboard or in the customer profile. Delivering to any address other than the registered one (CDL §4).
- Card renewal for expired cards.
- Calculating or guaranteeing a delivery date (OD-003).
- Creating the new card in the portal, and activating, tracking, or fulfilling it. Request status changes after Submitted.
- Deactivating damaged cards, or detecting that a replacement card was activated. The bank does this outside the portal (OD-002).
- Viewing request history beyond the active request shown on the card. Cancelling or editing a request.
- A customer-support or back-office user interface for request records.
- Replacement reasons other than Lost, Stolen, and Damaged.
- Notifications by email, SMS, or any other channel.
- Real authentication, card-network integration, and automated browser tests, all unchanged from the baseline.
