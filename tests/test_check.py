"""check.py 的端到端测试：每个用例在临时目录里造一棵最小项目树，跑真实子进程。

自检器是知识层规则的执行者，所以它本身必须被钉住：正向用例证明合法树通过，
反向用例证明每条规则真的会失败（断言失败信息包含关键片段，避免「碰巧因别的原因
失败」）；范围用例证明它只判 `docs/mozi/`，不判目标项目自己的同名文件。
发布面（`manifest.json`、`skills/`）不在本文件的覆盖范围内：那些契约由
`tests/test_release_surface.py` 执行。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CHECK = Path(__file__).resolve().parents[1] / "docs/mozi/scripts/check.py"

KNOWLEDGE = {
    "SOUL.md": "# SOUL\n\n直接回应。\n",
    "USER.md": "# 用户偏好\n\n- **文档语言：** 中文\n",
    "MEMORY.md": "# MEMORY\n\n- **环境：** Python 3\n",
    "ARCHITECTURE.md": "# 架构\n",
    "LESSONS.md": "# LESSONS\n\n- [2026-10-20｜缺陷] **标题：** 现象 -> 做法 ｜ 执行者: check\n",
    "AGENTS.md": "# 代理初始化\n\n先读 [`SOUL.md`](SOUL.md)。\n",
}

NOTE_BODY = """# Agent Note: 建立自检闭环

Status: implemented

## 问题

规则没有执行者，写了也不会失败。

## 决策

把每条规则落到自检器上。

## 曾考虑的替代方案

**纯文档约定：** 落选，因为没有失败信号。

## 后果

