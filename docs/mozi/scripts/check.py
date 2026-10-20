#!/usr/bin/env python3
"""墨子知识层与技能面的唯一自检入口。

只依赖标准库。发布到目标项目后同样可运行，因此每一项都容忍目标侧的缺席：
没有 `manifest.json` 或没有技能源树时跳过对应检查，而不是报错。

检查项（可用位置参数只跑其中一项）：

  links     所有 Markdown 相对链接的目标存在
  skills    SKILL.md 的 frontmatter、行数与 playbook 行数预算
  manifest  manifest.json 列出的路径存在，且 docs/mozi 下的文件都已声明
  knowledge LESSONS.md 条目格式与容量、知识文件字符预算、禁止的悬空标识
  notes     Agent Note 的路径、状态、固定章节与取代标记

只读报告（不参与门禁）：

  --supersede-graph  列出全部取代边
  --supersede-audit  列出没有取代关系的活跃记录

退出码：0 全部通过，1 存在违规，2 用法错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

# 项目根 = 本文件上溯三层（docs/mozi/scripts/check.py）
DEFAULT_ROOT = Path(__file__).resolve().parents[3]

LIFECYCLES = ("proposed", "implemented", "rejected", "archived")
CLASSES = ("feature", "bug-fix", "simplification", "architecture", "process", "testing")

# 固定章节：生命周期 -> 必需章节
REQUIRED_SECTIONS = {
    "proposed": ("## 问题", "## 提案", "## 曾考虑的替代方案", "## 验收标准", "## 风险"),
    "implemented": ("## 问题", "## 决策", "## 曾考虑的替代方案", "## 后果"),
    "rejected": ("## 问题", "## 提案", "## 曾考虑的替代方案"),
    "archived": ("## 问题", "## 决策", "## 曾考虑的替代方案", "## 后果"),
}

# implemented/archived 不得出现的提案期标题
PROPOSAL_HEADINGS = ("## 提案", "## 计划", "## 迁移计划", "## 验收标准")

LESSON_SOURCES = ("用户纠正", "命令失败", "缺陷", "更优做法", "用户偏好")
LESSON_EXECUTORS = ("check", "test", "type", "doc", "无")
LESSON_MAX_ENTRIES = 15
LESSON_MAX_CHARS = 200

# 知识文件的字符预算（正文字符数，权威值只在这里）
CHAR_BUDGETS = {"SOUL.md": 900, "USER.md": 1600, "MEMORY.md": 1600}

SKILL_MAX_LINES = 150
PLAYBOOK_MAX_LINES = 40
DESCRIPTION_MAX_CHARS = 200

# 本仓库不存在的机制，正文一旦提到就是悬空契约
FORBIDDEN_LITERALS = (".mozi/", "decisions.tsv")

SKIP_DIRS = {".git", "node_modules", "__pycache__"}
CJK = re.compile(r"[\u4e00-\u9fff]")
LINK = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
NOTE_NAME = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-[a-z0-9][a-z0-9-]*\.md$")
STATUS_LINE = re.compile(r"^Status: (proposed|implemented|rejected)( — .+)?$")
ARCHIVED_LINE = re.compile(r"^Archived: (\d{4})-(\d{2})-(\d{2})$")


class Report:
    def __init__(self) -> None:
        self.failures: list[tuple[str, str]] = []
        self.notes: list[str] = []
        self.passes = 0

    def fail(self, check: str, message: str) -> None:
        self.failures.append((check, message))

    def note(self, message: str) -> None:
        self.notes.append(message)

    def ok(self, check: str, count: int) -> None:
        self.passes += count

    def emit(self) -> int:
        for message in self.notes:
            print(f"NOTE {message}")
        for check, message in self.failures:
            print(f"FAIL [{check}] {message}")
        if self.failures:
            print(f"check: {len(self.failures)} 项违规（通过 {self.passes} 项）")
            return 1
        print(f"check: 全部通过（{self.passes} 项）")
        return 0


def markdown_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*.md"):
        if SKIP_DIRS.intersection(path.parts):
            continue
        files.append(path)
    return sorted(files)


def is_placeholder(target: str) -> bool:
    """文档里的模板占位（`<相对链接>`、`2026-…-….md`）不是链接缺陷。"""
    return "<" in target or "…" in target


def relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def read_frontmatter(text: str) -> dict[str, str] | None:
    """解析 SKILL.md 的简单 frontmatter；块状标量折叠成单行。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    fields: dict[str, str] = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        if key and (line.startswith("  ") or line.startswith("\t")):
            fields[key] = (fields[key] + " " + line.strip()).strip()
        elif ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            fields[key] = value.strip().strip('"').strip("'")
    return None


