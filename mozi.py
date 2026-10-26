#!/usr/bin/env python3
"""mozi 发布入口：把 skills/ 下的技能链接到目标的 skills 目录，或把 manifest.json 列出的条目拷贝到目标目录。

六条命令互相独立，必须分开调用（示例见 `--help` 末尾）：

  python3 mozi.py doctor -t <目标目录>
  python3 mozi.py status -t <目标目录> [--format json]
  python3 mozi.py link   -t <目标目录> [--profile core|engineering|unity|skynet|all]
  python3 mozi.py copy   -t <目标目录> [--managed|--seeded fail|preserve-local|overwrite]
  python3 mozi.py migrate -t <目标目录> --from <版本> --to <版本> --dry-run
  python3 mozi.py unlink -t <目标目录>

技能是符号链接（源码只有一份，改源头即生效），按分类目录发现（skills/<分类>/<技能>/），
发布到目标时平铺为 `skills/<技能>` 链接、各自指向具体技能目录（不镜像分类层级）；同分类
sibling 引用（../<技能>/…）在源树与目标树解析到同一路径。知识是
真实副本（目标项目拥有并改写自己的副本），按仓库相对路径落在目标目录。脚本住在 mozi
checkout 根，源固定为入口所在目录，因此在任意 cwd 下都能执行。

manifest.json 形态：顶层 `managed` 与 `seeded` 两个仓库相对路径数组。条目可以是文件，也可以是
目录（目录按整棵树展开，跳过隐藏文件）。`managed` 归上游所有：`status` 比内容，`copy` 直接
升级；`seeded` 归目标项目所有，只写一遍：`status` 只比存在性，`copy` 只在缺失时写入，
重装必须显式 `--seeded=overwrite`。seeded 条目拷贝时还会剪掉上游专有片段（`<!-- seed:cut -->` 与
`<!-- /seed:cut -->` 之间的内容），只把说明性文字发布给目标项目。旧形态 `files`（或 v1 的
`knowledge.copied`）仍可读，其中条目一律按 `managed` 处理。`retired` 是曾经发布过、现已搬到
别处的目标路径：`copy` 先删掉目标上的这些旧副本再发布，`status` 只把残留报成错误（退出 1），
不擅自删文件。`directories` 是发布后目标上必须存在的目录（如 `.mozi/handoff`）：`copy` 用
`mkdir -p` 建出来并计入摘要，`status`/`doctor` 把缺失报成漂移，`migrate` 预览会建哪些。目录
内容归目标项目所有，发布器只保证存在，不比内容、不清理。

清单元数据：`schema`（清单结构版本）、`version`（发布版本）、`min_compatible`（最低兼容
版本）、`profiles`（技能 bundle）。profile 只决定 link 哪些技能；知识层各 profile 相同。
profile 定义由 `doctor`、`status` 与 `link --profile` 共同校验：引用的技能必须存在，有
`../<技能>/playbooks/` 引用的技能其依赖必须同组发布，`all` 必须覆盖全部技能。

升级策略（`copy --managed` 与 `copy --seeded`）：`fail` 发现冲突即失败；`preserve-local`
保留目标内容并报告上游已变；`overwrite` 覆盖。默认值按归属分开：managed 归上游所有，默认
`overwrite`，覆盖时逐条打印 `overwrite:` 行，不静默替换；seeded 归目标项目所有，存在即跳过，
默认 `preserve-local`，模板已变时打印 `stale:` 行提示（这是唯一的上游模板变更信号）。
`--strategy` 是同时设定两组的简写；分组开关与 `--strategy` 同时给出且取值不同时报用法错误，
不让其中一个静默胜出。`--force` 保留为 `--strategy=overwrite` 的兼容别名。

`status --format json` 输出机器可读状态；`doctor` 是只读诊断入口，聚合清单、源技能树、目标
链接、知识层与 `check.py` 的失败项，每条给路径、原因与建议动作。`migrate` 目前只做预览
（必须带 `--dry-run`），列出会自动变更的文件、冲突与需要人工处理的项目。

四条发布命令都幂等，并接受 `--dry-run` 只报告将要做的动作。目标已与源一致时跳过；managed
不一致时用上游版本覆盖并逐条打印，seeded 已存在时一律跳过。想拦下覆盖用 `--managed=fail`，
想重装 seeded 模板用 `--seeded=overwrite`。`status` 只读，从不改写，存在漂移时同样以 1
结束，可直接当门禁用。

`link` 建立新链接之前先清掉 `<目标目录>/skills` 里失效的符号链接（指向已不存在的路径，
例如旧 checkout 已搬家或被删的技能），这样陈旧链接不会挡路；仍然有效的链接不论指向哪里
都原样保留，`--dry-run` 只报告不删。带 `--profile` 时还会清理指向本 checkout、但不属于
该 profile 的链接，让目标上的技能集合与 profile 一致。

退出码约定：0 通过；1 发现违规或漂移；2 命令用法错误（参数、清单结构、版本号）。
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILLS_DIR = ROOT / "skills"
MANIFEST_PATH = ROOT / "manifest.json"
KNOWLEDGE_DIR = ROOT / "docs/mozi"

LIFECYCLES = ("proposed", "implemented", "rejected", "archived")
NOTE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*\.md$")
SKIP_PARTS = {".git", "node_modules", "__pycache__"}
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# 技能树里对共享 playbook 的跨技能引用，如 ../mozi-mode/playbooks/bug-fix.md；
# 同分类 sibling 引用（../<技能>/playbooks/…）。这是发布依赖（目标上经 sibling
# 符号链接解析），「边界」一节的互相说明不算
SKILL_REF = re.compile(r"\]\(\.\./([a-z0-9][a-z0-9-]*)/playbooks/")

STRATEGIES = ("fail", "preserve-local", "overwrite")

# seeded 条目的剪裁标记：块内是上游专有内容（具体条目、仓库侧命令），不随发布出去
SEED_OPEN = "<!-- seed:cut -->"
SEED_CLOSE = "<!-- /seed:cut -->"

EXAMPLES = """常用命令（六条命令互相独立，必须分开调用）：

  python3 mozi.py doctor -t .agents
  python3 mozi.py status -t .agents
  python3 mozi.py status -t .agents --format json
  python3 mozi.py link   -t .agents --profile core
  python3 mozi.py copy   -t ../目标项目
  python3 mozi.py migrate -t ../目标项目 --from 4.1.0 --to 4.2.0 --dry-run

  doctor  只读诊断：清单、源技能树、目标链接与 sibling 死链、知识层漂移、check.py，
          逐条给路径、原因与建议动作；有违规退出 1
  status  只读比对目标与源，逐条报 missing / same / differs / foreign / broken；同时检查
          清单与实际知识文件是否双向一致、当前 profile 与技能依赖。有漂移或漏声明时退出 1
  link    先清掉 <目标目录>/skills 里失效的链接，再把技能符号链接进去；--profile 只链接
          该 profile 的技能，并清掉本 checkout 在 profile 外的链接
  copy    把 manifest.json 的 managed 条目升级到 <目标目录>，seeded 条目只在缺失时写入，
          并在写入前剪掉 seed:cut 标记块（上游专有内容不随发布出去）；`directories` 里的
          目录用 mkdir -p 建出来
  migrate 只读预览从 --from 到 --to 的迁移：会变更的文件、冲突、需要人工处理的项目
  unlink  只删除指向本 checkout 的技能符号链接，别的一律不碰

