# Codex Skill Curator

A portable Codex skill plus zero-dependency CLI for managing local Codex skills.

It helps you:

- inventory installed skills under `~/.codex/skills`
- audit `SKILL.md` metadata and duplicate skill names
- inspect update manifests under `~/.codex/skill-update-manifests`
- check and apply GitHub-backed skill updates with backups
- recommend relevant skills for a task prompt

## Repository layout

```text
skills/codex-skill-curator/      # installable Codex skill
scripts/codex_skill_curator.py   # CLI used by the skill
```

## Install

```bash
mkdir -p ~/.codex/skills
cp -R skills/codex-skill-curator ~/.codex/skills/
mkdir -p ~/.codex/bin
cp scripts/codex_skill_curator.py ~/.codex/bin/codex-skill-curator
chmod +x ~/.codex/bin/codex-skill-curator
```

Restart Codex or open a new thread so the new skill appears in the active skill list.

## Quick start

```bash
# dashboard
python3 scripts/codex_skill_curator.py doctor

# list skills
python3 scripts/codex_skill_curator.py inventory

# audit metadata and duplicates
python3 scripts/codex_skill_curator.py audit --severity warn

# inspect update manifests
python3 scripts/codex_skill_curator.py manifests

# check GitHub updates from manifests
python3 scripts/codex_skill_curator.py check-updates

# apply manifest-backed updates with backups
python3 scripts/codex_skill_curator.py apply-updates --dry-run
python3 scripts/codex_skill_curator.py apply-updates

# recommend skills for a task
python3 scripts/codex_skill_curator.py recommend --task "WRF-Chem VOC/O3 manuscript writing"
```

## Update manifest format

Place JSON files in `~/.codex/skill-update-manifests/*.json`:

```json
{
  "kind": "codex-skill-update-manifest",
  "group": "example-skills",
  "items": [
    {
      "name": "example-skill",
      "repo": "owner/repo",
      "ref": "main",
      "path": "skills/example-skill",
      "installed_sha": "abc123..."
    }
  ]
}
```

`apply-updates` downloads the GitHub repo zip for each changed item, copies the requested `path` into `~/.codex/skills/<name>`, and moves the previous folder to `~/.codex/skills-backups/`.

## Design notes

- No third-party Python dependencies.
- Does not delete skills automatically.
- Does not guess upstream sources for unmanaged skills.
- Intended to be universal; project-specific routing can be layered on top via task prompts and local memory.
