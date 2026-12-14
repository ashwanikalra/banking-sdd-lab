---
name: sdd-implement
description: Implement a planned change incrementally from its specification (spec.md) and technical plan (plan.md), with tests, verification, and progress tracked in the plan's checklist. Use when the user asks to implement a planned change, a task or range of tasks from its plan, or to resume interrupted implementation. Not for writing specifications, planning, or changes without a plan.
argument-hint: "<change ID, or path to the change> [T3 | T2-T5 | all] [feedback or manual check results]"
---

# SDD: Implement

Implement tasks from one change's technical plan, verify them, and record progress in that plan. Work in the main session. Do not invoke another SDD skill.

The spec defines **what** and **why**, and the plan defines **how**. This step changes code and tests. It never edits `spec.md`, and it edits only the task checklist in `plan.md` (step 5).

## 1. Locate the change and check it can start

`$ARGUMENTS` holds a change ID or a path, and optionally a task scope, feedback, or results of manual checks.

- A change ID resolves to `specs/changes/<change-id>/` unless the project instructions say otherwise. A path can name the folder, `spec.md`, or `plan.md`. If the argument is missing, matches nothing, or is ambiguous, list the available changes and ask.

Read `spec.md` and `plan.md` in full. Start only if all of these hold:

- The spec is `Ready for planning` or `Approved`, with no unresolved decisions.
- The plan is `Ready for implementation` or `Approved`.
- The plan is based on the current spec: its recorded hash equals `git hash-object <spec path>`. If they differ, inspect `git diff <recorded hash> <spec path>`. Proceed only if nothing but the status or approval wording changed, and say so. If anything else changed, or the old version is unavailable, stop and request replanning, even if only layout or IDs changed. Only the planning step updates the recorded hash.
- No blocker, in the plan's blockers section or in a task note, affects the tasks in scope.

Otherwise stop, change nothing, and say what is missing and whether it needs specification refinement or replanning.

## 2. Establish the starting state

Work from the repository, not conversation history. Every run does this, whether it is the first or a resumption.

1. Read the project instructions, the standards that the plan and tasks rely on, the parts of the existing specs that the change modifies, and the code and tests that the tasks touch. If the code no longer matches what the plan relies on, treat it as in step 6.
2. Inspect the branch, `git status`, and the uncommitted diff. Identify earlier work on this change and unrelated modifications. Never stash, reset, discard, or reformat unrelated modifications. If one overlaps a file you must edit, work around it, and ask if the two cannot be separated safely.
3. Run the full existing test suite, and the lint and format checks, to learn the starting results. Report failures that already exist, and do not fix unrelated ones.
4. Compare the checklist with the evidence. A recorded `Result` shows what passed then, not that the current code still passes:
   - **Marked done:** inspect the code and its tests, and use the run in item 3 as the automated evidence. Rerun any other automated check that later changes could affect. Keep a manual result unless later changes could affect what it checked. If evidence is missing, failing, or invalidated, reopen the task and replace its `Result` with a `Note` naming the check needed, carrying over any manual evidence that is still valid.
   - **Open but partly or fully implemented:** keep what is correct and complete only what is missing. Do not regenerate it. Mark it done once its verification passes.

## 3. Select the tasks

- **Specific task or range:** exactly those tasks.
- **`all`, or "the remaining tasks":** every open task.
- **No scope given:** the next open task whose dependencies are met. If the user asks to resume an interrupted scope and it is not clear what that was, ask.

Skip tasks marked `Removed`. Work in dependency order, one task at a time. State the selected tasks before editing.

If a selected task depends on an open task outside the scope, stop and ask whether to include it. Do not implement it silently. The exception is a dependency that is open only because a manual check is pending: proceed if its automated verification passes and the pending check cannot invalidate the new task's design, and report it.

## 4. Implement each task

1. Review the task, its ACs and the business rules they cite, and the plan sections it relies on. Re-read them only if they are no longer in context. Inspect the existing implementation, and identify the smallest set of changes that delivers the task.
2. Implement the planned behavior with the repository's existing patterns, keeping to the plan's decisions, contracts, and codes. Routine mechanics that the plan leaves open (helper names, structure within a module, test steps) are yours to choose. Add nothing that the task, plan, or spec does not call for: no extra features, refactoring, dependencies, or documents.
3. Add or update the tests in the same task, covering the positive and negative cases and every scenario that a grouped AC lists. Follow the plan's convention for identifying this change's ACs. If it gives none, include the change ID in the test identifiers wherever AC numbers could collide with another spec's. Each test must fail if the behavior is wrong.
4. Run the targeted tests and every other check under the task's **Verify** line, plus lint and format checks on the changed files.
5. Fix failures within the task's scope. Never weaken, skip, or delete a test, or hide an error, to get a pass. If an existing test fails because the plan requires different behavior and does not say so, escalate.
6. Compare the actual behavior with each AC that the task lists, not only with the test results. An AC is verified only when all of its scenarios are. If the task covers only part of one, say in the report which part remains.
7. Update the checklist (step 5), then move to the next task.

