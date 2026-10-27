"""隔离辅助命令的契约测试：verb、参数、退出码、JSON 字段与安全拒绝。

契约的唯一权威是 `docs/mozi/agent-notes/implemented/process/2026-10-23-parallel-slice-dispatch.md`
的「辅助命令契约」一节；这里逐条把它变成断言，改契约先让对应断言红。

全部用例在 `tempfile` 下自建 `git init` 仓库，不依赖本机任何既有路径或仓库状态。
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
WORKTREE = REPO / "skills/mozi/mozi-mode/scripts/worktree.py"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "mozi-test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "mozi-test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, **GIT_ENV}
    result = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False, env=env
    )
    if result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} 失败：{result.stderr.strip()}")
    return result.stdout.strip()


def run(*args: str) -> tuple[int, dict[str, Any]]:
    """跑辅助命令，返回 (退出码, 解析后的 JSON)。stdout 必须是单个 JSON 对象。"""
    env = {**os.environ, **GIT_ENV}
    result = subprocess.run(
        [sys.executable, str(WORKTREE), *args], capture_output=True, text=True, check=False, env=env
    )
    stdout = result.stdout.strip()
    if not stdout:
        raise AssertionError(f"stdout 为空（退出码 {result.returncode}）：{result.stderr.strip()}")
    payload = json.loads(stdout)
    if not isinstance(payload, dict):
        raise AssertionError(f"stdout 必须是单个 JSON 对象，实际为 {type(payload).__name__}")
    return result.returncode, payload



def hook(repo: Path, name: str, body: str) -> None:
    """装一个 git 钩子：用来让 `git worktree add` 在**注册之后**失败，或往主树写别的脏改动。"""
    path = repo / ".git" / "hooks" / name
    path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    path.chmod(0o755)


def worktrees(repo: Path) -> int:
    return len(git(repo, "worktree", "list", "--porcelain").split("\n\n"))


def load_module() -> Any:
    """直接导入辅助脚本：子进程用例够不到的纯函数在这里测。"""
    spec = importlib.util.spec_from_file_location("mozi_worktree", WORKTREE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DiscardOwnFileTest(unittest.TestCase):
    """写入失败时的清理：只删自己那个 inode，删不掉要如实返回 False。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.module = load_module()

    def tearDown(self) -> None:
        self.dir.chmod(0o755)
        self._tmp.cleanup()

    def test_removes_the_file_it_opened(self) -> None:
        target = self.dir / ".gitignore"
        handle = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        try:
            self.assertTrue(self.module.discard_own_file(target, handle))
        finally:
            os.close(handle)
        self.assertFalse(target.exists())

    def test_keeps_a_file_that_was_replaced_by_someone_else(self) -> None:
        """按路径删会删错：路径上现在装的是别人的文件，必须保留。"""
        target = self.dir / ".gitignore"
        handle = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        try:
            target.unlink()
            target.write_text("mine\n", encoding="utf-8")
            self.assertTrue(self.module.discard_own_file(target, handle))
        finally:
            os.close(handle)
        self.assertEqual(target.read_text(encoding="utf-8"), "mine\n")

    @unittest.skipIf(os.geteuid() == 0, "root 无视目录权限，删不掉这件事造不出来")
    def test_reports_failure_when_it_cannot_unlink(self) -> None:
        target = self.dir / ".gitignore"
        handle = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        try:
            self.dir.chmod(0o555)
            self.assertFalse(self.module.discard_own_file(target, handle), "删不掉就要说没清干净")
        finally:
            os.close(handle)
            self.dir.chmod(0o755)
        self.assertTrue(target.exists())