易错开关：

  --dry-run    只打印将要做的动作，不落盘（发布命令与 migrate 都接受；migrate 必须带）
  --profile    技能 bundle，定义在 manifest.json 的 profiles：core / engineering / unity / skynet / photocraft / all；
               profile 自动校验共享依赖在其组内，all 必须覆盖全部技能
  --managed    fail | preserve-local | overwrite；默认 overwrite。managed 归上游所有，
               覆盖时逐条打印 overwrite: 行；要拦下覆盖用 --managed=fail
  --seeded     fail | preserve-local | overwrite；默认 preserve-local。seeded 归目标项目
               所有，存在即跳过；上游模板已变时打印 stale: 行，重装用 --seeded=overwrite
  --strategy   同时设定 --managed 与 --seeded 的简写；与分组开关取值不同时报用法错误
  --force      --strategy=overwrite 的兼容别名（会连 seeded 一起覆盖）
  --format     status 的输出格式：text（默认）或 json
"""


def fail(message: str) -> int:
    print("error: " + message, file=sys.stderr)
    return 2


@dataclass(frozen=True)
class Manifest:
    """清单的完整形态；旧形态没有元数据，相关字段为 None / 空。"""

    managed: list[Path]
    seeded: list[Path]
    retired: list[Path]
    directories: list[Path] = field(default_factory=list)
    schema: int | None = None
    version: str | None = None
    min_compatible: str | None = None
    profiles: dict[str, list[str]] = field(default_factory=dict)


def skill_sources() -> dict[str, Path]:
    """skills/ 下的可发布技能：{技能名: 相对 SKILLS_DIR 的路径}。

    技能必须放在一层分类目录下：skills/<分类>/<技能>/SKILL.md，或单文件
    skills/<分类>/<技能>.md。技能名取叶子名；跨分类重名直接报错——profile 与
    sibling 引用都只用技能名，重名就无法判断指向谁。
    """
    if not SKILLS_DIR.is_dir():
        raise ValueError(f"找不到技能目录 {SKILLS_DIR}")
    sources: dict[str, Path] = {}
    for category in sorted(SKILLS_DIR.iterdir()):
        if not category.is_dir() or category.name.startswith("."):
            continue
        for entry in sorted(category.iterdir()):
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                if not (entry / "SKILL.md").is_file():
                    continue
                name, rel = entry.name, Path(category.name) / entry.name
            elif entry.suffix == ".md":
                name, rel = entry.stem, Path(category.name) / entry.name
            else:
                continue
            if name in sources:
                raise ValueError(f"技能名重名：{name} 同时在 {sources[name]} 与 {rel}")
            sources[name] = rel
    if not sources:
        raise ValueError(f"{SKILLS_DIR} 下没有可发布的技能")
    return sources


def discover_skills() -> list[str]:
    """列出 skills/ 下可发布的技能名（skills/<分类>/<技能>/SKILL.md）。"""
    return list(skill_sources())


def frontmatter(text: str) -> dict[str, str] | None:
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


def manifest_paths(entries: object, field_name: str) -> list[Path]:
    """校验一个清单数组，返回仓库相对路径。"""
    if not isinstance(entries, list) or not all(isinstance(item, str) for item in entries):
        raise ValueError(f'manifest.json 的 "{field_name}" 必须是字符串数组')
    relatives: list[Path] = []
    for item in entries:
        rel = Path(item)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"manifest.json 只接受仓库内相对路径：{item}")
        relatives.append(rel)
    return relatives


def manifest_directories(entries: object, published: list[Path]) -> list[Path]:
    """校验 `directories`：目标上要存在的目录，条目不得与发布文件重叠。

    目录只是「发布后必须存在」的占位：内容归目标项目所有，所以不比对、不清理。与 managed /
    seeded 重叠时两种语义会打架（同一条目既按文件发布又按目录建），因此直接拒绝。
    """
    relatives = manifest_paths(entries, "directories")
    seen: set[Path] = set()
    directories: list[Path] = []
    for rel in relatives:
        if rel in seen:
            raise ValueError(f'manifest.json 的 "directories" 有重复条目：{rel}')
        seen.add(rel)
        clash = next((item for item in published if item == rel or rel in item.parents), None)
        if clash is not None:
            raise ValueError(f'manifest.json 的 "directories" 与发布条目重叠：{rel}（{clash}）')
        if (ROOT / rel).is_file():
            raise ValueError(f'manifest.json 的 "directories" 指向仓库里的文件：{rel}')
        directories.append(rel)
    return directories


def parse_version(text: object, label: str) -> tuple[int, int, int]:
    """把 x.y.z 解析成可比较的元组；非法版本号直接报错，不猜。"""
    match = SEMVER.match(text) if isinstance(text, str) else None
    if not match:
        raise ValueError(f"{label} 必须是 x.y.z 形式的版本号：{text!r}")
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def parse_profiles(entries: object) -> dict[str, list[str]]:
    """校验 profile 定义：名字与技能名都是技能名闭集内的字符串，组内不重复。"""
    if entries is None:
        return {}
    if not isinstance(entries, dict):
        raise ValueError('manifest.json 的 "profiles" 必须是对象')
    profiles: dict[str, list[str]] = {}
    for name, skills in entries.items():
        if not isinstance(name, str) or not NAME.match(name):
            raise ValueError(f"profile 名不合法：{name!r}")
        if not isinstance(skills, list) or not all(isinstance(item, str) for item in skills):
            raise ValueError(f'profile "{name}" 必须是技能名数组')
        if len(set(skills)) != len(skills):
            raise ValueError(f'profile "{name}" 有重复技能')
        for skill in skills:
            if not NAME.match(skill):
                raise ValueError(f'profile "{name}" 含非法技能名：{skill}')
        profiles[name] = list(skills)
    return profiles


def load_manifest() -> Manifest:
    """读 manifest.json，返回完整清单形态。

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
    if not isinstance(data, dict):
        raise ValueError(f"{MANIFEST_PATH.name} 顶层必须是对象")
    if "managed" not in data and "seeded" not in data:
        legacy = data.get("files")
        if legacy is None:
            knowledge = data.get("knowledge")
            legacy = knowledge.get("copied") if isinstance(knowledge, dict) else None
        if legacy is None:
            raise ValueError(
                'manifest.json 缺少条目：需要顶层 "managed"/"seeded" 数组（或旧形态 "files"/"knowledge.copied"）'
            )
        return Manifest(manifest_paths(legacy, "files"), [], [])
    schema = data.get("schema")
    if schema is not None and not isinstance(schema, int):
        raise ValueError('manifest.json 的 "schema" 必须是整数')
    version = data.get("version")
    if version is not None:
        parse_version(version, 'manifest.json 的 "version"')
    minimum = data.get("min_compatible")
    if minimum is not None:
        parse_version(minimum, 'manifest.json 的 "min_compatible"')
    managed = manifest_paths(data.get("managed", []), "managed")
    seeded = manifest_paths(data.get("seeded", []), "seeded")
    return Manifest(
        managed,
        seeded,
        manifest_paths(data.get("retired", []), "retired"),
        directories=manifest_directories(data.get("directories", []), managed + seeded),
        schema=schema,
        version=version,
        min_compatible=minimum,
        profiles=parse_profiles(data.get("profiles")),
    )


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


