#!/usr/bin/env python3
"""Codex Skill Curator: inventory, audit, update, and route local Codex skills.

No third-party dependencies. Works with skill folders containing SKILL.md and
optional update manifests under ~/.codex/skill-update-manifests/*.json.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import fnmatch
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import urllib.request
import zipfile
from dataclasses import dataclass, asdict
from typing import Any

VERSION = "0.3.0"
HOME = pathlib.Path.home()
DEFAULT_CODEX_HOME = pathlib.Path(os.environ.get("CODEX_HOME", HOME / ".codex"))
DEFAULT_SKILLS_DIR = DEFAULT_CODEX_HOME / "skills"
DEFAULT_MANIFEST_DIR = DEFAULT_CODEX_HOME / "skill-update-manifests"
DEFAULT_BACKUP_DIR = DEFAULT_CODEX_HOME / "skills-backups"
IGNORE_DIRS = {"codex-primary-runtime"}
STOPWORDS = {"and","or","the","a","an","to","of","in","on","for","with","by","from","as","is","are","be","my","your","our","this","that","these","those","using","use","into","about"}

REPO_URL_RE = re.compile(r"^(?P<owner>[^/]+)/(?P<repo>[^/]+)$")

@dataclass
class Skill:
    folder: str
    path: str
    name: str | None
    description: str | None
    source: str
    frontmatter: dict[str, Any]
    has_skill_md: bool
    size_bytes: int
    script_count: int
    reference_count: int
    agent_metadata: bool

@dataclass
class AuditIssue:
    severity: str
    code: str
    skill: str
    message: str


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


def read_text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Small YAML-frontmatter parser for common scalar/list fields.

    It intentionally avoids PyYAML. It handles the simple frontmatter used by
    most Codex skills: key: value, folded values, and simple list blocks.
    """
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text
    fm_lines = lines[1:end]
    body = "\n".join(lines[end + 1 :])
    data: dict[str, Any] = {}
    current_key: str | None = None
    collecting_folded = False
    folded: list[str] = []
    for raw in fm_lines:
        line = raw.rstrip("\n")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if collecting_folded:
            if re.match(r"^[A-Za-z0-9_.-]+:\s*", line):
                data[current_key or ""] = " ".join(s.strip() for s in folded).strip()
                collecting_folded = False
                folded = []
                current_key = None
            else:
                folded.append(stripped)
                continue
        m = re.match(r"^([A-Za-z0-9_.-]+):\s*(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        current_key = key
        if val in (">", "|", ">-", "|-", ">+", "|+"):
            collecting_folded = True
            folded = []
        elif val.startswith("[") and val.endswith("]"):
            items = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
            data[key] = items
        else:
            data[key] = val.strip("'\"")
    if collecting_folded and current_key:
        data[current_key] = " ".join(s.strip() for s in folded).strip()
    return data, body


def detect_source(path: pathlib.Path, skills_dir: pathlib.Path) -> str:
    rel = path.relative_to(skills_dir) if path.is_relative_to(skills_dir) else path
    parts = rel.parts
    if parts and parts[0] == ".system":
        return "system"
    if ".codex" in str(path):
        return "local"
    return "unknown"


def folder_size(path: pathlib.Path) -> int:
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def scan_skills(skills_dir: pathlib.Path) -> list[Skill]:
    skills: list[Skill] = []
    if not skills_dir.exists():
        return skills
    candidates = []
    for child in sorted(skills_dir.iterdir(), key=lambda p: p.name.lower()):
        if child.name.startswith(".") and child.name != ".system":
            continue
        if child.is_dir():
            if child.name in IGNORE_DIRS:
                continue
            if child.name == ".system":
                candidates += [p for p in child.iterdir() if p.is_dir()]
            else:
                candidates.append(child)
    for d in candidates:
        skill_md = d / "SKILL.md"
        fm: dict[str, Any] = {}
        desc = None
        name = None
        has = skill_md.exists()
        if has:
            text = read_text(skill_md)
            fm, _ = parse_frontmatter(text)
            name = fm.get("name")
            desc = fm.get("description")
        skills.append(
            Skill(
                folder=d.name,
                path=str(d),
                name=name,
                description=desc,
                source=detect_source(d, skills_dir),
                frontmatter=fm,
                has_skill_md=has,
                size_bytes=folder_size(d),
                script_count=len(list((d / "scripts").rglob("*"))) if (d / "scripts").exists() else 0,
                reference_count=len(list((d / "references").rglob("*"))) if (d / "references").exists() else 0,
                agent_metadata=(d / "agents" / "openai.yaml").exists(),
            )
        )
    return skills


def format_table(rows: list[dict[str, Any]], columns: list[str]) -> str:
    if not rows:
        return "(none)"
    widths = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in columns}
    out = ["  ".join(c.ljust(widths[c]) for c in columns)]
    out.append("  ".join("-" * widths[c] for c in columns))
    for r in rows:
        out.append("  ".join(str(r.get(c, "")).ljust(widths[c]) for c in columns))
    return "\n".join(out)


