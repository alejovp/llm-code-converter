---
name: sdd
description: Use whenever working with Spec-Driven Development in this project (docs/constitution.md or any file inside specs/) — drafting, reviewing, or changing specs, plans, and tasks, or implementing and validating tasks from a spec.
---

## Workflow
Constitution → Spec → Clarification → Plan → Tasks → Implementation → Validation →
Change.
- Never move to the next phase without the user's explicit approval.
- The spec is authoritative: if something is not in the spec, do not implement it. If a
decision is missing, stop and ask.
- Make requirement changes in the spec first, then in the plan and tasks, and finally in
the code.
- Keep each spec in its own directory: `specs/NNN-name/` with `spec.md`, `plan.md`, and
`tasks.md`.
- Update `MEMORY.md` after completing each phase.

## Output language
Always use English for file and directory names and for project artifacts such as specs,
plans, tasks, documentation, code, and comments. This applies even when the conversation or
source material is in another language. For user-facing text, follow the project's
established language and localization conventions; it may be in any language the project
requires.

## Spec template (spec.md)
```
# Spec NNN — <Name>
Status: draft | approved | implemented
## Context and objective
## Users
## User stories
- US-1. As a <role>, I want <action> so that <benefit>.
## Definitions (only if any terms could be interpreted in multiple ways)
## Functional requirements
## Non-functional requirements
## Edge cases
## Out of scope
## Completion criteria
## Open questions
- [NEEDS CLARIFICATION] <question>
```
The spec describes the WHAT and the WHY. Do not include stack, architecture, or file names.

## EARS requirements
- FR-x: WHEN <event>, THE SYSTEM SHALL <response>.
- FR-x: IF <undesired condition>, THEN THE SYSTEM SHALL <response>.
- FR-x: WHILE <state>, THE SYSTEM SHALL <response>.
- FR-x: THE SYSTEM SHALL <permanent behavior>.
Each FR must be verifiable: do not use terms such as "fast," "intense," or "beautiful"
without a measurable criterion.

## Spec size
Keep the spec in proportion to the change. For a change confined to one file or one screen,
aim for about 10 FRs and never exceed 15, with at most 5 NFRs.
- State each behavior once, as a rule; do not write one FR per state combination, message
  or color. Exact copy and values go in Definitions or a short table, not in separate FRs.
- Add an edge case only if it changes what the user sees or what the code must do.
- If the spec still needs more than 15 FRs, stop and propose splitting it, or doing the
  change as a small `/feature` plan instead.
- When reviewing a spec, report a spec over these limits as a blocking finding.

## Plan (plan.md)
Files and responsibilities · Pure functions · Algorithm in
pseudocode · Interface · Decisions justified with the rejected alternative · Test strategy
using the project's established test framework and command. Indicate which FR each part
covers.

## Tasks (tasks.md)
```
- [ ] **Tn. <Description>.** FR-x, FR-y
 - Done when: <verifiable check>.
```
Each task should take no more than 20–30 minutes and must be ordered by dependency. If there
are more than 10 tasks, propose splitting the spec.

## Implementation
Work on one task at a time: write tests first (red), then the code, run the project's
established test command (green), mark the task complete, and stop.