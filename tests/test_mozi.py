"""mozi.py 的行为测试：跑真实子进程，只把目标目录放在临时目录里。

发布器是唯一有执行逻辑的代码，所以它需要被钉住：幂等（第二次全跳过）、冲突时报错且
不改写、`--force` 才覆盖、`--dry-run` 不落盘、`link` 先清失效链接且只碰失效的、`unlink`
只碰自己的链接。
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
MOZI = REPO / "mozi.py"
SKILLS = REPO / "skills"


def load_module() -> Any:
    spec = importlib.util.spec_from_file_location("mozi_cli", MOZI)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法导入 {MOZI}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mozi_cli = load_module()


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(MOZI), *args], capture_output=True, text=True, check=False)


class PublishTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_link_is_idempotent(self) -> None:
        first = run("link", "-t", str(self.target))
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = run("link", "-t", str(self.target))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("跳过", second.stdout)
        linked = self.target / "skills/mozi-mode"
        self.assertTrue(linked.is_symlink())
        self.assertEqual(linked.resolve(), SKILLS / "mozi-mode")

    def test_link_dry_run_writes_nothing(self) -> None:
        result = run("link", "-t", str(self.target), "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("would link", result.stdout)
        self.assertFalse((self.target / "skills").exists())

    def test_link_removes_broken_links_first(self) -> None:
        skills = self.target / "skills"
        skills.mkdir(parents=True)
        broken = skills / "gone"
        broken.symlink_to(Path(self._tmp.name) / "no-such-checkout/skills/gone")
        result = run("link", "-t", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("unlink broken", result.stdout)
        self.assertIn("清理失效链接 1 项", result.stdout)
        self.assertFalse(broken.is_symlink())
        self.assertEqual((skills / "mozi-mode").resolve(), SKILLS / "mozi-mode")

    def test_link_dry_run_reports_broken_without_deleting(self) -> None:
        skills = self.target / "skills"
        skills.mkdir(parents=True)
        broken = skills / "gone"
        broken.symlink_to(Path(self._tmp.name) / "no-such-checkout/skills/gone")
        result = run("link", "-t", str(self.target), "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("would unlink broken", result.stdout)
        self.assertTrue(broken.is_symlink())
        self.assertFalse((skills / "mozi-mode").exists())

    def test_link_keeps_valid_foreign_links(self) -> None:
        skills = self.target / "skills"
        skills.mkdir(parents=True)
        elsewhere = Path(self._tmp.name) / "elsewhere"
        elsewhere.mkdir()
        occupying = skills / "mozi-mode"
        occupying.symlink_to(elsewhere)
        result = run("link", "-t", str(self.target))
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("unlink broken", result.stdout)
        self.assertEqual(occupying.resolve(), elsewhere.resolve())

    def test_status_clean_after_link_and_copy(self) -> None:
        self.assertEqual(run("link", "-t", str(self.target)).returncode, 0)
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        self.assertIn("missing 0", status.stdout)

    def test_status_reports_drift(self) -> None:
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 1)
        self.assertIn("missing", status.stdout)

    def test_status_ignores_seeded_local_edit(self) -> None:
        """seeded 归目标项目所有：改写不算漂移，不影响门禁。"""
        self.assertEqual(run("link", "-t", str(self.target)).returncode, 0)
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        (self.target / "docs/mozi/local/MEMORY.md").write_text("目标自己的记忆\n", encoding="utf-8")
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        self.assertIn("seeded 本地所有", status.stdout)

    def test_status_reports_managed_local_edit(self) -> None:
        self.assertEqual(run("link", "-t", str(self.target)).returncode, 0)
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        (self.target / "docs/mozi/AGENTS.md").write_text("目标自己改了代理入口\n", encoding="utf-8")
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 1)
        self.assertIn("differs", status.stdout)

    def test_copy_conflict_keeps_foreign_target(self) -> None:
        """目标位置被目录或链接占着：managed 升级不擅自删除非普通文件。"""
        occupying = self.target / "docs/mozi/AGENTS.md"
        occupying.mkdir(parents=True)
        conflict = run("copy", "-t", str(self.target))
        self.assertEqual(conflict.returncode, 1)
        self.assertIn("加 --force", conflict.stderr)
        self.assertTrue(occupying.is_dir())

    def test_copy_keeps_seeded_local_file(self) -> None:
        """seeded 只写一次：二次 copy 不碰目标改过的那份。"""
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        local = self.target / "docs/mozi/local/MEMORY.md"
        local.write_text("目标本地改写\n", encoding="utf-8")
        second = run("copy", "-t", str(self.target))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("seeded 本地保留 5 项", second.stdout)
        self.assertEqual(local.read_text(encoding="utf-8"), "目标本地改写\n")

    def test_copy_force_overwrites_seeded(self) -> None:
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        local = self.target / "docs/mozi/local/MEMORY.md"
        local.write_text("目标本地改写\n", encoding="utf-8")
        forced = run("copy", "-t", str(self.target), "--force")
        self.assertEqual(forced.returncode, 0, forced.stdout + forced.stderr)
        self.assertEqual(
            local.read_text(encoding="utf-8"),
            mozi_cli.seed_text(REPO / "docs/mozi/local/MEMORY.md", "MEMORY"),
        )

    def test_seeded_copy_drops_upstream_blocks(self) -> None:
        """seeded 条目只发布说明性文字：seed:cut 块是上游专有内容，不进目标副本。"""
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        for rel in ("AGENTS.md", "docs/mozi/local/LESSONS.md", "docs/mozi/local/MEMORY.md"):
            shipped = (self.target / rel).read_text(encoding="utf-8")
            self.assertNotIn("seed:cut", shipped, rel)
            self.assertNotIn("unittest", shipped, rel)
        self.assertIn("执行者", (self.target / "docs/mozi/local/LESSONS.md").read_text(encoding="utf-8"))
        self.assertTrue((self.target / "CLAUDE.md").is_file())

    def test_unlink_removes_only_own_links(self) -> None:
        self.assertEqual(run("link", "-t", str(self.target)).returncode, 0)
        foreign = self.target / "skills/foreign"
        foreign.symlink_to(self._tmp.name)
        result = run("unlink", "-t", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.target / "skills/mozi-mode").is_symlink())
        self.assertTrue(foreign.is_symlink())

    def test_unlink_without_skills_dir_is_noop(self) -> None:
        result = run("unlink", "-t", str(self.target))
        self.assertEqual(result.returncode, 0)
        self.assertIn("无需解除", result.stdout)

    def test_missing_manifest_path_is_usage_error(self) -> None:
        original = mozi_cli.MANIFEST_PATH
        manifest = Path(self._tmp.name) / "manifest.json"
        manifest.write_text(json.dumps({"files": ["docs/mozi/ghost.md"]}), encoding="utf-8")
        try:
            setattr(mozi_cli, "MANIFEST_PATH", manifest)
            code = mozi_cli.cmd_copy(argparse.Namespace(target=str(self.target), dry_run=False, force=False))
        finally:
            setattr(mozi_cli, "MANIFEST_PATH", original)
        self.assertEqual(code, 2)


class ManifestTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.original_root = mozi_cli.ROOT
        self.original_manifest = mozi_cli.MANIFEST_PATH

    def tearDown(self) -> None:
        setattr(mozi_cli, "ROOT", self.original_root)
        setattr(mozi_cli, "MANIFEST_PATH", self.original_manifest)
        self._tmp.cleanup()

    def use_manifest(self, payload: dict) -> None:
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps(payload), encoding="utf-8")
        setattr(mozi_cli, "MANIFEST_PATH", manifest)

    def test_rejects_escaping_path(self) -> None:
        self.use_manifest({"files": ["../outside.md"]})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_rejects_absolute_path(self) -> None:
        self.use_manifest({"files": ["/etc/passwd"]})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_rejects_non_string_entries(self) -> None:
        self.use_manifest({"files": [1, 2]})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_rejects_escaping_path_in_layered_form(self) -> None:
        self.use_manifest({"managed": [], "seeded": ["../outside.md"]})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_legacy_files_form_is_all_managed(self) -> None:
        """旧清单没有归属信息，一律按 managed 处理，不让旧项目少拿升级。"""
        self.use_manifest({"files": ["docs/mozi/local/MEMORY.md"]})
        managed, seeded, retired = mozi_cli.load_manifest()
        self.assertEqual([path.as_posix() for path in managed], ["docs/mozi/local/MEMORY.md"])
        self.assertEqual(seeded, [])
        self.assertEqual(retired, [])

    def test_retired_paths_are_read(self) -> None:
        self.use_manifest({"managed": [], "seeded": [], "retired": ["docs/mozi/OLD.md"]})
        self.assertEqual(
            [path.as_posix() for path in mozi_cli.load_manifest()[2]], ["docs/mozi/OLD.md"]
        )

    def test_directory_entry_expands_and_skips_hidden(self) -> None:
        setattr(mozi_cli, "ROOT", self.root)
        (self.root / "data/nested").mkdir(parents=True)
        (self.root / "data/a.md").write_text("a", encoding="utf-8")
        (self.root / "data/nested/b.md").write_text("b", encoding="utf-8")
        (self.root / "data/.DS_Store").write_text("junk", encoding="utf-8")
        expanded = mozi_cli.expand_entry(Path("data"))
        self.assertEqual(
            [path.as_posix() for path in expanded],
            ["data/a.md", "data/nested/b.md"],
        )


class SurfaceTest(unittest.TestCase):
    """清单的反方向：知识层里的文件必须已声明，漏声明的由 status 报出来。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        # 符号链接比较用的是 resolve 后的路径，macOS 上 /var 会解析成 /private/var
        self.base = Path(self._tmp.name).resolve()
        self.root = self.base / "checkout"
        self.target = self.base / "target"
        self.knowledge = self.root / "docs/mozi"
        (self.root / "skills/demo").mkdir(parents=True)
        (self.root / "skills/demo/SKILL.md").write_text("---\nname: demo\ndescription: 示例。\n---\n\n# demo\n", encoding="utf-8")
        self.knowledge.mkdir(parents=True)
        self._patched = {
            "ROOT": mozi_cli.ROOT,
            "SKILLS_DIR": mozi_cli.SKILLS_DIR,
            "MANIFEST_PATH": mozi_cli.MANIFEST_PATH,
            "KNOWLEDGE_DIR": mozi_cli.KNOWLEDGE_DIR,
        }
        setattr(mozi_cli, "ROOT", self.root)
        setattr(mozi_cli, "SKILLS_DIR", self.root / "skills")
        setattr(mozi_cli, "MANIFEST_PATH", self.root / "manifest.json")
        setattr(mozi_cli, "KNOWLEDGE_DIR", self.knowledge)

    def tearDown(self) -> None:
        for name, value in self._patched.items():
            setattr(mozi_cli, name, value)
        self._tmp.cleanup()

    def declare(self, *paths: str) -> list[Path]:
        relatives = [Path(item) for item in paths]
        payload = {"files": list(paths)}
        (self.root / "manifest.json").write_text(json.dumps(payload), encoding="utf-8")
        return relatives

    def declare_layers(self, managed: list[str], seeded: list[str]) -> None:
        payload = {"version": "3.0.0", "managed": managed, "seeded": seeded}
        (self.root / "manifest.json").write_text(json.dumps(payload), encoding="utf-8")

    def test_declared_files_pass(self) -> None:
        (self.knowledge / "ARCHITECTURE.md").write_text("# 架构\n", encoding="utf-8")
        relatives = self.declare("docs/mozi/ARCHITECTURE.md")
        self.assertEqual(mozi_cli.undeclared_knowledge_files(relatives), [])

    def test_undeclared_file_is_reported(self) -> None:
        (self.knowledge / "ARCHITECTURE.md").write_text("# 架构\n", encoding="utf-8")
        (self.knowledge / "EXTRA.md").write_text("# 额外\n", encoding="utf-8")
        relatives = self.declare("docs/mozi/ARCHITECTURE.md")
        problems = mozi_cli.undeclared_knowledge_files(relatives)
        self.assertEqual(problems, ["未声明的知识文件：docs/mozi/EXTRA.md"])

    def test_directory_entry_covers_subtree(self) -> None:
        (self.knowledge / "agent-notes").mkdir()
        (self.knowledge / "agent-notes/AGENTS.md").write_text("# AGENTS\n", encoding="utf-8")
        relatives = self.declare("docs/mozi/agent-notes")
        self.assertEqual(mozi_cli.undeclared_knowledge_files(relatives), [])

    def test_note_record_need_not_be_declared(self) -> None:
        record = self.knowledge / "agent-notes/implemented/process/2026-10-20-x.md"
        record.parent.mkdir(parents=True)
        record.write_text("# Agent Note: 示例\n\nStatus: implemented\n", encoding="utf-8")
        relatives = self.declare()
        self.assertEqual(mozi_cli.undeclared_knowledge_files(relatives), [])

    def test_status_fails_on_undeclared_file(self) -> None:
        """目标完全同步、只是清单漏了一项：status 仍必须失败。"""
        (self.knowledge / "ARCHITECTURE.md").write_text("# 架构\n", encoding="utf-8")
        self.declare("docs/mozi/ARCHITECTURE.md")
        quiet = argparse.Namespace(target=str(self.target), dry_run=False, force=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mozi_cli.cmd_copy(quiet), 0)
            self.assertEqual(mozi_cli.cmd_link(quiet), 0)
        (self.knowledge / "EXTRA.md").write_text("# 额外\n", encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = mozi_cli.cmd_status(argparse.Namespace(target=str(self.target)))
        self.assertEqual(code, 1)
        self.assertIn("未声明的知识文件：docs/mozi/EXTRA.md", err.getvalue())
        self.assertIn("same 2", out.getvalue())

    def test_copy_upgrades_managed_and_keeps_seeded(self) -> None:
        """managed 二次 copy 升级到最新；seeded 保留目标本地内容。"""
        (self.knowledge / "AGENTS.md").write_text("# AGENTS v1\n", encoding="utf-8")
        (self.knowledge / "MEMORY.md").write_text("# MEMORY v1\n", encoding="utf-8")
        self.declare_layers(managed=["docs/mozi/AGENTS.md"], seeded=["docs/mozi/MEMORY.md"])
        args = argparse.Namespace(target=str(self.target), dry_run=False, force=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mozi_cli.cmd_copy(args), 0)
        (self.knowledge / "AGENTS.md").write_text("# AGENTS v2\n", encoding="utf-8")
        (self.knowledge / "MEMORY.md").write_text("# MEMORY v2\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mozi_cli.cmd_copy(args), 0)
        self.assertEqual((self.target / "docs/mozi/AGENTS.md").read_text(encoding="utf-8"), "# AGENTS v2\n")
        self.assertEqual((self.target / "docs/mozi/MEMORY.md").read_text(encoding="utf-8"), "# MEMORY v1\n")

    def test_status_ignores_seeded_drift_but_not_managed(self) -> None:
        (self.knowledge / "AGENTS.md").write_text("# AGENTS\n", encoding="utf-8")
        (self.knowledge / "MEMORY.md").write_text("# MEMORY\n", encoding="utf-8")
        self.declare_layers(managed=["docs/mozi/AGENTS.md"], seeded=["docs/mozi/MEMORY.md"])
        quiet = argparse.Namespace(target=str(self.target), dry_run=False, force=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mozi_cli.cmd_link(quiet), 0)
            self.assertEqual(mozi_cli.cmd_copy(quiet), 0)
        (self.target / "docs/mozi/MEMORY.md").write_text("# 本地记忆\n", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(mozi_cli.cmd_status(argparse.Namespace(target=str(self.target))), 0)
        self.assertIn("seeded 本地所有", out.getvalue())
        (self.target / "docs/mozi/AGENTS.md").write_text("# 本地入口\n", encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(mozi_cli.cmd_status(argparse.Namespace(target=str(self.target))), 1)
        self.assertIn("differs", out.getvalue())

    def test_copy_clears_retired_paths(self) -> None:
        """上游换了位置：target 上的旧副本被清掉，新位置写入，status 回到 0。"""
        old = self.target / "docs/mozi/MEMORY.md"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text("上一版发布到这里\n", encoding="utf-8")
        (self.target / "docs/mozi/ARCHITECTURE.md").write_text("旧架构\n", encoding="utf-8")
        result = run("copy", "-t", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("清理退役位置 2 项", result.stdout)
        self.assertFalse(old.exists())
        self.assertFalse((self.target / "docs/mozi/ARCHITECTURE.md").exists())
        self.assertTrue((self.target / "docs/mozi/local/MEMORY.md").is_file())
        self.assertEqual(run("link", "-t", str(self.target)).returncode, 0)
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)

    def test_dry_run_keeps_retired_paths(self) -> None:
        old = self.target / "docs/mozi/LESSONS.md"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text("旧教训\n", encoding="utf-8")
        result = run("copy", "-t", str(self.target), "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("would remove", result.stdout)
        self.assertTrue(old.exists())

    def test_status_reports_retired_residue(self) -> None:
        """status 只读：残留报到 stderr 并退出 1，提醒去跑 copy。"""
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        (self.target / "docs/mozi/MEMORY.md").write_text("残留\n", encoding="utf-8")
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 1)
        self.assertIn("已退役的位置：docs/mozi/MEMORY.md", status.stderr)

    def test_copy_fails_on_unbalanced_seed_markers(self) -> None:
        """标记不配对时不写入：静默剪多了和静默没剪一样难发现。"""
        (self.root / "SEEDED.md").write_text("# 模板\n\n<!-- seed:cut -->\n- 上游条目\n", encoding="utf-8")
        self.declare_layers(managed=[], seeded=["SEEDED.md"])
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = mozi_cli.cmd_copy(argparse.Namespace(target=str(self.target), dry_run=False, force=False))
        self.assertEqual(code, 2)
        self.assertIn("seed:cut 开始标记没有闭合", err.getvalue())
        self.assertFalse((self.target / "SEEDED.md").exists())



if __name__ == "__main__":
    unittest.main()