def cmd_inventory(args: argparse.Namespace) -> int:
    skills = scan_skills(pathlib.Path(args.skills_dir).expanduser())
    if args.query:
        q = args.query.lower()
        skills = [s for s in skills if q in s.folder.lower() or q in (s.name or "").lower() or q in (s.description or "").lower()]
    if args.format == "json":
        print(json.dumps([asdict(s) for s in skills], indent=2, ensure_ascii=False))
    elif args.format == "csv":
        w = csv.DictWriter(sys.stdout, fieldnames=["folder","name","source","has_skill_md","script_count","reference_count","size_bytes","description"])
        w.writeheader()
        for s in skills:
            w.writerow({"folder":s.folder,"name":s.name,"source":s.source,"has_skill_md":s.has_skill_md,"script_count":s.script_count,"reference_count":s.reference_count,"size_bytes":s.size_bytes,"description":s.description})
    else:
        rows = [{"folder":s.folder,"name":s.name or "", "src":s.source, "scripts":s.script_count, "refs":s.reference_count, "desc": shorten(s.description or "", 72)} for s in skills]
        print(format_table(rows, ["folder","name","src","scripts","refs","desc"]))
        print(f"\nTotal skills: {len(skills)}")
    return 0


def shorten(s: str, n: int) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def audit_skills(skills: list[Skill]) -> list[AuditIssue]:
    issues: list[AuditIssue] = []
    names: dict[str, list[Skill]] = {}
    folders: set[str] = set()
    for s in skills:
        folders.add(s.folder)
        label = s.folder
        if not s.has_skill_md:
            issues.append(AuditIssue("error", "missing-skill-md", label, "SKILL.md is missing"))
            continue
        if not s.name:
            issues.append(AuditIssue("error", "missing-name", label, "frontmatter is missing required name"))
        else:
            names.setdefault(str(s.name), []).append(s)
        if not s.description:
            issues.append(AuditIssue("error", "missing-description", label, "frontmatter is missing required description"))
        elif len(str(s.description).split()) < 8:
            issues.append(AuditIssue("warn", "short-description", label, "description may be too short for reliable triggering"))
        elif len(str(s.description)) > 800:
            issues.append(AuditIssue("warn", "long-description", label, "description is very long and may crowd skill metadata context"))
        if s.size_bytes > 2_000_000:
            issues.append(AuditIssue("info", "large-skill", label, f"skill folder is large ({s.size_bytes/1024/1024:.1f} MB)"))
        if not s.agent_metadata:
            issues.append(AuditIssue("info", "missing-openai-yaml", label, "agents/openai.yaml is absent; optional but useful for UI metadata"))
    for name, group in names.items():
        if len(group) > 1:
            folders_join = ", ".join(s.folder for s in group)
            issues.append(AuditIssue("warn", "duplicate-name", name, f"same frontmatter name used by: {folders_join}"))
    similar = find_similar_folders(sorted(folders))
    for a, b in similar:
        issues.append(AuditIssue("info", "similar-folder", a, f"folder name is similar to {b}; check for duplicate installs"))
    return issues


