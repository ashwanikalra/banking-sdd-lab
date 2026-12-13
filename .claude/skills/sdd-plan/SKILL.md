---
name: sdd-plan
description: Turn a ready or approved change specification (spec.md) into a practical technical plan (plan.md) with an implementation task checklist for an existing application, or update an existing plan. Use when a specified change needs technical design, task breakdown, or replanning after the spec or code changed. Not for writing specifications or for implementation.
argument-hint: "<change ID, or path to spec.md> [planning feedback or answers]"
---

# SDD: Plan

Produce or update one technical plan for a specified change to an existing application. Stop at the plan: no application code or tests changed, no edits to the spec, no other skill invoked.

The spec defines **what** and **why**. The plan defines **how**, within the spec's approved scope. Implementation follows as a separate step.

## 1. Locate the spec and check it is plannable

`$ARGUMENTS` holds a change ID or a path to a `spec.md`, and optionally feedback or answers.

- A change ID resolves to `specs/changes/<change-id>/spec.md` unless the project instructions say otherwise. The plan is `plan.md` in the same folder.
- If the argument is missing, matches nothing, or is ambiguous, list the available changes and ask. If the path is not a change specification in its own change folder, ask where the plan belongs.

Plan only if the spec's status is `Ready for planning` or `Approved` and it has no unresolved decisions or conflicts. Otherwise stop, say what is missing, and recommend refining the spec. Do not create or update the plan. If one already exists, warn that it may be out of date.

## 2. Gather context

Work from repository artifacts, not conversation history, so that any session can produce or resume the plan. Read before designing or asking:

1. Project instructions (`CLAUDE.md`) and the standards it names.
2. The whole change spec, including its points left to planning, and the existing specs it modifies.
3. The code the change touches, end to end through each layer, including shared infrastructure, configuration, setup or migration scripts, and UI.
4. The tests for those areas: fixtures, naming, and how criteria are referenced. Run the existing suite to learn the starting state, and report any failures.
5. Git state: branch, uncommitted changes, and recent commits that touch the affected area.
6. An existing `plan.md`, in full (see step 6).

Reuse established patterns. Where the code contradicts a standard or a spec, report it and do not plan an unrelated fix.

## 3. Decide, or escalate

Sort each open point:

- **Routine technical decision:** settled by existing patterns, the standards, or ordinary engineering judgment, and cheap to reverse (names, contracts, error codes, module placement, query shape). Decide it. Record the choice and a short reason only where a reader would otherwise wonder.
- **Significant architectural decision:** a new dependency, component, or external integration; a departure from an established pattern; a deviation from a mandatory standard; a destructive or hard-to-reverse data change; or a trade-off with lasting security or operational cost. Ask the user, giving the options, the consequences, and a recommendation.
- **Business-policy gap:** the spec is silent, contradictory, or infeasible on something that changes rules, eligibility, amounts, or what the customer experiences. A technical assumption cannot settle it. Do not choose an answer, even provisionally. Record it as a blocker to be resolved in the spec, and name the affected ACs.

Put every question in one consolidated round (use `AskUserQuestion` when available; otherwise one numbered message). Ask again only if the answers raise a new significant question. If a question stays unanswered, record it as a blocker and plan the parts that do not depend on it.

An answer that changes functional behavior belongs in the spec first. Say so, and do not let the plan become the only record of it.

## 4. Write the plan

Write one file. Use the sections below, and omit any that do not apply. Be specific enough that a developer in a fresh session can implement without redesigning: name real files, functions, fields, and codes. Do not include full code listings.

Reference ACs, business rules, and standards by ID. Do not restate them.

