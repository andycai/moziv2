#!/usr/bin/env python3
"""mozi 发布入口：把 skills/ 下的技能链接到目标的 skills 目录，或把 manifest.json 列出的条目拷贝到目标目录。

四条命令互相独立，必须分开调用（示例见 `--help` 末尾）：

  python3 mozi.py status -t <目标目录>
  python3 mozi.py link   -t <目标目录>
  python3 mozi.py copy   -t <目标目录>
  python3 mozi.py unlink -t <目标目录>

技能是符号链接（源码只有一份，改源头即生效），落在目标的 `skills/` 子目录下；知识是
真实副本（目标项目拥有并改写自己的副本），按仓库相对路径落在目标目录。脚本住在 mozi
checkout 根，源固定为入口所在目录，因此在任意 cwd 下都能执行。

manifest.json 形态：顶层 `managed` 与 `seeded` 两个仓库相对路径数组。条目可以是文件，也可以是
目录（目录按整棵树展开，跳过隐藏文件）。`managed` 归上游所有：`status` 比内容，`copy` 直接
升级；`seeded` 归目标项目所有，只写一遍：`status` 只比存在性，`copy` 只在缺失时写入，`--force`
才覆盖。seeded 条目拷贝时还会剪掉上游专有片段（`<!-- seed:cut -->` 与 `<!-- /seed:cut -->`
之间的内容），只把说明性文字发布给目标项目。旧形态 `files`（或 v1 的 `knowledge.copied`）仍可读，
其中条目一律按 `managed` 处理。`retired` 是曾经发布过、现已搬到别处的目标路径：`copy` 先删掉目标上的这些旧副本再发布，
`status` 只把残留报成错误（退出 1），不擅自删文件。目标里的对应路径 = 目标目录 + 仓库相对路径。

四条命令都幂等，并接受 `--dry-run` 只报告将要做的动作。目标已与源一致时跳过；不一致时
报冲突并以退出码 1 结束，加 `--force` 才覆盖（会丢掉目标本地的改动）。`status` 只读，
从不改写，存在漂移时同样以 1 结束，可直接当门禁用。

`link` 建立新链接之前先清掉 `<目标目录>/skills` 里失效的符号链接（指向已不存在的路径，
例如旧 checkout 已搬家或被删的技能），这样陈旧链接不会挡路；仍然有效的链接不论指向哪里
都原样保留，`--dry-run` 只报告不删。
"""

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILLS_DIR = ROOT / "skills"
MANIFEST_PATH = ROOT / "manifest.json"
KNOWLEDGE_DIR = ROOT / "docs/mozi"

LIFECYCLES = ("proposed", "implemented", "rejected", "archived")
NOTE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*\.md$")
SKIP_PARTS = {".git", "node_modules", "__pycache__"}

# seeded 条目的剪裁标记：块内是上游专有内容（具体条目、仓库侧命令），不随发布出去
SEED_OPEN = "<!-- seed:cut -->"
SEED_CLOSE = "<!-- /seed:cut -->"

EXAMPLES = """常用命令（四条命令互相独立，必须分开调用）：

  python3 mozi.py status -t .agents
  python3 mozi.py link   -t .agents
  python3 mozi.py copy   -t ../目标项目

  status  只读比对目标与源，逐条报 missing / same / differs / foreign；同时检查清单与实际
          知识文件是否双向一致。有漂移或漏声明时退出码 1
  link    先清掉 <目标目录>/skills 里失效的链接，再把 skills/ 下的技能符号链接进去
  copy    把 manifest.json 的 managed 条目升级到 <目标目录>，seeded 条目只在缺失时写入，
          并在写入前剪掉 seed:cut 标记块（上游专有内容不随发布出去）
  unlink  只删除指向本 checkout 的技能符号链接，别的一律不碰

易错开关：

  --dry-run    只打印将要做的动作，不落盘（四条命令都接受）
  --force      覆盖目标里与源不一致的 managed 条目，并覆盖已存在的 seeded 条目
               （会丢掉目标本地的改动，确认后才用）
"""