def skill_dependencies(rel: Path) -> list[tuple[str, str]]:
    """技能树里 `../<技能>/playbooks/…` 形式的同分类跨技能引用：发布后必须同行到达的依赖。"""
    directory = SKILLS_DIR / rel
    if not directory.is_dir():
        return []
    category = rel.parent.name
    dependencies: set[str] = set()
    for path in sorted(directory.rglob("*.md")):
        if SKIP_PARTS.intersection(path.parts):
            continue
        dependencies.update(SKILL_REF.findall(path.read_text(encoding="utf-8")))
    return sorted((category, name) for name in dependencies if name != rel.name)


def profile_problems(manifest: Manifest, sources: dict[str, Path]) -> list[str]:
    """profile 定义的自洽性：技能存在、共享依赖同组、all 覆盖全部、组不重复。"""
    if not manifest.profiles:
        return ["manifest.json 缺少 profiles 定义：link --profile 与 doctor 需要它"]
    problems: list[str] = []
    if "all" not in manifest.profiles:
        problems.append("manifest.json 缺少 all profile")
    for name in sorted(manifest.profiles):
        skills = manifest.profiles[name]
        for skill in skills:
            if skill not in sources:
                problems.append(f"profile {name} 引用了不存在的技能：{skill}")
        for skill in skills:
            if skill not in sources:
                continue
            for _category, dependency in skill_dependencies(sources[skill]):
                if dependency in sources and dependency not in skills:
                    problems.append(
                        f"profile {name} 的 {skill} 依赖 {dependency}，但 profile 未包含它（会留下 sibling 死链）"
                    )
    if "all" in manifest.profiles:
        for skill in sorted(set(sources) - set(manifest.profiles["all"])):
            problems.append(f"profile all 未包含技能：{skill}")
    seen: dict[frozenset[str], str] = {}
    for name in sorted(manifest.profiles):
        if name == "all":
            continue  # all 与单技能 profile 内容相同是正常的（仓库只有一两个技能时）
        key = frozenset(manifest.profiles[name])
        if key in seen:
            problems.append(f"profile {seen[key]} 与 {name} 内容相同，无法从目标推断当前 profile")
        else:
            seen[key] = name
    return problems


def profile_skills(manifest: Manifest, name: str) -> list[str]:
    """按名字取 profile 的技能列表；未定义 profile 时只接受默认的 all。"""
    if manifest.profiles:
        if name not in manifest.profiles:
            raise ValueError(f"未知 profile：{name}（可用：{'、'.join(sorted(manifest.profiles))}）")
        return list(manifest.profiles[name])
    if name != "all":
        raise ValueError(f"manifest.json 没有 profiles 定义，只能用默认 profile：all")
    return discover_skills()


def infer_profile(manifest: Manifest, target: Path, sources: dict[str, Path]) -> str:
    """从目标上指向本 checkout 的技能链接推断 profile；推断不出时返回 none/custom。"""
    linked = {
        name
        for name, rel in sources.items()
        if link_state(SKILLS_DIR / rel, target / "skills" / rel.name) == "same"
    }
    if not linked:
        return "none"
    if not manifest.profiles:
        return "all" if linked == set(sources) else "custom"
    for name in sorted(manifest.profiles):
        if set(manifest.profiles[name]) == linked:
            return name
    return "custom"


def dead_sibling_links(target: Path, sources: dict[str, Path]) -> list[str]:
    """目标上已链接的技能，其 `../<技能>/playbooks/` 依赖在目标 skills/ 平铺链接里必须同在。"""
    problems: list[str] = []
    for name, rel in sorted(sources.items()):
        if not (target / "skills" / rel.name).exists():
            continue
        for _category, dependency in skill_dependencies(rel):
            if not (target / "skills" / dependency).exists():
                problems.append(
                    f"skills/{rel.as_posix()} 引用 ../{dependency}/playbooks/，"
                    f"但目标上没有 skills/{dependency}（sibling 死链）"
                )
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


def directory_state(dest: Path) -> str:
    """`directories` 条目只比存在性：目录就算就位，被文件或链接占着算 foreign。"""
    if dest.is_symlink():
        return "foreign"
    if dest.is_dir():
        return "present"
    return "foreign" if dest.exists() else "missing"


def seeded_state(dest: Path) -> str:
    """seeded 条目的形态：内容不判差异，但符号链接或目录占位仍是 foreign。"""
    if dest.is_symlink() or (dest.exists() and not dest.is_file()):
        return "foreign"
    return presence_state(dest)


