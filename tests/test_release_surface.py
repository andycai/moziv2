"""仓库侧契约：只有墨子 checkout 本身才有对象的那部分。

`docs/mozi/scripts/check.py` 随知识层发布到目标项目，所以它只判 `docs/mozi/` 这棵树；
`mozi.py` 不属于发布面，因此下面两条留在这里：

- `skills/` 源树的 frontmatter 与行数预算：目标项目拿到的是符号链接，格式在这里钉住；
  预算数值本身写在随技能发布的 `authoring-a-skill.md` 里，这里只核对它与常量一致。
- 仓库根文档与技能树里 Markdown 的相对链接：这些文件不随知识层发布，`check.py` 已不判。

`manifest.json` 与实际文件的双向一致由 `mozi.py status` 执行（清单漂移就是在报漂移），
测试在 `tests/test_mozi.py`。最后一条用例直接对真实仓库运行。
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import subprocess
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
# 技能根目录的按需规程（PARALLEL.md 这类）：不进 playbooks/、不占触发表，但不能因此免检
ROOT_DOC_MAX_LINES = 200

SKIP_DIRS = {".git", "node_modules", "__pycache__"}

# 预算数值的发布位置：技能随 link 发布，目标项目看不到仓库侧测试，
# 「见常量」在那里等于没给数值。数值写进这份文档，由下面的检查核对它与常量一致。
BUDGET_DOC = "skills/mozi/mozi-mode/playbooks/authoring-a-skill.md"

# vendored 分类：上游仓库技能的原样副本，不改写上游内容，因此不适用本仓库的
# 行数与 description 预算、发布泄漏检查；frontmatter 名一致与相对链接完整性仍然全树检查
VENDORED_CATEGORIES = {"unity", "office"}

# 触发表里的 playbook 链接，与 SKILL.md 的相对路径一致
PLAYBOOK_LINK = re.compile(r"\]\(\./playbooks/([a-z0-9-]+\.md)\)")

# 复用共享工作流的跨技能引用，如 ../mozi-mode/playbooks/bug-fix.md（同分类 sibling）
CROSS_SKILL_PLAYBOOK = re.compile(r"\]\(\.\./([a-z0-9-]+)/playbooks/([a-z0-9-]+\.md)\)")

SKILL_OK = "---\nname: demo\ndescription: 示例技能，按需使用子 agent。\n---\n\n# demo\n"

# 并行规程的最小合同：两道准入、派发判定字段、四类降级、串行集成
PARALLEL_OK = (
    "# 并行\n\n## 两道准入\n\n第一道：能否委托。第二道：能否并行写。\n"
    "判定写进 `派发决定` 与 `不派发原因`；集成用 `merge --no-ff`。\n\n"
    "| Git，可建立可靠基线 | 并行 |\n| 无 HEAD、脏改动 | 修改串行 |\n"
    "| SVN 或无 VCS | 当前未适配该项目的隔离工作副本机制，串行 |\n| 只读调查 | 可并行 |\n\n"
    "```text\nGOAL：结果。\nSCOPE：路径。\nCONTEXT：基线。\nACCEPTANCE：判据。\n"
    "VERIFY：命令。\nFORBIDDEN：禁令。\nREPORT：回报。\n```\n\n"
    "未就绪 -> 待验收 -> 已验收；执行态信息一律不落盘。\n"
)

# playbook 的最小契约：适用于 / 不适用 / 完成判据 / 证据
PLAYBOOK_OK = (
    "# 演示\n\n适用于：演示路由。\n\n"
    "不适用：无 → 其他 playbook。\n完成判据：演示可判定。\n证据：命令输出。\n"
)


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


def skill_problems(root: Path) -> list[str]:
    """skills/ 源树的 frontmatter 与行数预算；vendored 分类豁免预算，只查入口形态。"""
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return []
    problems: list[str] = []
    for category in sorted(skills_dir.iterdir()):
        if not category.is_dir() or category.name.startswith("."):
            continue
        vendored = category.name in VENDORED_CATEGORIES
        for entry in sorted(category.iterdir()):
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
                elif not vendored and len(description) > DESCRIPTION_MAX_CHARS:
                    problems.append(f"{rel} 的 description {len(description)} 字，超过 {DESCRIPTION_MAX_CHARS}")
                flag = fields.get("disable-model-invocation")
                if flag is not None and flag not in ("true", "false"):
                    problems.append(f"{rel} 的 disable-model-invocation 必须是 true/false")
            if vendored:
                continue  # vendored 副本不改写上游内容：行数预算只查自研分类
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


def root_doc_problems(root: Path) -> list[str]:
    """技能根目录的按需规程也要受行数预算约束。

    `playbooks/` 有 40 行预算，是因为它是路由入口；根目录的长规程不占触发表，于是很容易
    变成「想写多长写多长」的免检通道。给它一个更宽但有限的预算，超出先删再拆。
    """
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return []
    problems: list[str] = []
    for category in sorted(skills_dir.iterdir()):
        if not category.is_dir() or category.name.startswith("."):
            continue
        if category.name in VENDORED_CATEGORIES:
            continue
        for entry in sorted(category.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            for doc in sorted(entry.glob("*.md")):
                if doc.name == "SKILL.md":
                    continue  # 入口单独按 SKILL_MAX_LINES 判
                lines = len(doc.read_text(encoding="utf-8").splitlines())
                if lines > ROOT_DOC_MAX_LINES:
                    problems.append(f"{relative(doc, root)} {lines} 行，超过 {ROOT_DOC_MAX_LINES}")
    return problems


def record_link_problems(root: Path) -> list[str]:
    """发布出去的文档不得链接到 Agent Note 记录。

    记录归目标项目所有，不随发布到达；在源仓库里链接得通，到了目标项目就是断链。
    `check.py` 不能判这条：它跑在目标项目里，那里的记录是目标自己的，链接本来就该通。
    """
    knowledge = root / "docs/mozi"
    if not knowledge.is_dir():
        return []
    problems: list[str] = []
    for path in sorted(knowledge.rglob("*.md")):
        if is_note_record(path):
            continue  # 记录本身，归目标项目所有
        text = path.read_text(encoding="utf-8")
        for line_no, line, in_code in check_cli.iter_markdown_lines(text):
            if in_code:
                continue
            for match in check_cli.LINK.finditer(line):
                target = match.group(2).strip().split("#", 1)[0]
                if not target or target.startswith(("http://", "https://", "mailto:")):
                    continue
                if is_note_record(path.parent / target):
                    problems.append(f"{relative(path, root)}:{line_no} 链接到 Agent Note 记录：{match.group(2)}")
    return problems


def is_note_record(path: Path) -> bool:
    # 记录挂在生命周期目录下，但分类子目录还可再深一层（implemented/process/...）
    return bool(check_cli.NOTE_NAME.match(path.name)) and any(part in check_cli.LIFECYCLES for part in path.parts)


def unpublished_markdown(root: Path) -> list[Path]:
    """不在知识层里、也不随发布出去的 Markdown：仓库根文档与技能树。"""
    files = [path for path in sorted(root.glob("*.md"))]
    skills_dir = root / "skills"
    if skills_dir.is_dir():
        files += [path for path in sorted(skills_dir.rglob("*.md")) if not SKIP_DIRS.intersection(path.parts)]
    return files


def playbook_index_problems(root: Path) -> list[str]:
    """SKILL.md 里的 playbook 入口与磁盘文件双向一致（逐个技能目录判定）。

    链接可解析只管一个方向：写了不存在的文件。反方向的孤儿更坏——文件在、入口没了，
    写了却永远不会被读到。这与清单漏声明是同一个形状。
    """
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return []
    problems: list[str] = []
    for skill in sorted(skills_dir.glob("*/*/SKILL.md")):
        indexed = set(PLAYBOOK_LINK.findall(skill.read_text(encoding="utf-8")))
        playbooks = skill.parent / "playbooks"
        on_disk = {path.name for path in playbooks.glob("*.md")} if playbooks.is_dir() else set()
        problems += [f"{relative(skill, root)} 链接到不存在的 playbook：{name}" for name in sorted(indexed - on_disk)]
        problems += [f"playbook 在 SKILL.md 里没有入口：{relative(playbooks / name, root)}" for name in sorted(on_disk - indexed)]
    return problems


def cross_skill_playbook_problems(root: Path) -> list[str]:
    """技能树内跨技能的 playbook 引用必须指向本仓库真实存在的目标文件。

    模式技能（unity-mode、skynet-mode）用 `../<skill>/playbooks/<name>.md` 复用
    mozi-mode 的工作流；目标技能改名或 playbook 删除时，引用方会静默变成死链，
    这里钉住。发布到目标项目后由 sibling 符号链接解析，前提是两个技能一起 link。
    """
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return []
    problems: list[str] = []
    for path in sorted(skills_dir.rglob("*.md")):
        if SKIP_DIRS.intersection(path.parts):
            continue
        text = path.read_text(encoding="utf-8")
        category = path.relative_to(skills_dir).parts[0]
        for line_no, line, in_code in check_cli.iter_markdown_lines(text):
            if in_code:
                continue
            for skill, name in CROSS_SKILL_PLAYBOOK.findall(line):
                if not (skills_dir / category / skill / "playbooks" / name).is_file():
                    problems.append(
                        f"{relative(path, root)}:{line_no} 跨技能 playbook 引用不存在："
                        f"{category}/{skill}/playbooks/{name}"
                    )
    return problems


def budget_statement_problems(root: Path) -> list[str]:
    """预算数值必须写在随技能发布的文档里，且与这里顶部的常量一致。

    技能随 `link` 发布到目标项目，那里没有 `tests/`；文档只写「见常量」等于没给数值。
    数值写进文档后，常量改了而文档没跟上就是静默失真，所以这里让不一致直接失败——
    漂移必须响，而不是靠「别处只许引用」把数值藏在本仓库里。
    """
    doc = root / BUDGET_DOC
    if not doc.is_file():
        return []
    text = doc.read_text(encoding="utf-8")
    expected = (
        (f"{SKILL_MAX_LINES} 行", "SKILL_MAX_LINES"),
        (f"{PLAYBOOK_MAX_LINES} 行", "PLAYBOOK_MAX_LINES"),
        (f"{DESCRIPTION_MAX_CHARS} 字", "DESCRIPTION_MAX_CHARS"),
        (f"{ROOT_DOC_MAX_LINES} 行", "ROOT_DOC_MAX_LINES"),
    )
    return [
        f"{BUDGET_DOC} 缺「{literal}」或与常量 {constant} 不一致：技能随 link 发布，目标项目看不到仓库侧测试"
        for literal, constant in expected
        if literal not in text
    ]


# 只在墨子仓库成立、不随技能发布的路径：写进技能文档，目标项目的 agent 照着跑就会报错
REPO_ONLY_IN_SKILLS = ("tests/", "mozi.py", "manifest.json")


def publish_leak_problems(root: Path) -> list[str]:
    """技能随 link 发布到目标项目：文档里不得出现只在本仓库成立的东西。

    `tests/`、`mozi.py`、`manifest.json` 都不随技能走，指向它们等于给目标项目一条跑不动的
    指令。要提上游的命令就写进根 `AGENTS.md`（seeded，进目标时会被剪掉）。
    """
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return []
    problems: list[str] = []
    for path in sorted(skills_dir.rglob("*.md")):
        if SKIP_DIRS.intersection(path.parts):
            continue
        if path.relative_to(skills_dir).parts[0] in VENDORED_CATEGORIES:
            continue  # vendored 副本里的这些字面量指上游项目自己的路径，不是泄漏
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for literal in REPO_ONLY_IN_SKILLS:
                if literal in line:
                    problems.append(
                        f"{relative(path, root)}:{line_no} 技能指向只在墨子仓库成立的 {literal}；"
                        "目标项目拿不到它，上游命令写进根 AGENTS.md"
                    )
    return problems


def manifest_layer_problems(root: Path) -> list[str]:
    """目标项目自己的知识文件必须集中在 `docs/mozi/local/`。

    目标项目靠目录判断「这里归我改」，散回别处就等于把归属边界又取消了；
    `retired` 是给 copy 清理旧位置用的，不能和现行条目重叠，否则刚发布就被删。
    """
    manifest = root / "manifest.json"
    if not manifest.is_file():
        return []
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"manifest.json 不是合法 JSON：{exc}"]
    seeded = [item for item in data.get("seeded", []) if isinstance(item, str)]
    managed = [item for item in data.get("managed", []) if isinstance(item, str)]
    retired = [item for item in data.get("retired", []) if isinstance(item, str)]
    problems = [
        f"seeded 的知识文件必须放在 docs/mozi/local/ 下：{item}"
        for item in seeded
        if item.startswith("docs/mozi/") and not item.startswith("docs/mozi/local/")
    ]
    problems += [
        f"retired 与现行条目重叠（会被刚发布就删掉）：{item}"
        for item in retired
        if item in seeded or item in managed
    ]
    return problems


def undeclared_runtime_directories(root: Path) -> list[str]:
    """发布文档提到的 `.mozi/<目录>` 必须在清单 `directories` 里声明。

    交接 playbook 让接手人把文件写进 `.mozi/handoff/`；目录不是发布出来的文件，只有清单
    `directories` 能保证 `copy` 在目标项目上建出它。少一条声明，文档里的指令就落不了地。
    Agent Note 是历史记录，可以提到已移除的目录，不参与本检查。
    """
    manifest = root / "manifest.json"
    if not manifest.is_file():
        return []
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"manifest.json 不是合法 JSON：{exc}"]
    declared = {item.rstrip("/") for item in data.get("directories", []) if isinstance(item, str)}
    sources = list(root.glob("skills/**/*.md")) if (root / "skills").is_dir() else []
    knowledge = root / "docs/mozi"
    if knowledge.is_dir():
        sources += [path for path in knowledge.rglob("*.md") if "agent-notes" not in path.parts]
    problems: list[str] = []
    for path in sorted(sources):
        if SKIP_DIRS.intersection(path.parts):
            continue
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for found in RUNTIME_DIR.findall(line):
                if found not in declared:
                    problems.append(
                        f"{relative(path, root)}:{line_no} 提到的 {found}/ 没有在 manifest.json 的 "
                        "directories 里声明：copy 不会在目标项目建出它"
                    )
    return problems


# 文档里提到的 `.mozi/<目录>`：目录归目标项目所有，只有清单能把它们建出来。
# 目录段不设字符集：`Acceptance/`、`drafts_v2/` 都是合法的新目录名。
# 排除全角标点：`写到 .mozi/artifacts，只收 brief` 里的 `，只收` 不是目录名
RUNTIME_DIR = re.compile(r"(\.mozi/[^`/\s.,;:)\]}'\"，。（）；：、]+)")


def playbook_contract_problems(root: Path) -> list[str]:
    """每个 playbook 的最小契约：适用范围、不适用场景、完成判据、证据。

    路由可疑时读者要知道「不该走这里」，执行时要能判定做完了没有。四项都写成独立行，
    缺哪一项都点名，避免靠人工记住。
    """
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return []
    problems: list[str] = []
    for book in sorted(skills_dir.glob("*/*/playbooks/*.md")):
        if SKIP_DIRS.intersection(book.parts):
            continue
        text = book.read_text(encoding="utf-8")
        rel = relative(book, root)
        if "适用于：" not in text:
            problems.append(f"{rel} 缺少「适用于：」一行")
        for label in ("不适用：", "完成判据：", "证据："):
            if not any(line.startswith(label) for line in text.splitlines()):
                problems.append(f"{rel} 缺少以「{label}」开头的契约行")
    return problems


def routing_case_problems(root: Path) -> list[str]:
    """路由回归集：每个 playbook 至少一条用例，用例指向真实文件，请求不重复。

    只判 mozi-mode：它是唯一的工作流库，模式技能按设计不带自己的 playbook。
    新增 playbook 时忘记加用例就失败——维护成本刻意可见，不让测试去猜语义。
    目标项目里没有技能源树时无可判对象。
    """
    playbooks = root / "skills/mozi/mozi-mode/playbooks"
    if not playbooks.is_dir():
        return []
    on_disk = {path.stem for path in playbooks.glob("*.md")}
    case_file = root / "tests/routing_cases.tsv"
    if not case_file.is_file():
        return ["tests/routing_cases.tsv 不存在：每个 playbook 都需要一条路由用例"]
    problems: list[str] = []
    requests: dict[str, int] = {}
    expected_by_request: dict[str, str] = {}
    covered: set[str] = set()
    rel = relative(case_file, root)
    for line_no, line in enumerate(case_file.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            problems.append(f"{rel}:{line_no} 必须是「请求<TAB>期望 playbook」两列")
            continue
        request, expected = (part.strip() for part in parts)
        if expected not in on_disk:
            problems.append(f"{rel}:{line_no} 指向不存在的 playbook：{expected}.md")
            continue
        if request in requests:
            problems.append(f"{rel}:{line_no} 请求重复（首次在第 {requests[request]} 行）：{request}")
            continue
        requests[request] = line_no
        expected_by_request[request] = expected
        covered.add(expected)
    problems += [
        f"playbook 没有路由用例：skills/mozi/mozi-mode/playbooks/{name}.md" for name in sorted(on_disk - covered)
    ]
    return problems


# 提交闸门：本地提交是草稿，push 到共享分支前必须确认。文案在上游技能里，这里钉住不回退。
COMMIT_GATE_SKILL = "skills/mozi/mozi-mode/SKILL.md"
COMMIT_GATE_ENTRY = "docs/mozi/AGENTS.md"
AUTONOMY_HEADING = "## 自主度"
DISCIPLINE_HEADING = "## 任务纪律"


def markdown_section(text: str, heading: str) -> list[str] | None:
    """返回 `## 标题` 到下一个二级标题之间的行；没有这一节时返回 None。"""
    lines = text.splitlines()
    if heading not in lines:
        return None
    body: list[str] = []
    for line in lines[lines.index(heading) + 1 :]:
        if line.startswith("## "):
            break
        body.append(line)
    return body


def commit_push_gate_problems(root: Path) -> list[str]:
    """本地提交是廉价草稿：自主度把提交列入「直接做」，显式闸门只钉 push。

    去掉「提交等确认」后，agent 收尾时自行 add/commit，用户既看不到提交计划，也没机会
    改拆分方式——所以 push 到共享分支前必须确认（不可逆）。技能之外的入口
    （`docs/mozi/AGENTS.md` 的最低纪律）同样要写明先确认 push。
    """
    problems: list[str] = []
    skill = root / COMMIT_GATE_SKILL
    if skill.is_file():
        section = markdown_section(skill.read_text(encoding="utf-8"), AUTONOMY_HEADING)
        if section is None:
            problems.append(f"{COMMIT_GATE_SKILL} 缺少「{AUTONOMY_HEADING[3:]}」一节")
        else:
            bullets = [line.strip() for line in section if line.strip().startswith("- ")]
            if not any("push" in bullet and "确认" in bullet for bullet in bullets):
                problems.append(f"{COMMIT_GATE_SKILL} 自主度缺少「push 等确认」的闸门")
            if not any("本地提交" in bullet and "草稿" in bullet for bullet in bullets):
                problems.append(f"{COMMIT_GATE_SKILL} 自主度缺少「本地提交是草稿」的定位")
    entry = root / COMMIT_GATE_ENTRY
    if entry.is_file():
        discipline = "\n".join(markdown_section(entry.read_text(encoding="utf-8"), DISCIPLINE_HEADING) or [])
        if "push" not in discipline or "确认" not in discipline:
            problems.append(f"{COMMIT_GATE_ENTRY} 的任务纪律缺少「push 前等任务发起人确认」")
    return problems


# 审计技能的最小契约：确认门、触发词与相邻技能边界。只写文字没有失败信号，
# 所以把三条承诺变成可复跑的检查；删掉任一条，测试必须变红。
AUDIT_SKILLS = {
    "mozi-improve": {
        "gate": ("停下等确认", "不改代码", "不等于通过", "全部执行", "不执行", "接受未审", "只做低风险"),
        "triggers": ("改善架构", "重构机会", "提升代码质量", "对标", "替换", "上线"),
        "neighbors": ("review", "refactor", "bug-fix"),
        "verdict": {"path": "QUALITY.md", "terms": ("## 改进判定", "达标", "有条件达标", "未达标", "不自批", "未接受", "未审", "批准人", "未接受的 P0/P1", "目标指标", "parity")},
    },
}
AUDIT_SKILL_ROUTING = "tests/skill_routing_cases.tsv"
# 两个用户场景是技能存在的理由：删掉对应用例会静默失去覆盖，所以单独钉住。
AUDIT_ROUTING_REQUIRED = (("参考", "mozi-improve"), ("替换", "mozi-improve"), ("重构机会", "mozi-improve"), ("正确性", "mozi-improve"), ("能不能上线", "mozi-improve"))


def audit_skill_contract_problems(root: Path) -> list[str]:
    """审计技能的核心承诺必须有失败信号。

    确认门与路由只写在描述里时，删掉一句没有任何测试会红；这里钉住三件事：
    流程里有「停下等确认 / 不改代码」，description 含用户会说的触发词，边界
    至少点到最容易混淆的相邻技能。
    """
    problems: list[str] = []
    for name, contract in AUDIT_SKILLS.items():
        skill = root / "skills/mozi" / name / "SKILL.md"
        if not skill.is_file():
            continue
        text = skill.read_text(encoding="utf-8")
        rel = relative(skill, root)
        problems += [
            f"{rel} 缺少确认门「{literal}」：审计技能必须先列全再等确认"
            for literal in contract["gate"]
            if literal not in text
        ]
        fields = read_frontmatter(text) or {}
        description = fields.get("description", "")
        problems += [
            f"{rel} 的 description 缺少触发词「{literal}」：模型看不到这条能力"
            for literal in contract["triggers"]
            if literal not in description
        ]
        problems += [
            f"{rel} 的边界没有点到相邻技能「{literal}」：两条路由会互相抢"
            for literal in contract["neighbors"]
            if literal not in text
        ]
        # 导语里的一句话不能代替流程小节：删掉整节、只留一句「会停下」必须失败。
        headings = [line.strip() for line in text.splitlines() if line.startswith("### ")]
        if not any("停下等确认" in heading for heading in headings):
            problems.append(f"{rel} 缺少「停下等确认」小节标题：导语不能代替流程")
        # 审计技能必须能被模型发现；写成显式调用等于永远不触发。
        if fields.get("disable-model-invocation", "false") != "false":
            problems.append(f"{rel} 的 disable-model-invocation 必须是 false：审计技能要被模型发现")
        # 结论名字不能代替判定逻辑：删掉判定表，报告会退回“作者说了算”。
        verdict = contract.get("verdict")
        if verdict:
            doc = root / "skills/mozi" / name / verdict["path"]
            if not doc.is_file():
                problems.append(f"{relative(doc, root)} 不存在：改进判定需要可引用的判定表")
            else:
                body = doc.read_text(encoding="utf-8")
                problems += [
                    f"{relative(doc, root)} 缺少判定要素「{literal}」：结论不能只写名字"
                    for literal in verdict["terms"]
                    if literal not in body
                ]
    return problems


def skill_routing_case_problems(root: Path) -> list[str]:
    """技能级路由回归集：每个审计技能至少一条真实请求，请求不重复。

    这张表判的是「skill 而不是 playbook」的分流；playbook 路由仍由
    `routing_case_problems` 判。目标项目没有审计技能时无可判对象。
    """
    if not any((root / "skills/mozi" / name / "SKILL.md").is_file() for name in AUDIT_SKILLS):
        return []
    case_file = root / AUDIT_SKILL_ROUTING
    if not case_file.is_file():
        return [f"{AUDIT_SKILL_ROUTING} 不存在：审计技能需要技能级路由用例"]
    problems: list[str] = []
    requests: dict[str, int] = {}
    expected_by_request: dict[str, str] = {}
    covered: set[str] = set()
    rel = relative(case_file, root)
    for line_no, line in enumerate(case_file.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 2:
            problems.append(f"{rel}:{line_no} 必须是「请求<TAB>期望技能」两列")
            continue
        request, expected = (part.strip() for part in parts)
        if not list((root / "skills").glob(f"*/{expected}/SKILL.md")):
            problems.append(f"{rel}:{line_no} 指向不存在的技能：{expected}")
            continue
        if request in requests:
            problems.append(f"{rel}:{line_no} 请求重复（首次在第 {requests[request]} 行）：{request}")
            continue
        requests[request] = line_no
        expected_by_request[request] = expected
        covered.add(expected)
    problems += [
        f"审计技能没有技能级路由用例：{name}" for name in sorted(set(AUDIT_SKILLS) - covered)
    ]
    missing_examples = [
        (keyword, expected)
        for keyword, expected in AUDIT_ROUTING_REQUIRED
        if not any(keyword in request and routed == expected for request, routed in expected_by_request.items())
    ]
    problems += [
        f"技能级路由缺少「{keyword}」→「{expected}」场景：架构、质量对标、同类项目参考/替换与上线体检要有回归用例"
        for keyword, expected in missing_examples
    ]
    return problems


def release_surface_problems(root: Path) -> list[str]:
    links = check_cli.link_failures(unpublished_markdown(root), root)
    return (
        skill_problems(root)
        + root_doc_problems(root)
        + audit_skill_contract_problems(root)
        + skill_routing_case_problems(root)
        + budget_statement_problems(root)
        + publish_leak_problems(root)
        + manifest_layer_problems(root)
        + undeclared_runtime_directories(root)
        + playbook_index_problems(root)
        + playbook_contract_problems(root)
        + routing_case_problems(root)
        + commit_push_gate_problems(root)
        + brief_contract_problems(root)
        + parallel_doc_problems(root)
        + gates_doc_problems(root)
        + cross_skill_playbook_problems(root)
        + relay_contract_problems(root)
        + process_artifact_problems(root)
        + legacy_dir_problems(root)
        + tracked_forbidden_artifacts(root)
        + documented_artifact_landings(root)
        + delivery_contract_problems(root)
        + crossing_word_problems()
        + lessons_contract_problems(root)
        + record_link_problems(root)
        + [f"断链 {item}" for item in links]
    )


GATES_DOC = "skills/mozi/mozi-mode/GATES.md"
GATE_SCRIPT = "skills/mozi/mozi-mode/scripts/gate.py"
# 交付合同的最小骨架：四段角色、分级、receipt 绑定字段、预算、门禁出口与独立性措辞。
# 少一样，读者就会退回「作者自测 + 口头 review」或把声明读成已核实的独立执行。
GATES_GATES = (
    "A",
    "B",
    "C",
    "D",
    "grade",
    "grade_reason",
    "downgrade_by",
    "exemption",
    "judgement",
    "candidate",
    "scope",
    "dispatch",
    "run_id",
    "worktree",
    "dispatched_at",
    "fix_rounds",
    "redispatch",
    "env_retries",
    "已按豁免交付",
    "声明级",
    "TIMEBOX",
    "gate.py",
    "changed-during-check",
)
# 四段必须真的分布在不同小节，而不是挤在一句话里：角色、分级、预算、门禁命令各自可判定
GATES_SECTIONS = ("## 四段合同", "## 分级与豁免", "## receipt 形态", "## 候选与失效", "## 预算与停止", "## 门禁命令与退出码", "## 交付报告与落盘")
# 交付类入口必须引用同一份合同，不各写一套：playbook 40 行预算会逼出重复或漏写
GATES_REFERENCES = (
    "skills/mozi/mozi-mode/playbooks/feature.md",
    "skills/mozi/mozi-mode/playbooks/bug-fix.md",
    "skills/mozi/mozi-mode/playbooks/refactor.md",
    "skills/mozi/mozi-mode/playbooks/hillclimb.md",
    "skills/mozi/mozi-mode/playbooks/authoring-a-skill.md",
    "skills/mozi/mozi-mode/playbooks/correct.md",
    "skills/mozi/mozi-mode/PARALLEL.md",
    "skills/mozi/mozi-improve/SKILL.md",
)
GATES_LINK = re.compile(r"\]\((?:(\.\./mozi-mode/)|\.\./|\./)?GATES\.md\)")


def gate_reasons(root: Path) -> list[str] | None:
    """从 `gate.py` 读拒绝原因闭集：文档与实现靠同一份取值核对，不靠人抄。"""
    script = root / GATE_SCRIPT
    if not script.is_file():
        return None
    try:
        tree = ast.parse(script.read_text(encoding="utf-8"))
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "REASONS" for target in node.targets
        ):
            try:
                value = ast.literal_eval(node.value)
            except ValueError:
                return None
            if isinstance(value, tuple) and all(isinstance(item, str) for item in value):
                return list(value)
    return None


def gate_constant(root: Path, name: str) -> Any:
    """从 gate.py 读一个顶层常量：文档里的数值必须与实现同源，不能各抄一份。"""
    script = root / GATE_SCRIPT
    if not script.is_file():
        return None
    try:
        tree = ast.parse(script.read_text(encoding="utf-8"))
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name for target in node.targets
        ):
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                return None
    return None


def gates_doc_problems(root: Path) -> list[str]:
    """交付规程存在时，它必须自足、被入口链接，且与门禁实现逐项一致。

    交付合同是新增的一层：写进四份 playbook 会撞 40 行预算，写进 SKILL 会撞 150 行，
    所以集中在一份按需规程里。代价是没人链接它就是孤儿、脚本丢了规程就全是空话。
    只查关键词会让一份小抄通过，所以拒绝原因按 `gate.py` 的 `REASONS` 逐项核对。
    """
    doc = root / GATES_DOC
    skill = root / WORKFLOW_SKILL
    if not doc.is_file():
        # 没有这份规程的树（如最小发布树）不判；但入口已经引用它却没文件，就是缺件。
        if skill.is_file() and GATES_LINK.search(skill.read_text(encoding="utf-8")):
            return [f"{GATES_DOC} 不存在：{WORKFLOW_SKILL} 已经引用它"]
        return []
    text = doc.read_text(encoding="utf-8")
    problems = [
        f"{GATES_DOC} 缺「{item}」：交付合同必须自带角色、分级、绑定字段、预算与门禁出口"
        for item in (*GATES_GATES, *GATES_SECTIONS)
        if item not in text
    ]
    for literal, meaning in (("`0`", "退出码 0"), ("`1`", "退出码 1"), ("`2`", "退出码 2")):
        if literal not in text:
            problems.append(f"{GATES_DOC} 缺{meaning} 的说明：消费方读不到失败信号")
    reasons = gate_reasons(root)
    if reasons is None:
        # 读不到就必须说出来：静默跳过会让「文档与实现一致」这条守卫悄悄失效。
        problems.append(f"{GATE_SCRIPT} 里读不到顶层 REASONS 元组：无法核对交付规程的拒绝原因清单")
    else:
        problems += [
            f"{GATES_DOC} 的拒绝原因清单缺 {reason}：与 gate.py 的 REASONS 不一致"
            for reason in reasons
            if reason not in text
        ]
    threshold = gate_constant(root, "MIN_EVIDENCE_CHARS")
    if isinstance(threshold, int):
        if f"至少 {threshold} 个字符" not in text:
            problems.append(
                f"{GATES_DOC} 没写证据阈值「至少 {threshold} 个字符」：与 gate.py 的 "
                "MIN_EVIDENCE_CHARS 不一致（阈值改了文档没跟上，读者会照旧数值写 receipt）"
            )
    elif (root / GATE_SCRIPT).is_file():
        problems.append(f"{GATE_SCRIPT} 里读不到 MIN_EVIDENCE_CHARS：无法核对证据阈值")
    if "expect" not in text:
        problems.append(f"{GATES_DOC} 缺 expect 字段说明：否定式检查无法表达，作者只能被迫写 false")
    if not (root / GATE_SCRIPT).is_file():
        problems.append(f"{GATE_SCRIPT} 不存在：规程里的门禁命令跑不起来")
    if skill.is_file() and not GATES_LINK.search(skill.read_text(encoding="utf-8")):
        problems.append(f"{WORKFLOW_SKILL} 没有链接 ./GATES.md：规程是孤儿，没人会读到")
    for rel in GATES_REFERENCES:
        target = root / rel
        if not target.is_file():
            continue
        if not GATES_LINK.search(target.read_text(encoding="utf-8")):
            problems.append(f"{rel} 没有引用 GATES.md：交付入口各写一套，合同会分叉")
    return problems


def lessons_contract_problems(root: Path) -> list[str]:
    """`local/LESSONS.md` 里写死的来源与执行者取值必须与 `check.py` 的闭集一致。

    旧条目把格式与容量写成散文，没有失败信号；现在校验器执行它，于是同一组取值
    在模板与常量各有一份——两边各改一半就是静默失真，这里让不一致直接失败。
    """
    doc = root / "docs/mozi/local/LESSONS.md"
    if not doc.is_file():
        return []
    text = doc.read_text(encoding="utf-8")
    return [
        f"docs/mozi/local/LESSONS.md 缺「{value}」或与常量 {constant} 不一致：{meaning}"
        for value, constant, meaning in (
            *((item, "LESSON_SOURCES", "来源闭集") for item in check_cli.LESSON_SOURCES),
            *((item, "LESSON_EXECUTORS", "执行者闭集") for item in check_cli.LESSON_EXECUTORS),
        )
        if value not in text
    ]


CLARIFY_PLAYBOOK = "skills/mozi/mozi-mode/playbooks/clarify.md"

# clarify 的主任务简报是需求合同：目标、完成判据、这次不做、切片清单，四样外加三条件落盘。
# 并行执行信息（worktree、基线、单片 brief）属于执行阶段，挤进这份简报就变成第二份权威。
BRIEF_FIELDS = (
    "目标（一句话）",
    "完成判据（3-5 条可判定条件）",
    "这次不做（exclude）",
    "切片清单（每片一句话 + 判据）",
)
BRIEF_BRIEF_PATH = "`.mozi/artifacts/<主题>/brief.md`"
BRIEF_THRESHOLD = "预计超过 3 个切片 / 会跨会话 / 需求里有互相冲突的约束"
# 单片派发 brief 的字段：写在技能根目录的并行规程里，不进 clarify 的简报合同
DISPATCH_FIELDS = ("SCOPE：", "FORBIDDEN：", "REPORT：")


def brief_contract_problems(root: Path) -> list[str]:
    """clarify 的主任务简报合同不得随并行派发扩张。

    派发需要 worktree 路径、基线 SHA 与禁令，都是执行阶段才确定的事实；把它们写进需求
    合同，主简报就同时承担「要什么」和「此刻在哪做」，与「不产出重链」直接冲突。
    这里钉住四样字段、三条件落盘与「不写设计/计划」，并禁止派发字段渗入。
    """
    doc = root / CLARIFY_PLAYBOOK
    if not doc.is_file():
        return []
    text = doc.read_text(encoding="utf-8")
    problems = [f"{CLARIFY_PLAYBOOK} 缺主简报字段「{field}」" for field in BRIEF_FIELDS if field not in text]
    for literal, meaning in (
        (BRIEF_THRESHOLD, "三条件落盘阈值"),
        (BRIEF_BRIEF_PATH, "任务简报落盘路径"),
        ("不写 FRD/设计/计划", "一页纸上限"),
    ):
        if literal not in text:
            problems.append(f"{CLARIFY_PLAYBOOK} 缺{meaning}「{literal}」")
    problems += [
        f"{CLARIFY_PLAYBOOK} 出现单片派发字段 {field}：执行信息归并行规程，主简报保持需求合同"
        for field in DISPATCH_FIELDS
        if field in text
    ]
    return problems


PARALLEL_DOC = "skills/mozi/mozi-mode/PARALLEL.md"
WORKFLOW_SKILL = "skills/mozi/mozi-mode/SKILL.md"

# 并行规程的合同：没有这两道准入，拆完片仍然只能靠感觉决定派发；
# 没有四条降级路径，非 Git 项目会被一句「不支持并行」误导或反过来共享目录并发写。
PARALLEL_GATES = (
    "## 两道准入",
    "第一道",
    "第二道",
    "派发决定",
    "不派发原因",
    "merge --no-ff",
    # 单片 brief 七项：少一项就派不出可执行的工作单元
    "GOAL：",
    "SCOPE：",
    "CONTEXT：",
    "ACCEPTANCE：",
    "VERIFY：",
    "FORBIDDEN：",
    "REPORT：",
    # 状态机与验收：下游只认已验收
    "未就绪",
    "待验收",
    "已验收",
    "一律不落盘",
)
PARALLEL_DEGRADATIONS = (
    "Git，可建立可靠基线",
    "修改串行",
    "当前未适配该项目的隔离工作副本机制",
    "只读调查",
)
DISPATCH_LINK = re.compile(r"\]\(\./PARALLEL\.md\)")
# 拆片后要判断派发的入口：这两个 playbook 负责按片实现
DISPATCH_PLAYBOOKS = ("feature.md", "refactor.md")


def parallel_doc_problems(root: Path) -> list[str]:
    """并行规程存在时，它必须自足、被入口链接，且两个实现 playbook 都要求先做依赖检查。

    规程放在技能根目录（与 `REFERENCE.md` 同层），因此不触发「每个 playbook 必须有路由用例」；
    代价是没人链接它就会变成永久不被读到的孤儿，所以这里钉住入口链接。
    """
    doc = root / PARALLEL_DOC
    if not doc.is_file():
        return []
    text = doc.read_text(encoding="utf-8")
    problems = [
        f"{PARALLEL_DOC} 缺「{item}」：并行规程必须自带准入与降级，不能只写在提示词里"
        for item in (*PARALLEL_GATES, *PARALLEL_DEGRADATIONS)
        if item not in text
    ]
    skill = root / WORKFLOW_SKILL
    if skill.is_file():
        skill_text = skill.read_text(encoding="utf-8")
        if not DISPATCH_LINK.search(skill_text):
            problems.append(f"{WORKFLOW_SKILL} 没有链接 ./PARALLEL.md：规程是孤儿，没人会读到")
        description = (read_frontmatter(skill_text) or {}).get("description", "")
        if "慎重" in description:
            problems.append(f"{WORKFLOW_SKILL} 的 description 仍写「慎重」使用子 agent：与拆片后主动派发相反")
        if "并行" not in description and "子 agent" not in description:
            problems.append(f"{WORKFLOW_SKILL} 的 description 没有提到并行派发或子 agent：模型看不到这条能力")
    playbooks = root / "skills/mozi/mozi-mode/playbooks"
    for name in DISPATCH_PLAYBOOKS:
        book = playbooks / name
        if not book.is_file():
            continue
        if not any("依赖" in line and "准入" in line for line in book.read_text(encoding="utf-8").splitlines()):
            problems.append(f"{relative(book, root)} 缺「依赖检查 + 两道准入」一行：切完片不会判断能否派发")
    return problems


RELAY_DOC = "skills/mozi/mozi-mode/RELAY.md"
# 转场包七块：按行首编号定位，块名出现在别处不算写了模板（散文里提一句「缺口」很常见）
RELAY_BLOCKS = {
    "0": "三十秒",
    "1": "需求合同",
    "2": "已落地",
    "3": "进行中",
    "4": "环境",
    "5": "下一步",
    "6": "缺口",
}
# 只在「## 转场包七块」的 ```text 围栏里认模板行，且编号必须与块名成对：内联五行纪律也是
# 1–5 编号，整文件扫 `^[0-6] ` 时它会顶替模板，删掉模板 1–5 仍然全绿。
RELAY_TEMPLATE_SECTION = "## 转场包七块"
# 块名后面可以是空白或行尾：极简模板（「6 缺口」单起一行）也是合法写法
RELAY_BLOCK_LINE = re.compile(r"^([0-6]) (三十秒|需求合同|已落地|进行中|环境|下一步|缺口)(?:\s|$)")
# 步骤数按小节逐个判：整文件子串匹配时，删掉步骤 4 只要标题里还有那个词就通过。
RELAY_STEPS = (("## 提交、写包、再过界", 3), ("## 交出方五步", 5), ("## 接收方四步门", 4))
# 两个写顺序的小节都判「过界是最后一步」：只判三步小节时，把五步小节改回旧顺序仍能全绿
RELAY_ORDER_SECTIONS = ("## 提交、写包、再过界", "## 交出方五步")
# 过界步骤按**整步**认，另排除两类正当上下文（第 6 轮实测出来的两处误伤与两处盲区）：
# - 不排除反引号内的命令：块 0 的「记录 `git bundle create` 的命令」会被算成第二个过界步骤。
# - 不排除「推到第 N 块」：「跑不通就推到第 6 块」是延后，与推分支无关。
# - 按标点截断主干（上一版做法）会把逗号/括号之后的真过界变成盲区，实测可静默通过。
RELAY_CROSSING_WORDS = (
    "git push",
    "git bundle create",
    "推送到",
    "推到共享",
    "推到接收方",
    "推到 origin",
    "推分支到",
    "导出 bundle",
    "交给接收方",
    "交付给接收方",
)
# 正当上下文：反引号里的命令示例、「推到第 N 块」这类延后说法
RELAY_CROSSING_EXEMPT = re.compile(r"`[^`]*`|推到第\s*\d+\s*块")
# 交接 SHA 必须在过界**之前**的步骤里出现：包提交早于过界，这是整条规则的目的
RELAY_HANDOFF_SHA = "交接 SHA"
RELAY_ORDER_SECTION = RELAY_ORDER_SECTIONS[0]
RELAY_STEP_LINE = re.compile(r"^(\d)\. ", re.MULTILINE)
# 无技能时可复制的五行纪律：接收方拿不到本技能，这五行就是它全部的纪律。
# 它必须在一个 ```text 围栏里且五条编号齐，否则「整块可复制」这个用途就没有了。
RELAY_MINIMUM = ("判据必须可判定", "关键论断标", "先跑复验命令", "跑不了的验证", "push 到共享分支前先问")
RELAY_MINIMUM_SECTION = "## 接收方没有这套技能时"
# 收发两侧的门：包的落点与两端的门各钉一个词，其余靠小节结构判
RELAY_GATES = ("交接 SHA", "复述", "声明缺口")
RELAY_POINTERS = (
    "skills/mozi/mozi-mode/playbooks/handoff.md",
    "skills/mozi/mozi-mode/playbooks/session-pickup.md",
)


def relay_doc(
    *,
    drop_block: str | None = None,
    drop_blocks: set[str] | None = None,
    rename_block: tuple[str, str] | None = None,
    drop_step: tuple[str, int] | None = None,
    drop_section: str | None = None,
    swap_order: bool = False,
    unfence_minimum: bool = False,
    giver_order: str = "new",
) -> str:
    """一份合法的转场包规程；参数用来造单一变异，避免每个用例各写一份近似文档。"""
    dropped = set(drop_blocks or ())
    if drop_block:
        dropped.add(drop_block)
    blocks: list[str] = []
    for number, name in RELAY_BLOCKS.items():
        if number in dropped:
            continue
        if rename_block and rename_block[0] == number:
            name = rename_block[1]
        blocks.append(f"{number} {name}")
    order = ["1. 提交切片，记下基线。", "2. 写包并提交，记下交接 SHA。", "3. 过界：推分支或导出 bundle；push 前问用户。"]
    if swap_order:
        order = ["1. 提交切片。", "2. 过界：推分支，push 前问用户。", "3. 写包并提交。"]
    giver = ["1. 提交切片。", "2. 写包。", "3. 写复验命令并自己跑一遍。", "4. 提交包。", "5. 过界并回复四样，push 前问用户。"]
    if giver_order == "old":
        giver = ["1. 提交切片。", "2. 过界：推分支或导出 bundle；push 前问用户。", "3. 写包。", "4. 写复验命令。", "5. 提交包并回复四样。"]
    steps = {
        "## 提交、写包、再过界": order,
        "## 交出方五步": giver,
        "## 接收方四步门": ["1. 复述。", "2. 重建。", "3. 声明缺口。", "4. 续作。"],
    }
    if drop_step:
        heading, index = drop_step
        steps[heading] = [line for position, line in enumerate(steps[heading], 1) if position != index]
    minimum = [
        "1 判据必须可判定；没有判据先问，不猜。",
        "2 关键论断标 实测 / 推断 / 猜测。",
        "3 先跑复验命令再动手；已完成项不重做。",
        "4 跑不了的验证说出来，不要用 PASS 掩盖。",
        "5 本地提交可以，push 到共享分支前先问。",
    ]
    parts = [
        "# 转场\n",
        "落成 `.mozi/handoff/<文件>.md`，交接 SHA 指含包的那次提交。\n",
        "## 转场包七块\n",
        "```text",
        *blocks,
        "```\n",
        "块 1 引用任务简报；块 6 留空。\n",
    ]
    for heading, lines in steps.items():
        if drop_section == heading:
            continue
        parts += [f"{heading}\n", *lines, ""]
    if drop_section != RELAY_MINIMUM_SECTION:
        parts.append(f"{RELAY_MINIMUM_SECTION}\n")
        if unfence_minimum:
            parts += [*minimum, ""]
        else:
            parts += ["```text", *minimum, "```\n"]
    return "\n".join(parts)


def fenced_lines(section: list[str]) -> list[str]:
    """一节里所有 ``` 围栏内的行（围栏标记本身不算）。"""
    lines: list[str] = []
    inside = False
    for line in section:
        if line.strip().startswith("```"):
            inside = not inside
            continue
        if inside:
            lines.append(line)
    return lines