def fail(message: str) -> int:
    print("error: " + message, file=sys.stderr)
    return 2


def discover_skills() -> list[str]:
    """列出 skills/ 下可发布的技能条目名（目录须含 SKILL.md，或单个 .md 文件）。"""
    if not SKILLS_DIR.is_dir():
        raise ValueError(f"找不到技能目录 {SKILLS_DIR}")
    names: list[str] = []
    for entry in sorted(SKILLS_DIR.iterdir()):
        if entry.name.startswith("."):
            continue
        if entry.is_dir():
            if (entry / "SKILL.md").is_file():
                names.append(entry.name)
            else:
                print(f"skip: {entry} 缺少 SKILL.md，不当作技能", file=sys.stderr)
        elif entry.suffix == ".md":
            names.append(entry.name)
    if not names:
        raise ValueError(f"{SKILLS_DIR} 下没有可发布的技能")
    return names


def manifest_paths(entries: object, field: str) -> list[Path]:
    """校验一个清单数组，返回仓库相对路径。"""
    if not isinstance(entries, list) or not all(isinstance(item, str) for item in entries):
        raise ValueError(f'manifest.json 的 "{field}" 必须是字符串数组')
    relatives: list[Path] = []
    for item in entries:
        rel = Path(item)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"manifest.json 只接受仓库内相对路径：{item}")
        relatives.append(rel)
    return relatives


def load_manifest() -> tuple[list[Path], list[Path], list[Path]]:
    """读 manifest.json，返回 (managed, seeded, retired) 三个条目列表。

    `managed` 归上游所有（比内容），`seeded` 归目标项目所有（只写一次）；`retired` 是曾经
    发布过、现已在仓库搬到别处（或删除）的目标路径，`copy` 会把目标上的旧副本删掉，免得上游
    改了位置、目标里两份同名文件并存。旧形态 `files` 没有归属信息，一律按 `managed` 处理。
    """
    if not MANIFEST_PATH.is_file():
        raise ValueError(f"找不到 {MANIFEST_PATH}")
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{MANIFEST_PATH.name} 不是合法 JSON：{exc}") from exc
    if "managed" in data or "seeded" in data:
        return (
            manifest_paths(data.get("managed", []), "managed"),
            manifest_paths(data.get("seeded", []), "seeded"),
            manifest_paths(data.get("retired", []), "retired"),
        )
    legacy = data.get("files")
    if legacy is None:
        legacy = (data.get("knowledge") or {}).get("copied")
    if legacy is None:
        raise ValueError(
            'manifest.json 缺少条目：需要顶层 "managed"/"seeded" 数组（或旧形态 "files"/"knowledge.copied"）'
        )
    return manifest_paths(legacy, "files"), [], []


def expand_entry(rel: Path) -> list[Path]:
    """把一个 manifest 条目展开成文件列表；目录按整棵树展开并跳过隐藏文件。"""
    source = ROOT / rel
    if source.is_file():
        return [rel]
    if source.is_dir():
        return [
            path.relative_to(ROOT)
            for path in sorted(source.rglob("*"))
            if path.is_file() and not any(part.startswith(".") for part in path.relative_to(ROOT).parts)
        ]
    raise ValueError(f"manifest.json 的条目既不是文件也不是目录：{rel}")


def undeclared_knowledge_files(*groups: list[Path]) -> list[str]:
    """清单的反方向：知识层里的每份文件都必须已声明，否则目标项目拿到的是半套。

    接受一组或多组条目（managed、seeded）；声明的条目不存在由 `expand_entry` 拦下，
    这里只算漏声明。Agent Note 是目标项目自己的记录，不随发布覆盖，因此不要求声明。
    """
    relatives = [rel for group in groups for rel in group]
    files = {rel.as_posix() for rel in relatives if (ROOT / rel).is_file()}
    directories = [rel.as_posix() for rel in relatives if (ROOT / rel).is_dir()]
    if not KNOWLEDGE_DIR.is_dir():
        return []
    problems: list[str] = []
    for path in sorted(KNOWLEDGE_DIR.rglob("*.md")):
        rel = path.relative_to(ROOT)
        if SKIP_PARTS.intersection(rel.parts):
            continue
        if NOTE_NAME.match(rel.name) and any(part in LIFECYCLES for part in rel.parts):
            continue
        key = rel.as_posix()
        if key in files or any(key.startswith(directory + "/") for directory in directories):
            continue
        problems.append(f"未声明的知识文件：{key}")
    return problems


