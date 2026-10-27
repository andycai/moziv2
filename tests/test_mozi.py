"""mozi.py 的行为测试：跑真实子进程，只把目标目录放在临时目录里。

发布器是唯一有执行逻辑的代码，所以它需要被钉住：幂等（第二次全跳过）、managed 默认覆盖且
逐条打印 `overwrite:`、seeded 默认跳过且模板已变时打印 `stale:`、`--managed=fail` 拦下覆盖
且不改写、`--dry-run` 不落盘、`link` 先清失效链接且只碰失效的、`unlink` 只碰自己的链接。
升级相关的新契约同样在这里执行：profile 只链接 bundle 内的技能且不留 sibling 死链、
分组策略与 `--strategy` 的语义、`status --format json` 可被脚本消费、`migrate` 只读、
`doctor` 聚合失败项且自身不改写目标。
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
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


def snapshot(root: Path) -> dict[str, bytes | None]:
    """目标树快照：只读命令跑完后必须完全一致。"""
    state: dict[str, bytes | None] = {}
    if not root.exists():
        return state
    for path in sorted(root.rglob("*")):
        key = path.relative_to(root).as_posix()
        if path.is_symlink():
            state[key] = ("link:" + str(path.resolve())).encode()
        elif path.is_file():
            state[key] = path.read_bytes()
        else:
            state[key] = None
    return state


class PublishTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def publish(self, *extra: str) -> None:
        for command in ("link", "copy"):
            result = run(command, "-t", str(self.target), *extra)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_link_is_idempotent(self) -> None:
        first = run("link", "-t", str(self.target))
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        second = run("link", "-t", str(self.target))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("跳过", second.stdout)
        linked = self.target / "skills/mozi-mode"
        self.assertTrue(linked.is_symlink())
        self.assertEqual(linked.resolve(), SKILLS / "mozi/mozi-mode")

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
        self.assertEqual((skills / "mozi-mode").resolve(), SKILLS / "mozi/mozi-mode")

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
        self.publish()
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        self.assertIn("missing 0", status.stdout)
        self.assertIn("profile: all", status.stdout)

    def test_status_reports_drift(self) -> None:
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 1)
        self.assertIn("missing", status.stdout)
        self.assertIn("next: python3 mozi.py link", status.stderr)

    def test_status_ignores_seeded_local_edit(self) -> None:
        """seeded 归目标项目所有：改写不算漂移，不影响门禁。"""
        self.publish()
        (self.target / "docs/mozi/local/MEMORY.md").write_text("目标自己的记忆\n", encoding="utf-8")
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        self.assertIn("seeded 本地所有", status.stdout)

    def test_status_reports_managed_local_edit(self) -> None:
        self.publish()
        (self.target / "docs/mozi/AGENTS.md").write_text("目标自己改了代理入口\n", encoding="utf-8")
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 1)
        self.assertIn("differs", status.stdout)

    def test_status_reports_broken_link(self) -> None:
        """目标上指向别处的已失效链接：status 报 broken，不再静默当成缺失之外的东西。"""
        self.publish()
        broken = self.target / "skills/unity-mode"
        broken.unlink()
        broken.symlink_to(Path(self._tmp.name) / "no-such-checkout/skills/unity-mode")
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 1)
        self.assertIn("broken", status.stdout)
        self.assertIn("skills/unity-mode", status.stdout)

    def test_status_json_is_machine_readable(self) -> None:
        self.publish()
        (self.target / "docs/mozi/AGENTS.md").write_text("本地改动\n", encoding="utf-8")
        result = run("status", "-t", str(self.target), "--format", "json")
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["exit_code"], 1)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["profile"], "all")
        self.assertEqual(payload["version"], mozi_cli.load_manifest().version)
        rows = {(row["path"], row["ownership"]) for row in payload["knowledge"]}
        self.assertIn(("docs/mozi/AGENTS.md", "managed"), rows)
        self.assertIn(("docs/mozi/local/MEMORY.md", "seeded"), rows)
        self.assertEqual(payload["counts"]["same"] + payload["counts"]["differs"] + payload["counts"]["missing"], len(payload["knowledge"]) + len(payload["skills"]))
        self.assertTrue(any("docs/mozi/AGENTS.md" in action for action in payload["actions"]))

    def test_status_json_clean_target(self) -> None:
        self.publish()
        result = run("status", "-t", str(self.target), "--format", "json")
        self.assertEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["exit_code"], 0)
        self.assertEqual(payload["dead_links"], [])
        self.assertEqual(payload["undeclared"], [])

    def test_copy_conflict_keeps_foreign_target_when_asked(self) -> None:
        """`--managed=fail` 把非普通文件占位当冲突，不擅自删除。"""
        occupying = self.target / "docs/mozi/AGENTS.md"
        occupying.mkdir(parents=True)
        conflict = run("copy", "-t", str(self.target), "--managed=fail")
        self.assertEqual(conflict.returncode, 1)
        self.assertIn("--managed=overwrite", conflict.stderr)
        self.assertTrue(occupying.is_dir())

    def test_default_copy_replaces_foreign_target(self) -> None:
        """默认 managed 覆盖：目录占位被清掉换回上游文件，并打印 overwrite:。"""
        occupying = self.target / "docs/mozi/AGENTS.md"
        occupying.mkdir(parents=True)
        result = run("copy", "-t", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("overwrite:", result.stdout)
        self.assertEqual(
            occupying.read_bytes(), (REPO / "docs/mozi/AGENTS.md").read_bytes()
        )

    def test_copy_keeps_seeded_local_file(self) -> None:
        """seeded 只写一次：二次 copy 不碰目标改过的那份，但会提示模板已变。"""
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        local = self.target / "docs/mozi/local/MEMORY.md"
        local.write_text("目标本地改写\n", encoding="utf-8")
        second = run("copy", "-t", str(self.target))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        seeded = len(json.loads((REPO / "manifest.json").read_text(encoding="utf-8"))["seeded"])
        self.assertIn(f"seeded 跳过 {seeded} 项", second.stdout)
        self.assertIn("stale:", second.stdout)
        self.assertIn("上游模板已变 1 项", second.stdout)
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

    def test_broken_pipe_exits_quietly(self) -> None:
        """`doctor | head` 这类提前关闭的管道不该吐 traceback。"""

        class Broken:
            """已关闭的管道：写入抛 BrokenPipeError，但描述符本身仍是真实文件。

            Python 3.14 起 argparse 构造帮助格式化器时会探测 stdout 是否支持颜色
            （`can_colorize()` → `fileno()`），桩对象只抛 ValueError 就会在到达
            BrokenPipeError 之前先炸在 argparse 里，测不到被测行为。
            """

            def __init__(self) -> None:
                self._fd = os.open(os.devnull, os.O_WRONLY)

            def write(self, _text: str) -> int:
                raise BrokenPipeError

            def flush(self) -> None:
                return None

            def fileno(self) -> int:
                return self._fd

            def close(self) -> None:
                os.close(self._fd)

        original = sys.argv
        sys.argv = ["mozi.py", "doctor", "-t", str(self.target)]
        broken = Broken()
        try:
            with contextlib.redirect_stdout(broken):
                self.assertEqual(mozi_cli.main(), 0)
        finally:
            sys.argv = original
            broken.close()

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


class StrategyTest(unittest.TestCase):
    """升级策略：managed 归上游（默认覆盖、覆盖出声），seeded 归目标（存在即跳过）。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"
        for command in ("link", "copy"):
            result = run(command, "-t", str(self.target))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def edit_managed(self) -> Path:
        path = self.target / "docs/mozi/AGENTS.md"
        path.write_text("本地改写\n", encoding="utf-8")
        return path

    def test_default_managed_conflict_overwrites(self) -> None:
        """managed 归上游所有：默认就用上游版本覆盖，并把覆盖打印出来。"""
        path = self.edit_managed()
        result = run("copy", "-t", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("overwrite:", result.stdout)
        self.assertIn("覆盖 1 项", result.stdout)
        self.assertEqual(path.read_bytes(), (REPO / "docs/mozi/AGENTS.md").read_bytes())

    def test_managed_overwrite_leaves_seeded_alone(self) -> None:
        """回归：managed 冲突不能连 seeded 一起重写（曾用 --strategy=overwrite 冲掉目标教训）。"""
        managed = self.edit_managed()
        seeded = self.target / "docs/mozi/local/LESSONS.md"
        seeded.write_text("# 目标自己的教训\n", encoding="utf-8")
        result = run("copy", "-t", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(managed.read_bytes(), (REPO / "docs/mozi/AGENTS.md").read_bytes())
        self.assertEqual(seeded.read_text(encoding="utf-8"), "# 目标自己的教训\n")
        self.assertIn("stale:", result.stdout)

    def test_managed_fail_keeps_edit_and_names_the_flag(self) -> None:
        path = self.edit_managed()
        result = run("copy", "-t", str(self.target), "--managed=fail")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--managed=overwrite", result.stderr)
        self.assertEqual(path.read_text(encoding="utf-8"), "本地改写\n")

    def test_grouped_flag_conflicting_with_strategy_is_usage_error(self) -> None:
        result = run("copy", "-t", str(self.target), "--managed=overwrite", "--strategy=fail")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--managed=overwrite 与 --strategy=fail 冲突", result.stderr)

    def test_preserve_local_keeps_managed_edit(self) -> None:
        path = self.edit_managed()
        result = run("copy", "-t", str(self.target), "--strategy=preserve-local")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("keep:", result.stdout)
        self.assertIn("managed 本地保留 1 项", result.stdout)
        self.assertEqual(path.read_text(encoding="utf-8"), "本地改写\n")

    def test_overwrite_replaces_managed_edit(self) -> None:
        path = self.edit_managed()
        result = run("copy", "-t", str(self.target), "--strategy=overwrite")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        source = REPO / "docs/mozi/AGENTS.md"
        self.assertEqual(path.read_bytes(), source.read_bytes())

    def test_seeded_fail_reports_local_edit(self) -> None:
        local = self.target / "docs/mozi/local/MEMORY.md"
        local.write_text("目标本地改写\n", encoding="utf-8")
        result = run("copy", "-t", str(self.target), "--strategy=fail")
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs/mozi/local/MEMORY.md", result.stderr)
        self.assertEqual(local.read_text(encoding="utf-8"), "目标本地改写\n")

    def test_force_conflicts_with_explicit_fail(self) -> None:
        result = run("copy", "-t", str(self.target), "--force", "--strategy=fail")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--force 与 --strategy 不能同时使用", result.stderr)


class DirectoriesTest(unittest.TestCase):
    """`directories` 条目：copy 只保证目录存在，内容归目标项目所有。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"
        self.manifest = mozi_cli.load_manifest()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_copy_creates_declared_directories(self) -> None:
        result = run("copy", "-t", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"创建目录 {len(self.manifest.directories)} 项", result.stdout)
        for rel in self.manifest.directories:
            self.assertTrue((self.target / rel).is_dir(), rel)

    def test_second_copy_does_not_recreate(self) -> None:
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        second = run("copy", "-t", str(self.target))
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertNotIn("创建目录", second.stdout)
        self.assertNotIn("create: ", second.stdout)

    def test_copy_leaves_directory_contents_alone(self) -> None:
        notes = self.target / ".mozi/handoff"
        notes.mkdir(parents=True)
        (notes / "2026-10-21-x.md").write_text("交接\n", encoding="utf-8")
        result = run("copy", "-t", str(self.target))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((notes / "2026-10-21-x.md").read_text(encoding="utf-8"), "交接\n")

    def test_dry_run_reports_without_creating(self) -> None:
        result = run("copy", "-t", str(self.target), "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("would create", result.stdout)
        for rel in self.manifest.directories:
            self.assertFalse((self.target / rel).exists(), rel)

    def test_file_at_directory_path_is_a_conflict(self) -> None:
        rel = self.manifest.directories[0]
        occupying = self.target / rel
        occupying.parent.mkdir(parents=True)
        occupying.write_text("占位\n", encoding="utf-8")
        conflict = run("copy", "-t", str(self.target), "--managed=fail")
        self.assertEqual(conflict.returncode, 1)
        self.assertIn(str(occupying), conflict.stderr)
        self.assertTrue(occupying.is_file())

    def test_overwrite_replaces_file_at_directory_path(self) -> None:
        """`directories` 跟随 managed 策略：默认覆盖，把占位文件清掉重建目录。"""
        rel = self.manifest.directories[0]
        occupying = self.target / rel
        occupying.parent.mkdir(parents=True)
        occupying.write_text("占位\n", encoding="utf-8")
        result = run("copy", "-t", str(self.target), "--managed=overwrite")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("overwrite:", result.stdout)
        self.assertTrue(occupying.is_dir())

    def test_status_reports_missing_directory(self) -> None:
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        missing = self.manifest.directories[0]
        (self.target / missing).rmdir()
        status = run("status", "-t", str(self.target), "--format", "json")
        self.assertEqual(status.returncode, 1)
        payload = json.loads(status.stdout)
        states = {row["path"]: row["state"] for row in payload["directories"]}
        self.assertEqual(states[missing.as_posix()], "missing")
        self.assertTrue(any(missing.as_posix() in action for action in payload["actions"]))

    def test_status_reports_foreign_directory(self) -> None:
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        rel = self.manifest.directories[0]
        occupied = self.target / rel
        occupied.rmdir()
        occupied.write_text("占位\n", encoding="utf-8")
        payload = json.loads(run("status", "-t", str(self.target), "--format", "json").stdout)
        states = {row["path"]: row["state"] for row in payload["directories"]}
        self.assertEqual(states[rel.as_posix()], "foreign")

    def test_status_passes_when_directories_exist(self) -> None:
        for command in ("link", "copy"):
            self.assertEqual(run(command, "-t", str(self.target)).returncode, 0)
        status = run("status", "-t", str(self.target), "--format", "json")
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        payload = json.loads(status.stdout)
        self.assertEqual({row["state"] for row in payload["directories"]}, {"present"})

    def test_doctor_reports_missing_directory(self) -> None:
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        (self.target / self.manifest.directories[0]).rmdir()
        result = run("doctor", "-t", str(self.target))
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL 目标目录: 缺少", result.stdout)

    def test_migrate_previews_directory_creation(self) -> None:
        result = run(
            "migrate", "-t", str(self.target), "--from", "4.0.0", "--to", self.manifest.version, "--dry-run"
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for rel in self.manifest.directories:
            self.assertIn(f"mkdir: {rel.as_posix()}/", result.stdout)
            self.assertFalse((self.target / rel).exists(), rel)


class ProfileTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def linked(self) -> list[str]:
        skills = self.target / "skills"
        if not skills.is_dir():
            return []
        return sorted(path.relative_to(skills).as_posix() for path in skills.rglob("*") if path.is_symlink())

    def test_core_links_only_mozi_mode(self) -> None:
        result = run("link", "-t", str(self.target), "--profile", "core")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.linked(), ["mozi-mode"])
        self.assertEqual(run("copy", "-t", str(self.target)).returncode, 0)
        status = run("status", "-t", str(self.target))
        self.assertEqual(status.returncode, 0, status.stdout + status.stderr)
        self.assertIn("profile: core", status.stdout)

    def test_mode_profiles_carry_shared_skill(self) -> None:
        sources = mozi_cli.skill_sources()
        for profile, mode in (("unity", "unity-mode"), ("skynet", "skynet-mode")):
            with self.subTest(profile=profile):
                target = Path(self._tmp.name) / profile
                result = run("link", "-t", str(target), "--profile", profile)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                skills = target / "skills"
                linked = sorted(path.relative_to(skills).as_posix() for path in skills.rglob("*") if path.is_symlink())
                self.assertEqual(linked, sorted(sources[name].name for name in mozi_cli.load_manifest().profiles[profile]))
                status = run("status", "-t", str(target), "--format", "json")
                payload = json.loads(status.stdout)
                self.assertEqual(payload["dead_links"], [])
                # 依赖经 sibling 链接解析：模式技能的触发表必须真能打开
                self.assertTrue((target / "skills" / sources[mode].name / "SKILL.md").is_file())
                self.assertTrue((target / "skills" / "mozi-mode/playbooks/bug-fix.md").is_file())

    def test_switching_profile_prunes_own_links(self) -> None:
        self.assertEqual(run("link", "-t", str(self.target), "--profile", "unity").returncode, 0)
        result = run("link", "-t", str(self.target), "--profile", "core")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        manifest = mozi_cli.load_manifest()
        pruned = len(set(manifest.profiles["unity"]) - set(manifest.profiles["core"]))
        self.assertIn(f"清理 profile 外链接 {pruned} 项", result.stdout)
        self.assertEqual(self.linked(), ["mozi-mode"])

    def test_switching_profile_keeps_foreign_links(self) -> None:
        skills = self.target / "skills"
        skills.mkdir(parents=True)
        foreign = skills / "unity-mode"
        elsewhere = Path(self._tmp.name) / "elsewhere"
        elsewhere.mkdir()
        foreign.symlink_to(elsewhere)
        result = run("link", "-t", str(self.target), "--profile", "core")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(foreign.is_symlink())
        self.assertEqual(foreign.resolve(), elsewhere.resolve())

    def test_unknown_profile_is_usage_error(self) -> None:
        result = run("link", "-t", str(self.target), "--profile", "nope")
        self.assertEqual(result.returncode, 2)
        self.assertIn("未知 profile", result.stderr)


class ProfileGuardTest(unittest.TestCase):
    """profile 定义不完整时拒绝发布：不允许发布出已知死链的模式技能。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name).resolve()
        self.root = self.base / "checkout"
        self.target = self.base / "target"
        (self.root / "skills/wf/mozi-mode").mkdir(parents=True)
        (self.root / "skills/wf/mozi-mode/SKILL.md").write_text(
            "---\nname: mozi-mode\ndescription: 工作流库。\n---\n\n# mozi-mode\n", encoding="utf-8"
        )
        (self.root / "skills/wf/demo-mode").mkdir(parents=True)
        (self.root / "skills/wf/demo-mode/SKILL.md").write_text(
            "---\nname: demo-mode\ndescription: 模式技能。\n---\n\n# demo-mode\n\n"
            "| 修复 | [bug-fix](../mozi-mode/playbooks/bug-fix.md) |\n",
            encoding="utf-8",
        )
        (self.root / "skills/wf/mozi-mode/playbooks").mkdir()
        (self.root / "skills/wf/mozi-mode/playbooks/bug-fix.md").write_text(
            "# 修复\n\n适用于：演示。\n\n不适用：无 → 其他。\n完成判据：演示。\n证据：输出。\n", encoding="utf-8"
        )
        (self.root / "manifest.json").write_text(
            json.dumps(
                {
                    "schema": 4,
                    "version": "4.0.0",
                    "min_compatible": "3.0.0",
                    "profiles": {
                        "core": ["mozi-mode"],
                        "demo": ["demo-mode"],
                        "all": ["mozi-mode", "demo-mode"],
                    },
                    "managed": [],
                    "seeded": [],
                }
            ),
            encoding="utf-8",
        )
        self._patched = {
            "ROOT": mozi_cli.ROOT,
            "SKILLS_DIR": mozi_cli.SKILLS_DIR,
            "MANIFEST_PATH": mozi_cli.MANIFEST_PATH,
        }
        setattr(mozi_cli, "ROOT", self.root)
        setattr(mozi_cli, "SKILLS_DIR", self.root / "skills")
        setattr(mozi_cli, "MANIFEST_PATH", self.root / "manifest.json")

    def tearDown(self) -> None:
        for name, value in self._patched.items():
            setattr(mozi_cli, name, value)
        self._tmp.cleanup()

    def test_link_refuses_profile_missing_shared_dependency(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = mozi_cli.cmd_link(
                argparse.Namespace(target=str(self.target), dry_run=False, force=False, profile="demo")
            )
        self.assertEqual(code, 2)
        self.assertIn("依赖 mozi-mode", err.getvalue())
        self.assertFalse((self.target / "skills").exists())

    def test_link_accepts_complete_profile(self) -> None:
        """所有 profile 都自洽时才发布：一个坏 profile 就足以挡住 link。"""
        (self.root / "manifest.json").write_text(
            json.dumps(
                {
                    "schema": 4,
                    "version": "4.0.0",
                    "min_compatible": "3.0.0",
                    "profiles": {"core": ["mozi-mode"], "all": ["mozi-mode", "demo-mode"]},
                    "managed": [],
                    "seeded": [],
                }
            ),
            encoding="utf-8",
        )
        with contextlib.redirect_stdout(io.StringIO()):
            code = mozi_cli.cmd_link(
                argparse.Namespace(target=str(self.target), dry_run=False, force=False, profile="all")
            )
        self.assertEqual(code, 0)
        self.assertTrue((self.target / "skills/demo-mode/SKILL.md").is_file())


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

    def test_rejects_non_object_manifest(self) -> None:
        manifest = self.root / "manifest.json"
        manifest.write_text("[]", encoding="utf-8")
        setattr(mozi_cli, "MANIFEST_PATH", manifest)
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_legacy_files_form_is_all_managed(self) -> None:
        """旧清单没有归属信息，一律按 managed 处理，不让旧项目少拿升级。"""
        self.use_manifest({"files": ["docs/mozi/local/MEMORY.md"]})
        manifest = mozi_cli.load_manifest()
        self.assertEqual([path.as_posix() for path in manifest.managed], ["docs/mozi/local/MEMORY.md"])
        self.assertEqual(manifest.seeded, [])
        self.assertEqual(manifest.retired, [])
        self.assertIsNone(manifest.version)

    def test_retired_paths_are_read(self) -> None:
        self.use_manifest({"managed": [], "seeded": [], "retired": ["docs/mozi/OLD.md"]})
        self.assertEqual([path.as_posix() for path in mozi_cli.load_manifest().retired], ["docs/mozi/OLD.md"])

    def test_metadata_is_read(self) -> None:
        self.use_manifest(
            {
                "schema": 4,
                "version": "4.0.0",
                "min_compatible": "3.0.0",
                "profiles": {"core": ["mozi-mode"]},
                "managed": [],
                "seeded": [],
            }
        )
        manifest = mozi_cli.load_manifest()
        self.assertEqual((manifest.schema, manifest.version, manifest.min_compatible), (4, "4.0.0", "3.0.0"))
        self.assertEqual(manifest.profiles, {"core": ["mozi-mode"]})

    def test_rejects_bad_version(self) -> None:
        self.use_manifest({"version": "4.0", "managed": [], "seeded": []})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_rejects_bad_schema(self) -> None:
        self.use_manifest({"schema": "4", "managed": [], "seeded": []})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_rejects_duplicate_profile_skill(self) -> None:
        self.use_manifest({"managed": [], "seeded": [], "profiles": {"core": ["mozi-mode", "mozi-mode"]}})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_rejects_profile_that_is_not_array(self) -> None:
        self.use_manifest({"managed": [], "seeded": [], "profiles": {"core": "mozi-mode"}})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_directories_are_read(self) -> None:
        self.use_manifest({"managed": [], "seeded": [], "directories": [".mozi/handoff"]})
        self.assertEqual(
            [path.as_posix() for path in mozi_cli.load_manifest().directories], [".mozi/handoff"]
        )

    def test_rejects_duplicate_directory(self) -> None:
        self.use_manifest({"managed": [], "seeded": [], "directories": [".mozi/handoff", ".mozi/handoff"]})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_rejects_directory_overlapping_published_entry(self) -> None:
        setattr(mozi_cli, "ROOT", self.root)
        (self.root / ".mozi").mkdir()
        (self.root / ".mozi/handoff.md").write_text("# 交接\n", encoding="utf-8")
        self.use_manifest(
            {"managed": [".mozi/handoff.md"], "seeded": [], "directories": [".mozi"]}
        )
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

    def test_rejects_directory_pointing_at_repo_file(self) -> None:
        setattr(mozi_cli, "ROOT", self.root)
        (self.root / ".mozi").mkdir()
        (self.root / ".mozi/handoff").write_text("不是目录\n", encoding="utf-8")
        self.use_manifest({"managed": [], "seeded": [], "directories": [".mozi/handoff"]})
        with self.assertRaises(ValueError):
            mozi_cli.load_manifest()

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


class RepoManifestTest(unittest.TestCase):
    """真实清单：profile 自洽、版本元数据齐全、profile 依赖真的能解析。"""

    def test_real_manifest_profiles_are_consistent(self) -> None:
        manifest = mozi_cli.load_manifest()
        sources = mozi_cli.skill_sources()
        self.assertEqual(mozi_cli.profile_problems(manifest, sources), [])
        self.assertEqual(sorted(manifest.profiles), ["all", "core", "engineering", "photocraft", "skynet", "unity"])
        self.assertEqual(manifest.profiles["core"], ["mozi-mode"])
        self.assertEqual(manifest.profiles["engineering"], ["mozi-mode", "mozi-improve"])
        for profile in ("unity", "skynet", "photocraft"):
            self.assertIn("mozi-mode", manifest.profiles[profile])
        # 工具类 profile 只带自己的技能：接入 PhotoCraft 的仓库不该被迫收下 Unity 与 office。
        self.assertEqual(manifest.profiles["photocraft"], ["mozi-mode", "photocraft"])
        # Unity 项目默认也拿代码库改进技能（见 2026-10-25 的 profile 记录），以及从 PSD 出 UI 的
        # photocraft；skynet 暂不扩散。
        self.assertEqual(manifest.profiles["unity"], [
            "mozi-mode",
            "mozi-improve",
            "unity-mode",
            "unity-cli",
            "unity-pipeline",
            "ui-ugui",
            "pdf",
            "docx",
            "xlsx",
            "pptx",
            "photocraft",
        ])
        self.assertNotIn("mozi-improve", manifest.profiles["skynet"])
        self.assertEqual(set(manifest.profiles["all"]), set(sources))

    def test_real_manifest_declares_runtime_directories(self) -> None:
        """`.mozi/` 下的工作目录必须由清单声明：交接与产物落在目标项目的目录里。"""
        manifest = mozi_cli.load_manifest()
        declared = [path.as_posix() for path in manifest.directories]
        self.assertIn(".mozi/handoff", declared)
        self.assertIn(".mozi/artifacts", declared)

    def test_real_manifest_metadata(self) -> None:
        manifest = mozi_cli.load_manifest()
        self.assertIsInstance(manifest.schema, int)
        mozi_cli.parse_version(manifest.version, "version")
        mozi_cli.parse_version(manifest.min_compatible, "min_compatible")
        self.assertLessEqual(mozi_cli.parse_version(manifest.min_compatible, "min"), mozi_cli.parse_version(manifest.version, "version"))

    def test_profile_missing_shared_dependency_is_reported(self) -> None:
        manifest = mozi_cli.Manifest(
            managed=[],
            seeded=[],
            retired=[],
            schema=4,
            version="4.0.0",
            profiles={"core": ["mozi-mode"], "unity": ["unity-mode"], "all": ["mozi-mode", "unity-mode", "skynet-mode"]},
        )
        problems = mozi_cli.profile_problems(manifest, mozi_cli.skill_sources())
        self.assertIn("profile unity 的 unity-mode 依赖 mozi-mode，但 profile 未包含它（会留下 sibling 死链）", problems)

    def test_profile_missing_all_coverage_is_reported(self) -> None:
        manifest = mozi_cli.Manifest(managed=[], seeded=[], retired=[], profiles={"all": ["mozi-mode"]})
        problems = mozi_cli.profile_problems(manifest, mozi_cli.skill_sources())
        self.assertTrue(any("profile all 未包含技能：unity-mode" in item for item in problems), problems)


class DoctorTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def publish(self) -> None:
        for command in ("link", "copy"):
            result = run(command, "-t", str(self.target))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def doctor(self) -> subprocess.CompletedProcess[str]:
        return run("doctor", "-t", str(self.target))

    def test_clean_target_passes_and_is_read_only(self) -> None:
        self.publish()
        before = snapshot(self.target)
        result = self.doctor()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("结论：通过", result.stdout)
        self.assertIn("证据等级：实测", result.stdout)
        self.assertEqual(snapshot(self.target), before)
        self.assertEqual(run("doctor", "-t", str(self.target), "--dry-run").returncode, 0)

    def test_missing_knowledge_file_fails_with_advice(self) -> None:
        self.publish()
        (self.target / "docs/mozi/AGENTS.md").unlink()
        result = self.doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL 知识层: 缺少 docs/mozi/AGENTS.md", result.stdout)
        self.assertIn("建议：python3 mozi.py copy", result.stdout)

    def test_drift_fails(self) -> None:
        self.publish()
        (self.target / "docs/mozi/AGENTS.md").write_text("本地改动\n", encoding="utf-8")
        result = self.doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("与源不一致", result.stdout)

    def test_dead_link_fails(self) -> None:
        self.publish()
        link = self.target / "skills/mozi-mode"
        link.unlink()
        link.symlink_to(Path(self._tmp.name) / "gone/skills/mozi-mode")
        result = self.doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("是失效链接", result.stdout)

    def test_missing_skill_link_fails(self) -> None:
        """删掉共享的 mozi-mode 后剩下的集合不对应任何 profile。"""
        self.publish()
        (self.target / "skills/mozi-mode").unlink()
        result = self.doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("profile: custom", result.stdout)
        self.assertIn("FAIL 技能链接: skills/mozi-mode 缺失", result.stdout)

    def test_subset_matching_a_profile_is_not_drift(self) -> None:
        """删掉 skynet 之外的技能后剩下的正好是 skynet profile：这是合法的接入状态，不是漂移。"""
        self.publish()
        manifest = mozi_cli.load_manifest()
        sources = mozi_cli.skill_sources()
        for name in set(manifest.profiles["all"]) - set(manifest.profiles["skynet"]):
            (self.target / "skills" / sources[name].name).unlink()
        result = self.doctor()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("目标 profile: skynet", result.stdout)

    def test_foreign_entry_fails(self) -> None:
        self.publish()
        entry = self.target / "docs/mozi/AGENTS.md"
        entry.unlink()
        entry.mkdir()
        result = self.doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("foreign", result.stdout)

    def test_sibling_dead_link_fails(self) -> None:
        """目标上有 unity-mode 但没有 mozi-mode：触发表全是死链。"""
        self.publish()
        (self.target / "skills/mozi-mode").unlink()
        result = self.doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("sibling 死链", result.stdout)

    def test_foreign_skill_link_fails(self) -> None:
        self.publish()
        entry = self.target / "skills/mozi-mode"
        entry.unlink()
        elsewhere = Path(self._tmp.name) / "elsewhere"
        elsewhere.mkdir()
        entry.symlink_to(elsewhere)
        result = self.doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("不是指向本 checkout 的链接", result.stdout)

    def test_knowledge_check_failure_is_reported(self) -> None:
        self.publish()
        local = self.target / "docs/mozi/local/MEMORY.md"
        local.write_text("# MEMORY\n\n见 [不存在](nope.md)。\n", encoding="utf-8")
        result = self.doctor()
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL 知识层自检", result.stdout)
        self.assertIn("check.py 退出 1", result.stdout)

    def test_usage_error_without_target(self) -> None:
        result = run("doctor")
        self.assertEqual(result.returncode, 2)


class MigrateTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "target"
        self.target.mkdir()
        self.manifest = mozi_cli.load_manifest()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_requires_dry_run(self) -> None:
        result = run("migrate", "-t", str(self.target), "--from", "3.0.0", "--to", self.manifest.version)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--dry-run", result.stderr)

    def test_rejects_unknown_target_version(self) -> None:
        result = run("migrate", "-t", str(self.target), "--from", "3.0.0", "--to", "9.9.9", "--dry-run")
        self.assertEqual(result.returncode, 2)
        self.assertIn("不是当前发布版本", result.stderr)

    def test_same_version_is_noop(self) -> None:
        result = run("migrate", "-t", str(self.target), "--from", self.manifest.version, "--to", self.manifest.version, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("无需迁移", result.stdout)

    def test_preview_creates_nothing(self) -> None:
        result = run("migrate", "-t", str(self.target), "--from", "3.0.0", "--to", self.manifest.version, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("create: docs/mozi/AGENTS.md", result.stdout)
        self.assertIn("seed: docs/mozi/local/ARCHITECTURE.md", result.stdout)
        self.assertIn("将变更", result.stdout)
        self.assertEqual(snapshot(self.target), {})

    def test_existing_seeded_is_preserved(self) -> None:
        local = self.target / "docs/mozi/local/MEMORY.md"
        local.parent.mkdir(parents=True)
        local.write_text("目标本地记忆\n", encoding="utf-8")
        result = run("migrate", "-t", str(self.target), "--from", "3.0.0", "--to", self.manifest.version, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("preserve: docs/mozi/local/MEMORY.md（归目标项目所有，不覆盖）", result.stdout)
        self.assertEqual(local.read_text(encoding="utf-8"), "目标本地记忆\n")

    def test_local_edit_is_previewed_as_overwrite(self) -> None:
        """migrate 与 copy 同一套语义：managed 本地改动会被覆盖，预览里点名但不阻塞。"""
        (self.target / "docs/mozi").mkdir(parents=True)
        (self.target / "docs/mozi/AGENTS.md").write_text("本地改动\n", encoding="utf-8")
        result = run("migrate", "-t", str(self.target), "--from", "3.0.0", "--to", self.manifest.version, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("overwrite: docs/mozi/AGENTS.md（目标内容与", result.stdout)
        self.assertIn("需人工处理 0 项", result.stdout)
        self.assertEqual((self.target / "docs/mozi/AGENTS.md").read_text(encoding="utf-8"), "本地改动\n")

    def test_retired_residue_is_listed(self) -> None:
        old = self.target / "docs/mozi/LESSONS.md"
        old.parent.mkdir(parents=True)
        old.write_text("旧教训\n", encoding="utf-8")
        result = run("migrate", "-t", str(self.target), "--from", "3.0.0", "--to", self.manifest.version, "--dry-run")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("remove: docs/mozi/LESSONS.md（已退役位置）", result.stdout)
        self.assertTrue(old.exists())


class SurfaceTest(unittest.TestCase):
    """清单的反方向：知识层里的文件必须已声明，漏声明的由 status 报出来。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        # 符号链接比较用的是 resolve 后的路径，macOS 上 /var 会解析成 /private/var
        self.base = Path(self._tmp.name).resolve()
        self.root = self.base / "checkout"
        self.target = self.base / "target"
        self.knowledge = self.root / "docs/mozi"
        (self.root / "skills/misc/demo").mkdir(parents=True)
        (self.root / "skills/misc/demo/SKILL.md").write_text("---\nname: demo\ndescription: 示例。\n---\n\n# demo\n", encoding="utf-8")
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
        payload = {
            "schema": 4,
            "version": "4.0.0",
            "min_compatible": "3.0.0",
            "profiles": {"core": ["demo"], "all": ["demo"]},
            "managed": managed,
            "seeded": seeded,
        }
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
        """分组语义：默认 managed 升版、seeded 保留；显式 --seeded=overwrite 才重装模板。"""
        (self.knowledge / "AGENTS.md").write_text("# AGENTS v1\n", encoding="utf-8")
        (self.knowledge / "MEMORY.md").write_text("# MEMORY v1\n", encoding="utf-8")
        self.declare_layers(managed=["docs/mozi/AGENTS.md"], seeded=["docs/mozi/MEMORY.md"])
        args = argparse.Namespace(target=str(self.target), dry_run=False, force=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mozi_cli.cmd_copy(args), 0)
        (self.knowledge / "AGENTS.md").write_text("# AGENTS v2\n", encoding="utf-8")
        (self.knowledge / "MEMORY.md").write_text("# MEMORY v2\n", encoding="utf-8")
        target_managed = self.target / "docs/mozi/AGENTS.md"
        target_seeded = self.target / "docs/mozi/MEMORY.md"
        # 默认：managed 用上游 v2 覆盖，seeded 仍留着目标那份 v1
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mozi_cli.cmd_copy(args), 0)
        self.assertEqual(target_managed.read_text(encoding="utf-8"), "# AGENTS v2\n")
        self.assertEqual(target_seeded.read_text(encoding="utf-8"), "# MEMORY v1\n")
        # 显式 preserve-local：managed 的本地改动也留下来
        target_managed.write_text("# 本地改写\n", encoding="utf-8")
        preserve = argparse.Namespace(
            target=str(self.target), dry_run=False, force=False, managed="preserve-local"
        )
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mozi_cli.cmd_copy(preserve), 0)
        self.assertEqual(target_managed.read_text(encoding="utf-8"), "# 本地改写\n")
        # --force 等价 --strategy=overwrite：连 seeded 一起重装
        upgrade = argparse.Namespace(target=str(self.target), dry_run=False, force=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mozi_cli.cmd_copy(upgrade), 0)
        self.assertEqual(target_managed.read_text(encoding="utf-8"), "# AGENTS v2\n")
        self.assertEqual(target_seeded.read_text(encoding="utf-8"), "# MEMORY v2\n")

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
