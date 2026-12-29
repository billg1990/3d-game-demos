# AGENTS.md

Guidance for any AI coding agent (Claude Code, Gemini CLI, Codex, Cursor, …) working in this
repository. Tool-neutral on purpose: nothing here assumes a particular vendor or model.

## What this repository is

A research and prototyping space for one question: **how far can a team of AI agents get in
making 3D games with no human game developer or artist involved?**

- The owner is not a game developer or graphic designer. Engine work, 3D models, textures,
  animation, sound and packaging are all done by agents.
- Each demo tries something different (genre, engine, asset pipeline). All kinds of 3D games are in
  scope, for desktop and mobile. For now, builds only need to run on the owner's Mac
  (Apple Silicon MacBook Pro).
- **The findings matter as much as the games.** Every demo must leave behind honest notes on which
  tools and pipelines worked, which did not, and what it cost.
- Nothing here is sold or published as a product. The repository is public, so licences are still
  recorded accurately.

## Layout

```
demos/<nn-name>/        one self-contained demo per folder (its own README, docs/, tools/, tests)
shared/                 assets used by more than one demo (e.g. shared/forest-kit/)
tools/                  asset pipelines that generate what is in demos/ and shared/
docs/research/          cross-demo findings (asset, character, weapon, environment pipelines…)
docs/agent-team-playbook.md   how to run a multi-agent team on this repo
```

Existing demos:

| Demo | Engine | What it explores |
|---|---|---|
| `demos/01-solar-system` | Godot 4 | Text-only engine authoring, procedural textures, macOS export from Linux |
| `demos/02-action-rpg` | Godot 4 | Third-person character: mesh, rig, skinning, shading, animation |
| `demos/03-forest-fps` | Three.js + TypeScript | Browser engine, first-person weapon model and reload animation |

New demos get the next number. Prefer trying a different engine or pipeline than the previous
demos when it serves the research question, and say why you chose it.

## How to work here

### Everything is made by code
- Author engine projects as text files; do not depend on a GUI editor.
- Generate assets with scripts (Python, headless Blender, engine scripts) kept under `tools/`, so
  they rebuild with one command. Aim for byte-identical rebuilds and keep checksums.
- Third-party assets are allowed for comparison or as alternates. Record source, licence and
  licence evidence in the demo's `MANIFEST.md`. Never claim something is agent-made when a
  third-party file fed into it — state the limits of the claim.
- Do not use paid services (AI image/3D generation, signing, hosting) unless the owner says so.
  Documenting them as options is welcome.

### Look at what you make
- Tests and metrics are necessary but not enough. Render screenshots (software rendering is fine)
  and actually open them. Several bugs in this repo passed every headless test and were only
  visible in a drawn frame.
- Judge art from the in-game camera, not only from a flattering preview render.

### Be honest about what is verified
Agents here usually have no GPU, no Mac, no ears and cannot watch motion in real time. So:
- Separate **checked** (with the command and the result) from **not checked**, in every report,
  README and research note.
- Never present a stand-in, placeholder or estimated number as final.
- Say plainly when something failed or was skipped. A known weakness written down is a finding;
  a hidden one is a defect.

### Conventions
- Asset interchange: glTF binary (`.glb`), +Y up, metres, no Draco/meshopt/quantization (Godot
  rejects them).
- Each demo has a single check command documented in its README (for example
  `tools/run_checks.sh` or `npm run check`). Run it before calling work done, and never skip or
  disable a test to get a pass.
- Each demo documents how to run it on the owner's Mac, written for a non-developer.
- Keep generated junk out of git (`node_modules/`, build output, engine caches, `__pycache__/`).
  Do commit generated assets that the game needs to run.

### Repository rules
- **No GitHub Actions / CI.** Do not add workflows. (An old one is kept for reference under
  `demos/01-solar-system/docs/ci-disabled/`.)
- Commit directly to `main`; demos are experiments, no pull requests needed unless asked.
- No releases, tags, hosted pages or other publishing without the owner's explicit yes.
- Before deleting anything you did not create, check what it is. If a permission system refuses an
  action, do not work around it or ask another agent to do it — tell the owner.
- Do not put personal details, model names or vendor names in commits or code comments.

## Working as an agent team

Larger demos here were built by a three-level agent team (manager → domain managers → workers).
If you are asked to work that way, follow [`docs/agent-team-playbook.md`](docs/agent-team-playbook.md).
It describes roles, which *class* of model fits each role (without naming vendors), the brief and
report protocol, and the lessons learned.

For a small, single-topic task, just do the work directly; a team is overhead.
