# LB-CR-001: Debit Card Replacement (Business Change Request)

> **Source:** Client-provided business input from Lumen Bank, recorded as received.
> This is **not** an approved functional specification. Ambiguities and open items are intentionally left unresolved.

| Field             | Value                          |
| ----------------- | ------------------------------ |
| Client            | Lumen Bank                     |
| Change Request ID | LB-CR-001                      |
| Title             | Debit Card Replacement         |
| Business Area     | Digital Banking, Debit Cards   |
| Priority          | High                           |
| Status            | Initial Business Request       |

## 1. Business Objective

Lumen Bank wants to introduce a self-service debit-card replacement capability within its existing digital banking portal.

Currently, customers must contact customer support to request a replacement debit card. This creates unnecessary effort for customers and increases operational costs.

Our objective is to enable eligible customers to request replacement cards online without contacting the bank.

## 2. Expected Customer Experience

Customers should be able to:

- View their existing debit cards.
- Select a debit card they want to replace.
- Choose a replacement reason, initially:
  - Lost card
  - Stolen card
  - Damaged card
- Review relevant information before submitting the request.
- Confirm their replacement request.
- Receive confirmation that the bank has accepted their request.

The experience should be straightforward and consistent with the existing digital banking portal.

## 3. Key Business Constraints

- The enhancement must be available only to authenticated customers.
- Customers must only be able to replace cards associated with their own accounts.
- Not every debit card may be eligible for replacement.
- The existing card-blocking and unblocking capabilities must continue to operate.
- Customers must be informed of any applicable replacement fees before confirming their request.
- The bank must maintain appropriate records of replacement requests for customer support and audit purposes.

## 4. Established Business Rules

The following rules have been agreed upon at this stage:

| ID     | Business Rule                                                                       |
| ------ | ----------------------------------------------------------------------------------- |
| BR-001 | Customers may request replacements only for their own debit cards.                  |
| BR-002 | Customers must select a replacement reason.                                         |
| BR-003 | Customers must explicitly confirm the request before submission.                    |
| BR-004 | A successfully submitted request must receive a confirmation reference.             |
| BR-005 | A card reported as lost or stolen must not remain available for customer transactions. |

## 5. Items Requiring Further Business Clarification

Some operational policies have not yet been finalized, including:

- Card eligibility criteria.
- Replacement fees and possible exemptions.
- Expected delivery timelines.
- Treatment of existing cards during replacement.
- Handling of duplicate or pending replacement requests.

These will require clarification with the relevant business stakeholders.

## 6. Business Acceptance Expectation

We will consider this enhancement successful when eligible customers can independently request debit-card replacements through the portal, receive clear confirmation, and understand what happens next.

## CDL Note

This is our initial business request, not a complete requirements specification.

We expect the delivery team to review the request, identify material gaps, and raise focused clarification questions where business decisions are needed.

Our preference is to avoid unnecessary clarification cycles while ensuring that customer experience, security, and banking operations are appropriately addressed.