def link_state(source: Path, dest: Path) -> str:
    if dest.is_symlink():
        if not dest.exists():
            return "broken"  # 指向的路径已不存在：既不是本 checkout 的链接，也不是可用条目
        return "same" if dest.resolve() == source else "foreign"
    return "missing" if not dest.exists() else "foreign"


def linked_entries(directory: Path) -> list[Path]:
    """directory 下（含一层分类子目录）的符号链接，按相对路径排序返回。"""
    if not directory.is_dir():
        return []
    found: list[Path] = []
    for entry in sorted(directory.iterdir()):
        if entry.is_symlink():
            found.append(Path(entry.name))
        elif entry.is_dir() and not entry.name.startswith("."):
            for path in sorted(entry.iterdir()):
                if path.is_symlink():
                    found.append(Path(entry.name) / path.name)
    return found


def broken_links(directory: Path) -> list[Path]:
    """列出 directory 里（含一层分类子目录）失效的符号链接（目标已不存在）。"""
    return [rel for rel in linked_entries(directory) if not (directory / rel).exists()]


def clean_broken_links(directory: Path, dry_run: bool) -> int:
    """删掉 directory 里（含一层分类子目录）失效的符号链接；有效链接一律不动，返回清理数。"""
    if not directory.is_dir():
        return 0
    cleaned = 0
    for rel in broken_links(directory):
        dest = directory / rel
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
    kept_managed: int = 0,
    removed: int = 0,
    pruned: int = 0,
    created: int = 0,
    replaced: int = 0,
    stale: int = 0,
    hint: str = "",
) -> int:
    if conflicts:
        for conflict in conflicts:
            print(f"error: 目标已存在且与源不一致：{conflict}", file=sys.stderr)
        advice = f"加 {hint} 覆盖" if hint else "确认丢弃目标本地内容后加 --managed=overwrite 或 --seeded=overwrite"
        print(f"error: {advice}（会丢掉目标本地的改动）", file=sys.stderr)
        return 1
    prefix = "would " if dry_run else ""
    tail = f"，清理失效链接 {cleaned} 项" if cleaned else ""
    tail += f"，清理 profile 外链接 {pruned} 项" if pruned else ""
    if kept:
        tail += f"，seeded 跳过 {kept} 项"
        tail += f"（其中上游模板已变 {stale} 项）" if stale else ""
    tail += f"，managed 本地保留 {kept_managed} 项" if kept_managed else ""
    tail += f"，覆盖 {replaced} 项" if replaced else ""
    tail += f"，清理退役位置 {removed} 项" if removed else ""
    tail += f"，创建目录 {created} 项" if created else ""
    print(f"done: {prefix}{verb} {actioned} 项，跳过 {skipped} 项{tail}")
    return 0


def collect_status(target: Path, manifest: Manifest, sources: dict[str, Path]) -> dict:
    """收集 status 的完整状态：人类输出与 JSON 共用同一份数据，规则只写一次。"""
    profile = infer_profile(manifest, target, sources)
    expected = profile_skills(manifest, profile) if profile in manifest.profiles else list(sources)
    counts = {"same": 0, "missing": 0, "differs": 0, "foreign": 0, "broken": 0}
    skills: list[dict[str, str]] = []
    for name in expected:
        rel = sources[name]
        state = link_state(SKILLS_DIR / rel, target / "skills" / rel.name)
        counts[state] += 1
        skills.append({"path": f"skills/{rel.name}", "state": state, "ownership": "linked"})
    for rel in broken_links(target / "skills"):
        if rel.name in expected:
            continue  # 已在上面按 profile 的技能逐个报过（状态 broken）
        counts["broken"] += 1
        skills.append({"path": f"skills/{rel.as_posix()}", "state": "broken", "ownership": "linked"})
    knowledge: list[dict[str, str]] = []
    for rel in expand_all(manifest.managed):
        state = file_state(ROOT / rel, target / rel)
        counts[state] += 1
        knowledge.append({"path": rel.as_posix(), "state": state, "ownership": "managed"})
    for rel in expand_all(manifest.seeded):
        state = seeded_state(target / rel)
        counts[state] += 1
        knowledge.append({"path": rel.as_posix(), "state": state, "ownership": "seeded"})
    residues = [rel.as_posix() for rel in manifest.retired if (target / rel).exists()]
    directories = [
        {"path": rel.as_posix(), "state": directory_state(target / rel)}
        for rel in manifest.directories
    ]
    directory_drift = [row["path"] for row in directories if row["state"] != "present"]
    undeclared = undeclared_knowledge_files(manifest.managed, manifest.seeded)
    dead = dead_sibling_links(target, sources)
    manifest_problems = profile_problems(manifest, sources) if manifest.profiles else []
    actions: list[str] = []
    label = profile if profile in manifest.profiles else "all"

    def listing(paths: list[str]) -> str:
        shown = "、".join(paths[:5])
        return shown + (" 等" if len(paths) > 5 else "")

    link_drift = [row["path"] for row in skills if row["state"] != "same"]
    if link_drift or dead or profile == "custom":
        detail = f"（{listing(link_drift + dead)}）" if link_drift or dead else ""
        actions.append(f"python3 mozi.py link -t {target} --profile {label}{detail}")
    copy_drift = [row["path"] for row in knowledge if row["state"] != "same"] + residues + directory_drift
    if copy_drift:
        detail = f"（{listing(copy_drift)}）"
        actions.append(
            f"python3 mozi.py copy -t {target}{detail}：managed 会被上游版本覆盖，要保留本地改动先手工合并或加 --managed=preserve-local"
        )
    if undeclared:
        actions.append("把漏声明的知识文件补进 manifest.json，或删除该文件")
    if manifest_problems:
        actions.append("修好 manifest.json 的 profiles 定义")
    drift = any(counts[state] for state in ("missing", "differs", "foreign", "broken")) or bool(directory_drift)
    ok = not (drift or residues or undeclared or dead or manifest_problems)
    return {
        "target": str(target),
        "schema": manifest.schema,
        "version": manifest.version,
        "min_compatible": manifest.min_compatible,
        "profile": profile,
        "ok": ok,
        "exit_code": 0 if ok else 1,
        "counts": counts,
        "skills": skills,
        "knowledge": knowledge,
        "directories": directories,
        "broken_links": [row["path"] for row in skills if row["state"] == "broken"],
        "dead_links": dead,
        "retired_residues": residues,
        "undeclared": undeclared,
        "manifest_problems": manifest_problems,
        "actions": actions,
    }


