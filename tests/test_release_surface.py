"""发布面测试：只在墨子仓库里有意义的那部分契约。

`docs/mozi/scripts/check.py` 随知识层发布到目标项目，所以它只判 `docs/mozi/` 这棵树。
其余契约在本仓库才有对象，由这里执行：

- `manifest.json` 与实际文件双向一致：声明的路径存在、不逃逸仓库、`docs/mozi/` 下的
  文件都已声明（Agent Note 是目标项目自己的记录，不参与发布，因此不要求声明）；
- `skills/` 源树的 frontmatter 与行数预算：目标项目拿到的是符号链接，格式在这里钉住；
- 仓库根文档与技能树里 Markdown 的相对链接：这些文件不随知识层发布，`check.py` 已不判。

最后一条用例直接对真实仓库运行：清单漂移、技能越界或根文档断链都会让
`python3 -m unittest discover -s tests` 失败。
"""

from __future__ import annotations

import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "docs/mozi/scripts/check.py"

# 阈值只写在这里，文档只说明查什么
SKILL_MAX_LINES = 150
PLAYBOOK_MAX_LINES = 40
DESCRIPTION_MAX_CHARS = 200

KNOWLEDGE_DIR = "docs/mozi"
LIFECYCLES = ("proposed", "implemented", "rejected", "archived")
NOTE_NAME = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-[a-z0-9][a-z0-9-]*\.md$")
SKIP_DIRS = {".git", "node_modules", "__pycache__"}

SKILL_OK = "---\nname: demo\ndescription: 示例技能。\n---\n\n# demo\n"


def load_check() -> Any:
    spec = importlib.util.spec_from_file_location("mozi_check", CHECK)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法导入 {CHECK}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_cli = load_check()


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


def is_note_record(path: Path) -> bool:
    return bool(NOTE_NAME.match(path.name)) and any(part in LIFECYCLES for part in path.parts)


def manifest_problems(root: Path) -> list[str]:
    """manifest.json 与实际文件的双向一致性；没有清单时无可判对象。"""
    manifest = root / "manifest.json"
    if not manifest.is_file():
        return []
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"manifest.json 不是合法 JSON：{exc}"]
    paths = data.get("files")
    if not isinstance(paths, list) or not all(isinstance(item, str) for item in paths):
        return ['manifest.json 缺少顶层 "files" 字符串数组']

    problems: list[str] = []
    for item in paths:
        rel = Path(item)
        if rel.is_absolute() or ".." in rel.parts:
            problems.append(f"只接受仓库内相对路径：{item}")
        elif not (root / rel).exists():
            problems.append(f"声明的路径不存在：{item}")

    knowledge_dir = root / KNOWLEDGE_DIR
    if not knowledge_dir.is_dir():
        return problems
    declared = {Path(item).as_posix() for item in paths}
    for path in sorted(knowledge_dir.rglob("*.md")):
        if SKIP_DIRS.intersection(path.parts):
            continue
        if is_note_record(path.relative_to(root)):
            continue  # Agent Note 是目标项目自己的记录，不随发布覆盖
        rel = relative(path, root)
        if rel not in declared:
            problems.append(f"未声明的知识文件：{rel}")
    return problems


