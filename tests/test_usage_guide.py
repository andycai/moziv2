"""`USAGE.md` 与真实 CLI 的接口对齐。

使用指南最常见的坏法不是写错，而是**漏写**：加了 `--location` 却没人更新文档，读者按文档
操作就会撞墙。这里把「完整接口」变成可执行判据——四个入口脚本的每个子命令与每个选项都必须
在指南里出现；反过来，指南里出现的每个 `--选项` 也必须是真实存在的，避免文档自己发明开关。

还有第三类：指南声称「每个块都能单独复制执行」，但复用上一个块的 shell 变量时单独复制就会
失败。`test_every_command_block_defines_the_variables_it_uses` 把这条承诺变成结构检查。

只判字符串覆盖与形状，不判解释是否正确：语义与数字要靠 `tests/usage_drill.py` 与人复审。
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GUIDE = REPO / "docs" / "USAGE.md"
MOZI = REPO / "mozi.py"
CHECK = REPO / "docs/mozi/scripts/check.py"
GATE = REPO / "skills/mozi/mozi-mode/scripts/gate.py"
WORKTREE = REPO / "skills/mozi/mozi-mode/scripts/worktree.py"

OPTION = re.compile(r"--[a-z0-9][a-z0-9-]*")
MOZI_VERBS = ("doctor", "status", "link", "copy", "migrate", "unlink")
WORKTREE_VERBS = ("check", "create", "audit", "status", "remove")
# 会被读者整块复制执行的块：bash/sh/shell 语言标记与无语言围栏（GitHub 也按脚本读）。
# `text`/`json`/`yaml` 是输出与配置样例，不在此列。
COMMAND_LANGS = {"", "bash", "sh", "shell"}
# 读者环境里本来就有的变量，不需要文档自己赋值
AMBIENT = {"EDITOR", "HOME", "PATH", "PWD", "TMPDIR", "SHELL", "USER"}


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


def commentless(block: str) -> str:
    """去掉行内注释，但保留 `#!` 与字符串里的 `#` 之前的赋值判定足够用。

    只处理两种真实写法：整行注释与「空白 + #」开头的行尾注释。
    """
    kept: list[str] = []
    for line in block.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        marker = line.find("  #")
        if marker != -1:
            line = line[:marker]
        kept.append(line)
    return "\n".join(kept)


def fenced_blocks(text: str) -> list[tuple[str, str]]:
    """逐行扫围栏，返回 [(语言标记, 块内文本)]。

    正则在这里不可靠：非贪婪的 `` ```(?:bash)?\n`` 也会从**结束**围栏开始匹配，把两块之间
    的正文当成一个块。围栏是行级的，就按行解析。
    """
    blocks: list[tuple[str, str]] = []
    lang: str | None = None
    body: list[str] = []
    for line in text.splitlines():
        if line.startswith("```"):
            if lang is None:
                lang, body = line[3:].strip(), []
            else:
                blocks.append((lang, "\n".join(body)))
                lang = None
            continue
        if lang is not None:
            body.append(line)
    return blocks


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
        self.assertIn("](docs/USAGE.md)", readme, "README.md 没有链接到 USAGE.md：指南会变成孤儿")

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

    def test_skill_table_matches_manifest_profiles(self) -> None:
        """§6.1 技能表的 profile 列必须与 `manifest.json` 一致。

        只判「profile 名字出现在文档里」时，「技能加了、表格没跟上」不会红：`2026-10-25`
        把 `mozi-improve` 放进 unity、`d77f3db` 又把 `photocraft` 放进去，两次都是表格晚
        一步。这里把表格那一列当数据判，成员对不上就失败。
        """
        manifest = json.loads((REPO / "manifest.json").read_text(encoding="utf-8"))
        section = self.guide.split("### 6.1", 1)[-1].split("###", 1)[0]
        known = {path.parent.name for path in (REPO / "skills").glob("*/*/SKILL.md")}
        # 一行可以列多个技能（`pdf` / `docx` / …），每个都要判；只取行首那个时，
        # office 三个与「整行被删」都不会红——那正是这条护栏声称要拦的场景。
        documented: dict[str, set[str]] = {}
        for line in section.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) != 3 or not line.strip().startswith("|"):
                continue
            names = set(re.findall(r"`([^`]+)`", cells[0]))
            if not names:
                continue
            profiles = {
                name.strip("` ") for name in re.split(r"[、,]", cells[2]) if name.strip("` ")
            } - {"all"}
            if "全部" in profiles:
                profiles = set(manifest["profiles"]) - {"all"}
            for name in names:
                documented[name] = profiles
        self.assertGreater(len(documented), 6, f"只解析到 {len(documented)} 个技能：表格格式变了")
        # 表格里的每一项都判；缺行同样失败（manifest 里有、表里没有 = 文档漏写）
        for name in sorted(documented):
            if name not in known:
                continue
            expected = {
                profile for profile, members in manifest["profiles"].items() if name in members
            } - {"all"}
            with self.subTest(skill=name):
                self.assertEqual(
                    documented[name],
                    expected,
                    f"§6.1 技能表的 `{name}` 行写的 profile 与 manifest.json 不一致",
                )
        missing = sorted(known - set(documented))
        self.assertEqual(missing, [], f"§6.1 技能表里没有这些技能：{'、'.join(missing)}")

    def test_every_command_block_defines_the_variables_it_uses(self) -> None:
        """每个命令块都能单独复制执行：用了 `$M` 就必须在同块里赋值。

        场景块被设计成“按需复制”，可是复用上一个块的变量时，单独复制就会得到
        `python3 $M ...` → 找不到文件 → 退出码 2。这类缺陷只能靠结构检查拦住。

        赋值必须是一条独立的赋值语句：`NAME=…` 出现在行首、或 `;`/`&&`/`||`/`(` 之后，
        可带 `export`。藏在注释里的 `M=` 先被剥掉再判，否则注释一行就能把检查骗过去。
        变量名不区分大小写——`$m` 与 `$M` 一样会让单独复制失败。
        """
        blocks = [body for lang, body in fenced_blocks(self.guide) if lang in COMMAND_LANGS]
        self.assertGreater(len(blocks), 10, f"只抓到 {len(blocks)} 个命令块：围栏解析与文档脱节了")
        for index, block in enumerate(blocks, 1):
            code = commentless(block)
            assignments = {
                match.group(1)
                for match in re.finditer(
                    r"(?:^|[;&|]\s*|\bexport\s+)([A-Za-z_][A-Za-z0-9_]*)=", code, re.M
                )
            }
            for name in re.findall(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)", code):
                if name in AMBIENT or name in assignments:
                    continue
                with self.subTest(block=index, variable=name):
                    self.fail(f"第 {index} 个命令块用了 ${name} 但没在块内赋值：单独复制会失败")

    def test_every_fence_declares_a_language(self) -> None:
        """围栏必须写语言：不写就既不知道能不能复制执行，也不知道该不该高亮。"""
        bare = [body.splitlines()[0][:40] for lang, body in fenced_blocks(self.guide) if not lang]
        self.assertEqual(bare, [], f"有 {len(bare)} 个围栏没写语言，例如：{bare[:2]}")

    def test_prefix_table_names_the_command_behind_every_prefix(self) -> None:
        """§10 前缀表的每一行都必须指明产生它的命令。

        前缀表是读者排障时的第一站：看到 `stale:` 要知道去找 `copy`，看到 `manual:` 要知道
        归 `migrate`。行还在、命令列丢了，表就只是一堆符号。
        """
        section = self.guide.split("## 10 速查表", 1)
        self.assertEqual(len(section), 2, "缺少「## 10 速查表」一节")
        table = section[1].split("`status` 状态", 1)[0]
        rows = [
            line for line in table.splitlines()
            if line.startswith("| `") and not line.startswith("| ---")
        ]
        self.assertGreater(len(rows), 8, f"前缀表只解析出 {len(rows)} 行：格式变了")
        for line in rows:
            with self.subTest(row=line[:24]):
                self.assertRegex(
                    line,
                    r"^\| [^|]+\|\s*(?:`?(?:link|unlink|copy|migrate|status|doctor|全部写命令|全部)`?"
                    r"\s*/\s*)*`?(?:link|unlink|copy|migrate|status|doctor|全部写命令|全部)`?\s*\|",
                    f"前缀表这一行没指明产生它的命令：{line[:60]}",
                )
        for prefix in ("seed", "preserve", "mkdir", "manual"):
            with self.subTest(prefix=prefix):
                self.assertIn(f"`{prefix}:`", table, f"前缀表缺少 migrate 的 {prefix}: 行")

    def test_documented_examples_are_rerun_by_a_gated_drill(self) -> None:
        """文档里的示例必须由一条**门禁里会跑**的命令复验，而不是靠人记得跑。

        一份写了数字的示例，只靠「作者当时跑过」就等于没有执行者：下一个改 `copy`
        计数的人不会去读 700 行文档。这里钉住两件事——装置存在，且 CI 调用它。
        """
        drill = REPO / "tests/usage_drill.py"
        self.assertTrue(drill.is_file(), "缺少 tests/usage_drill.py：示例没有复跑装置")
        workflow = (REPO / ".github/workflows/check.yml").read_text(encoding="utf-8")
        # 先剥注释：把 step 注释掉、只把文件名留在 `# run:` 里，是最省事的绕过方式。
        active = "\n".join(
            line for line in workflow.splitlines() if not line.lstrip().startswith("#")
        )
        self.assertIn(
            "usage_drill.py",
            active,
            "CI 没有（有效地）运行 tests/usage_drill.py：把 step 注释掉等于没跑",
        )

    def test_exit_codes_and_verdicts_are_documented(self) -> None:
        for token in ("退出码", "same", "missing", "differs", "foreign", "broken"):
            with self.subTest(token=token):
                self.assertIn(token, self.guide)


if __name__ == "__main__":
    unittest.main()