def iter_markdown_lines(text: str):
    """产出 (行号, 行, 是否在代码块内)，避免把示例当作正文规则。"""
    in_code = False
    for line_no, line in enumerate(text.splitlines(), 1):
        if line.strip().startswith("```"):
            in_code = not in_code
            yield line_no, line, True
            continue
        yield line_no, line, in_code


def check_links(root: Path, report: Report) -> None:
    for path in markdown_files(root):
        text = path.read_text(encoding="utf-8")
        for line_no, line, in_code in iter_markdown_lines(text):
            if in_code:
                continue
            for match in LINK.finditer(line):
                target = match.group(2).strip()
                if not target or target.startswith(("http://", "https://", "#", "mailto:")):
                    continue
                if is_placeholder(target):
                    continue
                target = target.split("#", 1)[0]
                if not target:
                    continue
                if not (path.parent / target).exists():
                    report.fail("links", f"{relative(path, root)}:{line_no} -> {match.group(2)}")
                else:
                    report.ok("links", 0)


def check_skills(root: Path, report: Report) -> None:
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return  # 目标项目可能只发布知识层
    for entry in sorted(skills_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        skill_file = entry / "SKILL.md"
        if not skill_file.is_file():
            continue
        text = skill_file.read_text(encoding="utf-8")
        fields = read_frontmatter(text)
        if fields is None:
            report.fail("skills", f"{relative(skill_file, root)} 缺少 frontmatter")
        else:
            name = fields.get("name", "")
            if name != entry.name:
                report.fail("skills", f"{relative(skill_file, root)} 的 name={name!r} 与目录名不一致")
            description = fields.get("description", "").strip()
            if not description:
                report.fail("skills", f"{relative(skill_file, root)} 缺少 description")
            elif len(description) > DESCRIPTION_MAX_CHARS:
                report.fail(
                    "skills",
                    f"{relative(skill_file, root)} 的 description {len(description)} 字，超过 {DESCRIPTION_MAX_CHARS}",
                )
            flag = fields.get("disable-model-invocation")
            if flag is not None and flag not in ("true", "false"):
                report.fail("skills", f"{relative(skill_file, root)} 的 disable-model-invocation 必须是 true/false")
        lines = len(text.splitlines())
        if lines > SKILL_MAX_LINES:
            report.fail("skills", f"{relative(skill_file, root)} {lines} 行，超过 {SKILL_MAX_LINES}")
        report.ok("skills", 1)
        playbooks = entry / "playbooks"
        if not playbooks.is_dir():
            continue
        for book in sorted(playbooks.glob("*.md")):
            book_lines = len(book.read_text(encoding="utf-8").splitlines())
            if book_lines > PLAYBOOK_MAX_LINES:
                report.fail(
                    "skills",
                    f"{relative(book, root)} {book_lines} 行，超过 {PLAYBOOK_MAX_LINES}",
                )
            report.ok("skills", 1)


def is_note_record(path: Path) -> bool:
    return bool(NOTE_NAME.match(path.name)) and any(part in LIFECYCLES for part in path.parts)


def manifest_paths(root: Path, report: Report) -> list[str] | None:
    manifest = root / "manifest.json"
    if not manifest.is_file():
        return None  # 目标项目没有发布清单时跳过
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        report.fail("manifest", f"manifest.json 不是合法 JSON：{exc}")
        return None
    paths = data.get("files")
    if not isinstance(paths, list) or not all(isinstance(item, str) for item in paths):
        report.fail("manifest", 'manifest.json 缺少顶层 "files" 字符串数组')
        return None
    return paths


def check_manifest(root: Path, report: Report) -> None:
    paths = manifest_paths(root, report)
    if paths is None:
        return
    for item in paths:
        rel = Path(item)
        if rel.is_absolute() or ".." in rel.parts:
            report.fail("manifest", f"只接受仓库内相对路径：{item}")
            continue
        if not (root / rel).exists():
            report.fail("manifest", f"声明的路径不存在：{item}")
        else:
            report.ok("manifest", 1)
    knowledge_dir = root / "docs/mozi"
    if not knowledge_dir.is_dir():
        return
    declared = {Path(item).as_posix() for item in paths}
    for path in sorted(knowledge_dir.rglob("*.md")):
        if SKIP_DIRS.intersection(path.parts):
            continue
        if is_note_record(path.relative_to(root)):
            continue  # Agent Note 是目标项目自己的记录，不随发布覆盖
        rel = relative(path, root)
        if rel not in declared:
            report.fail("manifest", f"未声明的知识文件：{rel}")
        else:
            report.ok("manifest", 1)


def check_knowledge(root: Path, report: Report) -> None:
    notes_dir = root / "docs/mozi/agent-notes"
    for path in markdown_files(root):
        # Agent Note 是历史记录：它必须能点名被移除的机制，否则「为什么删」无法查。
        if path.is_relative_to(notes_dir):
            continue
        text = path.read_text(encoding="utf-8")
        for line_no, line, in_code in iter_markdown_lines(text):
            if in_code:
                continue
            for literal in FORBIDDEN_LITERALS:
                if literal in line:
                    report.fail(
                        "knowledge",
                        f"{relative(path, root)}:{line_no} 提到本仓库不存在的机制：{literal}",
                    )
    knowledge_dir = root / "docs/mozi"
    if not knowledge_dir.is_dir():
        return
    for filename, budget in CHAR_BUDGETS.items():
        path = knowledge_dir / filename
        if not path.is_file():
            continue
        size = len(path.read_text(encoding="utf-8"))
        if size > budget:
            report.fail("knowledge", f"docs/mozi/{filename} {size} 字符，超过预算 {budget}")
        else:
            report.ok("knowledge", 1)

    lessons = knowledge_dir / "LESSONS.md"
    if not lessons.is_file():
        return
    entries = 0
    unowned = 0
    for line_no, line, in_code in iter_markdown_lines(lessons.read_text(encoding="utf-8")):
        if in_code or not line.startswith("- ["):
            continue
        entries += 1
        if not re.match(r"^- \[\d{4}-\d{2}-\d{2}｜", line):
            report.fail("knowledge", f"docs/mozi/LESSONS.md:{line_no} 条目缺少 [YYYY-MM-DD｜来源]")
        elif not any(f"｜{source}]" in line for source in LESSON_SOURCES):
            report.fail("knowledge", f"docs/mozi/LESSONS.md:{line_no} 来源不在五值闭集内")
        executor = re.search(r"｜ 执行者: (" + "|".join(LESSON_EXECUTORS) + r")$", line)
        if not executor:
            report.fail(
                "knowledge",
                f"docs/mozi/LESSONS.md:{line_no} 条目缺少 `｜ 执行者: {'|'.join(LESSON_EXECUTORS)}`",
            )
        elif executor.group(1) == "无":
            unowned += 1
        if len(line) > LESSON_MAX_CHARS:
            report.fail(
                "knowledge",
                f"docs/mozi/LESSONS.md:{line_no} {len(line)} 字，超过单条 {LESSON_MAX_CHARS}",
            )
        report.ok("knowledge", 1)
    if entries > LESSON_MAX_ENTRIES:
        report.fail("knowledge", f"docs/mozi/LESSONS.md 活跃条目 {entries} 条，超过 {LESSON_MAX_ENTRIES}")
    if unowned:
        report.note(f"LESSONS.md 有 {unowned} 条教训没有执行者（执行者: 无），它们只靠文字生效")


def note_records(notes_dir: Path) -> list[tuple[Path, tuple[str, ...]]]:
    """列出 Agent Note 记录（跳过目录说明文件）。"""
    records: list[tuple[Path, tuple[str, ...]]] = []
    for path in sorted(notes_dir.rglob("*.md")):
        if path.name == "AGENTS.md":
            continue
        parts = path.relative_to(notes_dir).parts
        if len(parts) == 1:
            continue  # 目录说明（README.md）不是记录
        records.append((path, parts))
    return records


def marker_targets(line: str) -> list[str]:
    bare = line.strip().lstrip(">").strip().lstrip("-").strip().strip("*").strip()
    if not (bare.startswith("取代：") or bare.startswith("被取代：")):
        return []
    return [target.strip() for _, target in LINK.findall(line)]


def print_supersede_graph(root: Path) -> int:
    notes_dir = root / "docs/mozi/agent-notes"
    if not notes_dir.is_dir():
        return 0
    edges = 0
    for path, _ in note_records(notes_dir):
        for line in path.read_text(encoding="utf-8").splitlines():
            for target in marker_targets(line):
                resolved = (path.parent / target.split("#", 1)[0]).resolve()
                print(f"{relative(path, root)} -> {relative(resolved, root) if resolved.is_relative_to(root) else target}")
                edges += 1
    print(f"supersede-graph: {edges} 条取代边")
    return 0


def print_supersede_audit(root: Path) -> int:
    notes_dir = root / "docs/mozi/agent-notes"
    if not notes_dir.is_dir():
        return 0
    silent = 0
    for path, parts in note_records(notes_dir):
        if parts[0] == "archived":
            continue  # 冻结的归档记录不参与复审
        if not any(marker_targets(line) for line in path.read_text(encoding="utf-8").splitlines()):
            print(f"no-supersede: {relative(path, root)}")
            silent += 1
    print(f"supersede-audit: {silent} 条活跃记录没有取代关系（提醒，非门禁）")
    return 0


def check_notes(root: Path, report: Report) -> None:
    notes_dir = root / "docs/mozi/agent-notes"
    if not notes_dir.is_dir():
        return
    for path, parts in note_records(notes_dir):
        rel = relative(path, root)
        if len(parts) != 3:
            report.fail("notes", f"{rel} 路径必须是 {{lifecycle}}/{{class}}/{{date}}-{{slug}}.md")
            continue
        lifecycle, category, _ = parts
        if lifecycle not in LIFECYCLES:
            report.fail("notes", f"{rel} 生命周期 {lifecycle!r} 不在闭集内")
            continue
        if category not in CLASSES:
            report.fail("notes", f"{rel} 类别 {category!r} 不在闭集内")
        match = NOTE_NAME.match(path.name)
        if not match:
            report.fail("notes", f"{rel} 文件名不是 yyyy-mm-dd-slug.md")
            continue
        try:
            date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            report.fail("notes", f"{rel} 文件名日期不合法")
            continue
        check_note_body(path, rel, lifecycle, report)


def check_note_body(path: Path, rel: str, lifecycle: str, report: Report) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) < 3:
        report.fail("notes", f"{rel} 过短，缺少头部块")
        return
    title = lines[0]
    if not title.startswith("# Agent Note: ") or not CJK.search(title):
        report.fail("notes", f"{rel} 首行必须是含中文的 `# Agent Note: <标题>`")
    if lines[1].strip():
        report.fail("notes", f"{rel} 标题与 Status 行之间必须是空行")
    status = STATUS_LINE.match(lines[2].strip())
    if not status:
        report.fail("notes", f"{rel} 第 3 行必须是 `Status: proposed|implemented|rejected — 原因`")
        return
    value, reason = status.group(1), status.group(2)
    if lifecycle == "archived":
        if value != "implemented":
            report.fail("notes", f"{rel} 归档记录的状态必须是 implemented")
        if len(lines) < 4:
            report.fail("notes", f"{rel} 归档记录缺少 Archived 行")
        else:
            archived = ARCHIVED_LINE.match(lines[3].strip())
            if not archived:
                report.fail("notes", f"{rel} 归档记录第 4 行必须是 `Archived: YYYY-MM-DD`")
            else:
                try:
                    stamp = date(*(int(archived.group(i)) for i in (1, 2, 3)))
                except ValueError:
                    report.fail("notes", f"{rel} Archived 日期不合法")
                    stamp = None
                if stamp and stamp > date.today():
                    report.fail("notes", f"{rel} Archived 日期不得晚于今天")
    elif value != lifecycle:
        report.fail("notes", f"{rel} Status: {value} 与所在目录 {lifecycle} 不一致")
    if value == "rejected" and not (reason and CJK.search(reason)):
        report.fail("notes", f"{rel} rejected 记录必须带中文拒绝原因")

    headings = [line.strip() for line in lines if line.startswith("## ")]
    if not headings or headings[0] != "## 问题":
        report.fail("notes", f"{rel} 正文必须以 `## 问题` 开头")
    for section in REQUIRED_SECTIONS[lifecycle]:
        if section not in headings:
            report.fail("notes", f"{rel} 缺少固定章节 {section}")
    if lifecycle in ("implemented", "archived"):
        for heading in PROPOSAL_HEADINGS:
            if heading in headings:
                report.fail("notes", f"{rel} 不得包含提案期标题 {heading}")
    body = "\n".join(lines[3:])
    if not CJK.search(body):
        report.fail("notes", f"{rel} 正文必须使用中文")
    check_supersede_markers(path, lines, rel, report)
    report.ok("notes", 1)


