# Agent team playbook

How to run a multi-agent team on this repository. Written to be vendor-neutral: it names *classes*
of model, not products. Map them to whatever your tool offers.

Use a team when a task spans several domains (engine code, characters, environment art, weapons,
audio, packaging). For a single-topic task, one agent working directly is faster and cheaper.

## Roles

| Role | Does | Does not |
|---|---|---|
| **Team manager** (the session the owner talks to) | Understands the goal, picks engine and repo layout, identifies domains, creates one domain manager per domain, relays between domains, tracks everything, commits, reports to the owner | Do the itemized work itself |
| **Domain manager** (one per domain) | Probes feasibility, decides the approach, splits the domain into itemized tasks, writes worker briefs, reviews results by re-running checks and looking at output, integrates, writes the domain's research note | Take the worker's word for it |
| **Worker** (one per itemized task) | Carries out one brief end to end, looks at its own output, writes a report | Touch files outside its brief, commit, or change scope |

Typical domains in this repo: game engineering (one per demo), characters & animation,
environment art, weapons/props, audio, build & distribution.

## Which model for which role

Pick by capability class, not by brand. Most vendors offer roughly these tiers:

| Tier | Typical description | Use for |
|---|---|---|
| **Frontier / most capable** | The vendor's top reasoning model; slowest and most expensive | Team manager and domain managers: planning, judgement, cross-domain trade-offs, review |
| **Strong workhorse** | High-capability model one step below the top, good at long coding tasks | Workers: itemized implementation, asset scripts, tests, documents |
| **Fast / small** | Cheapest and quickest | Lookups, file searches, simple summaries only — not for art or engine work here |

Reasoning effort (where the tool has such a setting):

| Role | Model tier | Effort |
|---|---|---|
| Team manager | Frontier | Medium — it coordinates more than it computes |
| Domain manager | Frontier | High |
| Worker | Strong workhorse | High |

The split that proved itself: **the most capable model decides and reviews; a strong, cheaper model
executes at high effort.** If your vendor has only two tiers, use the top tier for managers and
workers alike rather than dropping workers to the fast tier — visual and engine work needs it.

Workers must be able to see images (to inspect their own renders). Do not use a text-only model.

## Protocol

Many tools do not let a sub-agent spawn its own sub-agents. This protocol works either way.

1. **Shared context.** The team manager writes one `common` file: goal, environment (tools,
   versions, what the network allows), repo layout, cross-domain contracts, rules. Every agent
   reads it first.
2. **Contracts before content.** Before parallel work starts, fix the interfaces between domains in
   writing: file formats, axes and units, node and clip names, data-file schemas, budgets
   (triangles, draw calls, megabytes). This was the single most valuable step — it let many
   workers run in parallel and made their outputs interchangeable. Ship a crude placeholder that
   obeys the contract on day one so game code is never blocked on art.
3. **Briefs.** A domain manager writes one self-contained brief file per task: goal, exact files the
   worker owns, inputs, acceptance checks, what to report. A worker knows nothing but its brief
   and the common files.
4. **Spawning.** If domain managers can spawn workers, they do. If not, they hand the brief list
   (with ordering and what can run in parallel) to the team manager, who spawns the workers and
   later resumes the domain manager with the report paths.
5. **Reports.** Each worker writes a report file next to its brief: what was built, checks run with
   results, what was *not* checked, weak points, deviations from the brief, needs from others.
6. **Shared findings log.** One append-only file where anyone records discoveries that affect other
   domains (engine pitfalls, tool bugs, contract changes, "X is now final" with checksums).
7. **Review rounds.** The domain manager reviews by re-running the checks and opening the pictures,
   then writes the next round. Typical shape: round 1 build in parallel → round 2 integrate and
   polish → final pass on final inputs.
8. **Final declarations.** A domain that feeds others declares its output final (time + checksums)
   in the findings log, so downstream final passes know what they tested against.
9. **Commits.** Only the team manager commits, in checkpoints, so parallel workers never fight over
   git.

Briefs, reports and the findings log are working files; keep them in a scratch area, not in the
repository. What belongs in the repository is the result: code, assets, manifests, READMEs and the
research notes distilled from those reports.

## Rules for parallel workers

- Own disjoint files. The brief lists them; touch nothing else.
- Never delete files you did not create.
- Use unique names for scripts, processes, ports and output folders (prefix with your task id).
  Never stop processes by name or pattern — a worker once killed two others' jobs that way.
- Cap CPU use (a couple of threads each) and run one heavy job at a time; state the machine's size
  in the common file.
- Work against a frozen copy of another domain's files when they may change under you, and record
  which version you measured.
- Do not commit or push.
- If the permission system refuses an action, stop and report it. Never retry it another way, and
  never ask another agent to do it for you. Managers do not perform refused actions on a worker's
  behalf either — it goes to the owner.

## Lessons from the first three demos

- **Pictures catch what tests cannot, and the reverse.** Metrics found resampling errors, knee
  snaps and clipping; only a screenshot from the game camera showed the sword was invisible from
  behind, a reticle was four pixels wide, or a drawn game was frozen while headless tests passed.
- **Budget for what nobody can verify.** Frame rate, feel, motion at real speed and sound were never
  checked by any agent. Build the owner a short first-run checklist and an in-game benchmark, and
  treat their ten minutes of play as the most valuable test.
- **Ask every worker for weak points.** Reports that list their own shortfalls made reviews fast
  and kept the research honest.
- **Measure on the thing that ships.** The same animation slid 0.2 cm on one mesh and 3.5 cm on
  another; a triangle goal was set from an engine counter that undercounted.
- **Managers must re-verify.** Reviews that re-ran checks found claims that were not yet true (for
  example a "no third-party input" label on a build that still read a library file).
- **Usage limits and restarts happen.** Many workers in parallel can exhaust a rate limit together.
  Keep work resumable: files on disk, reports written as you go, checkpoint commits by the team
  manager, and resume agents rather than restarting them.
- **Cross-engine assets work.** One forest kit (glTF + a JSON level file with a written schema)
  fed both a Godot and a Three.js demo without changes.

For the detailed findings per topic, read `docs/research/` and each demo's `docs/`.