**Databases and local data**

- Never modify, migrate, reset, or delete the user's local database without explicit authorization. Before running the app or a script, check which database it uses by default, and point it explicitly at a temporary one.
- Follow the plan's migration approach and preserve existing data. Test the upgrade from the earlier schema with data in it, a repeated run, and a failure partway through, not only a new database.
- Test against a copy when the plan calls for real local data. Copying leaves the original untouched.

**Manual checks**

- Perform a manual check yourself only if you can actually observe the result (for example, with available browser tools) on an isolated instance. Reading the code is not a manual check.
- Otherwise leave it pending and give the user exact steps: setup, action, and expected result. Record results that the user supplies as reported by the user.

## 5. Update progress

The checklist in `plan.md` is the only progress record. Do not create `tasks.md`, a progress file, or a report file. Change only the checkbox, and keep one line under the task:

```markdown
- [x] **T1: <outcome>** (AC-4, AC-13: viewing)
  - ...
  - Result: <date>: <method> → <outcome> (<ACs verified>)
- [ ] **T2: <outcome>** (AC-5)
  - ...
  - Note: <date>: <the missing check or work, or why it is blocked or reopened>
```

- `[x]` means implemented **and** verified: everything under **Verify** has run and passed in the current state of the code. Otherwise leave the task `[ ]` with a note, including when only a manual check is missing.
- **Result** is a summary that a later session can act on. The method names the test files, command, or manual check. Write "all ACs" when it covers every one the task lists. For a manual check, add the environment (such as browser, screen size, and database) and who observed it. For example: `2026-12-13: tests/test_cards_api.py, lint → passed (AC-4); manual → passed (AC-9), Chrome 375 px, temporary database, observed by the user`.
- Keep logs, test counts, individual test results, and narrative for the final response.
- Update after each task, not at the end, so that an interrupted run can be resumed. Replace an outdated line instead of adding another. Leave longer entries from earlier runs as they are unless their task changes.
- Do not edit task wording, IDs, the plan's status, or any other section.

## 6. Adjust, or escalate

- **Routine adjustment:** consistent with the spec, plan, and standards, and cheap to reverse (a helper, a private name, a small correction to how a planned step is coded). Proceed, and report it only if it differs from the plan's text.
- **Functional gap:** the spec is silent, contradictory, or infeasible on something that changes rules or what users experience. Do not choose an answer, even provisionally. Report it with the affected ACs, and request specification refinement.
- **Significant technical change:** a different approach, contract, schema, or migration from the plan; a new dependency or component; a departure from an established pattern or a mandatory standard; or a risk to data or security that the plan does not address. Report what was found, the options, and a recommendation, and request replanning. Approval given in conversation does not replace updating the spec or plan.

When you escalate, stop the affected task, leave it open with a note, and do not leave the existing suite broken. Continue only with selected tasks that cannot be affected by the answer. Also stop if the same failure persists after a few distinct attempts: report the evidence instead of working around it.

## 7. Finish and report

When the selected tasks are done or blocked, stop. Do not start tasks outside the scope. Run the full regression suite and the lint and format checks on the final code, and review the diff for unrelated changes. If a late fix touches a completed task, verify that task again.

The **change is complete** only when all of these hold:

- Every task that is not `Removed` is `[x]`, with current evidence.
- Every active AC in the spec (not marked `Removed` or `Merged`), with every scenario it lists, has been verified by a passing test or a recorded manual result.
- The full suite and the lint and format checks pass on the final code.
- No blocker, unresolved escalation, or unapproved deviation from the plan or standards remains.

End with a report in your response. It is the only place for the detailed results, so keep it complete but compact:

- **Verdict:** `Complete`, `Implemented, manual verification pending`, or `Incomplete`, and the scope that was run
- Tasks implemented and verified, and any reopened
- Files changed
- ACs covered, each with its test or manual result, and ACs that are partly covered or not verified
- Commands run with actual pass and fail counts, including failures that already existed and anything skipped
- Manual verification still required, with steps
- Deviations from the plan, or none
- Remaining tasks, blockers, and the next open task

Do not commit, push, or merge unless the user explicitly asks.
