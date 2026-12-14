---
name: sdd-specify
description: Turn a change request into a concise, testable, implementation-independent functional specification (spec.md) for an existing application, or refine an existing one. Use when a new feature, behavior change, or change request needs specifying or re-specifying before technical planning. Not for technical design or implementation.
argument-hint: "<change request text, or path to an existing spec.md to refine>"
---

# SDD: Specify

Produce or refine one functional specification for a change to an existing application. Stop at the specification: no technical plan, no code, no other skill invoked.

The spec defines **what** the change must do and **why**. The technical plan (`plan.md`, a later step) defines **how**. Implementation follows both.

## Inputs

`$ARGUMENTS` holds a change request, a path to an existing `spec.md`, or both (refinement feedback plus the spec). If it is empty, ask what change to specify.

## 1. Gather context

Read before writing or asking anything:

1. Project instructions (`CLAUDE.md`) and the standards it names. Cite standards by their IDs, and do not copy them into the spec.
2. Existing specifications that cover the affected area. They describe current approved behavior.
3. The source code, tests, and seed or config data behind that behavior. Where code and spec disagree, report the gap rather than choosing one.
4. If a spec for this change already exists, read it in full together with the current repository state (see step 5).

## 2. Find the gaps

Compare the request against current behavior and list what is unclear or missing. Sort each gap into one of four groups:

- **Routine:** a minor functional default that follows existing behavior and does not change a business outcome (for example, customer-facing wording, or the order in which information is shown). Resolve it, record it as an assumption where it is worth noting, and do not ask.
- **Technical:** a choice about how to build the behavior (interfaces, data model, code structure). Leave it to technical planning: do not resolve it in the spec, and do not ask unless it is a significant architectural choice (see Material).
- **Material:** materially affects business outcomes (rules, eligibility, fees, customer-facing results), security or privacy posture, or requires a significant architectural choice (a new component or dependency, a departure from established patterns), and the repository does not decide it. Never invent an answer. Ask.
- **Conflict:** the request contradicts a standard or an existing approved spec. Always surface it explicitly with the options.

## 3. Clarify in one round

Put every material question and conflict in a single consolidated round (use `AskUserQuestion` when available; otherwise ask in one numbered message). For each question, give the context, the options, and a recommended default where one is defensible. Ask a follow-up round only if the answers raise a new material question.

If the user defers a question, or asks you to proceed without an answer, record it under **Unresolved decisions**. Do not guess.

## 4. Write the spec

**Location:** `specs/changes/<change-id>/spec.md` by default, unless the project instructions say otherwise. `<change-id>` is a short kebab-case name, the user's if they give one and otherwise derived from the request. Write one file only.

Match the tone and business terminology of the existing specs, but not any technical detail or repetition they contain.

### Keep it functional

Describe observable behavior and business outcomes in the language of the business, and preserve approved decisions exactly.

- **Do not prescribe** new API endpoints, HTTP methods, status codes, internal error codes, request or response field names, database schemas, or implementation structures. State the outcome instead:

  | Instead of | Write |
  |---|---|
  | `POST /orders` returns 201 with `order_ref` | The order is accepted and the customer receives a unique order reference |
  | Returns 409 `ORDER_EXISTS` | The request is refused, and the customer is told that an order already exists |
  | Both rows are written in one transaction | The submission succeeds or fails as a whole |

- **Do not lose precision.** Keep every rule, value, order of precedence, and security guarantee. When situations must be told apart (invalid, not found, not eligible, duplicate), say so, and say what the customer is told in each. What the customer sees (amounts, statuses, messages, reference formats) is observable behavior and belongs in the spec.
- **Exception:** include a technical detail only when the client explicitly mandates it or an existing contractual interface fixes it, and name that source next to it. A pattern in the current code or an existing spec is not a mandate.
- **Standards:** cite the applicable standards by ID as constraints, without restating them. If a standard requires a technical detail to be documented, record that as an obligation for technical planning.

### State each fact once

Every rule, value, and message has one home, and everything else refers to it. Before finishing, search the spec for each amount, limit, and status rule, and remove any second statement.