def relay_template_blocks(text: str) -> dict[str, str] | None:
    """「## 转场包七块」一节里 ```text 围栏内的编号 → 块名；没有这一节或围栏时返回 None。"""
    section = markdown_section(text, RELAY_TEMPLATE_SECTION)
    if section is None:
        return None
    lines = fenced_lines(section)
    if not lines:
        return None
    found: dict[str, str] = {}
    duplicates: set[str] = set()
    for line in lines:
        match = RELAY_BLOCK_LINE.match(line)
        if match is None:
            continue
        number, name = match.group(1), match.group(2)
        if number in found:
            duplicates.add(number)
        found[number] = name
    for number in duplicates:
        found[number] = f"{found[number]}（重复）"
    return found


def relay_minimum_problems(text: str) -> list[str]:
    """五行内联纪律必须是围栏内、编号 1–5 齐的一块。

    只判整文件子串时，把它拆成普通段落、或去掉围栏，检查照样通过——而它的用途正是
    「接收方没有这套技能时整块复制」。
    """
    section = markdown_section(text, RELAY_MINIMUM_SECTION)
    if section is None:
        return [f"{RELAY_DOC} 缺「{RELAY_MINIMUM_SECTION[3:]}」一节：接收方没有本技能时无处可抄"]
    numbered = {
        match.group(1): match.group(2).strip()
        for line in fenced_lines(section)
        if (match := re.match(r"^([1-5]) (.+)$", line))
    }
    problems: list[str] = []
    if len(numbered) != 5:
        problems.append(f"{RELAY_DOC} 的五行纪律不在 ```text 围栏里，或编号不齐（找到 {len(numbered)} 条）")
    problems += [
        f"{RELAY_DOC} 缺内联纪律「{item}」：接收方没有本技能时，这五行就是它全部的纪律"
        for item in RELAY_MINIMUM
        if not any(item in line for line in numbered.values())
    ]
    return problems


