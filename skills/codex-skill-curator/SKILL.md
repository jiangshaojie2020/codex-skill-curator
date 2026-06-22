---
name: codex-skill-curator
description: Manage local Codex skills. Use when the user asks to inventory installed skills, audit SKILL.md metadata, find duplicate or noisy skills, check or apply GitHub-backed skill updates from manifests, recommend which skills to invoke for a task, or maintain a clean Codex skill library across projects and sessions.
---

# Codex Skill Curator

Use this skill to keep a local Codex skill library healthy, current, and usable.

## Command resolution

Prefer the installed PATH command when available:

```bash
codex-skill-curator doctor
```

If it is not on PATH, use the bundled script from the installed skill folder:

```bash
python3 ~/.codex/skills/codex-skill-curator/scripts/codex_skill_curator.py doctor
```

If working inside this repository, the repo-local script is also valid:

```bash
python3 scripts/codex_skill_curator.py doctor
```

## Default workflow

1. Inspect the local skill library:
   ```bash
   codex-skill-curator inventory
   ```
2. Run a health check:
   ```bash
   codex-skill-curator audit --severity warn
   ```
3. Check update manifests:
   ```bash
   codex-skill-curator check-updates
   ```
4. Recommend skills for a task:
   ```bash
   codex-skill-curator recommend --task "paper writing for WRF-Chem VOC/O3 manuscript"
   ```
5. Apply updates only when explicitly requested or clearly intended:
   ```bash
   codex-skill-curator apply-updates --dry-run
   codex-skill-curator apply-updates
   ```

## Safety rules

- Do not delete skills automatically.
- `prune-candidates` only reports candidates; it never deletes. By default it is conservative; add `--include-unmanaged` to list all untracked skills.
- Treat `apply-updates` as a modifying operation: it backs up old skill folders under `~/.codex/skills-backups/` before replacement.
- If a skill has no update manifest, report it as unmanaged rather than guessing its upstream.
- Keep user project memory separate from skill inventory; only read project memory when the user asks for project-specific routing.

## Common commands

```bash
codex-skill-curator --version
codex-skill-curator doctor
codex-skill-curator inventory --format json
codex-skill-curator inventory --query wrf
codex-skill-curator audit --severity warn
codex-skill-curator manifests
codex-skill-curator check-updates
codex-skill-curator apply-updates --dry-run
codex-skill-curator prune-candidates
codex-skill-curator prune-candidates --include-unmanaged
codex-skill-curator recommend --task "Qinling VOC manuscript with OBM and WRF evidence"
```

## Output interpretation

- `error`: likely broken skill metadata or missing `SKILL.md`; fix soon.
- `warn`: usability or routing risk; review before installing more skills.
- `info`: optional cleanup or UI-quality improvement.
- `update`: upstream commit differs from the recorded `installed_sha` in a manifest.
- `unmanaged`: installed locally but not tracked by any update manifest.
