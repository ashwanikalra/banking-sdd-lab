# SDD Lab Overview

Notes for a 30-40 minute technical discussion. The lab is a small fictional banking portal (FastAPI, SQLite, plain JavaScript) changed through a custom Spec-Driven Development workflow. It follows up on two concerns from our last conversation:

1. **Too much back-and-forth** during requirements clarification, when AI can implement quickly.
2. **Too many intermediate documents**, which cost maintenance, context, and tokens.

One change has gone through the whole workflow so far: [LB-CR-001, debit card replacement](specs/changes/LB-CR-001/request.md).

## 1. Architecture

```mermaid
flowchart TB
    user(["User: invokes skills, decides, approves"])
    rules["CLAUDE.md and enterprise-standards.md"]

    subgraph agent["Claude Code: one main agent, which loads a skill's instructions when invoked"]
        specify["/sdd-specify"]
        plan["/sdd-plan"]
        implement["/sdd-implement"]
    end

    subgraph repo["Repository, with Git as persistent version history"]
        request["Business request"]
        spec["spec.md: what and why"]
        planmd["plan.md: how, tasks, progress"]
        code["Application code and tests"]
    end

    user <--> agent
    rules -.->|constrain| agent

    request --> specify --> spec
    spec --> plan --> planmd
    planmd --> implement --> code

    plan -.->|missing business behavior| specify
    implement -.->|technical issue| plan
    implement -.->|business-policy gap| specify

    classDef skill fill:#e8f0fe,stroke:#3367d6,color:#111
    classDef artifact fill:#f1f8e9,stroke:#558b2f,color:#111
    class specify,plan,implement skill
    class request,spec,planmd,code artifact
```

Solid arrows are the forward flow and dotted arrows are feedback. The three skills are **not separate agents**. Each is a Markdown file of reusable instructions that the main agent follows in the same session. They never call each other: the user starts each step, and the files carry the state.

## 2. Skills and responsibilities

| | [sdd-specify](.claude/skills/sdd-specify/SKILL.md) | [sdd-plan](.claude/skills/sdd-plan/SKILL.md) | [sdd-implement](.claude/skills/sdd-implement/SKILL.md) |
|---|---|---|---|
| **Purpose** | Turn a request into testable business behavior | Turn a ready spec into technical decisions and tasks | Deliver tasks with tests and evidence |
| **Invoke** | `/sdd-specify <request or spec path>` | `/sdd-plan LB-CR-001` | `/sdd-implement LB-CR-001 T3` (or `T2-T5`, `all`) |
| **Inputs** | Request, existing specs, standards, code | `spec.md`, standards, code, tests | `spec.md`, `plan.md`, code, tests |
| **Output** | `spec.md` | `plan.md` | Code, tests, and progress in `plan.md` |
| **Key behavior** | Never invents business policy | Stops if the spec is not ready | Never edits the spec. Stops if the spec changed after planning. |

- **Consolidated clarification:** `sdd-specify` reads the repository first, then sorts each gap. Routine gaps become marked assumptions, technical ones go to planning, and only material questions and conflicts reach the user, in one batch.
- **Decision-oriented planning:** the plan is exact about contracts, error codes, data integrity, security, and compatibility. Helper names, rendering, and test steps are left to implementation.
- **Task-based implementation:** one task at a time, in dependency order, with its tests. A task is ticked only when it is implemented *and* verified.
- **Resumption:** every run rebuilds its state from the files, Git, and a fresh test run, not from chat history. A ticked box is treated as a claim to check.

Standing rules live in [CLAUDE.md](CLAUDE.md) (working rules) and [enterprise-standards.md](enterprise-standards.md) (numbered engineering rules that specs and plans cite by ID).

## 3. Handoffs, clarification, and traceability

**Forward:** request → specification → technical plan → implementation → verification. Each handoff is a file plus a gate:

| Handoff | Gate |
|---|---|
| Spec to plan | Spec is `Ready for planning` or `Approved`, with no unresolved decisions |
| Plan to implementation | Plan is `Ready for implementation` or `Approved`, and its recorded hash matches the current spec |
| Task to task | Dependencies are ticked, with verification evidence |
| Done | Every acceptance criterion (AC) has a passing test or a recorded manual result, and the full suite passes |

`Approved` is only ever set by a person. `Ready` is enough to proceed, which is a deliberate speed choice.

**Backward:**

| Discovered | Goes back to |
|---|---|
| Planning finds missing business behavior | Spec refinement, with a business answer |
| Implementation finds a technical issue that changes the design | The plan |
| Implementation finds a business-policy gap | The spec and the business. The agent must not pick an answer, even provisionally. |
| Verification fails | The code first, or the plan or spec if that is where the error is |

**What happened in LB-CR-001.** The first spec noted that no decision covered a customer without a Canadian mailing address. This was settled during planning. Commit `5bcf234` contains both the spec change (rule BR-009 extended, AC-46 to AC-51 added, nothing renumbered) and the first plan, based on the corrected spec. The repository records no escalation during implementation, so those return paths are designed but not yet exercised.

**One decision, traced end to end:**

