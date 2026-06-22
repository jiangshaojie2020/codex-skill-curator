---
name: codex-skill-curator
description: Manage local Codex skills. Use when the user asks to inventory installed skills, audit SKILL.md metadata, find duplicate or noisy skills, check or apply GitHub-backed skill updates from manifests, recommend which skills to invoke for a task, or maintain a clean Codex skill library across projects and sessions.
---

# Codex Skill Curator

Use this skill to keep a local Codex skill library healthy, current, and usable.

## Default workflow

1. Inspect the local skill library:
   ```bash
   python3 scripts/codex_skill_curator.py inventory
   ```
2. Run a health check:
   ```bash
   python3 scripts/codex_skill_curator.py audit --severity warn
   ```
3. Check update manifests:
   ```bash
   python3 scripts/codex_skill_curator.py check-updates
   ```
4. Recommend skills for a task:
   ```bash
   python3 scripts/codex_skill_curator.py recommend --task "paper writing for WRF-Chem VOC/O3 manuscript"
   ```
5. Apply updates only when explicitly requested or clearly intended:
   ```bash
   python3 scripts/codex_skill_curator.py apply-updates
   ```

## When working inside an installed skill folder

The bundled CLI is in `scripts/codex_skill_curator.py` relative to this `SKILL.md`.
If the script is also installed on PATH as `codex-skill-curator`, prefer the PATH command.

## Safety rules

- Do not delete skills automatically.
- Treat `apply-updates` as a modifying operation: it backs up old skill folders under `~/.codex/skills-backups/` before replacement.
- For pruning, only produce candidates unless the user explicitly asks to remove or archive.
- If a skill has no update manifest, report it as unmanaged rather than guessing its upstream.
- Keep user project memory separate from skill inventory; only read project memory when the user asks for project-specific routing.

## Common commands

```bash
# Summary dashboard
python3 scripts/codex_skill_curator.py doctor

# JSON inventory for downstream tools
python3 scripts/codex_skill_curator.py inventory --format json

# Find relevant skills
python3 scripts/codex_skill_curator.py inventory --query wrf
python3 scripts/codex_skill_curator.py recommend --task "Qinling VOC manuscript with OBM and WRF evidence"

# Update flow
python3 scripts/codex_skill_curator.py manifests
python3 scripts/codex_skill_curator.py check-updates
python3 scripts/codex_skill_curator.py apply-updates --dry-run
python3 scripts/codex_skill_curator.py apply-updates
```

## Output interpretation

- `error`: likely broken skill metadata or missing `SKILL.md`; fix soon.
- `warn`: usability or routing risk; review before installing more skills.
- `info`: optional cleanup or UI-quality improvement.
- `update`: upstream commit differs from the recorded `installed_sha` in a manifest.
