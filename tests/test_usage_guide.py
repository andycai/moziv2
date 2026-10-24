"""`USAGE.md` 与真实 CLI 的接口对齐。

使用指南最常见的坏法不是写错，而是**漏写**：加了 `--location` 却没人更新文档，读者按文档
操作就会撞墙。这里把「完整接口」变成可执行判据——四个入口脚本的每个子命令与每个选项都必须
在指南里出现；反过来，指南里出现的每个 `--选项` 也必须是真实存在的，避免文档自己发明开关。

只判字符串覆盖，不判解释是否正确：语义要靠人复审，格式靠这道闸门。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GUIDE = REPO / "USAGE.md"
MOZI = REPO / "mozi.py"
CHECK = REPO / "docs/mozi/scripts/check.py"
GATE = REPO / "skills/mozi/mozi-mode/scripts/gate.py"
WORKTREE = REPO / "skills/mozi/mozi-mode/scripts/worktree.py"

OPTION = re.compile(r"--[a-z0-9][a-z0-9-]*")
MOZI_VERBS = ("doctor", "status", "link", "copy", "migrate", "unlink")
WORKTREE_VERBS = ("check", "create", "status", "remove")
BASH_BLOCK = re.compile(r"```bash\n(.*?)```", re.S)
# 读者环境里本来就有的变量，不需要文档自己赋值
AMBIENT = {"EDITOR", "HOME", "PATH", "PWD", "TMPDIR"}


def run_help(*args: str) -> str:
    result = subprocess.run(
        [sys.executable, str(args[0]), *args[1:], "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise AssertionError(f"{' '.join(args)} --help 失败：{result.stderr.strip()}")
    return result.stdout + result.stderr


def documented_options() -> set[str]:
    return set(OPTION.findall(GUIDE.read_text(encoding="utf-8")))


def real_options() -> set[str]:
    helps = [run_help(str(MOZI))]
    helps += [run_help(str(MOZI), verb) for verb in MOZI_VERBS]
    helps += [run_help(str(CHECK)), run_help(str(GATE), "check")]
    helps += [run_help(str(WORKTREE), verb) for verb in WORKTREE_VERBS]
    found: set[str] = set()
    for text in helps:
        found.update(OPTION.findall(text))
    return found


class UsageGuideTest(unittest.TestCase):
    def setUp(self) -> None:
        self.guide = GUIDE.read_text(encoding="utf-8")

    def test_guide_exists_and_is_linked_from_readme(self) -> None:
        self.assertTrue(GUIDE.is_file(), "缺少 USAGE.md")
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        self.assertIn("](USAGE.md)", readme, "README.md 没有链接到 USAGE.md：指南会变成孤儿")

    def test_every_cli_option_is_documented(self) -> None:
        missing = sorted(real_options() - documented_options())
        self.assertEqual(missing, [], f"CLI 有这些选项没写进 USAGE.md：{'、'.join(missing)}")

    def test_guide_invents_no_option(self) -> None:
        invented = sorted(documented_options() - real_options())
        self.assertEqual(invented, [], f"USAGE.md 提到这些不存在的选项：{'、'.join(invented)}")

    def test_every_verb_is_documented(self) -> None:
        for verb in MOZI_VERBS:
            with self.subTest(verb=verb):
                self.assertIn(f"mozi.py {verb}", self.guide)
        for verb in WORKTREE_VERBS:
            with self.subTest(verb=verb):
                self.assertIn(f"worktree.py {verb}", self.guide)

    def test_every_profile_and_playbook_is_documented(self) -> None:
        manifest = json.loads((REPO / "manifest.json").read_text(encoding="utf-8"))
        for name in sorted(manifest["profiles"]):
            with self.subTest(profile=name):
                self.assertIn(name, self.guide)
        playbooks = REPO / "skills/mozi/mozi-mode/playbooks"
        for book in sorted(playbooks.glob("*.md")):
            with self.subTest(playbook=book.stem):
                self.assertIn(f"`{book.stem}`", self.guide)

    def test_every_bash_block_defines_the_variables_it_uses(self) -> None:
        """每个 bash 块都能单独复制执行：用了 `$M` 就必须在同块里赋值。

        场景块被设计成“按需复制”，可是复用上一个块的变量时，单独复制就会得到
        `python3 $M ...` → 找不到文件 → 退出码 2。这类缺陷只能靠结构检查拦住。
        """
        for index, block in enumerate(BASH_BLOCK.findall(self.guide), 1):
            for name in re.findall(r"\$([A-Z][A-Z0-9]*)\b", block):
                if name in AMBIENT:
                    continue
                with self.subTest(block=index, variable=name):
                    self.assertRegex(
                        block,
                        rf"(?m)^\s*{name}=",
                        f"第 {index} 个 bash 块用了 ${name} 但没在块内赋值：单独复制会失败",
                    )

    def test_exit_codes_and_verdicts_are_documented(self) -> None:
        for token in ("退出码", "same", "missing", "differs", "foreign", "broken"):
            with self.subTest(token=token):
                self.assertIn(token, self.guide)


if __name__ == "__main__":
    unittest.main()
