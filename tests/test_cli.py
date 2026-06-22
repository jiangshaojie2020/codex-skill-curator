#!/usr/bin/env python3
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "codex_skill_curator.py"


def write_skill(root: pathlib.Path, folder: str, name: str, desc: str | None):
    d = root / folder
    d.mkdir(parents=True)
    lines = ["---", f"name: {name}"]
    if desc is not None:
        lines.append(f"description: {desc}")
    lines += ["---", "", "# Skill"]
    (d / "SKILL.md").write_text("\n".join(lines), encoding="utf-8")


class CliTests(unittest.TestCase):
    def run_cli(self, *args, skills_dir, manifest_dir):
        cmd = [sys.executable, str(SCRIPT), "--skills-dir", str(skills_dir), "--manifest-dir", str(manifest_dir), *args]
        return subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

    def test_inventory_audit_and_prune(self):
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            skills = base / "skills"
            manifests = base / "manifests"
            skills.mkdir(); manifests.mkdir()
            write_skill(skills, "managed-good", "managed-good", "A useful managed skill for testing inventory and routing behavior.")
            write_skill(skills, "unmanaged-clean", "unmanaged-clean", "A useful local skill that is not tracked by a manifest.")
            write_skill(skills, "bad", "bad", None)
            (manifests / "managed.json").write_text(json.dumps({"kind":"codex-skill-update-manifest","group":"test","items":[{"name":"managed-good","repo":"owner/repo","ref":"main","path":"skills/managed-good","installed_sha":"abc"}]}), encoding="utf-8")

            inv = self.run_cli("inventory", "--format", "json", skills_dir=skills, manifest_dir=manifests)
            self.assertEqual(len(json.loads(inv.stdout)), 3)

            audit = self.run_cli("audit", "--format", "json", skills_dir=skills, manifest_dir=manifests)
            issues = json.loads(audit.stdout)
            self.assertTrue(any(i["code"] == "missing-description" and i["skill"] == "bad" for i in issues))

            prune = self.run_cli("prune-candidates", "--format", "json", skills_dir=skills, manifest_dir=manifests)
            rows = json.loads(prune.stdout)
            folders = {r["folder"] for r in rows}
            self.assertIn("bad", folders)
            self.assertNotIn("unmanaged-clean", folders)

            prune_all = self.run_cli("prune-candidates", "--format", "json", "--include-unmanaged", skills_dir=skills, manifest_dir=manifests)
            folders_all = {r["folder"] for r in json.loads(prune_all.stdout)}
            self.assertIn("unmanaged-clean", folders_all)

    def test_recommend(self):
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            skills = base / "skills"; manifests = base / "manifests"
            skills.mkdir(); manifests.mkdir()
            write_skill(skills, "wrf-skill", "wrf", "Weather Research and Forecasting model for atmospheric science workflows.")
            out = self.run_cli("recommend", "--format", "json", "--task", "WRF atmosphere model setup", skills_dir=skills, manifest_dir=manifests)
            rows = json.loads(out.stdout)
            self.assertEqual(rows[0]["folder"], "wrf-skill")


if __name__ == "__main__":
    unittest.main()