多一个脚本要维护，换来规则可验证。
"""

NOTE_PATH = "docs/mozi/agent-notes/implemented/process/2026-10-20-check-closure.md"


def build(root: Path) -> None:
    """造一棵合法的最小知识层；发布面不在这里造，它归 test_release_surface.py。"""
    for name, text in KNOWLEDGE.items():
        write(root / "docs/mozi" / name, text)
    write(root / "docs/mozi/agent-notes/README.md", "# Agent Notes\n\n格式说明。\n")
    write(root / "docs/mozi/agent-notes/implemented/AGENTS.md", "# AGENTS.md\n\n已实施记录。\n")
    write(root / NOTE_PATH, NOTE_BODY)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run(root: Path, only: str | None = None) -> subprocess.CompletedProcess[str]:
    args = [sys.executable, str(CHECK), "--project-root", str(root)]
    if only:
        args.insert(2, only)
    return subprocess.run(args, capture_output=True, text=True, check=False)


class CheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        build(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def assert_fails(self, fragment: str, only: str | None = None) -> None:
        result = run(self.root, only)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(fragment, result.stdout)

    def test_valid_tree_passes(self) -> None:
        result = run(self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("全部通过", result.stdout)

    def test_broken_link_fails(self) -> None:
        write(self.root / "docs/mozi/AGENTS.md", "# 代理初始化\n\n先读 [`SOUL.md`](docs/mozi/SOUL.md)。\n")
        self.assert_fails("SOUL.md", only="links")

    def test_absolute_link_is_not_a_failure(self) -> None:
        write(self.root / "docs/mozi/AGENTS.md", "# 代理初始化\n\n见 <https://example.com>。\n")
        result = run(self.root, only="links")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_forbidden_literal_fails(self) -> None:
        write(self.root / "docs/mozi/LESSONS.md", "# LESSONS\n\n见 `decisions.tsv`。\n")
        self.assert_fails("decisions.tsv", only="knowledge")

    def test_lesson_source_outside_closed_set_fails(self) -> None:
        write(
            self.root / "docs/mozi/LESSONS.md",
            "# LESSONS\n\n- [2026-10-20｜道听途说] **标题：** 现象 -> 做法 ｜ 执行者: doc\n",
        )
        self.assert_fails("来源不在五值闭集", only="knowledge")

    def test_lesson_missing_executor_fails(self) -> None:
        write(self.root / "docs/mozi/LESSONS.md", "# LESSONS\n\n- [2026-10-20｜缺陷] **标题：** 现象 -> 做法\n")
        self.assert_fails("缺少 `｜ 执行者:", only="knowledge")

    def test_lesson_without_executor_is_reported(self) -> None:
        write(
            self.root / "docs/mozi/LESSONS.md",
            "# LESSONS\n\n- [2026-10-20｜缺陷] **标题：** 现象 -> 做法 ｜ 执行者: 无\n",
        )
        result = run(self.root, only="knowledge")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("没有执行者", result.stdout)

    def test_lesson_capacity_fails(self) -> None:
        lines = "".join(
            f"- [2026-10-20｜缺陷] **标题 {i}：** 现象 -> 做法 ｜ 执行者: doc\n" for i in range(16)
        )
        write(self.root / "docs/mozi/LESSONS.md", "# LESSONS\n\n" + lines)
        self.assert_fails("活跃条目 16 条", only="knowledge")

    def test_undeclared_knowledge_file_is_not_judged_here(self) -> None:
        """清单一致性是仓库侧的契约，目标项目里没有清单可判。"""
        write(self.root / "docs/mozi/EXTRA.md", "# 额外文件\n")
        result = run(self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_target_owned_manifest_and_skills_are_not_judged(self) -> None:
        """复现过的误报：目标项目自己的 manifest.json / skills/ / 根文档不归 mozi 判。"""
        write(self.root / "manifest.json", json.dumps({"name": "some-web-app", "version": "1.0.0"}))
        write(self.root / "skills/mine/SKILL.md", "---\nname: other\ndescription: 目标自己的技能。\n---\n\n# mine\n")
        write(self.root / "NOTES.md", "# 目标自己的文档\n\n见 [不存在](nope.md)。\n还有 `decisions.tsv`。\n")
        result = run(self.root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_release_surface_selectors_are_gone(self) -> None:
        """skills / manifest 不再是 check.py 的检查项：传进来是用法错误，不是静默跳过。"""
        for name in ("skills", "manifest"):
            with self.subTest(name=name):
                result = run(self.root, only=name)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_note_english_title_fails(self) -> None:
        write(self.root / NOTE_PATH, NOTE_BODY.replace("# Agent Note: 建立自检闭环", "# Agent Note: Check closure"))
        self.assert_fails("首行必须是含中文", only="notes")

    def test_note_wrong_lifecycle_status_fails(self) -> None:
        write(self.root / NOTE_PATH, NOTE_BODY.replace("Status: implemented", "Status: proposed"))
        self.assert_fails("与所在目录 implemented 不一致", only="notes")

    def test_note_missing_section_fails(self) -> None:
        write(self.root / NOTE_PATH, NOTE_BODY.replace("## 后果\n\n多一个脚本要维护，换来规则可验证。\n", ""))
        self.assert_fails("缺少固定章节 ## 后果", only="notes")

    def test_note_proposal_heading_in_implemented_fails(self) -> None:
        write(self.root / NOTE_PATH, NOTE_BODY + "\n## 验收标准\n\n自检全绿。\n")
        self.assert_fails("不得包含提案期标题", only="notes")

    def test_note_unknown_class_fails(self) -> None:
        target = "docs/mozi/agent-notes/implemented/refactor/2026-10-20-x.md"
        write(self.root / target, NOTE_BODY)
        self.assert_fails("类别 'refactor' 不在闭集内", only="notes")

    def test_note_bad_filename_fails(self) -> None:
        target = "docs/mozi/agent-notes/implemented/process/check-closure.md"
        write(self.root / target, NOTE_BODY)
        self.assert_fails("文件名不是 yyyy-mm-dd-slug.md", only="notes")

    def test_archived_future_date_fails(self) -> None:
        target = "docs/mozi/agent-notes/archived/process/2026-01-01-x.md"
        body = NOTE_BODY.replace("Status: implemented\n", "Status: implemented\nArchived: 2999-01-01\n")
        write(self.root / target, body)
        self.assert_fails("不得晚于今天", only="notes")

    def test_supersede_marker_needs_single_link(self) -> None:
        body = NOTE_BODY.replace(
            "## 问题",
            "> 取代：[旧记录](https://example.com) — 完全取代\n\n## 问题",
        )
        write(self.root / NOTE_PATH, body)
        self.assert_fails("相对链接", only="notes")

    def test_usage_error_on_missing_root(self) -> None:
        result = run(self.root / "ghost")
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