def cmd_status(args: argparse.Namespace) -> int:
    """只读比对：逐条报状态，有漂移时退出码 1。"""
    fmt = getattr(args, "format", "text")
    try:
        sources = skill_sources()
        manifest = load_manifest()
        payload = collect_status(Path(args.target).expanduser().resolve(), manifest, sources)
    except ValueError as exc:
        return fail(str(exc))
    if fmt == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return payload["exit_code"]
    profile = payload["profile"]
    version = manifest.version or "未声明"
    print(f"profile: {profile}（version {version}，schema {manifest.schema if manifest.schema is not None else '未声明'}）")
    for row in payload["skills"] + payload["knowledge"]:
        if row["state"] != "same":
            print(f"{row['state']:8} {row['path']}")
    for row in payload["directories"]:
        if row["state"] != "present":
            print(f"{row['state']:8} {row['path']}/")
    counts = payload["counts"]
    summary = "、".join(f"{state} {counts.get(state, 0)}" for state in ("same", "missing", "differs", "foreign", "broken"))
    print(f"status: {summary}")
    seeded = sum(1 for row in payload["knowledge"] if row["ownership"] == "seeded")
    if seeded:
        print(f"        seeded 本地所有：{seeded} 项只比存在性，改内容不算漂移")
    for residue in payload["retired_residues"]:
        print(f"error: 目标上还留着已退役的位置：{residue}（跑一次 copy 清理）", file=sys.stderr)
    for problem in payload["undeclared"]:
        print(f"error: {problem}", file=sys.stderr)
    for message in payload["dead_links"]:
        print(f"error: {message}", file=sys.stderr)
    for message in payload["manifest_problems"]:
        print(f"error: {message}", file=sys.stderr)
    for action in payload["actions"]:
        print(f"next: {action}", file=sys.stderr)
    return payload["exit_code"]


def cmd_link(args: argparse.Namespace) -> int:
    """把技能链到 <目标目录>/skills，使目标目录拥有自己的 skills 根。"""
    profile = getattr(args, "profile", None)
    try:
        sources = skill_sources()
        manifest = load_manifest()
        if profile is not None:
            problems = profile_problems(manifest, sources)
            if problems:
                raise ValueError("；".join(problems))
            skills = profile_skills(manifest, profile)
        else:
            skills = list(sources)
    except ValueError as exc:
        return fail(str(exc))
    target = Path(args.target).expanduser().resolve() / "skills"
    cleaned = clean_broken_links(target, args.dry_run)
    pruned = 0
    if profile is not None and target.is_dir():
        # 只清指向本 checkout、但不属于该 profile 的链接；目标上链接平铺，按技能名逐个看
        for name in sorted(set(sources) - set(skills)):
            rel = sources[name]
            dest = target / rel.name
            if not dest.is_symlink() or dest.resolve() != SKILLS_DIR / rel:
                continue
            print(f"{'would unlink (not in profile)' if args.dry_run else 'unlink (not in profile)'}: {dest}")
            if args.dry_run or remove_entry(dest):
                pruned += 1
    if not args.dry_run:
        target.mkdir(parents=True, exist_ok=True)
    conflicts: list[str] = []
    actioned = skipped = 0
    for name in skills:
        rel = sources[name]
        source = SKILLS_DIR / rel
        dest = target / rel.name
        state = link_state(source, dest)
        if state == "same":
            skipped += 1
            continue
        if state == "broken":
            # 失效链接已经由 clean_broken_links 处理；dry-run 时这里只报告重建
            if not args.dry_run and not remove_entry(dest):
                continue
            state = "missing"
        if state == "foreign" and not args.force:
            conflicts.append(str(dest))
            continue
        if state == "foreign" and not args.dry_run and not remove_entry(dest):
            continue
        print(f"{'would link' if args.dry_run else 'link'}: {dest} -> {source}")
        if not args.dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.symlink_to(source)
        actioned += 1
    return report("链接", conflicts, actioned, skipped, args.dry_run, cleaned, pruned=pruned)


def cmd_unlink(args: argparse.Namespace) -> int:
    """只删除指向本 checkout 的技能符号链接；其他条目原样保留并报告。"""
    target = Path(args.target).expanduser().resolve() / "skills"
    if not target.is_dir():
        print(f"done: 目标没有 skills 目录，无需解除：{target}")
        return 0
    removed = kept = 0
    for rel in linked_entries(target):
        dest = target / rel
        source = dest.resolve()
        # 链接平铺为 skills/<名>，源在 skills/<分类>/<名>：按解析结果的归属与名字判断
        if source.parent.parent == SKILLS_DIR and source.stem == rel.name:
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


def ensure_directory(dest: Path, dry_run: bool) -> bool:
    """建出 `directories` 条目；已存在是幂等的，写失败时回报而不是让异常冒出去。"""
    print(f"{'would create' if dry_run else 'create'}: {dest}")
    if dry_run:
        return True
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"error: 无法创建目录 {dest}：{exc}", file=sys.stderr)
        return False
    return True


def copy_entry(
    source: Path, dest: Path, dry_run: bool, text: str | None = None, replacing: bool = False
) -> bool:
    """把一份源文件写到目标；写失败时回报而不是让异常冒出去。

    `text` 给出时写入这段文本而不是源文件的字节：seeded 条目要先剪掉上游专有片段。
    `replacing` 表示目标已有旧内容：打印 `overwrite:` 而不是 `copy:`，让覆盖在输出里可见。
    """
    verb = "overwrite" if replacing else "copy"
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
    print(f"{'would ' + verb if dry_run else verb}: {source} -> {dest}")
    return True


def resolve_policies(args: argparse.Namespace) -> tuple[str, str]:
    """把分组开关、`--strategy` 与兼容别名 `--force` 归一成 (managed, seeded) 两个策略。

    分组开关优先；`--strategy` 同时设定两组；`--force` 等价 `--strategy=overwrite`。
    同时给出且取值不同时报用法错误：让其中一个静默胜出，就是拿全局开关掩盖分组语义。
    """
    strategy = getattr(args, "strategy", None)
    force = getattr(args, "force", False)
    if strategy and force and strategy != "overwrite":
        raise ValueError("--force 与 --strategy 不能同时使用：--force 等价于 --strategy=overwrite")
    shared = strategy or ("overwrite" if force else None)
    policies: list[str] = []
    for name, default in (("managed", "overwrite"), ("seeded", "preserve-local")):
        explicit = getattr(args, name, None)
        if explicit and shared and explicit != shared:
            raise ValueError(
                f"--{name}={explicit} 与 --strategy={shared} 冲突：二选一，别让全局开关掩盖分组语义"
            )
        policies.append(explicit or shared or default)
    return policies[0], policies[1]