def relay_contract_problems(root: Path) -> list[str]:
    """跨执行者转场规程：七块齐、落点入库、收发两侧都指得到它。

    转场包是 `handoff` 与 `session-pickup` 在「换了执行者」时的增量；写错了不会有人
    当场失败，只会让下一个 harness 少读到一段。所以块名、落点与两条指针各钉一遍。
    """
    doc = root / RELAY_DOC
    skill = root / WORKFLOW_SKILL
    if not doc.is_file():
        # 缺件判定不能只看指针：指针与文件一起删就静默通过了。只要技能树还带着
        # handoff 或 session-pickup，转场就仍然会发生，规程必须在。
        carries_transfer = any((root / rel).is_file() for rel in RELAY_POINTERS)
        if carries_transfer or (skill.is_file() and "RELAY.md" in skill.read_text(encoding="utf-8")):
            return [f"{RELAY_DOC} 不存在：转场仍会发生，规程必须在"]
        return []
    text = doc.read_text(encoding="utf-8")
    problems: list[str] = []
    found = relay_template_blocks(text)
    if found is None:
        problems.append(f"{RELAY_DOC} 缺「{RELAY_TEMPLATE_SECTION[3:]}」里的 ```text 模板：块无处可找")
    else:
        problems += [
            f"{RELAY_DOC} 模板缺第「{number} {name}」块，或块名与编号不成对"
            for number, name in RELAY_BLOCKS.items()
            if found.get(number) != name
        ]
    for heading, expected in RELAY_STEPS:
        section = markdown_section(text, heading)
        if section is None:
            problems.append(f"{RELAY_DOC} 缺「{heading[3:]}」一节：步骤没有落点")
            continue
        steps = len(RELAY_STEP_LINE.findall("\n".join(section)))
        if steps != expected:
            problems.append(f"{RELAY_DOC} 的「{heading[3:]}」有 {steps} 步，应为 {expected}")
    problems += relay_minimum_problems(text)
    problems += [f"{RELAY_DOC} 缺「{item}」：转场门少一侧，缺的活会静默落到接收方猜" for item in RELAY_GATES if item not in text]
    for heading in RELAY_ORDER_SECTIONS:
        order = markdown_section(text, heading)
        if order is None:
            problems.append(f"{RELAY_DOC} 缺「{heading[3:]}」一节：包与过界的顺序没有落点")
            continue
        steps = [line for line in order if RELAY_STEP_LINE.match(line)]
        crossing = [index for index, line in enumerate(steps) if step_crosses(line)]
        if len(crossing) != 1 or crossing[0] != len(steps) - 1:
            problems.append(
                f"{RELAY_DOC} 的「{heading[3:]}」里过界必须是唯一且最后一步"
                f"（推出动作在第 {[i + 1 for i in crossing] or '无'} 步，共 {len(steps)} 步）："
                "包提交必须发生在过界之前。若只是某步提到了 bundle 或推送方式而不是真的要推，"
                "改写那一步的措辞（写「块 0 记录取包方式」而不是写命令行），不要调换顺序"
            )
        # 提交包这一步：只认「提交包」/「把包提交」两个词形会漏掉三步小节的「写包并提交」
        # （第 5 轮实测：删掉三步小节的交接 SHA 仍全绿）。改成位置断言——包提交就是过界
        # 前一步，两个小节自动同判，也不依赖同义词。
        commit_package = [crossing[0] - 1] if crossing and crossing[0] > 0 else []
        if heading == "## 交出方五步":
            # 只比较「写复验命令」与「提交包」的先后会漏：把这一步改写成「自己先跑一遍块 5
            # 的命令」时，「复验命令」四个字消失，次序断言就不再触发。所以判两件事：
            # 提交包之前必须出现过「复验命令」，且写它的那一步在提交包之前。
            verify = [index for index, line in enumerate(steps) if "复验命令" in line]
            if not commit_package:
                problems.append(f"{RELAY_DOC} 的「{heading[3:]}」没有提交包这一步：交接 SHA 无处产生")
            elif not verify or min(verify) > min(commit_package):
                problems.append(
                    f"{RELAY_DOC} 的「{heading[3:]}」没有在提交包之前写复验命令"
                    "：改命令就是改已提交的文件，交接 SHA 与包内容会脱钩"
                )
        # 「过界之前的某一步出现过交接 SHA」会被占位指代满足（「记下…交接 SHA 的位置」），
        # 而真正的记录在提交包那一步。判提交包那一步本身，才钉得住「包提交即交接 SHA」。
        if commit_package and RELAY_HANDOFF_SHA not in steps[commit_package[0]]:
            problems.append(
                f"{RELAY_DOC} 的「{heading[3:]}」里过界前一步（包提交）没记下{RELAY_HANDOFF_SHA}"
                "：接收方要核的范围就是「基线..交接」，缺它无法核对包是否在过界范围内"
            )
        if "push 前问用户" not in "\n".join(order):
            problems.append(f"{RELAY_DOC} 的「{heading[3:]}」过界步骤没写「push 前问用户」：push 是不可逆操作")
    if ".mozi/handoff/" not in text:
        problems.append(f"{RELAY_DOC} 没写落点 `.mozi/handoff/`：交接包会留在聊天记录里")
    if skill.is_file() and "RELAY.md" not in skill.read_text(encoding="utf-8"):
        problems.append(f"{WORKFLOW_SKILL} 没有链接 RELAY.md：规程是孤儿，转场时没人读到")
    problems += [
        f"{rel} 没有指向 RELAY.md：交出方与接收方按各自的 playbook 走，看不到包规程"
        for rel in RELAY_POINTERS
        if (root / rel).is_file() and "RELAY.md" not in (root / rel).read_text(encoding="utf-8")
    ]
    return problems