def find_similar_folders(names: list[str]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    seen = set()
    for i, a in enumerate(names):
        ak = re.sub(r"[-_ ]", "", a.lower())
        for b in names[i+1:]:
            bk = re.sub(r"[-_ ]", "", b.lower())
            if ak == bk and a != b and (a,b) not in seen:
                pairs.append((a,b)); seen.add((a,b))
    return pairs


def cmd_audit(args: argparse.Namespace) -> int:
    issues = audit_skills(scan_skills(pathlib.Path(args.skills_dir).expanduser()))
    if args.severity:
        order = {"info":0,"warn":1,"error":2}
        minv = order[args.severity]
        issues = [i for i in issues if order.get(i.severity,0) >= minv]
    if args.format == "json":
        print(json.dumps([asdict(i) for i in issues], indent=2, ensure_ascii=False))
    else:
        rows = [asdict(i) for i in issues]
        print(format_table(rows, ["severity","code","skill","message"]))
        print(f"\nIssues: {len(issues)}")
    return 1 if any(i.severity == "error" for i in issues) and args.fail_on_error else 0


def load_manifests(manifest_dir: pathlib.Path) -> list[dict[str, Any]]:
    manifests = []
    if not manifest_dir.exists():
        return manifests
    for p in sorted(manifest_dir.glob("*.json")):
        try:
            data = json.loads(read_text(p))
            data["_path"] = str(p)
            manifests.append(data)
        except Exception as exc:
            manifests.append({"_path": str(p), "_error": str(exc), "items": []})
    return manifests

def managed_skill_map(manifest_dir: pathlib.Path) -> dict[str, dict[str, Any]]:
    managed: dict[str, dict[str, Any]] = {}
    for m in load_manifests(manifest_dir):
        for item in m.get("items", []):
            name = item.get("name")
            if name:
                managed[name] = {**item, "manifest": m.get("_path"), "group": m.get("group")}
    return managed


def cmd_manifests(args: argparse.Namespace) -> int:
    manifests = load_manifests(pathlib.Path(args.manifest_dir).expanduser())
    if args.format == "json":
        print(json.dumps(manifests, indent=2, ensure_ascii=False))
        return 0
    rows = []
    for m in manifests:
        rows.append({"file": pathlib.Path(m.get("_path", "")).name, "group": m.get("group", ""), "items": len(m.get("items", [])), "error": m.get("_error", "")})
    print(format_table(rows, ["file","group","items","error"]))
    return 0


def git_latest_sha(repo: str, ref: str) -> str | None:
    out = subprocess.check_output(["git", "ls-remote", f"https://github.com/{repo}.git", f"refs/heads/{ref}"], text=True, timeout=60).strip()
    return out.split()[0] if out else None


def check_updates(manifest_dir: pathlib.Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    checks: list[dict[str, Any]] = []
    manifests = load_manifests(manifest_dir)
    for m in manifests:
        for item in m.get("items", []):
            repo = item.get("repo")
            ref = item.get("ref", "main")
            name = item.get("name") or item.get("path") or repo
            old = item.get("installed_sha")
            latest = None
            error = None
            try:
                latest = git_latest_sha(repo, ref) if repo else None
            except Exception as exc:
                error = str(exc)
            checks.append({"manifest": m.get("_path"), "name": name, "repo": repo, "ref": ref, "installed_sha": old, "latest_sha": latest, "status": "error" if error else ("current" if latest == old else "update"), "error": error})
    return manifests, checks


def cmd_check_updates(args: argparse.Namespace) -> int:
    _, checks = check_updates(pathlib.Path(args.manifest_dir).expanduser())
    if args.format == "json":
        print(json.dumps(checks, indent=2, ensure_ascii=False))
    else:
        rows = [{"status":c["status"],"name":c["name"],"repo":c["repo"],"installed":short_sha(c["installed_sha"]),"latest":short_sha(c["latest_sha"]),"error":shorten(c.get("error") or "", 50)} for c in checks]
        print(format_table(rows, ["status","name","repo","installed","latest","error"]))
    return 1 if any(c["status"] == "error" for c in checks) else 0


def short_sha(s: str | None) -> str:
    return s[:10] if s else ""


def download_repo(repo: str, ref: str, dest: pathlib.Path) -> pathlib.Path:
    url = f"https://codeload.github.com/{repo}/zip/{ref}"
    z = dest / "repo.zip"
    headers = {"User-Agent": "codex-skill-curator"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=180) as resp:
        z.write_bytes(resp.read())
    with zipfile.ZipFile(z) as zipf:
        zipf.extractall(dest)
        tops = {n.split("/")[0] for n in zipf.namelist() if n}
    if len(tops) != 1:
        raise RuntimeError(f"unexpected zip layout for {repo}: {tops}")
    return dest / next(iter(tops))


def apply_updates(args: argparse.Namespace) -> int:
    manifest_dir = pathlib.Path(args.manifest_dir).expanduser()
    skills_dir = pathlib.Path(args.skills_dir).expanduser()
    backup_dir = pathlib.Path(args.backup_dir).expanduser()
    manifests = load_manifests(manifest_dir)
    changed = 0
    for m in manifests:
        if m.get("_error"):
            eprint(f"skip invalid manifest {m['_path']}: {m['_error']}")
            continue
        m_changed = False
        for item in m.get("items", []):
            repo, ref, name, subpath = item.get("repo"), item.get("ref", "main"), item.get("name"), item.get("path", ".")
            if not repo or not name:
                continue
            try:
                latest = git_latest_sha(repo, ref)
            except Exception as exc:
                eprint(f"ERR {name}: {exc}"); continue
            if latest == item.get("installed_sha") and not args.force:
                print(f"current {name}"); continue
            print(f"update {name}: {short_sha(item.get('installed_sha'))} -> {short_sha(latest)}")
            if args.dry_run:
                continue
            with tempfile.TemporaryDirectory(prefix="skill-curator-") as td:
                root = download_repo(repo, ref, pathlib.Path(td))
                src = root / subpath
                if not (src / "SKILL.md").exists():
                    raise RuntimeError(f"SKILL.md not found at {src}")
                dst = skills_dir / name
                if dst.exists():
                    backup_dir.mkdir(parents=True, exist_ok=True)
                    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
                    backup = backup_dir / f"{name}.{ts}"
                    shutil.move(str(dst), str(backup))
                    print(f"  backup -> {backup}")
                shutil.copytree(src, dst)
            item["installed_sha"] = latest
            item["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
            changed += 1; m_changed = True
        if m_changed and not args.dry_run:
            p = pathlib.Path(m["_path"])
            m.pop("_path", None)
            m["last_apply_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
            p.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Applied updates: {changed}" if not args.dry_run else "Dry run complete.")
    return 0


def cmd_prune_candidates(args: argparse.Namespace) -> int:
    """Report safe prune/archive candidates without deleting anything."""
    skills = scan_skills(pathlib.Path(args.skills_dir).expanduser())
    managed = managed_skill_map(pathlib.Path(args.manifest_dir).expanduser())
    issues = audit_skills(skills)
    warn_by_skill: dict[str, list[str]] = {}
    for i in issues:
        if i.severity in {"error", "warn"}:
            warn_by_skill.setdefault(i.skill, []).append(i.code)
    rows = []
    for s in skills:
        reasons = []
        unmanaged = s.folder not in managed and s.source != "system"
        if args.include_unmanaged and unmanaged:
            reasons.append("unmanaged")
        if s.folder in warn_by_skill:
            reasons += warn_by_skill[s.folder]
        if s.name in warn_by_skill:
            reasons += warn_by_skill[s.name]
        if s.size_bytes > args.large_bytes:
            reasons.append("large")
        # Avoid recommending deletion of core/system skills. This is only an archive-review list.
        if reasons and s.source != "system":
            rows.append({"folder": s.folder, "name": s.name or "", "reasons": ",".join(sorted(set(reasons))), "size_mb": f"{s.size_bytes/1024/1024:.2f}", "desc": shorten(s.description or "", 80)})
    rows.sort(key=lambda r: ("unmanaged" not in r["reasons"], r["folder"]))
    if args.format == "json":
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        print(format_table(rows[: args.limit], ["folder","name","reasons","size_mb","desc"]))
        print("\nNo deletion was performed. Review candidates manually before archiving/removing.")
    return 0



TOPIC_RULES = {
    "paper-writing": ["paper", "manuscript", "writing", "review", "journal", "投稿", "论文", "审稿", "润色"],
    "research": ["literature", "research", "hypothesis", "experiment", "citation", "文献", "科研", "实验", "假设"],
    "atmosphere-modeling": ["wrf", "cesm", "cam", "geos", "chem", "ctsm", "noah", "regcm", "climate", "atmos", "模式", "大气", "气候", "臭氧", "voc"],
    "data-science": ["python", "data", "plot", "xarray", "netcdf", "zarr", "dask", "pandas", "polars", "数据", "绘图"],
    "frontend": ["react", "frontend", "web", "ui", "figma", "前端", "网页"],
    "devops": ["deploy", "cloud", "vercel", "netlify", "render", "github", "ci", "部署"],
    "task-context": ["plan", "context", "memory", "task", "goal", "planning", "上下文", "任务", "计划", "记忆"],
}


def score_skill_for_task(skill: Skill, task: str) -> tuple[int, list[str]]:
    hay = " ".join([skill.folder, skill.name or "", skill.description or ""]).lower()
    task_l = task.lower()
    hits = []
    score = 0
    for token in re.findall(r"[\w\-]+|[\u4e00-\u9fff]+", task_l):
        if token in STOPWORDS:
            continue
        if len(token) >= 2 and token in hay:
            score += 5; hits.append(token)
    for topic, kws in TOPIC_RULES.items():
        if any(k.lower() in task_l for k in kws):
            for k in kws:
                if k.lower() in hay:
                    score += 2; hits.append(topic)
                    break
    return score, sorted(set(hits))


def cmd_recommend(args: argparse.Namespace) -> int:
    skills = scan_skills(pathlib.Path(args.skills_dir).expanduser())
    rows = []
    for s in skills:
        score, hits = score_skill_for_task(s, args.task)
        if score > 0:
            rows.append({"score": score, "folder": s.folder, "name": s.name or "", "hits": ",".join(hits[:5]), "desc": shorten(s.description or "", 90)})
    rows.sort(key=lambda r: (-r["score"], r["folder"]))
    rows = rows[: args.limit]
    if args.format == "json":
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        print(format_table(rows, ["score","folder","name","hits","desc"]))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    skills_dir = pathlib.Path(args.skills_dir).expanduser()
    manifest_dir = pathlib.Path(args.manifest_dir).expanduser()
    skills = scan_skills(skills_dir)
    issues = audit_skills(skills)
    _, updates = check_updates(manifest_dir)
    print("# Codex Skill Doctor\n")
    print(f"Skills dir: {skills_dir}")
    print(f"Skills: {len(skills)}")
    managed = managed_skill_map(manifest_dir)
    print(f"Manifests: {len(load_manifests(manifest_dir))}")
    print(f"Manifest-managed skills: {len(managed)}")
    print(f"Unmanaged non-system skills: {sum(1 for s in skills if s.source != 'system' and s.folder not in managed)}")
    print(f"Audit issues: {len(issues)} (errors={sum(i.severity=='error' for i in issues)}, warns={sum(i.severity=='warn' for i in issues)})")
    print(f"Update candidates: {sum(c['status']=='update' for c in updates)}; update errors: {sum(c['status']=='error' for c in updates)}\n")
    print("## Top audit issues")
    rows = [asdict(i) for i in issues if i.severity in ("error", "warn")][:20]
    print(format_table(rows, ["severity","code","skill","message"]))
    print("\n## Updates")
    upd_rows = [{"status":c["status"],"name":c["name"],"repo":c["repo"],"installed":short_sha(c["installed_sha"]),"latest":short_sha(c["latest_sha"])} for c in updates if c["status"] != "current"]
    print(format_table(upd_rows, ["status","name","repo","installed","latest"]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Curate local Codex skills: inventory, audit, update, recommend.")
    p.add_argument("--version", action="version", version=f"codex-skill-curator {VERSION}")
    p.add_argument("--skills-dir", default=str(DEFAULT_SKILLS_DIR), help="Codex skills directory")
    p.add_argument("--manifest-dir", default=str(DEFAULT_MANIFEST_DIR), help="update manifest directory")
    sub = p.add_subparsers(dest="cmd", required=True)

    inv = sub.add_parser("inventory", help="list installed skills")
    inv.add_argument("--format", choices=["table","json","csv"], default="table")
    inv.add_argument("--query", help="filter by name/description")
    inv.set_defaults(func=cmd_inventory)

    audit = sub.add_parser("audit", help="audit skill metadata and duplicates")
    audit.add_argument("--format", choices=["table","json"], default="table")
    audit.add_argument("--severity", choices=["info","warn","error"])
    audit.add_argument("--fail-on-error", action="store_true")
    audit.set_defaults(func=cmd_audit)

    man = sub.add_parser("manifests", help="list update manifests")
    man.add_argument("--format", choices=["table","json"], default="table")
    man.set_defaults(func=cmd_manifests)

    chk = sub.add_parser("check-updates", help="check GitHub update manifests")
    chk.add_argument("--format", choices=["table","json"], default="table")
    chk.set_defaults(func=cmd_check_updates)

    app = sub.add_parser("apply-updates", help="apply updates from manifests with backups")
    app.add_argument("--backup-dir", default=str(DEFAULT_BACKUP_DIR))
    app.add_argument("--dry-run", action="store_true")
    app.add_argument("--force", action="store_true")
    app.set_defaults(func=apply_updates)

    prune = sub.add_parser("prune-candidates", help="report possible archive/removal candidates without deleting")
    prune.add_argument("--format", choices=["table","json"], default="table")
    prune.add_argument("--limit", type=int, default=80)
    prune.add_argument("--large-bytes", type=int, default=2_000_000)
    prune.add_argument("--include-unmanaged", action="store_true", help="include all skills not tracked by update manifests")
    prune.set_defaults(func=cmd_prune_candidates)

    rec = sub.add_parser("recommend", help="recommend skills for a task prompt")
    rec.add_argument("--task", required=True)
    rec.add_argument("--limit", type=int, default=12)
    rec.add_argument("--format", choices=["table","json"], default="table")
    rec.set_defaults(func=cmd_recommend)

    doc = sub.add_parser("doctor", help="run inventory + audit + update summary")
    doc.set_defaults(func=cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)

if __name__ == "__main__":
    raise SystemExit(main())
