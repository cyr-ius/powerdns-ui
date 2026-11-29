# AGENTS.md

Instructions for AI agents operating in this repository.

## Project

- Project name for the `security-review` MCP server: `powerdns-ui`.
- Always use this name in `save_security_report`.

## Session start

At the start of every session, before answering the first message
(even a question), call `get_development_standards` with the technology
`agents` on the `security-review` MCP server and apply it.

## Purpose

This document defines the rules and workflow that AI agents must follow when analyzing, modifying, testing, or deploying this repository.

The objective is to:

- quickly understand the project structure;
- prepare a consistent local development environment;
- apply the required development standards;
- run the appropriate validation checks;
- avoid common dependency and implementation mistakes.

## Agent behavior

Before making any change, AI agents **must**:

1. Read and understand the relevant source files.
2. Identify existing architectural patterns and conventions.
3. Get the development standards of the technologies you touch from the `security-review`
   MCP server (see [Before writing code](#before-writing-code)) and apply them.
4. Make the smallest possible change required.
5. Run the appropriate verification commands.
6. Clearly report performed changes and validation results.

AI agents **must not**:

- introduce new dependencies without justification;
- replace existing technologies or patterns without approval;
- manually modify generated files;
- ignore existing conventions;
- bypass failing validation checks;
- create duplicated implementations when an existing component can be extended.

## Before writing code

- Call `get_development_standards` with the files you are going to change
  (or the technologies of the change).
- Apply these standards. Report any deviation with its reason.
- Do not copy the standards here: the server provides them up to date.
- In case of conflict with the standards of the server, this file wins.

## Security invariants

Each one is covered by a test in `backend/tests`; keep them when you change the code.

- A non-admin only sees and changes the zones of the accounts they belong to,
  including in the global search (`test_server.py`).
- The allowed record types of a zone (LUA included) are enforced by the API, not
  only by the UI: outside them, only deletions are accepted (`test_zones.py`).
- Creating or deleting a catalog, or changing its members, needs the account
  admin role, on the member zone and on the catalog (`test_catalogues.py`).
- Only a super admin may create a zone (or catalog) nested under a zone of
  another account: it would take over that account's names (`test_zones.py`).