PROCESS_ENTRY = "docs/mozi/AGENTS.md"
PROCESS_RULE_WORDS = ("`.mozi/`", "入库", "检索")


def ignores_process_dir(line: str) -> bool:
    """`.gitignore` 的一行是否忽略 `.mozi` 或其子目录（不是只认「整行等于 .mozi」）。

    忽略的写法至少有 `.mozi`、`/.mozi/`、`.mozi/*`、`.mozi/**`、`/.mozi/artifacts/`；
    只判一种写法，等于只拦住一种拼法。
    """
    entry = line.strip()
    if not entry or entry.startswith(("#", "!")):
        return False
    entry = entry.lstrip("/")
    for suffix in ("/**", "/*"):
        if entry.endswith(suffix):
            entry = entry[: -len(suffix)]
            break
    entry = entry.rstrip("/")
    return entry == ".mozi" or entry.startswith(".mozi/")


# 载体三分支与 D 的省略规则：这几句是交付合同的一部分，回退它们不该静默通过
GATES_D_CARRIER = ("无持久载体，未过 D", "judgement.path", "已实现，未过 D", "不接受第 ③ 类")
# 收窄的高风险枚举：`full` 行的情形被抄成一个子集就会漏项（安全/协议/…「五类」）
GATES_NARROWING = re.compile(r"(?:安全|协议|数据|持久化|并发)[^。\n]{0,20}(?:这)?五类")
PROCESS_ENTRY_LANDING = (".mozi/handoff/", ".mozi/artifacts/<主题>/")
PROCESS_ENTRY_FORBIDDEN = "证据与中间稿在 `.mozi/artifacts/`"


