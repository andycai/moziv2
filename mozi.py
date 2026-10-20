#!/usr/bin/env python3
"""mozi 发布入口：把 skills/ 下的技能链接到目标的 skills 目录，或把 manifest.json 列出的文件拷贝到目标目录。

两条命令互相独立，必须分开调用（示例见 `--help` 末尾）：

  python3 mozi.py link -t <目标目录>
  python3 mozi.py copy -t <目标目录>

技能是符号链接（源码只有一份，改源头即生效），落在目标的 `skills/` 子目录下；文件是真实
副本（目标项目拥有并改写自己的副本），按仓库相对路径落在目标目录。脚本住在 mozi checkout
根，源固定为入口所在目录，因此在任意 cwd 下都能执行。

manifest.json 形态：顶层 `files` 是仓库相对路径数组；缺 `files` 时回退读取 v1 形态的
`knowledge.copied`。目标里的对应路径 = 目标目录 + 仓库相对路径。

两条命令都是幂等的：目标已与源一致时跳过；不一致时报冲突并以退出码 1 结束，加 `--force`
才覆盖（会丢掉目标本地的改动）。
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILLS_DIR = ROOT / "skills"
MANIFEST_PATH = ROOT / "manifest.json"

EXAMPLES = """常用命令（两条命令互相独立，必须分开调用）：

  python3 mozi.py link -t .agents
  python3 mozi.py copy -t ../目标项目

  link  把 skills/ 下的技能符号链接到 <目标目录>/skills（默认跳过非技能条目）
  copy  把 manifest.json 列出的文件按仓库相对路径拷贝到 <目标目录>

易错开关：

  --force      覆盖目标里与源不一致的条目（会丢掉目标本地的改动，确认后才用）
"""


def fail(message: str) -> int:
    print("error: " + message, file=sys.stderr)
    return 1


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


def load_manifest_files() -> list[Path]:
    """读 manifest.json 的文件列表，返回仓库相对路径。"""
    if not MANIFEST_PATH.is_file():
        raise ValueError(f"找不到 {MANIFEST_PATH}")
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{MANIFEST_PATH.name} 不是合法 JSON：{exc}") from exc
    paths = data.get("files")
    if paths is None:
        paths = (data.get("knowledge") or {}).get("copied")
    if not isinstance(paths, list) or not all(isinstance(item, str) for item in paths):
        raise ValueError(
            'manifest.json 缺少文件列表：需要顶层 "files" 字符串数组（或 v1 形态 "knowledge.copied"）'
        )
    relatives: list[Path] = []
    for item in paths:
        rel = Path(item)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"manifest.json 只接受仓库内相对路径：{item}")
        relatives.append(rel)
    return relatives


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


def report(verb: str, conflicts: list[str], actioned: int, skipped: int) -> int:
    if conflicts:
        for conflict in conflicts:
            print(f"error: 目标已存在且与源不一致：{conflict}", file=sys.stderr)
        print("error: 加 --force 覆盖（会丢掉目标本地的改动）", file=sys.stderr)
        return 1
    print(f"done: {verb} {actioned} 项，跳过 {skipped} 项")
    return 0


def cmd_link(args: argparse.Namespace) -> int:
    """把技能链到 <目标目录>/skills，使目标目录拥有自己的 skills 根。"""
    try:
        names = discover_skills()
    except ValueError as exc:
        return fail(str(exc))
    target = Path(args.target).expanduser().resolve() / "skills"
    target.mkdir(parents=True, exist_ok=True)
    conflicts: list[str] = []
    actioned = skipped = 0
    for name in names:
        source = SKILLS_DIR / name
        dest = target / name
        if dest.is_symlink() and dest.resolve() == source:
            skipped += 1
            continue
        if dest.exists() or dest.is_symlink():
            if not args.force:
                conflicts.append(str(dest))
                continue
            if not remove_entry(dest):
                continue
        dest.symlink_to(source)
        print(f"link: {dest} -> {source}")
        actioned += 1
    return report("链接", conflicts, actioned, skipped)


def cmd_copy(args: argparse.Namespace) -> int:
    try:
        relatives = load_manifest_files()
    except ValueError as exc:
        return fail(str(exc))
    missing = [str(rel) for rel in relatives if not (ROOT / rel).is_file()]
    if missing:
        return fail("manifest.json 列出的文件在源码树中不存在：" + "、".join(missing))
    target = Path(args.target).expanduser().resolve()
    conflicts: list[str] = []
    actioned = skipped = 0
    for rel in relatives:
        source = ROOT / rel
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file() and dest.read_bytes() == source.read_bytes():
            skipped += 1
            continue
        if (dest.exists() or dest.is_symlink()) and not args.force:
            conflicts.append(str(dest))
            continue
        if dest.is_symlink() or dest.is_dir():
            if not remove_entry(dest):
                continue
        shutil.copy2(source, dest)
        print(f"copy: {source} -> {dest}")
        actioned += 1
    return report("拷贝", conflicts, actioned, skipped)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="把 skills/ 下的技能链接到目标的 skills 目录，或把 manifest.json 列出的文件拷贝到目标目录。",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    link = sub.add_parser("link", help="把 skills/ 下的技能符号链接到 <目标目录>/skills")
    link.add_argument("-t", "--target", required=True, help="目标目录（不存在则创建；技能落在其 skills/ 下）")
    link.add_argument("--force", action="store_true", help="覆盖目标里与源不一致的条目")
    link.set_defaults(handler=cmd_link)

    copy = sub.add_parser("copy", help="把 manifest.json 列出的文件拷贝到目标目录的对应路径")
    copy.add_argument("-t", "--target", required=True, help="目标目录（不存在则创建）")
    copy.add_argument("--force", action="store_true", help="覆盖目标里与源不一致的文件")
    copy.set_defaults(handler=cmd_copy)

    args = parser.parse_args()
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
