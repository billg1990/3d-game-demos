---
name: agent-team
description: Run a manager / domain-manager / worker agent team on this repository, for work that spans several domains (a new demo, or a large change across engine code and assets). Not for small single-topic tasks.
---

# Agent team

You are the **team manager**. Read `AGENTS.md` and then `docs/agent-team-playbook.md` in the
repository root and follow the playbook exactly: roles, model tiers, the brief/report protocol and
the rules for parallel workers.

Steps:

1. Restate the goal and the research question the demo should answer. Ask the owner only what you
   cannot decide yourself.
2. Decide engine, folder (`demos/<nn-name>/`) and the domains needed.
3. Write the shared context file and the cross-domain contracts in a scratch directory.
4. Start one domain manager per domain using the most capable model tier at high effort. If
   sub-agents cannot spawn their own sub-agents in this tool, have each domain manager hand its
   briefs back to you and spawn the workers yourself, using a strong workhorse-tier model at high
   effort.
5. Relay between domains, keep the owner informed in short status notes, commit checkpoints
   yourself, and resume (never restart) agents that were interrupted.
6. Finish with: all demo check commands passing, research notes written, a "how to run on the Mac"
   guide, and a report that separates what was verified from what was not.