def clean_retired(target: Path, retired: list[Path], dry_run: bool) -> int:
    """删掉目标上已退役位置的旧副本：上游换了位置时目标不该并存两份。

    只删普通文件与符号链接，不动目录；目标上没有就跳过。返回实际（或将要）删掉的条数。
    不删就会变成两个同名文件并存，而 `status` 只比清单里的路径，看不见残留。
    """
    cleaned = 0
    for rel in retired:
        dest = target / rel
        if not (dest.is_file() or dest.is_symlink()):
            continue
        print(f"{'would remove' if dry_run else 'remove'}: {dest}（已退役的位置）")
        cleaned += 1
        if not dry_run and not remove_entry(dest):
            continue
    return cleaned


def remove_entry(path: Path) -> bool:
    """删掉目标上的一份旧条目，删不掉就回报失败而不是让异常冒出去。"""
    try:
        if path.is_symlink() or path.is_file():
            path.unlink()
        else:
            shutil.rmtree(path)
    except OSError as exc:
        print(f"error: 无法覆盖 {path}：{exc}", file=sys.stderr)
        return False
    return True


def file_state(source: Path, dest: Path) -> str:
    """比较单个文件的四种状态。"""
    if not dest.exists():
        return "missing"
    if dest.is_symlink() or not dest.is_file():
        return "foreign"
    if dest.read_bytes() == source.read_bytes():
        return "same"
    return "differs"


def expand_all(relatives: list[Path]) -> list[Path]:
    """把一个条目列表展开成文件列表；声明的条目不存在由 `expand_entry` 报错。"""
    files: list[Path] = []
    for rel in relatives:
        files.extend(expand_entry(rel))
    return files


def presence_state(dest: Path) -> str:
    """seeded 条目只比存在性：内容归目标项目所有，上游不判差异。"""
    return "missing" if not dest.exists() else "same"


def link_state(source: Path, dest: Path) -> str:
    if dest.is_symlink():
        return "same" if dest.resolve() == source else "foreign"
    return "missing" if not dest.exists() else "foreign"


def clean_broken_links(directory: Path, dry_run: bool) -> int:
    """删掉 directory 里失效的符号链接（目标已不存在）；有效链接一律不动，返回清理数。"""
    if not directory.is_dir():
        return 0
    cleaned = 0
    for dest in sorted(directory.iterdir()):
        if not dest.is_symlink() or dest.exists():
            continue
        print(f"{'would unlink broken' if dry_run else 'unlink broken'}: {dest}")
        if dry_run or remove_entry(dest):
            cleaned += 1
    return cleaned


