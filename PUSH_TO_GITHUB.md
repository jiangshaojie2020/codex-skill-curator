# Push to GitHub

This repository is ready locally. To publish it, authenticate GitHub first, then run one of the following.

## Option A: GitHub CLI

```bash
brew install gh
gh auth login
gh repo create codex-skill-curator --public --source=. --remote=origin --push
```

## Option B: Existing remote repo

Create an empty GitHub repository named `codex-skill-curator`, then:

```bash
git remote add origin git@github.com:<your-user>/codex-skill-curator.git
git push -u origin main
```

or with HTTPS:

```bash
git remote add origin https://github.com/<your-user>/codex-skill-curator.git
git push -u origin main
```

## Local install command

```bash
mkdir -p ~/.codex/skills ~/.codex/bin
cp -R skills/codex-skill-curator ~/.codex/skills/
cp scripts/codex_skill_curator.py ~/.codex/bin/codex-skill-curator
chmod +x ~/.codex/bin/codex-skill-curator
```
