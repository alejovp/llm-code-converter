---
name: feature
description: Plan a small change that doesn't warrant a full SDD spec, and wait for approval before touching any file. Use when the user runs /feature <description>.
argument-hint: <what to add or change>
disable-model-invocation: true
---

I want to add this feature: $ARGUMENTS

First read MEMORY.md for the current project state, then AGENTS.md and
docs/constitution.md.

Before writing any code, prepare a plan with:
1. How you'll implement it, following the rules in AGENTS.md and docs/constitution.md.
2. Which files you'll change and what changes in each.
3. The edge cases and open questions I must decide before you start.
4. What you'd update in AGENTS.md and MEMORY.md.

Don't modify any file until I approve the plan.