def report(
    verb: str,
    conflicts: list[str],
    actioned: int,
    skipped: int,
    dry_run: bool,
    cleaned: int = 0,
    kept: int = 0,
    removed: int = 0,
) -> int:
    if conflicts:
        for conflict in conflicts:
            print(f"error: 目标已存在且与源不一致：{conflict}", file=sys.stderr)
        print("error: 加 --force 覆盖（会丢掉目标本地的改动）", file=sys.stderr)
        return 1
    prefix = "would " if dry_run else ""
    tail = f"，清理失效链接 {cleaned} 项" if cleaned else ""
    tail += f"，seeded 本地保留 {kept} 项" if kept else ""
    tail += f"，清理退役位置 {removed} 项" if removed else ""
    print(f"done: {prefix}{verb} {actioned} 项，跳过 {skipped} 项{tail}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """只读比对：逐条报状态，有漂移时退出码 1。"""
    try:
        names = discover_skills()
    except ValueError as exc:
        return fail(str(exc))
    target = Path(args.target).expanduser().resolve()
    counts: dict[str, int] = {}
    rows: list[tuple[str, str]] = []
    for name in names:
        state = link_state(SKILLS_DIR / name, target / "skills" / name)
        counts[state] = counts.get(state, 0) + 1
        rows.append((state, f"skills/{name}"))
    try:
        managed, seeded, retired = load_manifest()
        managed_files = expand_all(managed)
        seeded_files = expand_all(seeded)
    except ValueError as exc:
        return fail(str(exc))
    for rel in managed_files:
        state = file_state(ROOT / rel, target / rel)
        counts[state] = counts.get(state, 0) + 1
        rows.append((state, rel.as_posix()))
    for rel in seeded_files:
        state = presence_state(target / rel)
        counts[state] = counts.get(state, 0) + 1
        rows.append((state, rel.as_posix()))
    residues = [rel.as_posix() for rel in retired if (target / rel).exists()]
    problems = undeclared_knowledge_files(managed, seeded)
    for state, label in rows:
        if state != "same":
            print(f"{state:8} {label}")
    summary = "、".join(f"{state} {counts.get(state, 0)}" for state in ("same", "missing", "differs", "foreign"))
    print(f"status: {summary}")
    if seeded_files:
        print(f"        seeded 本地所有：{len(seeded_files)} 项只比存在性，改内容不算漂移")
    for residue in residues:
        print(f"error: 目标上还留着已退役的位置：{residue}（跑一次 copy 清理）", file=sys.stderr)
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    drift = any(counts.get(state) for state in ("missing", "differs", "foreign"))
    return 1 if drift or problems or residues else 0


def cmd_link(args: argparse.Namespace) -> int:
    """把技能链到 <目标目录>/skills，使目标目录拥有自己的 skills 根。"""
    try:
        names = discover_skills()
    except ValueError as exc:
        return fail(str(exc))
    target = Path(args.target).expanduser().resolve() / "skills"
    cleaned = clean_broken_links(target, args.dry_run)
    if not args.dry_run:
        target.mkdir(parents=True, exist_ok=True)
    conflicts: list[str] = []
    actioned = skipped = 0
    for name in names:
        source = SKILLS_DIR / name
        dest = target / name
        state = link_state(source, dest)
        if state == "same":
            skipped += 1
            continue
        if state == "foreign" and not args.force:
            conflicts.append(str(dest))
            continue
        if state == "foreign" and not args.dry_run and not remove_entry(dest):
            continue
        print(f"{'would link' if args.dry_run else 'link'}: {dest} -> {source}")
        if not args.dry_run:
            dest.symlink_to(source)
        actioned += 1
    return report("链接", conflicts, actioned, skipped, args.dry_run, cleaned)


def cmd_unlink(args: argparse.Namespace) -> int:
    """只删除指向本 checkout 的技能符号链接；其他条目原样保留并报告。"""
    target = Path(args.target).expanduser().resolve() / "skills"
    if not target.is_dir():
        print(f"done: 目标没有 skills 目录，无需解除：{target}")
        return 0
    removed = kept = 0
    for dest in sorted(target.iterdir()):
        if dest.is_symlink() and dest.resolve() == SKILLS_DIR / dest.name:
            print(f"{'would unlink' if args.dry_run else 'unlink'}: {dest}")
            if not args.dry_run and not remove_entry(dest):
                continue
            removed += 1
        else:
            print(f"skip: {dest} 不是指向本 checkout 的技能链接", file=sys.stderr)
            kept += 1
    prefix = "would " if args.dry_run else ""
    print(f"done: {prefix}解除 {removed} 项，保留 {kept} 项")
    return 0


def seed_text(source: Path, rel: str) -> str:
    """seeded 条目发给目标项目的文本：剪掉 seed:cut 标记块，只留说明性文字。

    标记块里是上游自己的具体条目（教训、稳定事实、用户偏好）与只在墨子仓库成立的命令；
    目标项目拿到同一份模板但不该继承这些内容，也不该靠每次手改去清。标记不配对时报错，
    因为静默剪多了和静默没剪一样难发现。
    """
    text = source.read_text(encoding="utf-8")
    kept: list[str] = []
    inside = False
    cut = False
    for line_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped == SEED_OPEN:
            if inside:
                raise ValueError(f"{rel}:{line_no} seed:cut 开始标记重复，块不能嵌套")
            inside = cut = True
            continue
        if stripped == SEED_CLOSE:
            if not inside:
                raise ValueError(f"{rel}:{line_no} seed:cut 结束标记没有对应的开始")
            inside = False
            continue
        if not inside:
            kept.append(line)
    if inside:
        raise ValueError(f"{rel} seed:cut 开始标记没有闭合")
    if not cut:
        return text
    # 剪掉块后可能留下连续空行，压成一个，免得目标副本开头就是几行空行
    collapsed: list[str] = []
    for line in kept:
        if not line.strip() and collapsed and not collapsed[-1].strip():
            continue
        collapsed.append(line)
    return "\n".join(collapsed).rstrip("\n") + "\n"


def copy_entry(source: Path, dest: Path, dry_run: bool, text: str | None = None) -> bool:
    """把一份源文件写到目标；写失败时回报而不是让异常冒出去。

    `text` 给出时写入这段文本而不是源文件的字节：seeded 条目要先剪掉上游专有片段。
    """
    if not dry_run:
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.is_symlink() or dest.is_dir():
                if not remove_entry(dest):
                    return False
            if text is None:
                shutil.copy2(source, dest)
            else:
                dest.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"error: 无法写入 {dest}：{exc}", file=sys.stderr)
            return False
    print(f"{'would copy' if dry_run else 'copy'}: {source} -> {dest}")
    return True


def cmd_copy(args: argparse.Namespace) -> int:
    try:
        managed, seeded, retired = load_manifest()
        managed_files = expand_all(managed)
        seeded_files = expand_all(seeded)
        seeds = {rel: seed_text(ROOT / rel, rel.as_posix()) for rel in seeded_files}
    except ValueError as exc:
        return fail(str(exc))
    target = Path(args.target).expanduser().resolve()
    # 先清退役位置：旧副本会与新位置并存，而 status 只比清单里的路径，看不见残留
    removed = clean_retired(target, retired, args.dry_run)
    conflicts: list[str] = []
    actioned = skipped = kept = 0
    for rel in managed_files:
        source, dest = ROOT / rel, target / rel
        state = file_state(source, dest)
        if state == "same":
            skipped += 1
            continue
        if state == "foreign" and not args.force:
            conflicts.append(str(dest))
            continue
        actioned += copy_entry(source, dest, args.dry_run)
    for rel in seeded_files:
        source, dest = ROOT / rel, target / rel
        if presence_state(dest) == "same" and not args.force:
            kept += 1
            continue
        actioned += copy_entry(source, dest, args.dry_run, seeds[rel])
    return report("拷贝", conflicts, actioned, skipped, args.dry_run, kept=kept, removed=removed)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="把 skills/ 下的技能链接到目标的 skills 目录，或把 manifest.json 列出的条目拷贝到目标目录。",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        child = sub.add_parser(name, help=help_text)
        child.add_argument("-t", "--target", required=True, help="目标目录（不存在则创建）")
        child.add_argument("--dry-run", action="store_true", help="只打印将要做的动作，不落盘")
        child.set_defaults(handler=HANDLERS[name])
        return child

    add("status", "只读比对目标与源，有漂移时退出码 1")
    add("link", "先清掉 <目标目录>/skills 里失效的链接，再把技能符号链接进去").add_argument(
        "--force", action="store_true", help="覆盖目标里与源不一致的条目"
    )
    add("copy", "把 manifest.json 列出的条目拷贝到目标目录的对应路径").add_argument(
        "--force", action="store_true", help="覆盖目标里与源不一致的文件"
    )
    add("unlink", "只删除指向本 checkout 的技能符号链接")

    args = parser.parse_args()
    return args.handler(args)


HANDLERS = {
    "status": cmd_status,
    "link": cmd_link,
    "copy": cmd_copy,
    "unlink": cmd_unlink,
}


if __name__ == "__main__":
    raise SystemExit(main())