class WorktreeCase(unittest.TestCase):
    """每个用例一套独立仓库：主目录 + 已提交的一个基线提交。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "proj"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "README.md").write_text("# demo\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-qm", "init")
        self.head = git(self.repo, "rev-parse", "HEAD")

    def tearDown(self) -> None:
        self._tmp.cleanup()


class CheckTest(WorktreeCase):
    def test_ready_repository_reports_head_and_no_problems(self) -> None:
        code, payload = run("check", "--repo", str(self.repo))
        self.assertEqual(code, 0, payload)
        self.assertTrue({"ok", "verb", "repo_root", "head", "branch", "dirty", "problems"} <= set(payload))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["verb"], "check")
        self.assertEqual(Path(payload["repo_root"]).resolve(), self.repo.resolve())
        self.assertEqual(payload["head"], self.head)
        self.assertEqual(payload["branch"], "main")
        self.assertFalse(payload["dirty"])
        self.assertEqual(payload["problems"], [])

    def test_non_repository_is_refused(self) -> None:
        plain = self.root / "plain"
        plain.mkdir()
        code, payload = run("check", "--repo", str(plain))
        self.assertEqual(code, 1)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["reason"], "not-a-git-repository")
        self.assertIn("message", payload)

    def test_repository_without_head_is_refused(self) -> None:
        """只有工作树、没有提交时不能作为基线：`git init` 之后立刻派发就是这种形态。"""
        empty = self.root / "empty"
        empty.mkdir()
        git(empty, "init", "-q")
        code, payload = run("check", "--repo", str(empty))
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "no-head")

    def test_no_head_still_reports_dirty_state(self) -> None:
        """无 HEAD 时也不能对 `dirty` 撒谎：字段比拒绝原因更常被脚本读取。"""
        empty = self.root / "empty-dirty"
        empty.mkdir()
        git(empty, "init", "-q")
        (empty / "junk.txt").write_text("x\n", encoding="utf-8")
        code, payload = run("check", "--repo", str(empty))
        self.assertEqual(code, 1)
        self.assertTrue(payload["dirty"])
        self.assertEqual(payload["problems"], ["no-head", "dirty-worktree"])
        self.assertEqual(payload["reason"], "no-head")

    def test_linked_worktree_cannot_be_the_baseline(self) -> None:
        """从链接 worktree 出发会各长一套树外根，脏主目录也能被绕过。"""
        linked = self.root / "linked"
        git(self.repo, "worktree", "add", "-q", str(linked), "-b", "side", "HEAD")
        (self.repo / "README.md").write_text("# dirty main\n", encoding="utf-8")
        code, payload = run("check", "--repo", str(self.repo))
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "dirty-worktree")
        code, payload = run("check", "--repo", str(linked))
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "not-main-worktree")
        code, payload = run("create", "--repo", str(linked), "--slice", "byp", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "not-main-worktree")
        self.assertFalse((self.root / "linked.worktrees").exists())
        self.assertFalse((self.repo / ".worktrees").exists(), "拒绝发生在建容器之前")

    def test_dirty_worktree_is_refused(self) -> None:
        (self.repo / "README.md").write_text("# changed\n", encoding="utf-8")
        code, payload = run("check", "--repo", str(self.repo))
        self.assertEqual(code, 1)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["reason"], "dirty-worktree")
        self.assertTrue(payload["dirty"])
        self.assertEqual(payload["problems"], ["dirty-worktree"])


class CreateTest(WorktreeCase):
    def test_default_location_is_inside_the_repository(self) -> None:
        code, payload = run("create", "--repo", str(self.repo), "--slice", "p1", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["verb"], "create")
        self.assertEqual(payload["branch"], "mozi-p1")
        self.assertEqual(payload["base"], self.head)
        self.assertEqual(payload["location"], "inside")
        expected = self.repo / ".worktrees" / "p1"
        self.assertEqual(Path(payload["path"]).resolve(), expected.resolve())
        self.assertTrue(expected.is_dir())
        self.assertEqual(git(expected, "rev-parse", "HEAD"), self.head)
        self.assertEqual(git(expected, "rev-parse", "--abbrev-ref", "HEAD"), "mozi-p1")
        self.assertIn(str(expected.resolve()), git(self.repo, "worktree", "list", "--porcelain"))
        self.assertFalse((self.root / "proj.worktrees").exists())

    def test_container_is_created_and_ignores_itself(self) -> None:
        """容器不存在就建；仓库没忽略它时由容器自己忽略，不碰仓库的 `.gitignore`。"""
        self.assertFalse((self.repo / ".worktrees").exists())
        code, payload = run("create", "--repo", str(self.repo), "--slice", "c1", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "container")
        self.assertTrue((self.repo / ".worktrees").is_dir())
        self.assertTrue((self.repo / ".worktrees" / ".gitignore").is_file())
        self.assertEqual(git(self.repo, "check-ignore", ".worktrees/c1"), ".worktrees/c1")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "", "容器不该让主工作树变脏")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "c2", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "container")

    def test_container_symlinked_outside_the_repository_is_refused(self) -> None:
        """容器指向仓库外时 worktree 会写进别人的目录却自称 inside：拒绝并保持现场干净。"""
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        (self.repo / ".git" / "info" / "exclude").write_text(".worktrees\n", encoding="utf-8")
        (self.repo / ".worktrees").symlink_to(elsewhere)
        code, payload = run("create", "--repo", str(self.repo), "--slice", "c3", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertEqual(list(elsewhere.iterdir()), [])
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_container_symlinked_inside_the_repository_is_refused(self) -> None:
        """穿链接的容器让 `audit` 的 `managed` 判定落空：切片永远不可回收，宁可直接建。"""
        inside = self.repo / "nested"
        inside.mkdir()
        (self.repo / ".git" / "info" / "exclude").write_text(".worktrees\n", encoding="utf-8")
        (self.repo / ".worktrees").symlink_to(inside)
        code, payload = run("create", "--repo", str(self.repo), "--slice", "c4", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertEqual(list(inside.iterdir()), [])
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-c4"), "")

    def test_container_occupied_by_a_file_is_refused(self) -> None:
        (self.repo / ".git" / "info" / "exclude").write_text(".worktrees\n", encoding="utf-8")
        (self.repo / ".worktrees").write_text("not a directory\n", encoding="utf-8")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "c5", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertEqual((self.repo / ".worktrees").read_text(encoding="utf-8"), "not a directory\n")

    def test_foreign_container_ignore_file_is_not_overwritten(self) -> None:
        """容器里已有用户自己的 `.gitignore`（已入库）时不覆盖也不假装忽略成功。"""
        container = self.repo / ".worktrees"
        container.mkdir()
        (container / ".gitignore").write_text("*.log\n", encoding="utf-8")
        git(self.repo, "add", ".worktrees/.gitignore")
        git(self.repo, "commit", "-qm", "keep")
        base = git(self.repo, "rev-parse", "HEAD")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "c6", "--base", base)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertEqual((container / ".gitignore").read_text(encoding="utf-8"), "*.log\n")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-c6"), "")

    def test_hand_written_container_ignore_is_reported_as_container(self) -> None:
        """忽略来自容器自己的文件就是 `container`，不能因为没写过标记就归给仓库规则。"""
        container = self.repo / ".worktrees"
        container.mkdir()
        (container / ".gitignore").write_text("*\n", encoding="utf-8")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "c7", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "container")
        self.assertEqual((container / ".gitignore").read_text(encoding="utf-8"), "*\n", "不覆盖用户写的文件")

    def test_repository_rule_negating_a_slice_path_is_covered_by_the_container(self) -> None:
        """仓库规则只让容器被忽略、把某切片重新纳入时，容器自己的 `.gitignore` 按 Git 优先级盖住它。

        关键是 `create` 不能因此假成功：建完之后仓库必须仍干净，切片路径真的被忽略。
        """
        (self.repo / ".gitignore").write_text(".worktrees/*\n!.worktrees/keep\n", encoding="utf-8")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-qm", "rules")
        base = git(self.repo, "rev-parse", "HEAD")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "keep", "--base", base)
        self.assertEqual(code, 0, payload)
        self.assertEqual(git(self.repo, "check-ignore", ".worktrees/keep/x"), ".worktrees/keep/x")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "", "切片不能进版本控制")

    def test_container_rule_reincluding_a_slice_tree_is_refused(self) -> None:
        """`!keep` 加 `!keep/**` 把整棵切片树重新纳入：切片内容会进版本控制，必须拒绝。

        `git check-ignore -v` 对否定匹配也返回 0，只按退出码判就会把这条规则读成「已忽略」。
        """
        container = self.repo / ".worktrees"
        container.mkdir()
        (container / ".gitignore").write_text("*\n!keep\n!keep/**\n", encoding="utf-8")
        git(self.repo, "add", "-f", ".worktrees/.gitignore")
        git(self.repo, "commit", "-qm", "keep")
        base = git(self.repo, "rev-parse", "HEAD")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "keep", "--base", base)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertEqual((container / ".gitignore").read_text(encoding="utf-8"), "*\n!keep\n!keep/**\n")
        self.assertFalse((container / "keep").exists())
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-keep"), "")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_container_rule_reincluding_a_slice_directory_is_refused(self) -> None:
        """`!keep*` 只把目录本身重新纳入、内容仍被忽略，也一样要拒：Git 照样把目录报成未跟踪。"""
        container = self.repo / ".worktrees"
        container.mkdir()
        (container / ".gitignore").write_text("*\n!keep*\n", encoding="utf-8")
        git(self.repo, "add", "-f", ".worktrees/.gitignore")
        git(self.repo, "commit", "-qm", "keep")
        base = git(self.repo, "rev-parse", "HEAD")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "keep1", "--base", base)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertFalse((container / "keep1").exists())
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_successful_create_leaves_the_repository_clean(self) -> None:
        """`ok: true` 与「仓库仍干净」必须同时成立：后者才是下游能否继续派发的依据。"""
        code, payload = run("create", "--repo", str(self.repo), "--slice", "clean", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertEqual(git(self.repo, "status", "--porcelain", "--ignored"), "!! .worktrees/")

    def test_symlink_loop_at_the_outside_parent_is_refused_not_crashed(self) -> None:
        """outside 的父目录成环或被同名文件占着：仍是 JSON 拒绝，不是未捕获异常。

        成环本身由 `mkdir` 的 EEXIST/ELOOP 兜住，不是 `lands_inside` 解析出来的——
        Python ≥3.13 的 `resolve()` 对成环不再抛异常。
        """
        loop = self.root / "proj.worktrees"
        loop.symlink_to(loop)
        code, payload = run(
            "create", "--repo", str(self.repo), "--slice", "loop", "--base", self.head, "--location", "outside"
        )
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-loop"), "")

    def test_occupied_outside_parent_is_refused_not_crashed(self) -> None:
        (self.root / "proj.worktrees").write_text("occupied\n", encoding="utf-8")
        code, payload = run(
            "create", "--repo", str(self.repo), "--slice", "occ", "--base", self.head, "--location", "outside"
        )
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-occ"), "")

    def test_dir_only_negation_in_repository_rule_is_repaired(self) -> None:
        """`!.worktrees/keep/`（仅目录负则）在建之前看不见：靠建后的 `git status` 兜住并自动补忽略。

        只按 `git check-ignore` 预检会判「仓库已忽略」并跳过写容器忽略文件，切片一落地就是
        未跟踪目录，`git add -A` 会把在途切片当嵌入式仓库提交成 gitlink。
        """
        (self.repo / ".gitignore").write_text(".worktrees/*\n!.worktrees/keep/\n", encoding="utf-8")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-qm", "rules")
        base = git(self.repo, "rev-parse", "HEAD")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "keep", "--base", base)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "container", "仓库规则不管这个切片，容器接手")
        self.assertTrue((self.repo / ".worktrees" / ".gitignore").is_file())
        self.assertEqual(git(self.repo, "status", "--porcelain"), "", "切片不能进版本控制")
        git(self.repo, "add", "-A")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "", "`git add -A` 不能吞进切片")

    def test_dir_only_negation_in_container_rule_is_refused(self) -> None:
        """容器自己的 `!keep/` 把切片重新纳入：不覆写用户文件，回滚干净并拒绝。"""
        container = self.repo / ".worktrees"
        container.mkdir()
        (container / ".gitignore").write_text("*\n!keep/\n", encoding="utf-8")
        git(self.repo, "add", "-f", ".worktrees/.gitignore")
        git(self.repo, "commit", "-qm", "keep")
        base = git(self.repo, "rev-parse", "HEAD")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "keep", "--base", base)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertEqual((container / ".gitignore").read_text(encoding="utf-8"), "*\n!keep/\n")
        self.assertFalse((container / "keep").exists(), "回滚必须收掉目录")
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-keep"), "", "回滚必须收掉分支")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_repository_dir_only_rule_for_the_slice_is_not_misrefused(self) -> None:
        """仓库规则写着 `.worktrees/keep/` 时切片真的被忽略：预检看不到它也不能误拒。"""
        (self.repo / ".gitignore").write_text(".worktrees/keep/\n", encoding="utf-8")
        container = self.repo / ".worktrees"
        container.mkdir()
        (container / ".gitignore").write_text("*.log\n", encoding="utf-8")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "add", "-f", ".worktrees/.gitignore")
        git(self.repo, "commit", "-qm", "rules")
        base = git(self.repo, "rev-parse", "HEAD")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "keep", "--base", base)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "repository")
        self.assertEqual((container / ".gitignore").read_text(encoding="utf-8"), "*.log\n")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    @unittest.skipIf(os.geteuid() == 0, "root 无视目录权限，造不出不可写容器")
    def test_unwritable_container_is_refused_with_json(self) -> None:
        """容器目录只读时 `os.open` 抛 PermissionError：必须转成 JSON 拒绝，不带 traceback。"""
        container = self.repo / ".worktrees"
        container.mkdir()
        container.chmod(0o555)
        try:
            code, payload = run("create", "--repo", str(self.repo), "--slice", "ro", "--base", self.head)
        finally:
            container.chmod(0o755)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertIn("写不了", payload["message"])
        self.assertFalse((container / "ro").exists())
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-ro"), "")

    def test_worktree_add_failure_leaves_no_branch(self) -> None:
        """`git worktree add` 在**注册之前**失败：不留只有分支没有目录的现场。"""
        (self.repo / ".git" / "worktrees").write_text("occupied\n", encoding="utf-8")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "wf", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "worktree-unsupported")
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-wf"), "")

    def test_post_registration_failure_rolls_everything_back(self) -> None:
        """钩子非零退出 = 目录、注册、分支都已存在之后才失败：三者都必须收掉。

        只 `branch -D` 收不干净——分支正被那个 worktree 检出，删除必然失败，现场留下
        「目录 + 注册 + 分支」，主工作树变脏，`git add -A` 还会把切片提交成 gitlink。
        """
        hook(self.repo, "post-checkout", "exit 1")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "hk", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "worktree-unsupported")
        self.assertIn("已回滚", payload["message"])
        self.assertEqual(worktrees(self.repo), 1, "只剩主工作树")
        self.assertFalse((self.repo / ".worktrees" / "hk").exists())
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-hk"), "")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        git(self.repo, "add", "-A")
        self.assertEqual(git(self.repo, "ls-files", ".worktrees"), "", "不能落 gitlink")

    def test_post_registration_failure_unlocks_before_removing(self) -> None:
        """钩子把 worktree lock 住再失败：回滚先 unlock，否则 `remove --force` 与删分支都失败。"""
        hook(
            self.repo,
            "post-checkout",
            'git worktree lock "$PWD" >/dev/null 2>&1\nexit 1',
        )
        code, payload = run("create", "--repo", str(self.repo), "--slice", "lk", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(worktrees(self.repo), 1)
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-lk"), "")
        self.assertFalse((self.repo / ".worktrees" / "lk").exists())

    @unittest.skipIf(os.geteuid() == 0, "root 无视目录权限，造不出删不掉的目录")
    def test_uncollectable_residue_is_reported_not_claimed_as_rolled_back(self) -> None:
        """目录真删不掉时不许说「已回滚」：message 要列出残留，让接手的人知道现场在哪。"""
        hook(self.repo, "post-checkout", 'chmod 555 "$(dirname "$PWD")"\nexit 1')
        try:
            code, payload = run("create", "--repo", str(self.repo), "--slice", "rz", "--base", self.head)
        finally:
            (self.repo / ".worktrees").chmod(0o755)
        self.assertEqual(code, 1)
        self.assertIn("未收干净", payload["message"])
        self.assertIn(".worktrees/rz", payload["message"])
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-rz"), "", "分支仍要收掉")

    def test_unrelated_dirt_in_the_main_worktree_is_not_read_as_an_ignored_failure(self) -> None:
        """切片自己确实被忽略时，别处的脏文件不能把它判成「没被忽略」并回滚掉。"""
        hook(
            self.repo,
            "post-checkout",
            'touch "$(git rev-parse --git-common-dir)/../unrelated.txt"\nexit 0',
        )
        code, payload = run("create", "--repo", str(self.repo), "--slice", "ok", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "container")
        self.assertTrue((self.repo / ".worktrees" / "ok").is_dir(), "切片不该被回滚")
        self.assertEqual(git(self.repo, "status", "--porcelain", "--", ".worktrees"), "")

    def test_hidden_untracked_files_do_not_defeat_the_authority_check(self) -> None:
        """`status.showUntrackedFiles=no` 会隐掉未跟踪项：判据必须显式 `-uall`，否则拒绝变假成功。

        这条配置常来自 `~/.gitconfig`（大仓库省时），它是用户环境而不是本工具的输入。
        """
        container = self.repo / ".worktrees"
        container.mkdir()
        (container / ".gitignore").write_text("*.log\n", encoding="utf-8")
        git(self.repo, "add", "-f", ".worktrees/.gitignore")
        git(self.repo, "commit", "-qm", "keep")
        base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "config", "status.showUntrackedFiles", "no")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "hid", "--base", base)
        self.assertEqual(code, 1, payload)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertIn("已回滚", payload["message"], "拒绝之前必须把切片收回")
        self.assertFalse((container / "hid").exists())
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-hid"), "")
        self.assertEqual(worktrees(self.repo), 1)
        git(self.repo, "add", "-A")
        self.assertEqual(git(self.repo, "ls-files", ".worktrees/hid"), "", "不能落 gitlink")

    def test_hidden_untracked_files_still_allow_the_repair_path(self) -> None:
        """开了隐藏未跟踪项时，仅目录负则仍要走到「补写忽略并重建」，不能退化成拒绝。

        判据里少了 `-uall` 就看不见 `?? .worktrees/keep/`，repair 不会触发；随后
        `ignore_layer` 读到 `!` 规则报「不在忽略规则里」，于是本可修复的配置被拒。
        """
        (self.repo / ".gitignore").write_text(".worktrees/*\n!.worktrees/keep/\n", encoding="utf-8")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-qm", "rules")
        base = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "config", "status.showUntrackedFiles", "no")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "keep", "--base", base)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "container")
        self.assertTrue((self.repo / ".worktrees" / "keep").is_dir())

    def test_hidden_untracked_files_still_count_as_a_dirty_baseline(self) -> None:
        """同一配置也不能让未跟踪脏文件从基线检查里消失。"""
        (self.repo / "junk.txt").write_text("x\n", encoding="utf-8")
        git(self.repo, "config", "status.showUntrackedFiles", "no")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "dbt", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "dirty-worktree")
        code, payload = run("check", "--repo", str(self.repo))
        self.assertEqual(code, 1)
        self.assertTrue(payload["dirty"])

    def test_hidden_untracked_files_do_not_break_the_normal_path(self) -> None:
        """开启了这条配置，正常的创建仍要成功：`-uall` 是纠正判据，不是把一切都判脏。"""
        git(self.repo, "config", "status.showUntrackedFiles", "no")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "fine", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "container")
        self.assertTrue((self.repo / ".worktrees" / "fine").is_dir())

    def test_ignored_by_is_not_fooled_by_a_same_named_global_excludes_file(self) -> None:
        """全局排除文件恰好也叫 `<某仓库>/.worktrees/.gitignore` 时不许报成 `container`。"""
        other = self.root / "other"
        (other / ".worktrees").mkdir(parents=True)
        excludes = other / ".worktrees" / ".gitignore"
        excludes.write_text(".worktrees/\n", encoding="utf-8")
        git(self.repo, "config", "core.excludesFile", str(excludes))
        code, payload = run("create", "--repo", str(self.repo), "--slice", "gl", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["ignored_by"], "repository")
        self.assertFalse((self.repo / ".worktrees" / ".gitignore").exists())

    def test_inside_location_uses_the_repository_ignore_rule(self) -> None:
        """仓库已有忽略规则时不再多写容器忽略文件。"""
        (self.repo / ".gitignore").write_text(".worktrees/\n", encoding="utf-8")
        git(self.repo, "add", ".gitignore")
        git(self.repo, "commit", "-qm", "ignore")
        base = git(self.repo, "rev-parse", "HEAD")
        code, payload = run(
            "create", "--repo", str(self.repo), "--slice", "p2", "--base", base, "--location", "inside"
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["location"], "inside")
        self.assertEqual(payload["ignored_by"], "repository")
        self.assertEqual(Path(payload["path"]).resolve(), (self.repo / ".worktrees" / "p2").resolve())
        self.assertTrue((self.repo / ".worktrees" / "p2").is_dir())
        self.assertFalse((self.repo / ".worktrees" / ".gitignore").exists())

    def test_outside_location_remains_available(self) -> None:
        code, payload = run(
            "create", "--repo", str(self.repo), "--slice", "p11", "--base", self.head, "--location", "outside"
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["location"], "outside")
        self.assertEqual(Path(payload["path"]).resolve(), (self.root / "proj.worktrees" / "p11").resolve())
        self.assertNotIn("ignored_by", payload)
        self.assertFalse((self.repo / ".worktrees").exists())

    def test_existing_outside_path_is_refused(self) -> None:
        target = self.root / "proj.worktrees" / "p3"
        target.mkdir(parents=True)
        (target / "keep.txt").write_text("don't touch\n", encoding="utf-8")
        code, payload = run(
            "create", "--repo", str(self.repo), "--slice", "p3", "--base", self.head, "--location", "outside"
        )
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "path-exists")
        self.assertEqual((target / "keep.txt").read_text(encoding="utf-8"), "don't touch\n")
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-p3"), "")

    def test_existing_slice_path_inside_the_container_is_refused(self) -> None:
        code, payload = run("create", "--repo", str(self.repo), "--slice", "keep", "--base", self.head)
        self.assertEqual(code, 0, payload)
        target = self.repo / ".worktrees" / "p3"
        target.mkdir()
        (target / "keep.txt").write_text("don't touch\n", encoding="utf-8")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "p3", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "path-exists")
        self.assertEqual((target / "keep.txt").read_text(encoding="utf-8"), "don't touch\n")
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-p3"), "")

    def test_existing_branch_is_refused(self) -> None:
        git(self.repo, "branch", "mozi-p4", self.head)
        code, payload = run("create", "--repo", str(self.repo), "--slice", "p4", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "branch-exists")
        self.assertFalse((self.repo / ".worktrees" / "p4").exists())

    def test_bad_base_is_refused(self) -> None:
        code, payload = run("create", "--repo", str(self.repo), "--slice", "p5", "--base", "deadbeef")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "bad-base")
        self.assertFalse((self.repo / ".worktrees" / "p5").exists())

    def test_outside_location_following_symlink_into_repo_is_refused(self) -> None:
        """`<仓库>.worktrees` 指向仓库本身时，outside 会写进工作树却仍自称 outside。"""
        (self.root / "proj.worktrees").symlink_to(self.repo)
        code, payload = run(
            "create", "--repo", str(self.repo), "--slice", "leak", "--base", self.head, "--location", "outside"
        )
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "location-not-ignored")
        self.assertFalse((self.repo / "leak").exists())
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_bad_slice_id_is_usage_error(self) -> None:
        code, payload = run("create", "--repo", str(self.repo), "--slice", "P6_Upper", "--base", self.head)
        self.assertEqual(code, 2)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["reason"], "bad-slice-id")

    def test_missing_argument_is_usage_error_with_json(self) -> None:
        """缺参数也要走 JSON 出口：`stdout` 恒为一个对象，脚本才不必分两种解析路径。"""
        code, payload = run("create", "--repo", str(self.repo), "--slice", "p9")
        self.assertEqual(code, 2)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["reason"], "bad-argument")
        self.assertEqual(payload["verb"], "create")
        self.assertIn("--base", payload["message"])

    def test_invalid_location_is_usage_error(self) -> None:
        code, payload = run(
            "create", "--repo", str(self.repo), "--slice", "p10", "--base", self.head, "--location", "elsewhere"
        )
        self.assertEqual(code, 2)
        self.assertEqual(payload["reason"], "bad-argument")

    def test_unknown_verb_is_usage_error(self) -> None:
        code, payload = run("bogus")
        self.assertEqual(code, 2)
        self.assertEqual(payload["reason"], "bad-argument")

    def test_refusal_order_is_base_before_branch(self) -> None:
        """两个条件同时成立时按契约顺序取第一个：`bad-base` 先于 `branch-exists`。"""
        git(self.repo, "branch", "mozi-ord", self.head)
        code, payload = run("create", "--repo", str(self.repo), "--slice", "ord", "--base", "deadbeef")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "bad-base")

    def test_dirty_main_worktree_is_refused(self) -> None:
        """基线必须无歧义：主工作目录带着未提交改动时不开工。"""
        (self.repo / "README.md").write_text("# uncommitted\n", encoding="utf-8")
        code, payload = run("create", "--repo", str(self.repo), "--slice", "p7", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "dirty-worktree")
        self.assertFalse((self.repo / ".worktrees" / "p7").exists())

    def test_non_repository_is_refused(self) -> None:
        plain = self.root / "plain"
        plain.mkdir()
        code, payload = run("create", "--repo", str(plain), "--slice", "p8", "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "not-a-git-repository")


class StatusTest(WorktreeCase):
    def setUp(self) -> None:
        super().setUp()
        code, payload = run("create", "--repo", str(self.repo), "--slice", "s1", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.path = Path(payload["path"])

    def test_clean_worktree_reports_branch_and_zero_commits(self) -> None:
        code, payload = run("status", "--repo", str(self.repo), "--path", str(self.path), "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["verb"], "status")
        self.assertEqual(payload["branch"], "mozi-s1")
        self.assertEqual(Path(payload["path"]).resolve(), self.path.resolve())
        self.assertEqual(payload["base"], self.head)
        self.assertEqual(payload["head"], self.head)
        self.assertEqual(payload["commits"], 0)
        self.assertFalse(payload["dirty"])

    def test_commits_and_dirty_state_are_reported(self) -> None:
        (self.path / "work.txt").write_text("done\n", encoding="utf-8")
        git(self.path, "add", "work.txt")
        git(self.path, "commit", "-qm", "slice work")
        head = git(self.path, "rev-parse", "HEAD")
        code, payload = run("status", "--repo", str(self.repo), "--path", str(self.path), "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["head"], head)
        self.assertEqual(payload["commits"], 1)
        self.assertFalse(payload["dirty"])
        (self.path / "scratch.txt").write_text("x\n", encoding="utf-8")
        code, payload = run("status", "--repo", str(self.repo), "--path", str(self.path), "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["dirty"])

    def test_unknown_path_is_refused(self) -> None:
        code, payload = run("status", "--repo", str(self.repo), "--path", str(self.root / "ghost"), "--base", self.head)
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "unknown-worktree")


class AuditTest(WorktreeCase):
    def setUp(self) -> None:
        super().setUp()
        code, payload = run("create", "--repo", str(self.repo), "--slice", "a1", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.path1 = Path(payload["path"])
        code, payload = run("create", "--repo", str(self.repo), "--slice", "a2", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.path2 = Path(payload["path"])

    def test_lists_slice_worktrees_and_excludes_main(self) -> None:
        code, payload = run("audit", "--repo", str(self.repo), "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["verb"], "audit")
        paths = {Path(item["path"]).resolve() for item in payload["worktrees"]}
        self.assertNotIn(self.repo.resolve(), paths)
        self.assertEqual(paths, {self.path1.resolve(), self.path2.resolve()})
        self.assertEqual(len(payload["cleanup"]), 2)
        for item in payload["worktrees"]:
            self.assertTrue({"path", "slice", "branch", "head", "commits", "clean", "merged", "removable"} <= set(item))
            self.assertTrue(item["clean"])
            self.assertTrue(item["merged"])
            self.assertTrue(item["removable"])

    def test_dirty_worktree_is_not_removable(self) -> None:
        (self.path1 / "scratch.txt").write_text("x\n", encoding="utf-8")
        code, payload = run("audit", "--repo", str(self.repo), "--base", self.head)
        self.assertEqual(code, 0, payload)
        item = next(item for item in payload["worktrees"] if Path(item["path"]).resolve() == self.path1.resolve())
        self.assertFalse(item["clean"])
        self.assertFalse(item["removable"])
        self.assertNotIn(str(self.path1.resolve()), payload["cleanup"])

    def test_unmerged_commit_is_not_removable(self) -> None:
        (self.path2 / "work.txt").write_text("done\n", encoding="utf-8")
        git(self.path2, "add", "work.txt")
        git(self.path2, "commit", "-qm", "slice work")
        code, payload = run("audit", "--repo", str(self.repo), "--base", self.head)
        self.assertEqual(code, 0, payload)
        item = next(item for item in payload["worktrees"] if Path(item["path"]).resolve() == self.path2.resolve())
        self.assertEqual(item["commits"], 1)
        self.assertFalse(item["merged"])
        self.assertFalse(item["removable"])

    def test_ignored_files_are_not_removable(self) -> None:
        exclude = self.repo / ".git" / "info" / "exclude"
        exclude.write_text("report.md\n", encoding="utf-8")
        (self.path1 / "report.md").write_text("evidence\n", encoding="utf-8")
        code, payload = run("audit", "--repo", str(self.repo), "--base", self.head)
        self.assertEqual(code, 0, payload)
        item = next(item for item in payload["worktrees"] if Path(item["path"]).resolve() == self.path1.resolve())
        self.assertTrue(item["ignored"])
        self.assertFalse(item["removable"])
        self.assertNotIn(str(self.path1.resolve()), payload["cleanup"])

    def test_non_slice_worktree_is_not_managed_or_removable(self) -> None:
        other = self.root / "review"
        git(self.repo, "worktree", "add", "-q", str(other), "-b", "feature-x", "HEAD")
        code, payload = run("audit", "--repo", str(self.repo), "--base", self.head)
        self.assertEqual(code, 0, payload)
        item = next(item for item in payload["worktrees"] if Path(item["path"]).resolve() == other.resolve())
        self.assertFalse(item["managed"])
        self.assertFalse(item["removable"])
        self.assertNotIn(str(other.resolve()), payload["cleanup"])

    def test_bad_base_is_refused(self) -> None:
        code, payload = run("audit", "--repo", str(self.repo), "--base", "deadbeef")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "bad-base")


class RemoveTest(WorktreeCase):
    def setUp(self) -> None:
        super().setUp()
        code, payload = run("create", "--repo", str(self.repo), "--slice", "r1", "--base", self.head)
        self.assertEqual(code, 0, payload)
        self.path = Path(payload["path"])

    def test_dirty_worktree_is_refused(self) -> None:
        (self.path / "scratch.txt").write_text("x\n", encoding="utf-8")
        code, payload = run("remove", "--repo", str(self.repo), "--path", str(self.path), "--verified")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "dirty-worktree")
        self.assertTrue(self.path.is_dir())

    def test_unverified_worktree_is_refused(self) -> None:
        code, payload = run("remove", "--repo", str(self.repo), "--path", str(self.path))
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "not-verified")
        self.assertTrue(self.path.is_dir())

    def test_ignored_files_are_refused_without_allow(self) -> None:
        exclude = self.repo / ".git" / "info" / "exclude"
        exclude.write_text("report.md\n", encoding="utf-8")
        (self.path / "report.md").write_text("evidence\n", encoding="utf-8")
        code, payload = run("remove", "--repo", str(self.repo), "--path", str(self.path), "--verified")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "ignored-files")
        self.assertTrue(self.path.is_dir())

    def test_ignored_files_can_be_removed_after_archive(self) -> None:
        exclude = self.repo / ".git" / "info" / "exclude"
        exclude.write_text("report.md\n", encoding="utf-8")
        (self.path / "report.md").write_text("evidence\n", encoding="utf-8")
        code, payload = run(
            "remove", "--repo", str(self.repo), "--path", str(self.path), "--verified", "--allow-ignored"
        )
        self.assertEqual(code, 0, payload)
        self.assertFalse(self.path.exists())

    def test_unmerged_branch_is_refused_when_deleting(self) -> None:
        (self.path / "work.txt").write_text("done\n", encoding="utf-8")
        git(self.path, "add", "work.txt")
        git(self.path, "commit", "-qm", "slice work")
        code, payload = run(
            "remove", "--repo", str(self.repo), "--path", str(self.path), "--verified", "--delete-branch"
        )
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "branch-not-merged")
        self.assertTrue(self.path.is_dir())
        self.assertNotEqual(git(self.repo, "branch", "--list", "mozi-r1"), "")

    def test_clean_verified_worktree_is_removed_without_force(self) -> None:
        code, payload = run("remove", "--repo", str(self.repo), "--path", str(self.path), "--verified")
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["verb"], "remove")
        self.assertFalse(self.path.exists())
        self.assertNotIn(str(self.path.resolve()), git(self.repo, "worktree", "list", "--porcelain"))
        self.assertNotEqual(git(self.repo, "branch", "--list", "mozi-r1"), "")
        self.assertFalse(payload["branch_deleted"])

    def test_verified_merge_allows_branch_deletion(self) -> None:
        """合成后分支已合入目标：`--delete-branch` 用安全删除，不用 `-D`。"""
        (self.path / "work.txt").write_text("done\n", encoding="utf-8")
        git(self.path, "add", "work.txt")
        git(self.path, "commit", "-qm", "slice work")
        git(self.repo, "merge", "--no-ff", "-m", "merge mozi-r1", "mozi-r1")
        code, payload = run(
            "remove", "--repo", str(self.repo), "--path", str(self.path), "--verified", "--delete-branch"
        )
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload["branch_deleted"])
        self.assertFalse(self.path.exists())
        self.assertEqual(git(self.repo, "branch", "--list", "mozi-r1"), "")

    def test_branch_not_named_after_slice_is_refused(self) -> None:
        """只删除本工具建立的分支：别人的 `feature-x` 不能被顺手删掉。"""
        other = self.root / "w2"
        git(self.repo, "worktree", "add", "-q", str(other), "-b", "feature-x", "HEAD")
        code, payload = run(
            "remove", "--repo", str(self.repo), "--path", str(other), "--verified", "--delete-branch"
        )
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "not-slice-branch")
        self.assertTrue(other.is_dir())
        self.assertNotEqual(git(self.repo, "branch", "--list", "feature-x"), "")

    def test_detached_commit_without_reachable_branch_is_refused(self) -> None:
        """游离 HEAD 又提交过：删目录会让提交只剩 reflog 可达，必须拒绝。"""
        git(self.path, "checkout", "-q", "--detach")
        (self.path / "lost.txt").write_text("work\n", encoding="utf-8")
        git(self.path, "add", "lost.txt")
        git(self.path, "commit", "-qm", "detached work")
        code, payload = run(
            "remove", "--repo", str(self.repo), "--path", str(self.path), "--verified", "--delete-branch"
        )
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "branch-not-merged")
        self.assertTrue(self.path.is_dir())
        self.assertNotEqual(git(self.path, "rev-parse", "HEAD"), self.head)

    def test_detached_head_keeps_its_branch(self) -> None:
        """游离 HEAD 的 worktree 没有可对账分支：只删目录，不猜分支。"""
        git(self.path, "checkout", "-q", "--detach")
        code, payload = run(
            "remove", "--repo", str(self.repo), "--path", str(self.path), "--verified", "--delete-branch"
        )
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload["branch"], "")
        self.assertFalse(payload["branch_deleted"])
        self.assertFalse(self.path.exists())
        self.assertNotEqual(git(self.repo, "branch", "--list", "mozi-r1"), "")

    def test_symlink_to_main_worktree_is_refused(self) -> None:
        link = self.root / "link-to-main"
        link.symlink_to(self.repo)
        code, payload = run("remove", "--repo", str(self.repo), "--path", str(link), "--verified")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "main-worktree")
        self.assertTrue(self.repo.is_dir())

    def test_worktree_of_another_repository_is_unknown(self) -> None:
        """跨仓库的 worktree 不归这里管：只认本仓库 `git worktree list` 登记过的路径。"""
        other = self.root / "other"
        other.mkdir()
        git(other, "init", "-q")
        (other / "x.txt").write_text("x\n", encoding="utf-8")
        git(other, "add", "x.txt")
        git(other, "commit", "-qm", "init")
        foreign = self.root / "other-wt"
        git(other, "worktree", "add", "-q", str(foreign), "-b", "o1", "HEAD")
        code, payload = run("remove", "--repo", str(self.repo), "--path", str(foreign), "--verified")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "unknown-worktree")
        self.assertTrue(foreign.is_dir())

    def test_main_worktree_is_refused(self) -> None:
        code, payload = run("remove", "--repo", str(self.repo), "--path", str(self.repo), "--verified")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "main-worktree")
        self.assertTrue(self.repo.is_dir())

    def test_unknown_path_is_refused(self) -> None:
        code, payload = run("remove", "--repo", str(self.repo), "--path", str(self.root / "ghost"), "--verified")
        self.assertEqual(code, 1)
        self.assertEqual(payload["reason"], "unknown-worktree")


if __name__ == "__main__":
    unittest.main()
