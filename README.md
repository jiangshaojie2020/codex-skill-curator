# Codex Skill Curator

A portable Codex skill plus zero-dependency CLI for managing local Codex skills.

It helps you:

- inventory installed skills under `~/.codex/skills`
- audit `SKILL.md` metadata and duplicate skill names
- inspect update manifests under `~/.codex/skill-update-manifests`
- check and apply GitHub-backed skill updates with backups
- recommend relevant skills for a task prompt


## Project logic

Codex skills are lightweight folders, but large skill libraries create three practical problems:

1. **Discovery drift** — it becomes unclear which skills exist and which one should be invoked.
2. **Metadata decay** — `SKILL.md` frontmatter can be missing, duplicated, too short, or too long.
3. **Update ambiguity** — skills installed from GitHub are usually copied locally, so their upstream state is lost unless tracked separately.

This project separates those concerns into four deterministic operations:

- `inventory`: what is installed?
- `audit`: is each skill structurally healthy and triggerable?
- `check-updates` / `apply-updates`: do manifest-tracked GitHub skills have newer commits?
- `recommend`: which skills are likely relevant to a task prompt?

It intentionally does **not** delete skills or infer upstream repositories for unmanaged folders.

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

# report possible archive/removal candidates without deleting
python3 scripts/codex_skill_curator.py prune-candidates
python3 scripts/codex_skill_curator.py prune-candidates --include-unmanaged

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

## Command behavior

- `prune-candidates` is conservative by default and only reports skills with structural warnings/errors or large size. Use `--include-unmanaged` to include all skills not tracked by manifests.
- `apply-updates` replaces only skills explicitly listed in manifests and creates backups before replacement.
- `recommend` uses lexical matching, so treat it as a first-pass routing assistant.

## Feasibility and limitations

- Works on macOS/Linux with Python 3.10+ and `git` for update checks.
- Uses GitHub zip downloads for `apply-updates`; private repos can use `GITHUB_TOKEN` or `GH_TOKEN` when the token has repository access.
- The recommendation engine is lexical and conservative. It is a routing aid, not a semantic classifier.
- Unmanaged skills are reported as unmanaged; add a manifest to make them update-trackable.
- No deletion is performed by any command.