def skill_problems(root: Path) -> list[str]:
    """skills/ 源树的 frontmatter 与行数预算；没有源树时无可判对象。"""
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return []
    problems: list[str] = []
    for entry in sorted(skills_dir.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        skill_file = entry / "SKILL.md"
        if not skill_file.is_file():
            continue
        rel = relative(skill_file, root)
        text = skill_file.read_text(encoding="utf-8")
        fields = read_frontmatter(text)
        if fields is None:
            problems.append(f"{rel} 缺少 frontmatter")
        else:
            name = fields.get("name", "")
            if name != entry.name:
                problems.append(f"{rel} 的 name={name!r} 与目录名不一致")
            description = fields.get("description", "").strip()
            if not description:
                problems.append(f"{rel} 缺少 description")
            elif len(description) > DESCRIPTION_MAX_CHARS:
                problems.append(f"{rel} 的 description {len(description)} 字，超过 {DESCRIPTION_MAX_CHARS}")
            flag = fields.get("disable-model-invocation")
            if flag is not None and flag not in ("true", "false"):
                problems.append(f"{rel} 的 disable-model-invocation 必须是 true/false")
        lines = len(text.splitlines())
        if lines > SKILL_MAX_LINES:
            problems.append(f"{rel} {lines} 行，超过 {SKILL_MAX_LINES}")
        playbooks = entry / "playbooks"
        if not playbooks.is_dir():
            continue
        for book in sorted(playbooks.glob("*.md")):
            book_lines = len(book.read_text(encoding="utf-8").splitlines())
            if book_lines > PLAYBOOK_MAX_LINES:
                problems.append(f"{relative(book, root)} {book_lines} 行，超过 {PLAYBOOK_MAX_LINES}")
    return problems


def unpublished_markdown(root: Path) -> list[Path]:
    """不在知识层里、也不随发布出去的 Markdown：仓库根文档与技能树。"""
    files = [path for path in sorted(root.glob("*.md"))]
    skills_dir = root / "skills"
    if skills_dir.is_dir():
        files += [path for path in sorted(skills_dir.rglob("*.md")) if not SKIP_DIRS.intersection(path.parts)]
    return files


def release_surface_problems(root: Path) -> list[str]:
    links = check_cli.link_failures(unpublished_markdown(root), root)
    return manifest_problems(root) + skill_problems(root) + [f"断链 {item}" for item in links]


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build(root: Path) -> None:
    """造一棵最小的合法发布树。"""
    write(root / "docs/mozi/SOUL.md", "# SOUL\n\n直接回应。\n")
    write(root / "skills/demo/SKILL.md", SKILL_OK)
    write(root / "README.md", "# 演示\n\n见 [`SOUL.md`](docs/mozi/SOUL.md)。\n")
    write(root / "manifest.json", json.dumps({"files": ["docs/mozi/SOUL.md", "skills/demo"]}, ensure_ascii=False))


class ReleaseSurfaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        build(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def assert_reports(self, fragment: str) -> None:
        problems = release_surface_problems(self.root)
        self.assertTrue(problems, "期望至少一条违规，实际没有")
        self.assertIn(fragment, "\n".join(problems))

    def test_valid_tree_has_no_problems(self) -> None:
        self.assertEqual(release_surface_problems(self.root), [])

    def test_undeclared_knowledge_file_fails(self) -> None:
        write(self.root / "docs/mozi/EXTRA.md", "# 额外文件\n")
        self.assert_reports("未声明的知识文件")

    def test_declared_path_missing_fails(self) -> None:
        write(self.root / "manifest.json", json.dumps({"files": ["docs/mozi/ghost.md"]}))
        self.assert_reports("声明的路径不存在")

    def test_escaping_path_fails(self) -> None:
        write(self.root / "manifest.json", json.dumps({"files": ["../outside.md"]}))
        self.assert_reports("只接受仓库内相对路径")

    def test_note_record_need_not_be_declared(self) -> None:
        write(
            self.root / "docs/mozi/agent-notes/implemented/process/2026-10-20-x.md",
            "# Agent Note: 示例\n\nStatus: implemented\n",
        )
        self.assertEqual(release_surface_problems(self.root), [])

    def test_skill_name_mismatch_fails(self) -> None:
        write(self.root / "skills/demo/SKILL.md", "---\nname: other\ndescription: 示例技能。\n---\n\n# demo\n")
        self.assert_reports("与目录名不一致")

    def test_skill_missing_frontmatter_fails(self) -> None:
        write(self.root / "skills/demo/SKILL.md", "# demo\n")
        self.assert_reports("缺少 frontmatter")

    def test_skill_description_budget_fails(self) -> None:
        write(self.root / "skills/demo/SKILL.md", f"---\nname: demo\ndescription: {'字' * 201}\n---\n\n# demo\n")
        self.assert_reports("超过 200")

    def test_playbook_line_budget_fails(self) -> None:
        write(self.root / "skills/demo/playbooks/long.md", "\n".join(f"第 {i} 行" for i in range(41)) + "\n")
        self.assert_reports("超过 40")

    def test_broken_link_outside_knowledge_fails(self) -> None:
        write(self.root / "README.md", "# 演示\n\n见 [不存在](nope.md)。\n")
        self.assert_reports("断链 README.md")

    def test_this_repository_passes(self) -> None:
        """真实仓库的发布面必须干净：清单漂移与技能越界在这里失败。"""
        self.assertEqual(release_surface_problems(REPO), [])


if __name__ == "__main__":
    unittest.main()