1. **Header:** title, `Status` (see step 7), and the spec it implements, with the spec's status and content hash (`git hash-object <spec path>`), so that a later run can detect a changed spec.
2. **Technical approach:** the design in a few sentences, what existing structure it reuses, and any architecture change.
3. **Affected components:** files or modules to add or change, and why. Include dependencies between them and existing behavior at risk.
4. **API contract:** for each endpoint: method, path, request and response fields with types, success status, and the order of checks. List each error's HTTP status, stable code, and `details`. Include changes to existing contracts and their effect on current consumers.
5. **Data and persistence:** schema, constraints, transaction boundaries, and concurrency control. Say how databases that already hold data are upgraded, not only how new ones are created.
6. **Security:** how authentication, ownership, input validation, data exposure, and logging are enforced, and in which layer.
7. **Integration boundaries:** what is inside the application, what is external, simulated, or manual, and the contract at each boundary. Never present an unbuilt or unapproved integration as if it exists.
8. **UI approach:** screens, states, and client-side structure. Server-owned rules stay on the server.
9. **Decisions and assumptions:** significant decisions with their source (the user, a standard, or an existing pattern), and technical assumptions marked **[Assumption]**.
10. **Verification strategy:** test levels and files, fixtures, anything that needs special control (time, concurrency, injected failures, upgrades of existing data), regression scope, commands to run, and the ACs verified manually and how. AC numbers can repeat between specs, so say how tests identify this change's ACs.
11. **Implementation tasks:** the checklist (step 5).
12. **Blockers:** open architectural questions and business-policy gaps, with the ACs and tasks they affect. Omit when there are none.

Do not create `tasks.md`, decision logs, research notes, or any other file.

## 5. Tasks

```markdown
- [ ] **T1: <outcome>** (AC-4, AC-13)
  - Change: <files or components>
  - Verify: <test, command, or manual check that proves it>
  - Depends on: <task IDs, omitted if none>
```

- Order tasks by dependency. Each is one coherent change that can be implemented and verified on its own, and leaves the existing suite passing.
- Include each task's tests in that task, not in a testing task at the end. The last task is the full regression run plus the manual checks.
- Every AC that is not marked removed appears in at least one task. A task with no AC states the standard or technical need it serves. If it serves neither, it is scope creep: remove it.
- `[x]` means implemented **and** verified. IDs are permanent: never renumber or reuse them, and give new tasks the next free number.
- The checklist in `plan.md` is the only progress record. Implementation updates it as tasks are completed.

## 6. Reruns and resumption

When `plan.md` already exists, compare it with the repository before editing:

1. **Spec changes:** compare the recorded hash with the current spec. If they differ, find what changed (`git diff <recorded hash> <spec path>`, or git history; if the old version is unavailable, recheck every AC) and reassess the plan sections and tasks that depend on it.
2. **Code changes:** check that the files, patterns, and contracts that the plan relies on still match the code, including uncommitted work.
3. **Task status:** check each task against the actual code and the results of its tests, not its checkbox.
   - Marked done but not supported by evidence: reopen it, and note why.
   - Not marked done but implemented, with its verification passing: mark it done.
   - Partly done: leave it open, and note what remains.
   - A manual check with no recorded result cannot be confirmed: say so, and do not assume either way.
4. **Update only what is affected.** Preserve valid decisions, wording, and completed tasks. If a spec change affects completed work, keep the completed task and add a new task for the difference. Mark obsolete tasks `Removed (<reason>)` and keep their IDs.
5. Record the new spec hash only after the reassessment is complete. If nothing needs to change, leave the file untouched and say so.

## 7. Readiness and report

The plan is **ready for implementation** only when all of these hold:

- The spec is still plannable (step 1), and the plan records its current hash.
- No blockers remain, and every significant architectural decision was made by the user or is settled by an existing standard or pattern.
- Every active AC is covered by a task with a concrete way to verify it.
- The design complies with the applicable standards, or the user has explicitly approved the deviation and the plan records it.
- It adds no behavior beyond the spec, and every assumption is technical.

Statuses:

- **Draft:** a condition above fails.
- **Ready for implementation:** all conditions hold. Explicit approval is not required.
- **Approved:** set only when the user explicitly approves the plan. If a later update materially changes the design, set it back to `Ready for implementation` or `Draft` and say so.

End with a short report: the plan path and what changed, the technical approach, major architectural decisions and who made them, the tasks (with progress on a rerun, and the next open task), the verification strategy, the starting test results, blockers, and the readiness verdict. Do not start implementation or invoke another skill.