| Step | Evidence |
|---|---|
| Open question | "Handling of duplicate or pending replacement requests" ([request, section 5](specs/changes/LB-CR-001/request.md#5-items-requiring-further-business-clarification)) |
| Business decision | One active request per card, recorded as [BR-007](specs/changes/LB-CR-001/spec.md#3-business-rules-and-constraints) with its source |
| Acceptance criteria | [AC-17 to AC-19](specs/changes/LB-CR-001/spec.md#5-acceptance-criteria), including two submissions at the same moment |
| Plan and task | [Unique index and transaction design](specs/changes/LB-CR-001/plan.md#4-data-and-persistence), delivered mainly by [T5](specs/changes/LB-CR-001/plan.md#10-implementation-tasks) |
| Code | [Partial unique index](app/replacements/models.py#L45-L54) and [submission transaction](app/replacements/service.py#L170-L242) |
| Test | [`test_lbcr001_ac19_simultaneous_submissions_record_one_request`](tests/test_replacements_service.py#L431) |

The change ID in the test name matters, because the baseline application has its own AC-19.

## 4. Context economy

The earlier lab is not in this repository, so the comparison with it comes from our experience, not from measurement.

**Used on LB-CR-001:**

| Change from the earlier lab | What we saw |
|---|---|
| Consolidated clarification instead of repeated discovery rounds | One client response settled eligibility, duplicates, and lost or stolen cards. It was not literally one round: fees, damaged cards, and delivery times were approved two days later, and the address question was settled during planning. |
| Fewer authoritative documents | The [change folder](specs/changes/LB-CR-001) holds three files: request, spec, and plan |
| No discovery logs or review trackers | Decisions and their sources sit in the spec |
| Existing code as the current-state reference | One [baseline spec](specs/baseline-banking-app.md), with no generated analysis documents |
| Tasks embedded in `plan.md` | No separate task or progress file |
| Repository-based state | T1-T2 and T3-T8 were delivered in separate runs and commits. The second started in a cleared session. |
| Progressive skill loading | Only a skill's name and description are in context until it is invoked |
| Selective reading of code and tests | Only the affected areas are read, although the spec and plan are still read in full |

**Refined afterwards, not yet tested on another change** (commit `9c7fc94`):

| Seen in LB-CR-001 | Refinement |
|---|---|
| The spec reached about 6,200 words, with the fee amounts on seven separate lines | Each business rule is defined once, next to its capability, and cited by ID |
| 51 acceptance criteria, some of them minor variations | Related scenarios are grouped, and negative and security cases stay explicit |
| The plan reached about 3,900 words, including UI and test mechanics | Decision-oriented planning |
| Test counts and run details built up under the tasks | One evidence line per task, with the details in the session response |

So we reduced the *number* of documents first, and only then noticed that the remaining ones were too long. We have **not measured token savings**. The refinements also made the skills themselves about 20% longer (roughly 4,600 to 5,600 words), so the net benefit depends on the next spec and plan being shorter.

## 5. Deterministic verification and results

The model proposes and writes. Wherever possible, something that does not reason decides whether the result holds.

| Kind | What it covers |
|---|---|
| **Deterministic** | Unit and API tests, and Ruff lint and format checks |
| | Database constraints: the unique index and a conditional status update reject conflicting writes, inside one transaction |
| | Git: status, diffs, and commits as checkpoints. The baseline tests are provably unedited. |
| | Spec hash: `git hash-object` on the spec must match the hash recorded in the plan |
| **Scripted or observed** | Browser checks of the screens, run by Claude in headless Chrome, with results recorded in the plan |
| **Semantic judgment (model, reviewed by people)** | Whether a test really proves its criterion, whether a gap is material, whether the design fits. AC IDs in test names make this searchable, not proven. |
| **Human decision** | Business policy, significant architecture, approval, commits, and changes to local data |

**LB-CR-001 outcome:**

- All [8 tasks](specs/changes/LB-CR-001/plan.md#10-implementation-tasks) are complete. The suite has 224 passing tests: the 72 baseline tests, unedited, and 152 new ones. Suite and Ruff checks were rerun cleanly on 2026-12-14.
- 10 of the 51 criteria cover screens and were verified in the browser, one of them partly by API tests. The other 41 rest on automated tests.
- The concurrency tests fail when the unique index or the conditional update is removed, so they do test the protection.
- The upgrade was run twice on a copy of an existing database, and existing rows were unchanged.

**Limitations to discuss:**

- **The gates are instructions, not enforcement.** The agent is told to check the hash and run the tests, but there is no CI pipeline or hook that forces it.
- **Browser checks are not repeatable from the repository.** The scripts were temporary. Only Chrome was used, with no screen reader.
- **The evidence is thin:** one change, one developer, a small fictional application, and simulated business approvals. The spec and plan were `Ready`, never formally `Approved`.
- **Specs do not consolidate yet.** The baseline spec still describes the application before LB-CR-001. After many changes, current behavior would be spread across several specs.

## For discussion

On your client engagements, with several teams, real approvers, and a large existing codebase, where would this break first: one spec and plan per change, readiness gates that rely on the agent following instructions, or keeping the specs current as changes accumulate?
