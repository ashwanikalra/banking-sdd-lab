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

Match the tone, business terminology, and formatting of the existing specs, but not any technical detail they contain. Keep it concise.

**Keep it functional.** Describe observable behavior and business outcomes in the language of the business, and preserve approved decisions exactly.

- **Do not prescribe** new API endpoints, HTTP methods, status codes, internal error codes, request or response field names, database schemas, or implementation structures.
- **State the outcome instead:**

  | Instead of | Write |
  |---|---|
  | `POST /orders` returns 201 with `order_ref` | The order is accepted and the customer receives a unique order reference |
  | Returns 409 `ORDER_EXISTS` | The request is refused, and the customer is told that an order already exists |
  | Both rows are written in one transaction | The submission succeeds or fails as a whole |

- **Do not lose precision.** Keep every rule, value, order of precedence, and security guarantee. When situations must be told apart (invalid, not found, not eligible, duplicate), say so, and say what the customer is told in each. What the customer sees (amounts, statuses, messages, reference formats) is observable behavior and belongs in the spec.
- **Exception:** include a technical detail only when the client explicitly mandates it or an existing contractual interface fixes it, and name that source next to it. A pattern in the current code or an existing spec is not a mandate for new details.
- **Standards:** cite the applicable standards by ID as constraints, without restating their technical conventions. If a standard requires a technical detail to be documented, record that as an obligation for technical planning, and say where it will be documented.

Sections:

1. **Header:** title, `Status` (`Draft`, `Ready for planning`, or `Approved`; see step 6), governing standards, and the existing specs this change modifies.
2. **Purpose and scope:** the business intent and what changes.
3. **Functional behavior:** what the system does, including error and edge behavior.
4. **Business rules and constraints:** rules, validations, business state transitions, and the applicable standards by ID.
5. **Acceptance criteria:** numbered (`AC-1`, …), each a single observable, pass/fail condition with concrete inputs and expected results. Cover the positive paths and the relevant negative paths (invalid input, not found or not owned, invalid state, security). Each must be testable without requiring a particular internal implementation: name the situation, the action, and the outcome, not the interface. Do not write user stories.
6. **Decisions and assumptions:** confirmed decisions, each with its source (the user, or the existing spec or standard), and assumptions, marked **[Assumption]**, each limited to routine items. Where needed, list points to consider during technical planning, as questions or constraints and not as designs.
7. **Unresolved decisions:** omit the section when there are none.
8. **Explicit exclusions:** what this change deliberately does not do.

Do not create discovery logs, clarification trackers, review reports, or any other file.

## 5. Reruns and refinement

When the spec already exists:

- Re-read it and re-check the repository, because code, specs, or standards may have changed since it was written.
- Apply the new input (answers, feedback, or a changed request) only to the affected sections. Preserve valid content, wording, and AC numbering. Do not renumber existing ACs; give new ones the next free number, and mark removed ones as `AC-n: Removed (<reason>)` so traceability holds.
- Move answered items from **Unresolved decisions** to **Decisions and assumptions**.
- If the existing spec contains implementation details that step 4 does not allow, restate them as functional behavior. Keep the AC numbers, the decisions and their sources, and every testable rule, and report what was generalized so that technical planning can pick it up.
- Flag any existing content that the repository state now contradicts.

## 6. Readiness and report

The spec is **ready for technical planning** only when all of these hold:

- No unresolved decisions and no unaddressed conflicts remain.
- Every assumption is routine, and none would change business behavior if reversed.
- Every functional behavior is covered by at least one testable acceptance criterion.
- Scope and exclusions are explicit.
- The spec contains no implementation details beyond the exception in step 4, and every acceptance criterion can be tested whatever the design.

Statuses:

- **Draft:** a condition above fails.
- **Ready for planning:** all conditions hold. This is enough for technical planning to proceed.
- **Approved:** set only when the user explicitly approves the spec. Never infer approval. If a refinement of an `Approved` spec changes its behavior, set it back to `Ready for planning` or `Draft` and say so.

End with a short report: the spec path, what was created or changed, the decisions recorded, the assumptions made, any technical details left to planning, any open questions, and the readiness verdict. If the spec is ready, state that it is ready for technical planning. Do not start planning or invoke another skill.