# 过界词表的正负例：题面是「不许误伤日常措辞，也不许放过真过界」。
# 把词表改回去（裸 `推到`/`git bundle`）时，正例会变红——这是唯一能钉住 c24 的方式。
RELAY_CROSSING_POSITIVE = (
    "3. **过界**：把集成分支推到共享远端。**push 前问用户**。",
    "3. **过界**：git push origin handoff/<主题>。**push 前问用户**。",
)
RELAY_CROSSING_NEGATIVE = (
    "2. 写包：块 0 记录取包方式（`git bundle create` 的文件路径）。",
    "3. 跑不通就推到第 6 块，留给接收方。",
)


def step_crosses(line: str) -> bool:
    """这一步是否在执行推出动作。

    先剥掉两类正当上下文（反引号里的命令示例、`推到第 N 块` 这类延后说法），再在整步里
    找动作词。按标点截断过（第 5 版），会把逗号或括号之后的真过界变成盲区。
    """
    stripped = RELAY_CROSSING_EXEMPT.sub("", line)
    return any(word in stripped for word in RELAY_CROSSING_WORDS)


def crossing_word_problems() -> list[str]:
    """词表自身的正负例：只判文档会漏掉「词表被改松」这一类回退。"""
    problems: list[str] = []
    problems += [
        f"过界词表放过一句真过界：{line}" for line in RELAY_CROSSING_POSITIVE
        if not step_crosses(line)
    ]
    problems += [
        f"过界词表误伤一句正当措辞：{line}" for line in RELAY_CROSSING_NEGATIVE
        if step_crosses(line)
    ]
    return problems


def delivery_contract_problems(root: Path) -> list[str]:
    """交付合同里「D 怎么省略」与入口文档的落点，必须有断言。

    这一层最容易被下一次「docs: 修措辞」整段改回去而全绿；`2026-10-26` 那轮就把
    「不开 receipt」写成过合法豁免。

    强度说明（第 6 轮审查实测）：判的是**短语在场 + 收窄枚举缺席**，不是语义等价。
    「整段删除」与「写回五类枚举」会红；「都不接受」弱化成「通常不接受」不会红——那类
    改写属于复审，不在机械层。
    """
    problems: list[str] = []
    gates = root / "skills/mozi/mozi-mode/GATES.md"
    if gates.is_file():
        text = gates.read_text(encoding="utf-8")
        problems += [
            f"GATES.md 缺「{item}」：载体归属与 D 的省略规则被改回去了" for item in GATES_D_CARRIER if item not in text
        ]
        # 分级表的 full 行是唯一权威。首版在正文另抄了一份「五类」清单，漏掉「高风险」与
        # 「用户明确要求完整闭环」——那正是 F1。所以判两件：正文引用分级表，且不得另立枚举。
        if "分级表" not in text:
            problems.append("GATES.md 没有把分级表指为唯一权威：D 的省略规则会另立一份类别清单")
        if GATES_NARROWING.search(text):
            problems.append(
                "GATES.md 又出现了收窄的高风险枚举"
                "（如「安全、协议、数据、持久化、并发这五类」）：分级表 full 行才是权威"
            )
    entry = root / PROCESS_ENTRY
    if entry.is_file():
        text = entry.read_text(encoding="utf-8")
        problems += [
            f"{PROCESS_ENTRY} 的过程产物落点缺「{item}」" for item in PROCESS_ENTRY_LANDING if item not in text
        ]
        if PROCESS_ENTRY_FORBIDDEN in text:
            problems.append(
                f"{PROCESS_ENTRY} 又写成「{PROCESS_ENTRY_FORBIDDEN}」：那是白名单拒绝的落点，照做会被判违规"
            )
    return problems


def process_artifact_problems(root: Path) -> list[str]:
    """`.mozi/` 是入库的过程产物：忽略它等于交接包不跟仓库走。

    这里只判本仓库的可判定那一半。目标项目拥有自己的 `.gitignore`，不从技能侧改写；
    「不检索」没有机械执行者，只能由入口文档的一句纪律承载。
    """
    problems: list[str] = []
    ignore = root / ".gitignore"
    if ignore.is_file():
        for line_no, line in enumerate(ignore.read_text(encoding="utf-8").splitlines(), 1):
            if ignores_process_dir(line):
                problems.append(f".gitignore:{line_no} 忽略了 .mozi/：交接包与证据不会跟着仓库走")
        # `.gitignore` 的写法不止一种：`*`、`**/artifacts` 这类规则只靠文本匹配看不出来。
        # 仓库有 git 就按 git 自己的语义再问一次；临时夹具树没有 git 时退回上面的前缀判定。
        if (root / ".git").exists() and not problems:
            probe = subprocess.run(
                ["git", "-C", str(root), "check-ignore", "-q", ".mozi/handoff/probe.md"],
                capture_output=True,
                check=False,
            )
            if probe.returncode == 0:
                problems.append(".gitignore 的规则实际忽略了 .mozi/handoff/：交接包不会跟着仓库走")
    entry = root / PROCESS_ENTRY
    if entry.is_file():
        text = entry.read_text(encoding="utf-8")
        missing = [word for word in PROCESS_RULE_WORDS if word not in text]
        if missing:
            problems.append(f"{PROCESS_ENTRY} 缺过程产物纪律：{'、'.join(missing)}")
    return problems

# 曾经的专装判据的野目录：不在清单里、不归任何检查管、每交付一次多一份。
# 判据载体是任务简报或 Agent Note，所以这个目录不该存在。
# `.mozi/` 入库，但只收三类文件：交接包、任务简报、用户要求留的证据。
# 白名单而不是黑名单：黑名单是按「被删文件的确切命名」写的，改名、换大小写、加后缀都能绕过；
# 而 report / plan / delivery-receipt 那些命名本来没有任何文档规定。
# 白名单按「文档承诺 agent 会写的落点」写，不按「此刻仓库里恰好存在的文件」写：
# 按现存文件反推时，clarify 与 mozi-improve 明写的两条交付路径都会让真仓库测试变红，
# 而另一条护栏又禁止把 clarify 改成白名单要的名字——两条护栏互斥。
PROCESS_ALLOWED = (
    re.compile(r"^\.mozi/handoff/[^/]+\.md$"),
    # 任务简报：判据就在里面的 ``## 完成判据`` 一节，`gate.py` 直接读它
    re.compile(r"^\.mozi/artifacts/[^/]+/brief\.md$"),
    # 交付证据：默认会话内，用户要求留证时才写
    re.compile(r"^\.mozi/artifacts/[^/]+/receipt\.json$"),
)
PROCESS_ALLOWED_HINT = "`.mozi/handoff/<名>.md`、`.mozi/artifacts/<主题>/brief.md`、`.mozi/artifacts/<主题>/receipt.json`"
# 任意层级名为 acceptance 的目录都是同一个旁路台账，不管它出现在根还是 .mozi 下
LEGACY_DIR_NAME = "acceptance"


def legacy_dir_problems(root: Path) -> list[str]:
    """任意层级都不得出现 `acceptance/`：它的存在前提已经消失（判据载体是任务简报）。

    只判根目录时，`.mozi/acceptance/` 换个位置就能复活同一个东西。
    """
    problems: list[str] = []
    for path in sorted(root.rglob(LEGACY_DIR_NAME)):
        if not path.is_dir() or SKIP_DIRS.intersection(path.parts):
            continue
        problems.append(
            f"{relative(path, root)}/ 仍然存在：判据载体是任务简报或 Agent Note，这个目录不归任何检查管"
        )
    return problems


# 技能文档里承诺的落点：`<...>` 是占位符，替换成 x 后必须落在白名单内
# 任何 `.mozi/<目录>/<文件>` 都算承诺：只认 artifacts|handoff 时，文档里约定一个新目录
# （下一个 `acceptance/` 的形态）不会被发现。
# 目录段不设字符集：新目录可能叫 `Acceptance/`、`drafts_v2/`。限定小写字母数字连字符时，
# 下一个「acceptance/」换个大小写就能复活，而判据写的是「任意 `.mozi/<新目录>/`」。
DOCUMENTED_ARTIFACT = re.compile(r"`(\.mozi/[^`/\s]+/[^`]+)`")
# 「不要写 `<路径>`」是禁止而不是承诺。判据是**紧邻**：禁止词与该路径之间最多隔一个动词，
# 不能按整行子串判——`mozi-improve` 那行末尾有「别为它单独造一份简报」，整行跳过会让
# 该行自己承诺的落点失去检查（B/C 都实测到这个漏）。
# 禁止句有很多自然写法：「不要写 X」「禁止把中间稿写到 X」「别把 report 落在 X」。
# 只允许「禁止词 + 至多一个动词」时，后两种会被当成承诺而误报（第 6 轮实测）。
DOCUMENTED_FORBIDDEN = re.compile(
    r"(?:不要|禁止|不得|别|勿|严禁)"
    r"(?:\s*(?:把|将)[^，。；：`]{0,20})?"
    r"(?:\s*(?:写|建|落|放|存|创建|写进|写至|放进|放在|落在|留在|存到|落到))*"
    r"\s*(?:到|进|在|于)?\s*$"
)


def documented_artifact_landings(root: Path) -> list[str]:
    """文档承诺写入 `.mozi/` 的路径，必须真的被白名单接受。

    白名单收紧时最容易发生的事：护栏挡住了执行态文件，顺带把文档承诺的正当产物也挡了。
    `clarify` 的简报、`mozi-improve` 的候选清单都是这种情况——文档说「写到这里」，
    而写入会被仓库侧检查判违规。这里把两边对账。
    """
    skills = root / "skills"
    if not skills.is_dir():
        return []
    problems: list[str] = []
    for path in sorted(skills.rglob("*.md")):
        if SKIP_DIRS.intersection(path.parts):
            continue
        for line_no, line, in_code in check_cli.iter_markdown_lines(path.read_text(encoding="utf-8")):
            if in_code:
                continue
            for match in DOCUMENTED_ARTIFACT.finditer(line):
                documented = match.group(1)
                if DOCUMENTED_FORBIDDEN.search(line[: match.start()]):
                    continue
                probe = re.sub(r"<[^>]*>", "x", documented)
                if any(pattern.match(probe) for pattern in PROCESS_ALLOWED):
                    continue
                problems.append(
                    f"{relative(path, root)}:{line_no} 承诺写到 {documented}，但它不在 `.mozi/` 白名单内"
                    f"（只收 {PROCESS_ALLOWED_HINT}）：照文档写会被本检查判违规"
                )
    return problems


def tracked_forbidden_artifacts(root: Path) -> list[str]:
    """`.mozi/` 下被 Git 跟踪的文件必须在白名单内。

    `PARALLEL.md` 写「report 一律不落盘」，`clarify` 写「不写 FRD/设计/计划」，GATES 写
    receipt 只在用户要求留证时写。落盘一旦进了提交，读者会把文件里的 PASS 当验收；
    所以这里判 Git 的跟踪状态（磁盘上的临时稿不算违规），且只放行三类有归属的文件。
    """
    if not (root / ".git").exists():
        return []  # 临时夹具树没有 Git：这里判不了，不猜
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", ".mozi"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return [f"git ls-files .mozi 失败：{result.stderr.strip()[:80]}"]
    return [
        f"{path} 被 Git 跟踪但不在 `.mozi/` 白名单内（只收 {PROCESS_ALLOWED_HINT}）"
        for path in result.stdout.split("\0")
        if path and not any(pattern.match(path) for pattern in PROCESS_ALLOWED)
    ]


GATE_MINIMAL = (
    "MIN_EVIDENCE_CHARS = 12\n"
    "REASONS = (\n"
    "    \"bad-criteria\",\n"
    "    \"changed-during-check\",\n"
    ")\n"
)

GATES_OK = (
    "# 交付证据门禁\n\n## 四段合同\n\nA B C D。\n\n## 分级与豁免\n\n"
    "`grade`、`grade_reason`、`downgrade_by`、`exemption`；`grade != full` 写「已按豁免交付」。\n\n"
    "## receipt 形态\n\n`judgement` `candidate` `scope` `dispatch` `run_id` `worktree` `dispatched_at`；"
    "`expect`，证据至少 12 个字符。\n\n"
    "## 候选与失效\n\n`bad-criteria`、`changed-during-check`。\n\n## 预算与停止\n\n"
    "`fix_rounds` `redispatch` `env_retries`；派发带 `TIMEBOX`。\n\n"
    "## 门禁命令与退出码\n\n`gate.py`；退出码 `0` 通过、`1` 拒绝、`2` 用法错误。\n\n"
    "## 交付报告与落盘\n\n独立性标「声明级」，不得写成已核实。\n"
)