- A **business rule** (`BR-1`, …) holds a policy, value, limit, or order of precedence, with its source. Define it in the capability that uses it, or under Common business rules when several do.
- **Behavior** describes what happens and what the customer sees, including on screen. It cites rules without paraphrasing them. Do not write a separate UI section.
- An **acceptance criterion** takes its values from the rule it cites: "the fee shown before and after submission is the one in BR-3, for every reason", not the amounts again. It is still pass/fail, because the rule is exact.
- A **decision** records who decided what and when, and points to the rule that holds the content.

### Sections

1. **Header:** title, `Status` (see step 6), governing standards, and the existing specs this change modifies.
2. **Purpose and scope:** the business intent, what changes, and explicit exclusions.
3. **Common business rules:** rules that several capabilities share, and constraints on the whole change (applicable standards by ID, privacy, existing data), with the criteria that belong to no single capability. Omit what is not needed.
4. **Capabilities:** one section for each thing the customer or the business can do:

   ```markdown
   ### <Capability, such as "Submit a replacement request">
   <Behavior, including errors and edge cases>

   **Rules**
   - **BR-3** <the rule, defined only here> (<source>)

   **Acceptance criteria**
   - **AC-4** <situation, action, and outcome> (BR-3)
   ```

5. **Decisions and assumptions:** one line per confirmed decision: its ID or a short label, its source and date, and the rules it settles. Mark routine assumptions **[Assumption]** where they apply, and list here only those with no other home. Add points to consider during technical planning, as questions or constraints and not as designs.
6. **Unresolved decisions:** omit when there are none.

Do not create discovery logs, clarification trackers, review reports, or any other file.

### Acceptance criteria

- Number them `AC-1`, … across the whole spec. Each is one meaningful behavior with a pass/fail outcome, testable whatever the design: it names the situation, the action, and the outcome, not the interface. Do not write user stories.
- **Group** scenarios that check the same behavior with different inputs into one criterion, and list every variation with its outcome. It passes only when all of them do.
- **Separate** scenarios that check different behaviors or belong to different capabilities.
- **Name** every important negative and security scenario (invalid input, not found, not owned, invalid state, duplicate or simultaneous requests, data exposure). Never fold one into "and other errors". Grouping must not drop a scenario.
- There is no target count.

## 5. Reruns and refinement

When the spec already exists:

- Re-read it and re-check the repository, because code, specs, or standards may have changed since it was written.
- Apply the new input (answers, feedback, or a changed request) only to the affected parts. Preserve valid content, wording, and layout. Reorganize an older spec to match step 4 only when the user asks.
- **IDs are permanent**, for rules, criteria, and decisions, because plans and tests refer to them. Never renumber or reuse one. Moving an item to another section does not change its ID, and new items get the next free number. Leave a one-line entry for an ID that no longer stands alone: `AC-5: Merged into AC-4` or `AC-7: Removed (<reason>)`. The surviving criterion must keep every scenario of the merged one.
- Before you merge, remove, or change the meaning of an ID, or move a section that is cited by number, search `plan.md` and the tests for references to it. Report every reference affected. Do not edit those files.
- Move answered items from **Unresolved decisions** to **Decisions and assumptions**.
- If the spec contains implementation details that step 4 does not allow, restate them as functional behavior without losing a testable rule, and report what was generalized so that technical planning can pick it up.
- Flag any existing content that the repository state now contradicts.

If a `plan.md` exists, any edit beyond the status or approval wording makes it out of date. Say that it must be reassessed in the planning step before implementation continues, and list the IDs that changed.

## 6. Readiness and report

The spec is **ready for technical planning** only when all of these hold:

- No unresolved decisions and no unaddressed conflicts remain.
- Every assumption is routine, and none would change business behavior if reversed.
- Every functional behavior and business rule is covered by at least one testable acceptance criterion.
- No two statements of a rule conflict, and every ID that is cited exists.
- Scope and exclusions are explicit.
- It contains no implementation details beyond the exception in step 4.

Statuses:

- **Draft:** a condition above fails.
- **Ready for planning:** all conditions hold. This is enough for technical planning to proceed.
- **Approved:** set only when the user explicitly approves the spec. Never infer approval. If a refinement of an `Approved` spec changes its behavior, set it back to `Ready for planning` or `Draft` and say so.

End with a short report: the spec path, what was created or changed, the decisions recorded, the assumptions made, any IDs merged, removed, or changed in meaning, any technical details left to planning, any open questions, and the readiness verdict. If the spec is ready, state that it is ready for technical planning. Do not start planning or invoke another skill.