def check_supersede_markers(path: Path, lines: list[str], rel: str, report: Report) -> None:
    for line_no, line in enumerate(lines, 1):
        if not marker_targets(line):
            continue
        links = LINK.findall(line)
        if len(links) != 1:
            report.fail("notes", f"{rel}:{line_no} 取代标记必须恰好包含一个相对链接")
            continue
        target = links[0][1].strip()
        if is_placeholder(target) or target.startswith(("http://", "https://")) or target.startswith("#"):
            report.fail("notes", f"{rel}:{line_no} 取代标记必须指向一份活跃 Agent Note 的相对链接")
        elif not (path.parent / target.split("#", 1)[0]).exists():
            report.fail("notes", f"{rel}:{line_no} 取代标记指向的记录不存在：{target}")
        if not CJK.search(line):
            report.fail("notes", f"{rel}:{line_no} 取代标记的范围说明必须含中文")


CHECKS = {
    "links": check_links,
    "skills": check_skills,
    "manifest": check_manifest,
    "knowledge": check_knowledge,
    "notes": check_notes,
}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="墨子知识层与技能面的唯一自检入口。",
        epilog="示例：python3 docs/mozi/scripts/check.py    （只跑一项：check.py notes）",
    )
    parser.add_argument(
        "only",
        nargs="?",
        choices=sorted(CHECKS),
        help="只运行指定检查；省略时全部运行",
    )
    parser.add_argument("--project-root", default=str(DEFAULT_ROOT), help="项目根目录（默认本文件上溯三层）")
    parser.add_argument("--supersede-graph", action="store_true", help="只读列出全部取代边")
    parser.add_argument("--supersede-audit", action="store_true", help="只读列出没有取代关系的活跃记录")
    args = parser.parse_args()

    root = Path(args.project_root).expanduser().resolve()
    if not root.is_dir():
        print(f"error: 项目根不存在：{root}", file=sys.stderr)
        return 2
    if args.supersede_graph or args.supersede_audit:
        if args.only not in (None, "notes"):
            print("error: 取代报告只能与 notes 检查一起用", file=sys.stderr)
            return 2
        return print_supersede_graph(root) if args.supersede_graph else print_supersede_audit(root)

    report = Report()
    for name, check in CHECKS.items():
        if args.only and args.only != name:
            continue
        check(root, report)
    return report.emit()


if __name__ == "__main__":
    raise SystemExit(main())