def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build(root: Path) -> None:
    """造一棵最小的合法发布树。"""
    write(root / "docs/mozi/MEMORY.md", "# MEMORY\n\n直接回应。\n")
    write(root / "skills/misc/demo/SKILL.md", SKILL_OK)
    write(root / "README.md", "# 演示\n\n见 [`MEMORY.md`](docs/mozi/MEMORY.md)。\n")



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

    def test_playbook_without_contract_fails(self) -> None:
        """playbook 只有标题：路由可疑时读者不知道不该走这里，也不知道何时算做完。"""
        write(self.root / "skills/misc/demo/playbooks/bare.md", "# 裸 playbook\n\n适用于：演示。\n")
        problems = playbook_contract_problems(self.root)
        self.assertIn("skills/misc/demo/playbooks/bare.md 缺少以「不适用：」开头的契约行", problems)
        self.assertIn("skills/misc/demo/playbooks/bare.md 缺少以「完成判据：」开头的契约行", problems)
        self.assertIn("skills/misc/demo/playbooks/bare.md 缺少以「证据：」开头的契约行", problems)

    def test_playbook_with_contract_passes(self) -> None:
        write(self.root / "skills/misc/demo/playbooks/real.md", PLAYBOOK_OK)
        self.assertEqual(playbook_contract_problems(self.root), [])

    def test_development_playbooks_require_closed_loop(self) -> None:
        """功能与修复不能只写实现后验证，必须留下先红、独立审查和复验门。"""
        feature = (REPO / "skills/mozi/mozi-mode/playbooks/feature.md").read_text(encoding="utf-8")
        bug_fix = (REPO / "skills/mozi/mozi-mode/playbooks/bug-fix.md").read_text(encoding="utf-8")
        refactor = (REPO / "skills/mozi/mozi-mode/playbooks/refactor.md").read_text(encoding="utf-8")
        for name, text in (("feature", feature), ("bug-fix", bug_fix)):
            with self.subTest(playbook=name):
                lines = text.splitlines()
                self.assertTrue(any("失败" in line and "skip: <理由>" in line for line in lines))
                self.assertTrue(any("非作者" in line and ("复审" in line or "review" in line) for line in lines))
                self.assertTrue(any("复验" in line for line in lines))
        self.assertTrue(any("非作者" in line and "review" in line for line in refactor.splitlines()))
        self.assertTrue(any("重跑" in line for line in refactor.splitlines()))

    def test_skill_declares_tdd_and_review_gate(self) -> None:
        text = (REPO / "skills/mozi/mozi-mode/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("默认走 TDD", text)
        self.assertIn("无独立审查者时", text)

    def test_playbook_missing_applicability_fails(self) -> None:
        write(
            self.root / "skills/misc/demo/playbooks/no-scope.md",
            "# 无范围\n\n不适用：无 → 其他。\n完成判据：演示。\n证据：输出。\n",
        )
        self.assertIn(
            "skills/misc/demo/playbooks/no-scope.md 缺少「适用于：」一行",
            playbook_contract_problems(self.root),
        )

    def test_playbook_without_routing_case_fails(self) -> None:
        write(self.root / "skills/mozi/mozi-mode/playbooks/bug-fix.md", PLAYBOOK_OK)
        write(self.root / "tests/routing_cases.tsv", "")
        self.assert_reports("playbook 没有路由用例：skills/mozi/mozi-mode/playbooks/bug-fix.md")

    def test_routing_case_to_missing_playbook_fails(self) -> None:
        write(self.root / "skills/mozi/mozi-mode/playbooks/bug-fix.md", PLAYBOOK_OK)
        write(self.root / "tests/routing_cases.tsv", "修 bug\tghost\n")
        self.assert_reports("指向不存在的 playbook：ghost.md")

    def test_duplicate_routing_request_fails(self) -> None:
        write(self.root / "skills/mozi/mozi-mode/playbooks/bug-fix.md", PLAYBOOK_OK)
        write(self.root / "tests/routing_cases.tsv", "修 bug\tbug-fix\n修 bug\tbug-fix\n")
        self.assert_reports("请求重复")

    def test_covered_playbook_passes(self) -> None:
        write(self.root / "skills/mozi/mozi-mode/playbooks/bug-fix.md", PLAYBOOK_OK)
        write(self.root / "tests/routing_cases.tsv", "# 说明\n修 bug\tbug-fix\n")
        self.assertEqual(release_surface_problems(self.root), [])

    def test_valid_tree_has_no_problems(self) -> None:
        self.assertEqual(release_surface_problems(self.root), [])

    def test_skill_name_mismatch_fails(self) -> None:
        write(self.root / "skills/misc/demo/SKILL.md", "---\nname: other\ndescription: 示例技能。\n---\n\n# demo\n")
        self.assert_reports("与目录名不一致")

    def test_skill_missing_frontmatter_fails(self) -> None:
        write(self.root / "skills/misc/demo/SKILL.md", "# demo\n")
        self.assert_reports("缺少 frontmatter")

    def test_skill_description_budget_fails(self) -> None:
        write(self.root / "skills/misc/demo/SKILL.md", f"---\nname: demo\ndescription: {'字' * 201}\n---\n\n# demo\n")
        self.assert_reports("超过 200")

    def test_playbook_line_budget_fails(self) -> None:
        write(self.root / "skills/misc/demo/playbooks/long.md", "\n".join(f"第 {i} 行" for i in range(41)) + "\n")
        self.assert_reports("超过 40")

    def test_relay_missing_block_fails(self) -> None:
        """转场包少一块，接收方就少一句该写的内容，而没人会当场失败。"""
        write(self.root / RELAY_DOC, relay_doc(drop_block="1"))
        self.assert_reports("模板缺第「1 需求合同」块")

    def test_relay_block_with_wrong_name_fails(self) -> None:
        """块名与编号不成对也算缺：`4 依赖` 不是第 4 块，接收方会照错的写。"""
        write(self.root / RELAY_DOC, relay_doc(rename_block=("4", "依赖")))
        self.assert_reports("模板缺第「4 环境」块")

    def test_relay_block_mentioned_in_prose_does_not_count(self) -> None:
        """散文里提一句「4 环境」不算写了第 4 块，内联五行的 1–5 也不算：模板只认围栏内。"""
        doc = relay_doc(drop_block="4") + "\n交付方的 4 环境差别很大。\n"
        write(self.root / RELAY_DOC, doc)
        self.assert_reports("模板缺第「4 环境」块")

    def test_relay_inline_discipline_cannot_impersonate_template(self) -> None:
        """内联五行纪律也是 1–5 编号：删掉模板 1–5 时，整文件扫编号会静默通过。"""
        write(self.root / RELAY_DOC, relay_doc(drop_blocks={"1", "2", "3", "4", "5"}))
        self.assert_reports("模板缺第「1 需求合同」块")

    def test_relay_step_count_fails(self) -> None:
        """删掉五步里的一步，整文件子串匹配发现不了；按小节数步骤才行。"""
        write(self.root / RELAY_DOC, relay_doc(drop_step=("## 交出方五步", 2)))
        self.assert_reports("「交出方五步」有 4 步，应为 5")

    def test_relay_order_inverted_fails(self) -> None:
        """把过界写在最后一步之前，包就不在 push/bundle 的范围里。"""
        write(self.root / RELAY_DOC, relay_doc(swap_order=True))
        self.assert_reports("过界必须是唯一且最后一步")

    def test_relay_giver_order_inverted_fails(self) -> None:
        """三步小节改对了、五步小节仍是旧顺序时，读者照五步做还是把包留在过界之后。"""
        write(self.root / RELAY_DOC, relay_doc(giver_order="old"))
        self.assert_reports("「交出方五步」里过界必须是唯一且最后一步")

    def test_relay_minimum_unfenced_fails(self) -> None:
        """五行纪律去掉围栏就失去「整块复制」的用途，而子串判定照样通过。"""
        write(self.root / RELAY_DOC, relay_doc(unfence_minimum=True))
        self.assert_reports("不在 ```text 围栏里")

    def test_relay_order_section_missing_fails(self) -> None:
        """整节删掉时，`先提交` 之类的话还在别处出现，子串匹配发现不了。"""
        write(self.root / RELAY_DOC, relay_doc(drop_section=RELAY_ORDER_SECTION))
        self.assert_reports("缺「提交、写包、再过界」一节")

    def test_relay_deleted_without_pointers_fails(self) -> None:
        """整份规程连指针一起删：只看 SKILL 的引用就静默放行，转场照旧有损。"""
        write(self.root / RELAY_POINTERS[0], "# 交接\n\n适用于：交接。\n")
        write(self.root / WORKFLOW_SKILL, SKILL_OK)
        self.assert_reports(f"{RELAY_DOC} 不存在")

    def test_process_ignored_by_glob_fails(self) -> None:
        """`.mozi/*` 与 `/.mozi/artifacts/` 是同一种失效，不能只拦住整行等于 `.mozi`。"""
        write(self.root / ".gitignore", ".mozi/*\n")
        self.assert_reports("忽略了 .mozi/")

    def test_legacy_acceptance_dir_fails(self) -> None:
        """`acceptance/` 是专装判据的野目录：重建它就等于恢复旁路台账。"""
        write(self.root / "acceptance/2026-01-01-x.md", "# 判据\n")
        self.assert_reports("acceptance/ 仍然存在")

    def git_track(self, *paths: str) -> None:
        for command in (
            ("init", "-q"),
            ("add", "."),
            ("-c", "user.email=t@e", "-c", "user.name=t", "commit", "-qm", "base"),
        ):
            subprocess.run(["git", "-C", str(self.root), *command], capture_output=True, check=False)
        for path in paths:
            subprocess.run(["git", "-C", str(self.root), "add", "-f", path], capture_output=True, check=False)

    def test_tracked_worker_report_fails(self) -> None:
        """worker report 被 Git 跟踪：后来者会把文件里的 PASS 当成已验收。"""
        write(self.root / ".mozi/artifacts/audit/b1-report.md", "# B\n\nPASS\n")
        self.git_track(".mozi/artifacts/audit/b1-report.md")
        self.assert_reports("不在 `.mozi/` 白名单内")

    def test_tracked_names_that_used_to_slip_fail(self) -> None:
        """白名单拦的是「不在名单里」，不是「像被删掉的那几个名字」。

        上一版按 `^delivery-receipt` 匹配，而路径恒以 `.mozi/` 开头，那条永远不命中；
        `report.md`、大写后缀同样绕过。这些都必须红。
        """
        for rel in (
            ".mozi/artifacts/delivery-receipt-c0727be.json",
            ".mozi/artifacts/x/report.md",
            ".mozi/artifacts/x/B1-REPORT.MD",
            ".mozi/artifacts/evidence-gates/2026-10-24-plan.md",
        ):
            with self.subTest(path=rel):
                self._tmp.cleanup()
                self._tmp = tempfile.TemporaryDirectory()
                self.root = Path(self._tmp.name)
                build(self.root)
                write(self.root / rel, "x\n")
                self.git_track(rel)
                self.assert_reports("不在 `.mozi/` 白名单内")

    def test_allowed_process_files_pass(self) -> None:
        """三类白名单文件是正常交付产物，不该被拦。"""
        for rel in (
            ".mozi/handoff/2026-10-26-topic.md",
            ".mozi/artifacts/topic/brief.md",
            ".mozi/artifacts/topic/receipt.json",
        ):
            with self.subTest(path=rel):
                self._tmp.cleanup()
                self._tmp = tempfile.TemporaryDirectory()
                self.root = Path(self._tmp.name)
                build(self.root)
                write(self.root / rel, "{}\n")
                self.git_track(rel)
                self.assertEqual(tracked_forbidden_artifacts(self.root), [])

    def test_untracked_worker_report_passes(self) -> None:
        """磁盘上的临时稿不算违规：判的是跟踪状态，不是目录内容。"""
        write(self.root / ".mozi/artifacts/audit/b1-report.md", "# B\n\nPASS\n")
        self.assertEqual(tracked_forbidden_artifacts(self.root), [])

    def test_gates_carrier_branch_reverted_fails(self) -> None:
        """把载体第三分支改回「不开 receipt」：那等于自授权跳过 D。"""
        write(self.root / "skills/mozi/mozi-mode/GATES.md", "# 门禁\n\n判据载体：brief 或 Note。\n")
        self.assert_reports("GATES.md 缺「无持久载体，未过 D」")

    def test_process_entry_landing_reverted_fails(self) -> None:
        """入口文档写回「证据与中间稿在 artifacts/」：白名单拒绝那个落点。"""
        write(
            self.root / PROCESS_ENTRY,
            "# 入口\n\n## 过程产物\n\n证据与中间稿在 `.mozi/artifacts/`。入库、不进检索。\n",
        )
        self.assert_reports("那是白名单拒绝的落点")

    def test_forbidden_word_far_from_path_does_not_exempt(self) -> None:
        """「别为它单独造一份简报」出现在行尾，不该让行首那个落点免检（B/C 都实测到这个漏）。"""
        write(
            self.root / "skills/misc/demo/SKILL.md",
            SKILL_OK + "\n写到 `.mozi/artifacts/demo/report.md`，别为它单独造一份 brief。\n",
        )
        self.assert_reports("不在 `.mozi/` 白名单内")

    def test_natural_prohibition_forms_are_exempt(self) -> None:
        """禁止句有很多自然写法，只允许「禁止词+一个动词」会把它们误报成承诺。"""
        write(
            self.root / "skills/misc/demo/SKILL.md",
            SKILL_OK
            + "\n禁止把中间稿写到 `.mozi/drafts/plan.md`。\n"
            + "别把 worker report 落在 `.mozi/artifacts/x/report.md`。\n"
            + "不得把中间稿写进 `.mozi/artifacts/x/plan.md`。\n",
        )
        self.assertEqual(documented_artifact_landings(self.root), [])

    def test_documented_runtime_dir_in_prose_is_reported(self) -> None:
        """散文（不带反引号）里提到的新目录同样要报：copy 不会建出它。"""
        write(self.root / "skills/misc/demo/SKILL.md", SKILL_OK + "\n报告放 .mozi/Notes 目录下。\n")
        write(self.root / "manifest.json", json.dumps({"managed": [], "seeded": [], "directories": []}))
        self.assert_reports(".mozi/Notes/ 没有在 manifest.json 的 directories 里声明")

    def test_uppercase_new_directory_fails(self) -> None:
        """目录名不受字符集限制：`.mozi/Notes/` 与 `.mozi/notes/` 在 macOS 上是同一个目录。"""
        write(self.root / "skills/misc/demo/SKILL.md", SKILL_OK + "\n写到 `.mozi/Notes/plan.md`。\n")
        self.assert_reports("不在 `.mozi/` 白名单内")

    def test_documented_landing_outside_whitelist_fails(self) -> None:
        """文档承诺写到白名单外：收紧白名单时最容易误伤这类正当产物。"""
        write(
            self.root / "skills/misc/demo/SKILL.md",
            SKILL_OK + "\n报告写到 `.mozi/artifacts/demo/<yyyy-mm-dd>-report.md`。\n",
        )
        self.assert_reports("不在 `.mozi/` 白名单内")

    def test_documented_landing_inside_whitelist_passes(self) -> None:
        write(
            self.root / "skills/misc/demo/SKILL.md",
            SKILL_OK + "\n简报写到 `.mozi/artifacts/<主题>/brief.md`，证据写到 `.mozi/handoff/<名>.md`。\n",
        )
        self.assertEqual(documented_artifact_landings(self.root), [])

    def test_nested_acceptance_dir_fails(self) -> None:
        """`.mozi/acceptance/` 换个位置就复活同一个旁路台账。"""
        write(self.root / ".mozi/acceptance/x.md", "# 判据\n")
        self.assert_reports(".mozi/acceptance/ 仍然存在")

    def test_process_ignored_subdirectory_fails(self) -> None:
        """只忽略 `.mozi/artifacts/` 同样让证据不跟仓库走：子目录前缀必须判到。

        这条单独存在，是因为只写 `.mozi/*` 的夹具删掉前缀判定后仍然全绿——它测不到子目录。
        """
        write(self.root / ".gitignore", "/.mozi/artifacts/\n")
        self.assert_reports("忽略了 .mozi/")

    def test_relay_not_linked_from_handoff_fails(self) -> None:
        """handoff 不指向 RELAY：交出方按旧 playbook 组包，跨 harness 时照旧有损。"""
        body = "# 转场\n\n" + "".join(f"{item}\n" for item in RELAY_BLOCKS)
        write(self.root / WORKFLOW_SKILL, SKILL_OK + "\n见 [RELAY](./RELAY.md)。\n")
        write(self.root / RELAY_DOC, body + "先提交。复述。声明缺口。落成 `.mozi/handoff/`。\n")
        write(self.root / RELAY_POINTERS[0], "# 交接\n\n适用于：交接。\n")
        self.assert_reports("没有指向 RELAY.md")

    def test_ignored_process_dir_fails(self) -> None:
        """`.mozi/` 被忽略：交接包与证据不跟仓库走，换机器就整包消失。"""
        write(self.root / ".gitignore", "/.mozi/\n")
        self.assert_reports("忽略了 .mozi/")

    def test_undeclared_runtime_directory_fails(self) -> None:
        """文档让接手人往 `.mozi/handoff/` 写文件，清单没声明这个目录就建不出来。"""
        write(self.root / "skills/misc/demo/playbooks/handoff.md", "# 交接\n\n落成文件到 `.mozi/handoff/` 下。\n")
        write(self.root / "manifest.json", json.dumps({"managed": [], "seeded": [], "directories": []}))
        self.assert_reports("提到的 .mozi/handoff/ 没有在 manifest.json 的 directories 里声明")

    def test_declared_runtime_directory_passes(self) -> None:
        write(self.root / "skills/misc/demo/playbooks/handoff.md", "# 交接\n\n落成文件到 `.mozi/handoff/` 下。\n")
        write(
            self.root / "manifest.json",
            json.dumps({"managed": [], "seeded": [], "directories": [".mozi/handoff"]}),
        )
        self.assertEqual(undeclared_runtime_directories(self.root), [])

    def test_skill_pointing_at_repo_tests_fails(self) -> None:
        """技能里写 `tests/`：目标项目没有这个目录，指令跑不动。"""
        write(self.root / "skills/misc/demo/playbooks/check.md", "# 自检\n\n跑 `tests/test_release_surface.py` 里的检查。\n")
        self.assert_reports("技能指向只在墨子仓库成立的 tests/")

    def test_seeded_knowledge_outside_local_fails(self) -> None:
        """知识文件散回 `docs/mozi/` 根：目标项目看不出哪些归自己。"""
        write(self.root / "manifest.json", json.dumps({"seeded": ["docs/mozi/MEMORY.md"]}))
        self.assert_reports("seeded 的知识文件必须放在 docs/mozi/local/ 下：docs/mozi/MEMORY.md")

    def test_retired_overlapping_seeded_fails(self) -> None:
        write(
            self.root / "manifest.json",
            json.dumps({"seeded": ["docs/mozi/local/MEMORY.md"], "retired": ["docs/mozi/local/MEMORY.md"]}),
        )
        self.assert_reports("retired 与现行条目重叠")

    def test_local_seeded_passes(self) -> None:
        write(self.root / "manifest.json", json.dumps({"seeded": ["docs/mozi/local/MEMORY.md"]}))
        self.assertEqual(manifest_layer_problems(self.root), [])

    def test_budget_statement_stale_fails(self) -> None:
        """阈值改了而文档没跟上：发布给目标项目的数值就是错的。"""
        write(
            self.root / BUDGET_DOC,
            "# 编写技能\n\n`SKILL.md` ≤150 行、每个 playbook ≤41 行、根目录规程 ≤200 行、`description` ≤200 字。\n",
        )
        self.assert_reports("缺「40 行」或与常量 PLAYBOOK_MAX_LINES 不一致")

    def test_budget_statement_present_passes(self) -> None:
        write(
            self.root / BUDGET_DOC,
            "# 编写技能\n\n`SKILL.md` ≤150 行、每个 playbook ≤40 行、根目录规程 ≤200 行、`description` ≤200 字。\n",
        )
        self.assertEqual(budget_statement_problems(self.root), [])

    def test_lessons_closed_set_must_match_check_constants(self) -> None:
        write(
            self.root / "docs/mozi/local/LESSONS.md",
            "# LESSONS\n\n来源为闭集：缺陷、更优做法 ｜ 执行者: <check|test|doc>\n",
        )
        self.assert_reports("缺「用户纠正」或与常量 LESSON_SOURCES 不一致")

    def test_broken_link_outside_knowledge_fails(self) -> None:
        write(self.root / "README.md", "# 演示\n\n见 [不存在](nope.md)。\n")
        self.assert_reports("断链 README.md")

    def test_orphan_playbook_fails(self) -> None:
        write(self.root / "skills/misc/demo/SKILL.md", SKILL_OK)
        write(self.root / "skills/misc/demo/playbooks/extra.md", PLAYBOOK_OK)
        self.assert_reports("在 SKILL.md 里没有入口：skills/misc/demo/playbooks/extra.md")

    def test_playbook_link_to_missing_file_fails(self) -> None:
        write(
            self.root / "skills/misc/demo/SKILL.md",
            SKILL_OK + "\n| 任务 | [gone](./playbooks/gone.md) |\n",
        )
        self.assert_reports("链接到不存在的 playbook：gone.md")

    def test_indexed_playbook_passes(self) -> None:
        write(
            self.root / "skills/misc/demo/SKILL.md",
            SKILL_OK + "\n| 任务 | [real](./playbooks/real.md) |\n",
        )
        write(self.root / "skills/misc/demo/playbooks/real.md", PLAYBOOK_OK)
        self.assertEqual(release_surface_problems(self.root), [])

    def test_cross_skill_playbook_to_missing_target_fails(self) -> None:
        write(
            self.root / "skills/misc/mode/SKILL.md",
            "---\nname: mode\ndescription: 示例模式技能。\n---\n\n# mode\n\n| 任务 | [gone](../demo/playbooks/gone.md) |\n",
        )
        self.assert_reports("跨技能 playbook 引用不存在：misc/demo/playbooks/gone.md")

    def test_cross_skill_playbook_to_existing_target_passes(self) -> None:
        write(
            self.root / "skills/misc/demo/SKILL.md",
            SKILL_OK + "\n| 任务 | [修复](./playbooks/bug-fix.md) |\n",
        )
        write(
            self.root / "skills/misc/mode/SKILL.md",
            "---\nname: mode\ndescription: 示例模式技能。\n---\n\n# mode\n\n| 任务 | [修复](../demo/playbooks/bug-fix.md) |\n",
        )
        write(self.root / "skills/misc/demo/playbooks/bug-fix.md", PLAYBOOK_OK)
        self.assertEqual(release_surface_problems(self.root), [])

    def test_link_to_note_record_fails(self) -> None:
        """发布出去的文档链接到记录：源仓库里通得过，到了目标项目就是断链。"""
        record = self.root / "docs/mozi/agent-notes/implemented/process/2026-10-20-x.md"
        write(record, "# Agent Note: 示例\n\nStatus: implemented\n")
        write(self.root / "docs/mozi/MEMORY.md", "# MEMORY\n\n见 [记录](agent-notes/implemented/process/2026-10-20-x.md)。\n")
        self.assert_reports("链接到 Agent Note 记录")


    def test_note_linking_to_note_passes(self) -> None:
        """记录自己之间互相引用是正常的（取代标记就靠它）。"""
        first = self.root / "docs/mozi/agent-notes/implemented/process/2026-10-20-a.md"
        second = self.root / "docs/mozi/agent-notes/implemented/process/2026-10-20-b.md"
        write(second, "# Agent Note: 乙\n\nStatus: implemented\n")
        write(first, "# Agent Note: 甲\n\nStatus: implemented\n\n> 取代：[乙](2026-10-20-b.md) — 完全取代\n")
        self.assertEqual(release_surface_problems(self.root), [])


    def test_autonomy_missing_push_gate_fails(self) -> None:
        """自主度缺「push 等确认」：agent 会直接 push 到共享分支，不可逆。"""
        write(
            self.root / COMMIT_GATE_SKILL,
            SKILL_OK + f"\n{AUTONOMY_HEADING}\n\n- 可逆操作直接做，不逐项请示：改代码、跑测试、本地提交。\n",
        )
        problems = commit_push_gate_problems(self.root)
        self.assertIn(f"{COMMIT_GATE_SKILL} 自主度缺少「push 等确认」的闸门", problems)
        self.assertIn(f"{COMMIT_GATE_SKILL} 自主度缺少「本地提交是草稿」的定位", problems)

    def test_autonomy_with_push_gate_passes(self) -> None:
        """本地提交直接做 + push 等确认：两层同时成立才算通过。"""
        write(
            self.root / COMMIT_GATE_SKILL,
            SKILL_OK
            + f"\n{AUTONOMY_HEADING}\n\n- 可逆操作直接做，不逐项请示：改代码、跑测试、本地提交（未推送）。提交是廉价草稿。\n- 不可逆操作先停下确认：push 到共享分支、force-push。\n",
        )
        write(self.root / COMMIT_GATE_ENTRY, f"# AGENTS\n\n{DISCIPLINE_HEADING}\n\n1. 本地逐片提交；push 前先经任务发起人确认。\n")
        self.assertEqual(commit_push_gate_problems(self.root), [])

    def test_minimal_discipline_without_push_gate_fails(self) -> None:
        """最低纪律没写 push 闸门：不装技能的 harness 就会把草稿历史直接推送。"""
        write(self.root / COMMIT_GATE_ENTRY, f"# AGENTS\n\n{DISCIPLINE_HEADING}\n\n1. 本地逐片提交。\n")
        self.assertEqual(
            commit_push_gate_problems(self.root),
            [f"{COMMIT_GATE_ENTRY} 的任务纪律缺少「push 前等任务发起人确认」"],
        )

    def test_clarify_brief_missing_field_fails(self) -> None:
        """主简报少一样字段：执行阶段就没有可逐条对勾的需求合同。"""
        write(self.root / CLARIFY_PLAYBOOK, "# 澄清\n\n落盘到 `.mozi/artifacts/<主题>/brief.md`。\n")
        problems = brief_contract_problems(self.root)
        self.assertIn(f"{CLARIFY_PLAYBOOK} 缺主简报字段「目标（一句话）」", problems)
        self.assertIn(f"{CLARIFY_PLAYBOOK} 缺三条件落盘阈值「{BRIEF_THRESHOLD}」", problems)

    def test_clarify_brief_gains_dispatch_fields_fails(self) -> None:
        """派发字段渗进 clarify：需求合同变成第二份执行清单。"""
        body = (
            "# 澄清\n\n"
            + "\n".join(f"- {field}" for field in BRIEF_FIELDS)
            + f"\n\n{BRIEF_THRESHOLD}\n\n{BRIEF_BRIEF_PATH}\n\n一页纸，不写 FRD/设计/计划。\n\n"
            + "派发时补 SCOPE：worktree 路径。\n"
        )
        write(self.root / CLARIFY_PLAYBOOK, body)
        self.assertIn("执行信息归并行规程", "\n".join(brief_contract_problems(self.root)))

    def test_root_doc_line_budget_fails(self) -> None:
        """根目录规程不受 40 行约束，但必须有上限，否则就是免检通道。"""
        write(self.root / "skills/misc/demo/PARALLEL.md", "\n".join(f"第 {i} 行" for i in range(201)) + "\n")
        self.assertIn(f"超过 {ROOT_DOC_MAX_LINES}", "\n".join(root_doc_problems(self.root)))

    def test_root_doc_within_budget_passes(self) -> None:
        write(self.root / "skills/misc/demo/PARALLEL.md", "\n".join(f"第 {i} 行" for i in range(120)) + "\n")
        self.assertEqual(root_doc_problems(self.root), [])

    def test_root_doc_budget_is_wired_into_release_surface(self) -> None:
        """根目录规程超预算必须让真实仓库的发布面失败，而不是只被单测直接调用。"""
        write(self.root / "skills/misc/demo/LONG.md", "\n".join(f"第 {i} 行" for i in range(201)) + "\n")
        self.assertIn("超过 200", "\n".join(release_surface_problems(self.root)))

    def test_audit_skill_missing_confirmation_gate_fails(self) -> None:
        write(
            self.root / "skills/mozi/mozi-improve/SKILL.md",
            "---\nname: mozi-improve\ndescription: 改善架构、找重构机会。\n---\n\n# x\n\n边界：review、refactor。\n",
        )
        problems = audit_skill_contract_problems(self.root)
        self.assertIn("缺少确认门「停下等确认」", "\n".join(problems))
        self.assertIn("缺少确认门「不改代码」", "\n".join(problems))

    def test_audit_skill_missing_trigger_fails(self) -> None:
        write(
            self.root / "skills/mozi/mozi-improve/SKILL.md",
            "---\nname: mozi-improve\ndescription: 一个审计技能。\n---\n\n# x\n\n停下等确认、不改代码；边界 review、refactor。\n",
        )
        self.assertIn("description 缺少触发词「改善架构」", "\n".join(audit_skill_contract_problems(self.root)))

    def test_audit_skill_needs_confirmation_section(self) -> None:
        write(
            self.root / "skills/mozi/mozi-improve/SKILL.md",
            "---\nname: mozi-improve\ndescription: 改善架构、找重构机会。\n---\n\n# x\n\n这是硬门，会停下等确认、不改代码；边界 review、refactor。\n",
        )
        self.assertIn("缺少「停下等确认」小节标题", "\n".join(audit_skill_contract_problems(self.root)))

    def test_audit_skill_must_be_model_invocable(self) -> None:
        write(
            self.root / "skills/mozi/mozi-improve/SKILL.md",
            "---\nname: mozi-improve\ndescription: 改善架构、找重构机会。\ndisable-model-invocation: true\n---\n\n# x\n\n### 5 停下等确认\n\n不改代码；边界 review、refactor。\n",
        )
        self.assertIn("disable-model-invocation 必须是 false", "\n".join(audit_skill_contract_problems(self.root)))

    def test_audit_skill_verdict_table_fails(self) -> None:
        write(
            self.root / "skills/mozi/mozi-improve/SKILL.md",
            "---\nname: mozi-improve\ndescription: 改善架构、找重构机会、提升代码质量、对标、替换。\n---\n\n# x\n\n### 6 停下等确认\n\n不改代码、不等于通过、全部执行、不执行；边界 review、refactor、bug-fix。\n",
        )
        write(self.root / "skills/mozi/mozi-improve/QUALITY.md", "# 质量\n\n## 改进判定\n\n达标。\n")
        problems = "\n".join(audit_skill_contract_problems(self.root))
        self.assertIn("缺少判定要素「有条件达标」", problems)
        self.assertIn("缺少判定要素「不自批」", problems)

    def test_audit_skill_routing_coverage_fails(self) -> None:
        for name in AUDIT_SKILLS:
            write(self.root / f"skills/mozi/{name}/SKILL.md", f"---\nname: {name}\ndescription: 示例。\n---\n")
        write(self.root / AUDIT_SKILL_ROUTING, "# 空表\n")
        self.assertIn("审计技能没有技能级路由用例：mozi-improve", "\n".join(skill_routing_case_problems(self.root)))

    def test_audit_skill_routing_required_scenarios_fail(self) -> None:
        for name in AUDIT_SKILLS:
            write(self.root / f"skills/mozi/{name}/SKILL.md", f"---\nname: {name}\ndescription: 示例。\n---\n")
        write(self.root / AUDIT_SKILL_ROUTING, "帮我改善架构\tmozi-improve\n")
        problems = "\n".join(skill_routing_case_problems(self.root))
        self.assertIn("缺少「参考」→「mozi-improve」场景", problems)
        self.assertIn("缺少「替换」→「mozi-improve」场景", problems)
        self.assertIn("缺少「重构机会」→「mozi-improve」场景", problems)
        self.assertIn("缺少「正确性」→「mozi-improve」场景", problems)
        self.assertIn("缺少「能不能上线」→「mozi-improve」场景", problems)

    def test_audit_skill_routing_to_missing_skill_fails(self) -> None:
        for name in AUDIT_SKILLS:
            write(self.root / f"skills/mozi/{name}/SKILL.md", f"---\nname: {name}\ndescription: 示例。\n---\n")
        write(self.root / AUDIT_SKILL_ROUTING, "帮我改善架构\tghost\n")
        self.assertIn("指向不存在的技能：ghost", "\n".join(skill_routing_case_problems(self.root)))

    def test_real_audit_skills_pass_their_contracts(self) -> None:
        self.assertEqual(audit_skill_contract_problems(REPO), [])
        self.assertEqual(skill_routing_case_problems(REPO), [])

    def test_parallel_doc_missing_brief_fields_fails(self) -> None:
        """brief 七项或状态机被删：规程只剩「可以并行」，没有可执行的工作单元与验收。"""
        trimmed = PARALLEL_OK.replace("GOAL：", "").replace("REPORT：", "").replace("未就绪", "")
        write(self.root / PARALLEL_DOC, trimmed)
        problems = "\n".join(parallel_doc_problems(self.root))
        self.assertIn(f"{PARALLEL_DOC} 缺「GOAL：」", problems)
        self.assertIn(f"{PARALLEL_DOC} 缺「REPORT：」", problems)
        self.assertIn(f"{PARALLEL_DOC} 缺「未就绪」", problems)

    def test_parallel_doc_missing_degradation_fails(self) -> None:
        """降级表缺一行：非 Git 项目要么被误导，要么退回共享目录并发写。"""
        write(self.root / PARALLEL_DOC, "# 并行\n\n## 两道准入\n\n第一道\n第二道\n\n派发决定 不派发原因 merge --no-ff\n\nGit，可建立可靠基线 → 并行。\n")
        problems = "\n".join(parallel_doc_problems(self.root))
        self.assertIn(f"{PARALLEL_DOC} 缺「修改串行」：", problems)
        self.assertIn(f"{PARALLEL_DOC} 缺「当前未适配该项目的隔离工作副本机制」：", problems)

    def test_parallel_doc_orphan_fails(self) -> None:
        """规程没人链接：文件在、入口没有，等于永不生效。"""
        write(self.root / PARALLEL_DOC, PARALLEL_OK)
        write(self.root / WORKFLOW_SKILL, SKILL_OK)
        self.assertIn(f"{WORKFLOW_SKILL} 没有链接 ./PARALLEL.md：", "\n".join(parallel_doc_problems(self.root)))

    def test_parallel_doc_linked_with_gates_passes(self) -> None:
        write(self.root / PARALLEL_DOC, PARALLEL_OK)
        write(self.root / WORKFLOW_SKILL, SKILL_OK + "\n见 [PARALLEL](./PARALLEL.md)。\n")
        write(
            self.root / "skills/mozi/mozi-mode/playbooks/feature.md",
            PLAYBOOK_OK + "3. 切完做依赖检查，按两道准入判定派发。\n",
        )
        self.assertEqual(parallel_doc_problems(self.root), [])

    def test_parallel_doc_accepts_cautious_wording_regression(self) -> None:
        """description 退回「慎重地使用子 agent」：与拆片后主动派发相反。"""
        write(self.root / PARALLEL_DOC, PARALLEL_OK)
        write(
            self.root / WORKFLOW_SKILL,
            "---\nname: demo\ndescription: 示例技能，慎重地使用子 agent。\n---\n\n# demo\n\n见 [PARALLEL](./PARALLEL.md)。\n",
        )
        self.assertIn("仍写「慎重」", "\n".join(parallel_doc_problems(self.root)))

    def test_gates_doc_missing_budget_fields_fails(self) -> None:
        """规程里漏掉预算或独立性措辞：读者会把「部分重试」与声明级独立性当成完整证据。"""
        trimmed = GATES_OK.replace("env_retries", "").replace("声明级", "")
        write(self.root / GATES_DOC, trimmed)
        write(self.root / GATE_SCRIPT, "# stub\n")
        write(self.root / WORKFLOW_SKILL, SKILL_OK + "\n见 [GATES](./GATES.md)。\n")
        problems = "\n".join(gates_doc_problems(self.root))
        self.assertIn(f"{GATES_DOC} 缺「env_retries」", problems)
        self.assertIn(f"{GATES_DOC} 缺「声明级」", problems)

    def test_gates_doc_orphan_fails(self) -> None:
        """规程没人链接：文件在、入口没有，四段合同永远不会被读到。"""
        write(self.root / GATES_DOC, GATES_OK)
        write(self.root / GATE_SCRIPT, "# stub\n")
        write(self.root / WORKFLOW_SKILL, SKILL_OK)
        self.assertIn(f"{WORKFLOW_SKILL} 没有链接 ./GATES.md：", "\n".join(gates_doc_problems(self.root)))

    def test_gates_doc_without_script_fails(self) -> None:
        """规程里的命令写到不存在的脚本：交付时照着跑会直接失败。"""
        write(self.root / GATES_DOC, GATES_OK)
        write(self.root / WORKFLOW_SKILL, SKILL_OK + "\n见 [GATES](./GATES.md)。\n")
        self.assertIn(f"{GATE_SCRIPT} 不存在", "\n".join(gates_doc_problems(self.root)))

    def test_delivery_playbook_without_gates_link_fails(self) -> None:
        """交付入口自写一套：bug-fix 只写「派非作者 review」，B/C 分工又分叉了。"""
        write(self.root / GATES_DOC, GATES_OK)
        write(self.root / GATE_SCRIPT, "# stub\n")
        write(self.root / WORKFLOW_SKILL, SKILL_OK + "\n见 [GATES](./GATES.md)。\n")
        write(self.root / "skills/mozi/mozi-mode/playbooks/bug-fix.md", PLAYBOOK_OK)
        self.assertIn(
            "skills/mozi/mozi-mode/playbooks/bug-fix.md 没有引用 GATES.md",
            "\n".join(gates_doc_problems(self.root)),
        )

    def test_gates_keyword_cheatsheet_fails(self) -> None:
        """关键词小抄：骨架词全在，但拒绝原因与 gate.py 不一致，必须失败。"""
        cheat = GATES_OK.replace("`changed-during-check`。", "原因若干。")
        write(self.root / GATES_DOC, cheat)
        write(self.root / GATE_SCRIPT, GATE_MINIMAL)
        write(self.root / WORKFLOW_SKILL, SKILL_OK + "\n见 [GATES](./GATES.md)。\n")
        self.assertIn(
            f"{GATES_DOC} 的拒绝原因清单缺 changed-during-check",
            "\n".join(gates_doc_problems(self.root)),
        )

    def test_gates_doc_threshold_must_match_the_constant(self) -> None:
        """阈值改了而文档没跟上：读者照旧数值写 receipt，门禁却按新值拒绝。"""
        stale = GATES_OK.replace("至少 12 个字符", "至少 8 个字符")
        write(self.root / GATES_DOC, stale)
        write(self.root / GATE_SCRIPT, GATE_MINIMAL)
        write(self.root / WORKFLOW_SKILL, SKILL_OK + "\n见 [GATES](./GATES.md)。\n")
        self.assertIn(
            "没写证据阈值「至少 12 个字符」",
            "\n".join(gates_doc_problems(self.root)),
        )

    def test_gates_doc_linked_with_contract_passes(self) -> None:
        write(self.root / GATES_DOC, GATES_OK)
        write(self.root / GATE_SCRIPT, GATE_MINIMAL)
        write(self.root / WORKFLOW_SKILL, SKILL_OK + "\n见 [GATES](./GATES.md)。\n")
        write(
            self.root / "skills/mozi/mozi-mode/playbooks/bug-fix.md",
            PLAYBOOK_OK + "5. 交付按 [GATES](../GATES.md) 派发 B/C 并跑门禁。\n",
        )
        for rel in GATES_REFERENCES:
            if rel.endswith(".md") and not (self.root / rel).is_file():
                write(self.root / rel, PLAYBOOK_OK + "5. 按 [GATES](../GATES.md) 交付。\n")
        self.assertEqual(gates_doc_problems(self.root), [])

    def test_this_repository_passes(self) -> None:
        """真实仓库的发布面必须干净：清单漂移与技能越界在这里失败。"""
        self.assertEqual(release_surface_problems(REPO), [])


if __name__ == "__main__":
    unittest.main()