def cmd_copy(args: argparse.Namespace) -> int:
    try:
        managed_policy, seeded_policy = resolve_policies(args)
        manifest = load_manifest()
        managed_files = expand_all(manifest.managed)
        seeded_files = expand_all(manifest.seeded)
        seeds = {rel: seed_text(ROOT / rel, rel.as_posix()) for rel in seeded_files}
    except ValueError as exc:
        return fail(str(exc))
    target = Path(args.target).expanduser().resolve()
    # 先清退役位置：旧副本会与新位置并存，而 status 只比清单里的路径，看不见残留
    removed = clean_retired(target, manifest.retired, args.dry_run)
    conflicts: list[str] = []
    actioned = skipped = kept = kept_managed = created = 0
    replaced = stale = 0
    # 目录先建：后面的 seeded/managed 条目与交接文件都要落在这些目录里
    for rel in manifest.directories:
        dest = target / rel
        state = directory_state(dest)
        if state == "present":
            skipped += 1
            continue
        if state == "foreign":
            if managed_policy == "fail":
                conflicts.append(str(dest))
                continue
            if managed_policy == "preserve-local":
                print(f"keep: {dest}（目标位置不是目录，按 --managed=preserve-local 保留）")
                kept_managed += 1
                continue
            replaced += 1
            verb = "would overwrite" if args.dry_run else "overwrite"
            print(f"{verb}: {dest}（非目录占位，按 --managed=overwrite 清掉重建）")
            if not args.dry_run and not remove_entry(dest):
                continue
        created += ensure_directory(dest, args.dry_run)
    for rel in managed_files:
        source, dest = ROOT / rel, target / rel
        state = file_state(source, dest)
        if state == "same":
            skipped += 1
            continue
        existing = state in ("differs", "foreign")
        if existing:
            if managed_policy == "fail":
                conflicts.append(str(dest))
                continue
            if managed_policy == "preserve-local":
                print(f"keep: {dest}（目标内容与当前发布不同，按 --managed=preserve-local 保留）")
                kept_managed += 1
                continue
        ok = copy_entry(source, dest, args.dry_run, replacing=existing)
        actioned += ok
        replaced += 1 if ok and existing else 0
    for rel in seeded_files:
        source, dest = ROOT / rel, target / rel
        state = seeded_state(dest)
        if state == "missing":
            actioned += copy_entry(source, dest, args.dry_run, seeds[rel])
            continue
        existing = state == "same"
        drift = existing and dest.read_text(encoding="utf-8", errors="ignore") != seeds[rel]
        if seeded_policy == "overwrite":
            ok = copy_entry(source, dest, args.dry_run, seeds[rel], replacing=existing)
            actioned += ok
            replaced += 1 if ok and existing else 0
        elif seeded_policy == "fail":
            if existing and not drift:
                skipped += 1
            else:
                conflicts.append(str(dest))
        else:
            # seeded 存在即跳过：内容归目标项目所有。上游模板已变时留一行提示，
            # 因为发布器不重写目标副本，这是唯一能让目标看见模板演进的信号。
            if drift:
                print(
                    f"stale: {dest}（保留目标副本；上游模板已变，需要时用 --seeded=overwrite 重装）"
                )
                stale += 1
            elif not existing:
                print(f"keep: {dest}（目标位置不是普通文件，按 --seeded=preserve-local 保留）")
            kept += 1
    hint = " 或 ".join(
        f"--{name}=overwrite"
        for name, policy in (("managed", managed_policy), ("seeded", seeded_policy))
        if policy == "fail"
    )
    return report(
        "拷贝",
        conflicts,
        actioned,
        skipped,
        args.dry_run,
        kept=kept,
        kept_managed=kept_managed,
        removed=removed,
        created=created,
        replaced=replaced,
        stale=stale,
        hint=hint,
    )


def source_skill_problems(sources: dict[str, Path]) -> list[str]:
    """源仓库技能结构：分类层级、入口、frontmatter 名字与跨技能引用必须自洽。"""
    problems: list[str] = []
    if SKILLS_DIR.is_dir():
        for category in sorted(SKILLS_DIR.iterdir()):
            if not category.is_dir() or category.name.startswith("."):
                continue
            if (category / "SKILL.md").is_file():
                problems.append(f"skills/{category.name} 直接放了 SKILL.md：技能必须放在一层分类目录下")
            elif not any(
                entry.is_dir() and (entry / "SKILL.md").is_file() or entry.suffix == ".md"
                for entry in category.iterdir()
                if not entry.name.startswith(".")
            ):
                problems.append(f"skills/{category.name} 下没有任何技能")
    for name, rel in sorted(sources.items()):
        skill_md = SKILLS_DIR / rel
        skill_file = skill_md if skill_md.is_file() else skill_md / "SKILL.md"
        if not skill_file.is_file():
            problems.append(f"skills/{rel.as_posix()} 缺少 SKILL.md")
            continue
        try:
            shown = skill_file.relative_to(ROOT).as_posix()
        except ValueError:
            shown = str(skill_file)
        fields = frontmatter(skill_file.read_text(encoding="utf-8"))
        if fields is None:
            problems.append(f"{shown} 缺少 frontmatter")
        else:
            if fields.get("name") != name:
                problems.append(f"{shown} 的 name={fields.get('name')!r} 与技能名不一致")
            if not fields.get("description"):
                problems.append(f"{shown} 缺少 description")
        for category, dependency in skill_dependencies(rel):
            if not (SKILLS_DIR / category / dependency).exists():
                problems.append(f"skills/{rel.as_posix()} 引用了不存在的技能：{category}/{dependency}")
    return problems


