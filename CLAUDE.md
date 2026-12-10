# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`banking-sdd-lab` is a hands-on learning lab for designing and running a custom, lightweight, AI-assisted **Spec-Driven Development (SDD)** workflow with Claude Code.

The subject application is a fictional digital banking portal:

- Backend: Python / FastAPI
- Database: SQLite
- Frontend: HTML / CSS / JavaScript

The portal serves as an existing codebase that future banking change requests will modify.

The SDD workflow is designed in-house. **Do not introduce GitHub Spec Kit, OpenSpec, or any other SDD framework** (no tooling, templates, or directory conventions). Concepts from them may be borrowed selectively, but only after discussing it with the user.

## Key References

These files are the source of truth. Read them instead of copying their contents here.

- `enterprise-standards.md`: engineering, security, coding, and quality standards. Consult it before making architectural, design, or implementation decisions.
- `specs/`: application specifications, the authoritative description of intended behavior. Kept in the repository alongside the code.

If either is missing or silent on a decision you need to make, say so and ask. Do not fill the gap with invented standards or business rules.

## Working Rules

**Standards**
- Follow the applicable standards in `enterprise-standards.md`.
- When a requirement conflicts with a standard, surface the conflict explicitly. Do not silently pick one.

**Spec-driven changes**
- Read the relevant spec before implementing or modifying functionality.
- Keep specs and implementation aligned. A behavior change updates the spec, and code must not diverge from the approved spec.
- Preserve existing functionality unless the approved spec requires a change.

**Lightweight workflow**
- Avoid unnecessary documents and intermediate artifacts. Update existing artifacts rather than creating new ones.
- Batch material clarification questions into a single consolidated round instead of repeated discovery rounds.
- State assumptions and unresolved decisions explicitly.

**Engineering and verification**
- Follow the repository's established architecture and conventions once they exist.
- Add appropriate automated tests with each change.
- Run the relevant tests and report the actual results. Never claim verification without evidence.

**Human oversight**
- Ask the user before consequential or materially ambiguous decisions (business rules, security posture, data model, architecture).
- Do not commit or push unless explicitly asked.

## Commands

Run all commands from the repository root (Python 3.13). On macOS/Linux, use `.venv/bin/` instead of `.venv/Scripts/`.

```bash
# Install (creates .venv, installs the app plus dev tools)
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"

# Configuration: environment variables only (see .env.example; no .env file is loaded).
# SIMULATED_CUSTOMER_ID is required, or every customer endpoint returns 401.
export SIMULATED_CUSTOMER_ID=6f1c2a4e-8b3d-4e5f-9a7b-1c2d3e4f5a60   # PowerShell: $env:SIMULATED_CUSTOMER_ID = "..."

# Create the schema and seed fictional data (idempotent; creates ./banking.db)
.venv/Scripts/python -m scripts.init_db

# Run the app at http://127.0.0.1:8000 (API docs at /docs)
.venv/Scripts/python -m uvicorn app.main:app --reload

# Tests: full suite, one file, one test
.venv/Scripts/python -m pytest
.venv/Scripts/python -m pytest tests/test_cards_api.py
.venv/Scripts/python -m pytest tests/test_cards_api.py::test_ac12_block_active_card

# Lint and format
.venv/Scripts/ruff check .
.venv/Scripts/ruff format .
```

To reset local data, delete `banking.db` and rerun the init script.