def check_runner_problems(target: Path) -> tuple[list[str], list[str]]:
    """在目标上跑随知识层发布的 check.py：返回 (失败项, 成功摘要)。"""
    checker = target / "docs/mozi/scripts/check.py"
    if not checker.is_file():
        return ["目标上没有 docs/mozi/scripts/check.py：无法验证知识层形态"], []
    if checker.is_symlink():
        return ["目标上的 docs/mozi/scripts/check.py 不是普通文件（foreign）：拒绝执行"], []
    try:
        result = subprocess.run(
            [sys.executable, str(checker), "--project-root", str(target)],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return [f"无法运行目标上的 check.py：{exc}"], []
    if result.returncode == 0:
        summary = [line for line in result.stdout.splitlines() if line.startswith("check:")]
        return [], summary or ["check.py: 全部通过"]
    detail = [line for line in (result.stdout + result.stderr).splitlines() if line.strip()]
    return [f"check.py 退出 {result.returncode}：" + "；".join(detail[:5])], []


def cmd_doctor(args: argparse.Namespace) -> int:
    """只读诊断：聚合清单、技能树、目标链接、知识层与 check.py 的失败项。"""
    target = Path(args.target).expanduser().resolve()
    problems: list[tuple[str, str, str]] = []
    infos: list[str] = []

    def problem(area: str, message: str, advice: str = "") -> None:
        problems.append((area, message, advice))

    try:
        sources = skill_sources()
    except ValueError as exc:
        sources = {}
        problem("源技能", str(exc), "按 skills/<分类>/<技能>/SKILL.md 补上技能后再发布")
    try:
        manifest = load_manifest()
        managed_files = expand_all(manifest.managed)
        seeded_files = expand_all(manifest.seeded)
    except ValueError as exc:
        problem("清单", str(exc), "修好 manifest.json 后重跑 doctor")
        return emit_doctor(target, problems, infos)

    if manifest.schema is None:
        problem("清单", "缺少 schema 版本", "在 manifest.json 声明清单结构版本")
    if manifest.version is None:
        problem("清单", "缺少发布版本 version", "在 manifest.json 声明 x.y.z 形式的发布版本")
    if manifest.min_compatible is None:
        problem("清单", "缺少最低兼容版本 min_compatible", "在 manifest.json 声明最低兼容版本")
    if manifest.profiles:
        infos.append(f"清单: schema {manifest.schema}，version {manifest.version}，profile {'/'.join(sorted(manifest.profiles))}")
        for message in profile_problems(manifest, sources):
            problem("清单", message, "修好 profile 定义：技能存在、共享依赖同组、all 覆盖全部技能")
    else:
        problem("清单", "缺少 profiles 定义", "在 manifest.json 声明 core/engineering/unity/skynet/all")
    seen: set[Path] = set()
    for rel in managed_files + seeded_files:
        if rel in seen:
            problem("清单", f"条目在 managed/seeded 中重复声明：{rel}", "删掉重复条目")
        seen.add(rel)
    for rel in manifest.directories:
        if rel in seen:
            problem("清单", f"directories 条目与发布条目重叠：{rel}", "从 directories 中删掉")
        seen.add(rel)
    for rel in manifest.retired:
        if rel in seen:
            problem("清单", f"retired 与现行条目重叠（会被刚发布就删掉）：{rel}", "从 retired 中删掉")
    for message in undeclared_knowledge_files(manifest.managed, manifest.seeded):
        problem("清单", message, "补进 manifest.json 或删除该文件")

    for message in source_skill_problems(sources):
        problem("源技能", message, "修好 skills/ 源树后再发布")
    if not any(area == "源技能" for area, _, _ in problems):
        infos.append(f"源技能: {len(sources)} 个技能可发布")

    profile = infer_profile(manifest, target, sources) if sources else "none"
    expected = profile_skills(manifest, profile) if profile in manifest.profiles else list(sources)
    if profile in manifest.profiles:
        infos.append(f"目标 profile: {profile}")
    elif profile == "custom":
        problem("技能链接", "目标技能集合与任何 profile 不一致（profile: custom）", "用 link --profile 重新对齐")
    for name in expected:
        rel = sources[name]
        state = link_state(SKILLS_DIR / rel, target / "skills" / rel.name)
        if state == "same":
            continue
        if state == "missing":
            problem(
                "技能链接",
                f"skills/{rel.name} 缺失",
                f"python3 mozi.py link -t {target} --profile {profile if profile in manifest.profiles else 'all'}",
            )
        elif state == "broken":
            problem("技能链接", f"skills/{rel.name} 是失效链接", "跑一次 link 清理，或手工删除")
        else:
            problem(
                "技能链接",
                f"skills/{rel.name} 不是指向本 checkout 的链接（foreign）",
                "确认归属后加 --force 重新链接",
            )
    for rel in broken_links(target / "skills"):
        if rel.name in expected:
            continue
        problem("技能链接", f"skills/{rel.as_posix()} 是失效链接", "跑一次 link 清理，或手工删除")
    for message in dead_sibling_links(target, sources):
        problem("技能链接", message, "把依赖技能一起链接（用 --profile）")

    for rel in managed_files:
        state = file_state(ROOT / rel, target / rel)
        if state == "same":
            continue
        if state == "missing":
            problem("知识层", f"缺少 {rel.as_posix()}", f"python3 mozi.py copy -t {target}")
        elif state == "differs":
            problem(
                "知识层",
                f"{rel.as_posix()} 与源不一致（本地改动或旧版本）",
                "跑 copy 会用上游版本覆盖；要保留本地改动先手工合并，或加 --managed=preserve-local",
            )
        else:
            problem("知识层", f"{rel.as_posix()} 被非普通文件占用（foreign）", "移走占用后跑 copy")
    for rel in seeded_files:
        state = seeded_state(target / rel)
        if state == "missing":
            problem("知识层", f"缺少 {rel.as_posix()}（seeded）", f"python3 mozi.py copy -t {target}")
        elif state == "foreign":
            problem("知识层", f"{rel.as_posix()} 不是普通文件（foreign，seeded）", "移走占用后跑 copy")
    for rel in manifest.directories:
        state = directory_state(target / rel)
        if state == "missing":
            problem("目标目录", f"缺少 {rel.as_posix()}/", f"python3 mozi.py copy -t {target}")
        elif state == "foreign":
            problem("目标目录", f"{rel.as_posix()}/ 被文件或符号链接占着（foreign）", "移走占用后跑 copy")
    if manifest.directories and not any(area == "目标目录" for area, _, _ in problems):
        infos.append(f"目标目录: {len(manifest.directories)} 项存在")
    for rel in manifest.retired:
        if (target / rel).exists():
            problem("知识层", f"已退役位置仍在：{rel.as_posix()}", f"python3 mozi.py copy -t {target}")
    if not any(area == "知识层" for area, _, _ in problems):
        infos.append(f"知识层: managed {len(managed_files)} 项一致，seeded {len(seeded_files)} 项存在")

    failed, passed = check_runner_problems(target)
    for item in failed:
        problem("知识层自检", item, "按 check.py 的 FAIL 行修复目标知识层")
    infos.extend(passed)

    return emit_doctor(target, problems, infos)


def emit_doctor(target: Path, problems: list[tuple[str, str, str]], infos: list[str]) -> int:
    """doctor 的统一输出：逐项结果 + 结论/证据等级/证据/剩余不确定性。"""
    for info in infos:
        print(f"OK   {info}")
    for area, message, advice in problems:
        print(f"FAIL {area}: {message}")
        if advice:
            print(f"     建议：{advice}")
    print(f"结论：{'通过' if not problems else '发现 %d 项违规' % len(problems)}")
    print("证据等级：实测")
    print(f"证据：python3 mozi.py doctor -t {target}；清单、源技能树、目标链接、知识层与 check.py 的上述检查")
    print("剩余不确定性：未运行目标项目自己的构建与测试；seeded 内容归目标项目所有，不判漂移")
    return 0 if not problems else 1


def cmd_migrate(args: argparse.Namespace) -> int:
    """只读预览迁移：列出会变更的文件、潜在冲突与需要人工处理的项目。"""
    if not args.dry_run:
        return fail("migrate 目前只支持 --dry-run：只检测与报告，不改写文件")
    try:
        manifest = load_manifest()
        managed_files = expand_all(manifest.managed)
        seeded_files = expand_all(manifest.seeded)
        source = parse_version(args.from_version, "--from")
        destination = parse_version(args.to_version, "--to")
        if manifest.version is None:
            raise ValueError("manifest.json 缺少 version，无法判断迁移目标")
        current = parse_version(manifest.version, 'manifest.json 的 "version"')
        minimum = parse_version(manifest.min_compatible, 'manifest.json 的 "min_compatible"') if manifest.min_compatible else None
    except ValueError as exc:
        return fail(str(exc))
    if destination != current:
        return fail(f"--to {args.to_version} 不是当前发布版本 {manifest.version}：本 checkout 只能预览到自己的版本")
    if source > destination:
        return fail("--from 不能高于 --to")
    if source == destination:
        print(f"done: 无需迁移（--from 与 --to 都是 {manifest.version}）")
        return 0

    target = Path(args.target).expanduser().resolve()
    changes = 0
    manual: list[str] = []
    for rel in managed_files:
        state = file_state(ROOT / rel, target / rel)
        if state == "same":
            continue
        if state == "missing":
            print(f"create: {rel.as_posix()}")
            changes += 1
        elif state == "differs":
            print(f"overwrite: {rel.as_posix()}（目标内容与 {manifest.version} 不同，升级会覆盖；本地改动需先合并）")
            changes += 1
        else:
            manual.append(f"{rel.as_posix()}：目标位置被非普通文件占用（foreign），需人工移走")
    for rel in seeded_files:
        state = seeded_state(target / rel)
        if state == "missing":
            print(f"seed: {rel.as_posix()}")
            changes += 1
        elif state == "foreign":
            manual.append(f"{rel.as_posix()}：目标位置不是普通文件（foreign，seeded），需人工移走")
        else:
            print(f"preserve: {rel.as_posix()}（归目标项目所有，不覆盖）")
    for rel in manifest.directories:
        state = directory_state(target / rel)
        if state == "missing":
            print(f"mkdir: {rel.as_posix()}/")
            changes += 1
        elif state == "foreign":
            manual.append(f"{rel.as_posix()}/：目标位置不是目录（foreign），需人工移走")
    for rel in manifest.retired:
        if (target / rel).exists():
            print(f"remove: {rel.as_posix()}（已退役位置）")
            changes += 1
    if minimum is not None and source < minimum:
        manual.append(f"--from {args.from_version} 低于最低兼容版本 {manifest.min_compatible}：需要人工迁移")
    try:
        sources = skill_sources()
        profile = infer_profile(manifest, target, sources)
        if profile == "custom":
            manual.append("目标技能链接与任何 profile 不一致：需人工确认后用 link --profile 对齐")
        for message in dead_sibling_links(target, sources):
            manual.append(message)
    except ValueError as exc:
        manual.append(str(exc))
    for item in manual:
        print(f"manual: {item}")
    print(f"migrate: {manifest.version}（dry-run）将变更 {changes} 项，需人工处理 {len(manual)} 项")
    return 0 if not manual else 1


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

    add("doctor", "只读诊断清单、技能树、目标链接、知识层与 check.py，有违规时退出码 1")
    status = add("status", "只读比对目标与源，有漂移时退出码 1")
    status.add_argument("--format", choices=("text", "json"), default="text", help="输出格式（默认 text）")
    add("link", "先把技能符号链接进去；带 --profile 时只链接该 bundle")
    link = sub.choices["link"]
    link.add_argument("--profile", help="技能 bundle：core / engineering / unity / skynet / photocraft / all（默认全部）")
    link.add_argument("--force", action="store_true", help="覆盖目标里与源不一致的条目")
    copy = add("copy", "把 manifest.json 列出的条目拷贝到目标目录的对应路径")
    copy.add_argument("--managed", choices=STRATEGIES, help="managed 冲突策略（默认 overwrite）")
    copy.add_argument("--seeded", choices=STRATEGIES, help="seeded 冲突策略（默认 preserve-local）")
    copy.add_argument("--strategy", choices=STRATEGIES, help="同时设定 --managed 与 --seeded 的简写")
    copy.add_argument("--force", action="store_true", help="--strategy=overwrite 的兼容别名（会连 seeded 一起覆盖）")
    migrate = add("migrate", "只读预览迁移：变更文件、冲突与需人工处理的项目")
    migrate.add_argument("--from", dest="from_version", required=True, help="迁移前版本（x.y.z）")
    migrate.add_argument("--to", dest="to_version", required=True, help="迁移后版本（必须是当前发布版本）")
    add("unlink", "只删除指向本 checkout 的技能符号链接")

    args = parser.parse_args()
    try:
        return args.handler(args)
    except BrokenPipeError:
        # 读取方提前关闭管道（`doctor | head`）：不是发布状态问题，安静退出而不是抛栈
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return 0


HANDLERS = {
    "doctor": cmd_doctor,
    "status": cmd_status,
    "link": cmd_link,
    "copy": cmd_copy,
    "migrate": cmd_migrate,
    "unlink": cmd_unlink,
}


if __name__ == "__main__":
    raise SystemExit(main())
