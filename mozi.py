#!/usr/bin/env python3
"""mozi 发布入口：把 skills/ 下的技能链接到目标的 skills 目录，或把 manifest.json 列出的条目拷贝到目标目录。

五条命令（示例见 `--help` 末尾）。日常用 `publish` 一条；`link`、`copy`、`unlink` 保留给
只需要动一半的场合：

  python3 mozi.py publish -t <项目根> [--profile core|unity|skynet|photocraft|all]
  python3 mozi.py status  -t <项目根> [--format json]
  python3 mozi.py link    -t <技能根> [--profile ...]
  python3 mozi.py copy    -t <知识根> [--managed|--seeded fail|preserve-local|overwrite]
  python3 mozi.py unlink  -t <技能根>

两个根：知识（`docs/mozi/`、`AGENTS.md` 等）落**项目根**，技能落**技能根下的 `skills/`**
（默认 `<项目根>/.agents`，Claude Code 用 `--harness .claude`）。v1 把两者叠在同一个目录，
于是「技能在 .agents/skills、知识在仓库根」的项目没有一条命令能判完，也没有一次调用能发完。
`-t` 是项目根时按版本戳 → 旧单根布局（`<项目根>/skills` 存在）→ `.agents` 的顺序推定技能根，
推定结果打印在 `roots:` 行上。

`publish` 在发布末尾写 `.mozi/publish.json`（目标侧版本戳）：这一版的版本号、源 checkout 的
HEAD、每个 managed 文件的指纹、每个 seeded 模板剪裁后的指纹、每个技能的链接落点。技能是
链接、锁不住内容，所以「技能是哪一版」由它指向的 checkout 的 HEAD 代言；没有这个戳，
`status` 只能把目标与当前 checkout 比内容，分不清「目标改过」（`local-modified`）与
「上游前进过」（`upstream-newer`），也看不见技能链接指向的是**另一份 checkout**
（`checkout-mismatch`）——正是「技能已是新版、知识还停在旧版」这种漂移长期无人发现的原因。

技能是符号链接（源码只有一份，改源头即生效），按分类目录发现（skills/<分类>/<技能>/），
发布到目标时平铺为 `skills/<技能>` 链接、各自指向具体技能目录（不镜像分类层级）；跨技能
引用（../<技能>/…）只在发布后的平铺树下解析得到，依赖的分类按技能名查，不要求引用方与
被引用方同类。知识是
真实副本（目标项目拥有并改写自己的副本），按仓库相对路径落在目标目录。脚本住在 mozi
checkout 根，源固定为入口所在目录，因此在任意 cwd 下都能执行。
manifest.json 形态：顶层 `managed` 与 `seeded` 两个仓库相对路径数组。条目可以是文件，也可以是
目录（目录按整棵树展开，跳过隐藏文件）。`managed` 归上游所有：`status` 比内容，`copy` 直接
升级；`seeded` 归目标项目所有，只写一遍：`status` 只比存在性，`copy` 只在缺失时写入，
重装必须显式 `--seeded=overwrite`。两类条目拷贝时都会剪掉上游专有片段（`<!-- seed:cut -->` 与
`<!-- /seed:cut -->` 之间的内容），只把说明性文字发布给目标项目——标记说的是「这段不发给
目标」，与条目归谁所有无关；剪裁后的文本也是 `status` 的比对基准。旧形态 `files`（或 v1 的
`knowledge.copied`）仍可读，其中条目一律按 `managed` 处理。`directories` 是发布后目标上必须
存在的目录（如 `.mozi/handoff`）：`copy` 用 `mkdir -p` 建出来并计入摘要，`status` 把缺失报成
漂移。目录内容归目标项目所有，发布器只保证存在，不比内容、不清理。

清单元数据：`schema`（清单结构版本）、`version`（发布版本）、`profiles`（技能 bundle）。
profile 只决定 link 哪些技能；知识层各 profile 相同。
profile 定义由 `status` 与 `link --profile` 共同校验：引用的技能必须存在，有
`../<技能>/playbooks/` 引用的技能其依赖必须同组发布，`all` 必须覆盖全部技能。

升级策略（`copy --managed` 与 `copy --seeded`）：`fail` 发现冲突即失败；`preserve-local`
保留目标内容并报告上游已变；`overwrite` 覆盖。默认值按归属分开：managed 归上游所有，默认
`overwrite`，覆盖时逐条打印 `overwrite:` 行，不静默替换；seeded 归目标项目所有，存在即跳过，
默认 `preserve-local`，模板已变时打印 `stale:` 行提示（这是唯一的上游模板变更信号）。
`--strategy` 是同时设定两组的简写；分组开关与 `--strategy` 同时给出且取值不同时报用法错误，
不让其中一个静默胜出。`--force` 保留为 `--strategy=overwrite` 的兼容别名。

`status --format json` 输出机器可读状态；`status` 同时判源技能树与清单结构，是唯一的只读
门禁：清单、源技能树、目标链接、知识层在同一个命令里判完，有漂移或漏声明时退出 1。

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
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILLS_DIR = ROOT / "skills"
MANIFEST_PATH = ROOT / "manifest.json"
KNOWLEDGE_DIR = ROOT / "docs/mozi"
KNOWLEDGE_REL = KNOWLEDGE_DIR.relative_to(ROOT)
NOTES_DIR = KNOWLEDGE_DIR / "agent-notes"
# 目标侧 `docs/mozi/` 下归目标项目所有的子目录：`status` 不判它们漏声明
PROJECT_OWNED_DIRS = ("local", "agent-notes")

SKIP_PARTS = {".git", "node_modules", "__pycache__"}
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# 技能树里对共享 playbook 的跨技能引用，如 ../mozi-mode/playbooks/bug-fix.md；
# `../<技能>/playbooks/…` 是发布依赖（目标上经 sibling 符号链接解析），依赖的分类按技能名
# 解析，不要求两者同类；「边界」一节的互相说明不算
SKILL_REF = re.compile(r"\]\(\.\./([a-z0-9][a-z0-9-]*)/playbooks/")

STRATEGIES = ("fail", "preserve-local", "overwrite")

# seeded 条目的剪裁标记：块内是上游专有内容（具体条目、仓库侧命令），不随发布出去
SEED_OPEN = "<!-- seed:cut -->"
SEED_CLOSE = "<!-- /seed:cut -->"

# 目标侧版本戳：发布器写在目标项目里的「我是谁、在哪一版、发了什么」。
# 没有它，status 只能拿目标和当前 checkout 比内容，分不清「目标改过」与「上游前进过」，
# 也看不见技能链接指向的是另一份 checkout。
STAMP_REL = Path(".mozi/publish.json")
STAMP_SCHEMA = 2

# 判失败的状态：目标侧漂移（missing/foreign/broken/local-modified/checkout-mismatch）
# 与上游前进（upstream-newer）都算，后者正是「技能已更新、知识还停在旧版」的信号。
DRIFT_STATES = ("missing", "differs", "foreign", "broken", "local-modified", "upstream-newer", "checkout-mismatch")

COMMANDS = """常用命令（publish 是前门；link/copy/unlink 保留给只动一半的场合）：

  python3 mozi.py publish -t ../目标项目 --profile core
  python3 mozi.py status  -t ../目标项目
  python3 mozi.py status  -t ../目标项目 --format json
  python3 mozi.py link    -t ../目标项目/.agents --profile core
  python3 mozi.py copy    -t ../目标项目

  publish 一次发布：技能链到 <技能根>/skills、知识拷到 <项目根>，末尾写 .mozi/publish.json
          版本戳（版本号、源 HEAD、逐文件指纹、逐技能链接落点）；冲突时不写戳。--only 只做
          link 或 copy 一段，版本戳只更新这一段
  status  只读门禁：清单与知识文件双向一致、源技能树、技能根与 sibling 死链、知识层、
          当前 profile 与版本戳，逐条报 missing / same / differs / local-modified /
          upstream-newer / checkout-mismatch / foreign / broken 并给下一步建议；
          有漂移、漏声明或源树不合规时退出 1
  link    先清掉 <目标目录>/skills 里失效的链接，再把技能符号链接进去；--profile 只链接
          该 profile 的技能，并清掉本 checkout 在 profile 外的链接
  copy    把 manifest.json 的 managed 条目升级到 <目标目录>，seeded 条目只在缺失时写入，
          并在写入前剪掉 seed:cut 标记块（上游专有内容不随发布出去）；`directories` 里的
          目录用 mkdir -p 建出来
  unlink  只删除指向本 checkout 的技能符号链接，别的一律不碰

易错开关：

  --dry-run    只打印将要做的动作，不落盘
  --profile    技能 bundle，定义在 manifest.json 的 profiles（见下）；
               profile 自动校验共享依赖在其组内，all 必须覆盖全部技能
  --managed    fail | preserve-local | overwrite；默认 overwrite。managed 归上游所有，
               覆盖时逐条打印 overwrite: 行；要拦下覆盖用 --managed=fail
  --seeded     fail | preserve-local | overwrite；默认 preserve-local。seeded 归目标项目
               所有，存在即跳过；上游模板已变时打印 stale: 行，重装用 --seeded=overwrite
  --strategy   同时设定 --managed 与 --seeded 的简写；与分组开关取值不同时报用法错误
  --force      --strategy=overwrite 的兼容别名（会连 seeded 一起覆盖）
  --format     status 的输出格式：text（默认）或 json
  --project    知识根（默认与 -t 相同）：docs/mozi/ 与根文档落这一层
  --harness    技能根的相对路径（如 .agents / .claude）；默认按版本戳或 .agents 推定
  --only       publish 只做 link 或 copy 一段
  --no-stamp   publish 不写版本戳
"""


def fail(message: str) -> int:
    print("error: " + message, file=sys.stderr)
    return 2


def profile_label() -> str:
    """`--profile` 的候选名单：从 manifest.json 读，手写名单必然在加 profile 时漂移。

    读不到时退回一句话而不是硬编码名单——与实际清单不符的枚举比没有枚举更误导。
    """
    try:
        names = sorted(load_manifest().profiles)
    except (OSError, ValueError):
        return "见 manifest.json"
    return " / ".join(names) if names else "见 manifest.json"


@dataclass(frozen=True)
class Manifest:
    """清单的完整形态；旧形态没有元数据，相关字段为 None / 空。"""

    managed: list[Path]
    seeded: list[Path]
    directories: list[Path] = field(default_factory=list)
    schema: int | None = None
    version: str | None = None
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
        if key and line.startswith(("  ", "\t")):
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

    `managed` 归上游所有（比内容），`seeded` 归目标项目所有（只写一次）。旧形态 `files`
    没有归属信息，一律按 `managed` 处理。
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
        return Manifest(manifest_paths(legacy, "files"), [])
    schema = data.get("schema")
    if schema is not None and not isinstance(schema, int):
        raise ValueError('manifest.json 的 "schema" 必须是整数')
    version = data.get("version")
    if version is not None:
        parse_version(version, 'manifest.json 的 "version"')
    managed = manifest_paths(data.get("managed", []), "managed")
    seeded = manifest_paths(data.get("seeded", []), "seeded")
    return Manifest(
        managed,
        seeded,
        directories=manifest_directories(data.get("directories", []), managed + seeded),
        schema=schema,
        version=version,
        profiles=parse_profiles(data.get("profiles")),
    )


@dataclass(frozen=True)
class Roots:
    """一次发布涉及的两个根：知识落项目根，技能落技能根下的 skills/。

    v1 把两者叠在同一个目录里（`-t .agents` 同时是知识根和技能根），于是真实项目的
    「技能在 .agents/skills、知识在仓库根」这种布局既不能用一条 status 判完，也没法
    一次发布；分开之后 `-t <项目根>` 一条命令就能判完两个根。
    """

    project: Path
    harness: Path
    origin: str = "默认"

    @property
    def skills(self) -> Path:
        return self.harness / "skills"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path) -> str | None:
    """普通文件的内容指纹；符号链接、目录、读不到的文件一律 None（不猜）。"""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        return sha256(path.read_bytes())
    except OSError:
        return None


def source_head() -> tuple[str | None, bool]:
    """当前 checkout 的 git HEAD 与是否有未提交改动；不是 git 仓库时返回 (None, False)。

    技能是链接，锁不住内容，所以「技能是哪一版」只能由它指向的 checkout 的 HEAD 代言。
    """
    try:
        head = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        if head.returncode != 0:
            return None, False
        status = subprocess.run(
            ["git", "-C", str(ROOT), "status", "--porcelain", "--", "skills", "docs/mozi", "manifest.json"],
            capture_output=True,
            text=True,
            check=False,
        )
        return head.stdout.strip() or None, bool(status.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return None, False


STAMP_NESTED = ("roots", "managed", "seeded", "harnesses")


def harness_key(roots: Roots) -> str:
    """harness 在戳里的键：相对项目根的路径，单根布局是 "."。

    同一个项目可以同时有 `.agents/skills` 与 `.claude/skills`；戳按这个键分槽，
    否则后一次发布就把前一个 harness 的记录覆盖掉，门禁对它的漂移彻底失明。
    """
    return "." if roots.harness == roots.project else os.path.relpath(roots.harness, roots.project)


def normalize_stamp(data: dict) -> dict:
    """把 schema 1（单 harness）升成 schema 2 的形状，读的人只认一种形状。"""
    if data.get("schema") != 1:
        return data
    raw_roots = data.get("roots")
    roots = raw_roots if isinstance(raw_roots, dict) else {}
    # 缺 harness 时**不能**假设 "."：schema 1 的 "." 意味着「知识根就是技能根」，
    # 据此会把墨子技能写进项目根用户自己的 skills/ 目录。留空表示「不知道」，
    # 由 resolve_roots 走「没有记录」的推定路径。
    harness = roots.get("harness") or ""
    upgraded = dict(data)
    upgraded["schema"] = STAMP_SCHEMA
    upgraded["harnesses"] = {}
    if harness:
        upgraded["harnesses"][harness] = {
            "profile": data.get("profile") or "",
            "skills": data.get("skills") or {},
        }
    upgraded["roots"] = {"project": roots.get("project") or ".", "harness": harness}
    upgraded.pop("profile", None)
    upgraded.pop("skills", None)
    return upgraded


def read_stamp(project: Path) -> tuple[dict | None, str]:
    """读目标侧版本戳，返回 (戳, 拒收原因)；缺失时是 (None, "")。

    拒收原因要能分开「没有戳」与「戳坏了」：两者的判定能力不同（后者仍能判内容，
    但分不出 local-modified 与 upstream-newer），而这个差别必须能被 `status --format json`
    与 publish 的写戳决定看见——降级成两方比对是失败安全的，静默覆盖别人的新版戳不是。
    """
    path = project / STAMP_REL
    if not path.is_file():
        return None, ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"{path} 不是合法 JSON（{exc.__class__.__name__}）"
    if not isinstance(data, dict):
        return None, f"{path} 顶层不是对象"
    if data.get("schema") not in (1, STAMP_SCHEMA):
        return None, f"{path} 的 schema 是 {data.get('schema')!r}，本版认 1..{STAMP_SCHEMA}"
    data = normalize_stamp(data)
    # 嵌套字段是手改与合并冲突的高发处；形状不对就整份拒收，别让 status 在比对中途抛栈
    for key in STAMP_NESTED:
        if key in data and not isinstance(data[key], dict):
            return None, f"{path} 的 {key} 不是对象"
    for group in ("managed", "seeded"):
        for value in (data.get(group) or {}).values():
            if not isinstance(value, str):
                return None, f"{path} 的 {group} 指纹不是字符串"
    for name, entry in (data.get("harnesses") or {}).items():
        if not isinstance(entry, dict):
            return None, f"{path} 的 harnesses[{name}] 不是对象"
        if not isinstance(entry.get("skills", {}), dict):
            return None, f"{path} 的 harnesses[{name}].skills 不是对象"
        if not isinstance(entry.get("profile", ""), str):
            return None, f"{path} 的 harnesses[{name}].profile 不是字符串"
    return data, ""


def build_stamp(
    roots: Roots,
    manifest: Manifest,
    sources: dict[str, Path],
    profile: str,
    previous: dict | None = None,
) -> dict:
    """记下这一版发布的上游指纹：managed 记源文件，seeded 记剪裁后的模板，技能记链接落点。

    记的是**上游**指纹而不是目标指纹：目标与它不同才说明目标被改过或上游前进过，
    两者都记目标指纹就永远相等，比对退化成恒真。

    `previous` 用来保住**别的** harness 的记录：一次 `publish --harness .agents` 不该
    抹掉 `.claude` 那一槽，否则门禁对另一个 harness 的漂移立刻失明。
    """
    head, dirty = source_head()
    managed: dict[str, str] = {}
    for rel in expand_all(manifest.managed):
        digest = published_sha(ROOT / rel, rel)
        if digest:
            managed[rel.as_posix()] = digest
    seeded: dict[str, str] = {}
    for rel in expand_all(manifest.seeded):
        try:
            seeded[rel.as_posix()] = sha256(seed_text(ROOT / rel, rel.as_posix()).encode("utf-8"))
        except ValueError as exc:
            print(f"warn: {exc}（该条目未记进版本戳）", file=sys.stderr)
    skills: dict[str, dict[str, str]] = {}
    for name in profile_skills(manifest, profile) if profile in manifest.profiles else sorted(sources):
        rel = sources.get(name)
        if rel is None:
            continue
        skills[name] = {
            "source": rel.as_posix(),
            "link": str(roots.skills / rel.name),
            "version": manifest.version or "",
            "head": head or "",
        }
    harnesses: dict[str, dict] = {}
    if previous is not None:
        for name, entry in (previous.get("harnesses") or {}).items():
            if name != harness_key(roots) and isinstance(entry, dict):
                harnesses[name] = entry
    harnesses[harness_key(roots)] = {"profile": profile, "skills": skills}
    return {
        "schema": STAMP_SCHEMA,
        "version": manifest.version or "",
        "manifest_schema": manifest.schema,
        "published_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": str(ROOT),
        "source_head": head or "",
        "source_dirty": dirty,
        # 记下「最近一次发布的槽」，供 resolve_roots 下一趟推定：不记的话，一个只接过
        # `.claude` 的项目跑不带 --harness 的 publish 会凭空在 `.agents` 建第二套链接，
        # 而 status 两槽都判绿——发错地方且门禁全绿。
        "roots": {"project": ".", "harness": harness_key(roots)},
        "managed": managed,
        "seeded": seeded,
        "harnesses": harnesses,
    }


def write_stamp(roots: Roots, stamp: dict, dry_run: bool) -> int:
    """写版本戳；内容除时间戳外没变就跳过，免得每次发布都在目标仓库留一行 diff。"""
    path = roots.project / STAMP_REL
    if dry_run:
        print(f"would stamp: {path}")
        return 0
    previous, rejected = read_stamp(roots.project)
    if rejected and path.is_file():
        # 目标里那份戳来自别的版本（更高 schema、被手改、合并冲突残留）：覆盖它等于
        # 用旧格式记录抹掉别人更新的记录，而且没人会发现。留原文件，让人来处置。
        print(f"error: 目标已有版本戳但本版不认：{rejected}", file=sys.stderr)
        print(
            "error: 不覆盖它。确认可以丢弃后自行删除该文件，或先用更新版本的墨子发布",
            file=sys.stderr,
        )
        return 1
    if previous is not None:
        trimmed_old = {key: value for key, value in previous.items() if key != "published_at"}
        trimmed_new = {key: value for key, value in stamp.items() if key != "published_at"}
        if trimmed_old == trimmed_new:
            print(f"stamp: 未变（{path}）")
            return 0
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stamp, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"error: 无法写入版本戳 {path}：{exc}", file=sys.stderr)
        return 1
    slots = "、".join(
        f"{name}（profile {entry.get('profile') or '?'}）"
        for name, entry in sorted((stamp.get("harnesses") or {}).items())
    )
    print(
        f"stamp: {path}（{stamp['version'] or '未声明版本'}"
        f" @ {(stamp['source_head'] or 'no-git')[:7]}，harness {slots or '无'}）"
    )
    return 0


def in_linked_worktree() -> str | None:
    """当前 checkout 是不是 `git worktree add` 出来的：返回主 checkout 路径，否则 None。

    从 worktree 发布会把目标的技能链接指到这个临时目录；删除 worktree 即全体死链。
    这不是禁止，但必须让人看见——否则一次「顺手验证」就把所有目标改指向了草稿。
    """
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--git-dir", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return None
        lines = result.stdout.split()
        if len(lines) != 2:
            return None
        git_dir = (ROOT / lines[0]).resolve()
        common = (ROOT / lines[1]).resolve()
        return str(common.parent) if git_dir != common else None
    except (OSError, subprocess.SubprocessError):
        return None


LEGACY_SKILL = re.compile(r"(?:^|/)skills/[^/]+/[^/]+$")
HARNESS_DIRS = (".agents", ".claude")


def looks_like_legacy_target(directory: Path) -> bool:
    """`<dir>` 是不是 v1 发布出来的单根目标（知识与技能同层）。

    正方向（必须活着）：v1 的技能链接解析到**某个墨子 checkout** 的 `skills/<分类>/<技能>`。
    只看「长得像 skills/a/b」不够——用户自己的 `skills/` 里完全可能有 `…/skills/ui/button`
    这种链接，认错了就会把墨子的链接写进用户的源码目录，还会顺手清掉那里的失效链接。

    反方向（链接全失效）：checkout 被删或搬走后，`-t .agents` 上的链接全是 dangling，
    解析不出任何东西；这时用「目录名是 .agents/.claude 且下面有内容」认它，否则
    `publish -t .agents` 会在 `.agents/` 里再套一层 `.agents/skills`。
    """
    skills = directory / "skills"
    if not skills.is_dir():
        return False
    for rel in linked_entries(skills):
        dest = skills / rel
        if not (dest.is_symlink() and dest.exists()):
            continue
        resolved = dest.resolve()
        if not LEGACY_SKILL.search(str(resolved)):
            continue
        # v1 的落点是 <checkout>/skills/<分类>/<技能>：checkout 根必然有 manifest.json
        if (resolved.parents[2] / "manifest.json").is_file():
            return True
    # 反方向（链接全失效）：目录名是 harness 目录且有内容，就按旧单根认
    return directory.name in HARNESS_DIRS and any(skills.iterdir())


def resolve_roots(args: argparse.Namespace) -> Roots:
    """按显式开关、版本戳、旧布局、默认值的顺序定两个根，并把来源打印出来。"""
    target = Path(args.target).expanduser().resolve()
    explicit_project = getattr(args, "project", None)
    project = Path(explicit_project).expanduser().resolve() if explicit_project else target
    harness_arg = getattr(args, "harness", None)
    if harness_arg:
        # `--project` 换的是知识根；技能根仍由 -t 指的那一层决定，别让 -t 静默失效
        candidate = (target / harness_arg).resolve()
        if candidate != project and not candidate.is_relative_to(project):
            # 槽键会写进目标仓库的 .mozi/publish.json：`../shared` 换台机器就指向别处，
            # status 会去判一个不存在的目录并全报 missing。宁可现在报用法错误。
            raise ValueError(f"--harness 必须在项目根之内：{candidate} 不在 {project} 下")
        return Roots(project, candidate, "--harness")
    if explicit_project is not None and target != project:
        # 两个根被显式分开：-t 就是技能根，不再推定
        return Roots(project, target, "--project 与 -t 分开")
    stamp, _rejected = read_stamp(project)
    if stamp is not None:
        recorded = stamp.get("roots") if isinstance(stamp.get("roots"), dict) else {}
        slot = (recorded or {}).get("harness") or ""
        slots = sorted(stamp.get("harnesses") or {})
        if not slot and len(slots) == 1:
            # 旧形状的戳没有记录「最近一槽」，但只接过一个 harness 时答案唯一
            slot = slots[0]
        if not slot and len(slots) > 1:
            # 多个槽又没记最近那一槽：优先取磁盘上真实存在的那个，避免凭空造新槽
            present = [name for name in slots if (project / name / "skills").is_dir()]
            slot = present[0] if len(present) == 1 else ""
        if slot:
            candidate = (project / slot).resolve()
            if candidate != project and not candidate.is_relative_to(project):
                raise ValueError(f"版本戳记的 harness 在项目根之外：{slot}（改掉或删掉 {project / STAMP_REL}）")
            return Roots(project, candidate, "版本戳记录")
    if looks_like_legacy_target(project):
        return Roots(project, project, "旧单根布局（知识在 -t，技能在 -t/skills）")
    return Roots(project, project / ".agents", "默认 .agents")


def is_ours(skills_dir: Path, sources: dict[str, Path]) -> bool:
    """这个 skills 目录里是否至少有一条指向本 checkout 的技能链接。

    用户自己的 `.claude/skills/mytool` 不能被当成墨子的槽：那会让 status 报一堆
    missing 并建议 publish，照做就会往用户的 harness 目录里塞墨子的技能。
    """
    for rel in sources.values():
        state = skill_entry_state(SKILLS_DIR / rel, skills_dir / rel.name)
        if state in ("same", "checkout-mismatch"):
            return True
    return False


def resolve_harnesses(
    args: argparse.Namespace, sources: dict[str, Path] | None = None
) -> list[Roots]:
    """定出这次要判的 harness：显式给一个，或把戳里记的全判一遍。

    「不带 `--harness` 就只判一个」是这次要消灭的行为：项目同时接 `.agents` 与
    `.claude` 时，另一个 harness 的漂移完全没有门禁，`delete .claude/skills/x`
    之后不带参数跑 status 依然退出 0。
    """
    primary = resolve_roots(args)
    explicit_project = getattr(args, "project", None)
    # `--project` 与 `-t` 相同时并没有把两个根分开，不该因此退化成「只判一槽」：
    # 那会让 `status -t R --project R` 漏掉其余槽的漂移并退出 0。
    split_roots = explicit_project is not None and Path(explicit_project).expanduser().resolve() != primary.project
    if getattr(args, "harness", None) or split_roots:
        return [primary]
    if primary.harness == primary.project:
        return [primary]  # 旧单根布局：技能与知识同层，没有第二槽
    stamp, _rejected = read_stamp(primary.project)
    recorded = (stamp.get("harnesses") or {}) if stamp else {}
    keys = sorted(recorded)
    if not keys:
        return [primary]
    harnesses = [Roots(primary.project, (primary.project / key).resolve(), "版本戳记录") for key in keys]
    # 兜底扫一遍两个常见 harness 目录：刚接进来、还没发布过的那个也该被判。
    # 只认「里面确实有本 checkout 的技能链接」的目录——用户自己的 .agents/.claude
    # 不算墨子的槽，否则 status 会把它们判成漂移并建议去发布。
    for name in HARNESS_DIRS:
        candidate = (primary.project / name).resolve()
        if not (candidate / "skills").is_dir():
            continue
        if any(candidate == roots.harness for roots in harnesses):
            continue
        if sources is not None and not is_ours(candidate / "skills", sources):
            continue
        harnesses.append(Roots(primary.project, candidate, "目录存在但未记进版本戳"))
    return harnesses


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
        if NOTES_DIR in path.parents:
            continue
        key = rel.as_posix()
        if key in files or any(key.startswith(directory + "/") for directory in directories):
            continue
        problems.append(f"未声明的知识文件：{key}")
    return problems


def undeclared_target_files(project: Path, *groups: list[Path]) -> list[str]:
    """清单的反方向（目标侧）：目标 `docs/mozi/` 里上游名下的多余文件。

    `publish` 只建链接、升 managed、补 seeded，没有删除路径：上游删掉的机制（v6 删掉的
    `docs/mozi/scripts/check.py` 就是）会原样留在目标里，甚至继续被目标的 CI 执行，而此前
    `status` 一个字也不报——源侧漏声明有 `undeclared_knowledge_files` 判，目标侧残留只能靠
    人记得。`local/` 与 `agent-notes/` 归目标项目所有，不在这里判。
    """
    relatives = [rel for group in groups for rel in group]
    files = {rel.as_posix() for rel in relatives if (ROOT / rel).is_file()}
    directories = [rel.as_posix() for rel in relatives if (ROOT / rel).is_dir()]
    knowledge = project / KNOWLEDGE_REL
    if not knowledge.is_dir():
        return []
    problems: list[str] = []
    for path in sorted(knowledge.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(project)
        if SKIP_PARTS.intersection(rel.parts) or any(part.startswith(".") for part in rel.parts):
            continue
        inner = rel.parts[len(KNOWLEDGE_REL.parts) :]
        if inner and inner[0] in PROJECT_OWNED_DIRS:
            continue
        key = rel.as_posix()
        if key in files or any(key.startswith(directory + "/") for directory in directories):
            continue
        problems.append(key)
    return problems


def skill_dependencies(rel: Path, sources: dict[str, Path]) -> list[tuple[str | None, str]]:
    """技能树里 `../<技能>/playbooks/…` 形式的跨技能引用：发布后必须同行到达的依赖。

    分类取**被引用技能自己的**落点（`sources[name].parent`），不是引用方的分类：`../<技能>/`
    由发布后的平铺链接解析，引用方与被引用方可以分居两个分类目录（`skills/gamedev/unity-mode`
    引用 `../mozi-mode/playbooks/…`，而 mozi-mode 在 `skills/mozi/`）。名字解析不到时分类为
    `None`——那是一条真实错误（拼错或该技能已删），由调用方报出来。
    """
    directory = SKILLS_DIR / rel
    if not directory.is_dir():
        return []
    names: set[str] = set()
    for path in sorted(directory.rglob("*.md")):
        if SKIP_PARTS.intersection(path.parts):
            continue
        names.update(SKILL_REF.findall(path.read_text(encoding="utf-8")))
    return sorted(
        ((sources[name].parent.name if name in sources else None, name) for name in names if name != rel.name),
        key=lambda item: item[1],
    )


def profile_problems(manifest: Manifest, sources: dict[str, Path]) -> list[str]:
    """profile 定义的自洽性：技能存在、共享依赖同组、all 覆盖全部、组不重复。"""
    if not manifest.profiles:
        return ["manifest.json 缺少 profiles 定义：link --profile 与 status 需要它"]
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
            for _category, dependency in skill_dependencies(sources[skill], sources):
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
        raise ValueError("manifest.json 没有 profiles 定义，只能用默认 profile：all")
    return discover_skills()


def infer_profile(manifest: Manifest, skills_dir: Path, sources: dict[str, Path]) -> str:
    """从目标技能根上指向本 checkout 的技能链接推断 profile；推断不出时返回 none/custom。"""
    linked = {
        name
        for name, rel in sources.items()
        if link_state(SKILLS_DIR / rel, skills_dir / rel.name) == "same"
    }
    if not linked:
        return "none"
    if not manifest.profiles:
        return "all" if linked == set(sources) else "custom"
    for name in sorted(manifest.profiles):
        if set(manifest.profiles[name]) == linked:
            return name
    return "custom"


def dead_sibling_links(skills_dir: Path, sources: dict[str, Path]) -> list[str]:
    """目标上已链接的技能，其 `../<技能>/playbooks/` 依赖在目标 skills/ 平铺链接里必须同在。"""
    problems: list[str] = []
    for _name, rel in sorted(sources.items()):
        if not (skills_dir / rel.name).exists():
            continue
        for category, dependency in skill_dependencies(rel, sources):
            if category is None:
                # 名字解析不到不是「目标上没链接」：publish 修不了它，源侧
                # source_skill_problems 已经报过「引用了不存在的技能」，这里不再重复报
                continue
            if not (skills_dir / dependency).exists():
                problems.append(
                    f"skills/{rel.as_posix()} 引用 ../{dependency}/playbooks/，"
                    f"但目标上没有 skills/{dependency}（sibling 死链）"
                )
    return problems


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


def same_file(left: Path, right: Path) -> bool:
    """源与目标是不是同一份文件（把墨子发布给墨子自己时会这样）。"""
    try:
        return left.exists() and right.exists() and os.path.samefile(left, right)
    except OSError:
        return False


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


def skill_entry_state(source: Path, dest: Path) -> str:
    """技能条目的状态：把「链接指向另一份 checkout」与「目标上是别的东西」分开。

    v1 与 v2 的 checkout 同时存在时，目标上的链接依然有效（不是 broken），但它指向的那份
    技能与本次要发布的版本不是同一份——`foreign` 分不出这两种情况，漂移就这样静默存在。
    """
    if dest.is_symlink() and not dest.exists():
        return "broken"
    if dest.is_symlink():
        return "same" if dest.resolve() == source else "checkout-mismatch"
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
    pruned: int = 0,
    created: int = 0,
    replaced: int = 0,
    stale: int = 0,
    hint: str = "",
    failed: int = 0,
) -> int:
    if conflicts:
        for conflict in conflicts:
            print(f"error: 目标已存在且与源不一致：{conflict}", file=sys.stderr)
        advice = f"加 {hint} 覆盖" if hint else "确认丢弃目标本地内容后加 --managed=overwrite 或 --seeded=overwrite"
        print(f"error: {advice}（会丢掉目标本地的改动）", file=sys.stderr)
        return 1
    if failed:
        # 写不进去也是失败：退出 0 会让调用方（含 CI）把「打了一堆 error」当成发布成功
        print(f"error: {failed} 项写入失败", file=sys.stderr)
        return 1
    prefix = "would " if dry_run else ""
    tail = f"，清理失效链接 {cleaned} 项" if cleaned else ""
    tail += f"，清理 profile 外链接 {pruned} 项" if pruned else ""
    if kept:
        tail += f"，seeded 跳过 {kept} 项"
        tail += f"（其中上游模板已变 {stale} 项）" if stale else ""
    tail += f"，managed 本地保留 {kept_managed} 项" if kept_managed else ""
    tail += f"，覆盖 {replaced} 项" if replaced else ""
    tail += f"，创建目录 {created} 项" if created else ""
    print(f"done: {prefix}{verb} {actioned} 项，跳过 {skipped} 项{tail}")
    return 0


def published_text(source: Path, rel: Path | None = None) -> str:
    """发布给目标的文本：`managed` 与 `seeded` 一样按 `seed:cut` 剪裁。

    标记的意思就是「这段不发给目标」，与条目归谁所有无关。`docs/mozi/AGENTS.md` 是
    managed（上游所有、随发布覆盖），但它的「自检」一节带着只在墨子仓库成立的维护命令；
    不剪，目标项目就会拿到一份教它跑上游命令的文档，而上游删掉那些命令后也没人看得见。
    """
    return seed_text(source, (rel or Path(source.name)).as_posix())


def published_sha(source: Path, rel: Path | None = None) -> str | None:
    """「应发布的文本」的指纹：戳与 `status` 都拿它比，才与磁盘上的真实字节对得上。"""
    try:
        return sha256(published_text(source, rel).encode("utf-8"))
    except OSError:
        return None


def published_state(source: Path, dest: Path, rel: Path | None = None) -> str:
    """目标与「应发布的文本」比对：剪裁之后，源字节不再等于目标字节。"""
    if not dest.exists():
        return "missing"
    if dest.is_symlink() or not dest.is_file():
        return "foreign"
    # 先解析一次：自发布时源即目标，下面的短路会让标记配对检查失效，而那份源文件
    # 正是所有人看的模板——标记不配对必须在上游自己的树上也报出来。
    want = published_text(source, rel)
    if dest.resolve() == source.resolve():
        # 把墨子发布给墨子自己：目标就是源，剪裁会删掉源里的 seed:cut 块
        return "same"
    return "same" if dest.read_text(encoding="utf-8", errors="ignore") == want else "differs"


def managed_state(source: Path, dest: Path, recorded: str | None, rel: Path | None = None) -> str:
    """managed 条目的三方比对：目标当前内容 / 戳里记的上游内容 / 当前源内容。

    没有戳时只能比两方（same/differs），这是 v1 的行为；有戳才能把「目标改过」
    与「上游前进过」分开——两者在旧状态里都是 `differs`，处置却相反。
    """
    if not dest.exists():
        return "missing"
    if dest.is_symlink() or not dest.is_file():
        return "foreign"
    current = file_sha(dest) or ""
    # 短路前先算上游指纹：自发布时源即目标，short-circuit 会让标记配对检查在
    # 上游自己的树上失效，而那份文件正是所有人看的模板。
    upstream = published_sha(source, rel) or ""
    if dest.resolve() == source.resolve():
        return "same"  # 自发布：目标即源，不能按剪裁后的文本判「上游前进过」
    if current == upstream:
        return "same"
    if recorded and current == recorded:
        return "upstream-newer"  # 目标仍是我们发布的原件，是上游动了
    if recorded:
        return "local-modified"  # 目标改过（含改后又落后于上游）
    return "differs"


def collect_status(harnesses: list[Roots], manifest: Manifest, sources: dict[str, Path]) -> dict:
    """收集 status 的完整状态：人类输出与 JSON 共用同一份数据，规则只写一次。

    收一组 harness 而不是一个：同一个项目可以同时接 `.agents` 与 `.claude`，只判
    其中一个，另一个的漂移就没有门禁——那正是「技能与知识版本不一致」能长期无人
    发现的同一个病根，只是换了个维度。
    """
    project = harnesses[0].project
    stamp, stamp_rejected = read_stamp(project)
    recorded = stamp.get("managed", {}) if stamp else {}
    recorded_seeded = stamp.get("seeded", {}) if stamp else {}
    recorded_harnesses = (stamp.get("harnesses") or {}) if stamp else {}
    profiles: dict[str, str] = {}
    counts: dict[str, int] = {}
    # 顶层 profile 是汇总值，取「最近发布的那一槽」：从无序集合里任取一个，
    # 两槽 profile 不同时输出会随哈希种子变，读的人以为状态在抖
    recent = ((stamp or {}).get("roots") or {}).get("harness") or harness_key(harnesses[0])
    for state in DRIFT_STATES + ("same",):
        counts[state] = 0

    def bump(state: str) -> None:
        counts[state] = counts.get(state, 0) + 1

    skills: list[dict[str, str]] = []
    dead: list[str] = []
    for roots in harnesses:
        key = harness_key(roots)
        recorded_profile = (recorded_harnesses.get(key) or {}).get("profile") or ""
        # 戳里记的 profile 优先：目标上的链接可能被手动增删过，推断会把 profile 判成
        # custom，而「这一槽当初按什么 profile 发布」是发布当时的确定事实。
        profile = (
            recorded_profile
            if recorded_profile in manifest.profiles
            else infer_profile(manifest, roots.skills, sources)
        )
        profiles[key] = profile
        expected = profile_skills(manifest, profile) if profile in manifest.profiles else list(sources)
        for name in expected:
            rel = sources[name]
            dest = roots.skills / rel.name
            state = skill_entry_state(SKILLS_DIR / rel, dest)
            bump(state)
            # 指向别的 checkout 时报出落点，否则「指向哪里」要靠人自己去 readlink
            linked_to = str(dest.resolve()) if dest.is_symlink() and dest.exists() else ""
            skills.append(
                {
                    "path": f"skills/{rel.name}",
                    "state": state,
                    "ownership": "linked",
                    "target": linked_to,
                    "harness": key,
                }
            )
        for rel in broken_links(roots.skills):
            if rel.name in expected:
                continue  # 已在上面按 profile 的技能逐个报过（状态 broken）
            bump("broken")
            skills.append(
                {
                    "path": f"skills/{rel.as_posix()}",
                    "state": "broken",
                    "ownership": "linked",
                    "harness": key,
                }
            )
        dead.extend(f"{message}（{key}）" for message in dead_sibling_links(roots.skills, sources))
    knowledge: list[dict[str, str]] = []
    for rel in expand_all(manifest.managed):
        state = managed_state(ROOT / rel, project / rel, recorded.get(rel.as_posix()), rel)
        bump(state)
        knowledge.append({"path": rel.as_posix(), "state": state, "ownership": "managed"})
    # seeded 归目标项目：内容不判漂移，但「上游模板已变」要能看见——它只由戳算得出，
    # 否则要等下一次 copy 才有 stale: 行，模板演进等于隐形。
    stale: list[str] = []
    for rel in expand_all(manifest.seeded):
        state = seeded_state(project / rel)
        bump(state)
        knowledge.append({"path": rel.as_posix(), "state": state, "ownership": "seeded"})
        recorded_hash = recorded_seeded.get(rel.as_posix())
        if not recorded_hash or state != "same":
            continue
        try:
            current = sha256(seed_text(ROOT / rel, rel.as_posix()).encode("utf-8"))
        except ValueError:
            continue
        if current != recorded_hash:
            stale.append(rel.as_posix())
    directories = [
        {"path": rel.as_posix(), "state": directory_state(project / rel)}
        for rel in manifest.directories
    ]
    directory_drift = [row["path"] for row in directories if row["state"] != "present"]
    undeclared = undeclared_knowledge_files(manifest.managed, manifest.seeded)
    undeclared_target = undeclared_target_files(project, manifest.managed, manifest.seeded)
    manifest_problems = profile_problems(manifest, sources)
    source_problems = source_skill_problems(sources)
    head, dirty = source_head()
    stamp_head = (stamp or {}).get("source_head") or None
    actions: list[str] = []

    def listing(paths: list[str]) -> str:
        shown = "、".join(paths[:5])
        return shown + (" 等" if len(paths) > 5 else "")

    # 每个 harness 各自给一条建议：--profile 是发布参数，把不同 profile 的几槽合并成
    # 一条命令，跑哪一槽就对哪一槽错一半。
    for roots in harnesses:
        key = harness_key(roots)
        drifted = [row["path"] for row in skills if row["harness"] == key and row["state"] != "same"]
        harness_dead = [message for message in dead if message.endswith(f"（{key}）")]
        if not (drifted or harness_dead or profiles.get(key) == "custom"):
            continue
        detail = f"（{listing(drifted + harness_dead)}）" if drifted or harness_dead else ""
        label = profiles.get(key) if profiles.get(key) in manifest.profiles else "all"
        flag = "" if key == "." else f" --harness {key}"
        actions.append(
            f"python3 mozi.py publish -t {project}{flag} --profile {label}{detail}"
        )
    knowledge_drift = [row["path"] for row in knowledge if row["state"] in DRIFT_STATES]
    if knowledge_drift or directory_drift:
        detail = f"（{listing(knowledge_drift + directory_drift)}）"
        # 目录条目不是 managed 内容：它没有「上游版本会覆盖你的改动」这回事，占位异常
        # 只意味着 publish 会把文件或链接清掉建目录。归进文件那条建议会让人白翻 diff。
        if directory_drift and not knowledge_drift:
            missing_dirs = [row["path"] for row in directories if row["state"] == "missing"]
            if len(missing_dirs) == len(directory_drift):
                actions.append(
                    f"python3 mozi.py publish -t {project}{detail}：目录缺失，publish 用 mkdir -p 建出"
                )
            else:
                actions.append(
                    f"python3 mozi.py publish -t {project}{detail}：目录被文件或链接占着，"
                    f"publish 会按 --managed=overwrite 清掉重建"
                )
        else:
            # 建议按状态分：missing/upstream-newer 的文件根本没有本地改动可保，publish 直接
            # 覆盖就好；把它们归进「要保留本地改动先合并」会让人白翻一遍 diff 去找那个改动。
            fresh = [
                row["path"] for row in knowledge if row["state"] in ("upstream-newer", "missing")
            ]
            local = [path for path in knowledge_drift if path not in fresh]
            if fresh and not local:
                actions.append(f"python3 mozi.py publish -t {project}{detail}：目标上没有本地改动，直接覆盖")
            else:
                suffix = "；其中 missing 与 upstream-newer 的无需合并" if fresh else ""
                actions.append(
                    f"python3 mozi.py publish -t {project}{detail}：managed 会被上游版本覆盖，"
                    f"要保留本地改动先手工合并或加 --managed=preserve-local{suffix}"
                )
    if stale:
        actions.append(
            f"seeded 模板已变：{listing(stale)}；目标副本归你所有，需要时用 --seeded=overwrite 重装"
        )
    if undeclared:
        actions.append("把漏声明的知识文件补进 manifest.json，或删除该文件")
    if undeclared_target:
        actions.append(
            f"目标里有上游已不再发布的文件：{listing(undeclared_target)}；"
            "publish 没有删除路径，手工 git rm 掉（先改掉引用它的命令与文档）"
        )
    if manifest_problems or source_problems:
        actions.append("修好 manifest.json 的 profiles 定义与 skills/ 源技能树")
    drift = any(counts[state] for state in DRIFT_STATES) or bool(directory_drift)
    ok = not (drift or undeclared or undeclared_target or dead or manifest_problems or source_problems)
    all_profiles = sorted(set(profiles.values()))
    # 只判了一个槽时，顶层 profile 就是那一槽的值；吐 mixed 会让
    # `status -t X --harness .agents` 报一个并不存在的「混合状态」
    return {
        "target": str(project),
        "roots": {
            "project": str(project),
            "harness": str(project) if len(harnesses) == 1 and harnesses[0].harness == project else "、".join(
                str(roots.harness) for roots in harnesses
            ),
            "origin": "、".join(dict.fromkeys(roots.origin for roots in harnesses)),
        },
        "harnesses": [
            {
                "path": str(roots.harness),
                "key": harness_key(roots),
                "origin": roots.origin,
                "profile": profiles.get(harness_key(roots), ""),
            }
            for roots in harnesses
        ],
        "schema": manifest.schema,
        "version": manifest.version,
        "profile": profiles.get(recent)
        or (all_profiles[0] if len(all_profiles) == 1 else ("mixed" if all_profiles else "")),
        "ok": ok,
        "exit_code": 0 if ok else 1,
        "counts": counts,
        "skills": skills,
        "knowledge": knowledge,
        "directories": directories,
        "stale_templates": stale,
        "stamp_rejected": stamp_rejected,
        "publish": None
        if stamp is None
        else {
            "version": stamp.get("version"),
            "source_head": stamp.get("source_head"),
            "published_at": stamp.get("published_at"),
            "profiles": {name: entry.get("profile") for name, entry in sorted(recorded_harnesses.items())},
            "source": stamp.get("source"),
            "head_moved": bool(stamp_head and head and stamp_head != head),
            "source_dirty": bool(dirty),
        },
        "broken_links": [row["path"] for row in skills if row["state"] == "broken"],
        "dead_links": dead,
        "undeclared": undeclared,
        "undeclared_target": undeclared_target,
        "manifest_problems": manifest_problems,
        "source_problems": source_problems,
        "actions": actions,
    }


def cmd_status(args: argparse.Namespace) -> int:
    """只读比对：逐条报状态，有漂移时退出码 1。"""
    fmt = getattr(args, "format", "text")
    try:
        sources = skill_sources()
        manifest = load_manifest()
        harnesses = resolve_harnesses(args, sources)
        payload = collect_status(harnesses, manifest, sources)
    except ValueError as exc:
        return fail(str(exc))
    if fmt == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return payload["exit_code"]
    version = manifest.version or "未声明"
    print(f"profile: {payload['profile']}（version {version}，schema {manifest.schema if manifest.schema is not None else '未声明'}）")
    harnesses = payload.get("harnesses") or []
    origin = payload["roots"]["origin"] if len(harnesses) <= 1 else ""
    print(
        f"roots:   project={payload['roots']['project']} harness={payload['roots']['harness']}"
        + (f"（{origin}）" if origin else "")
    )
    if len(harnesses) > 1:
        # 一槽一行：哪个 harness 用什么 profile、来源是什么，都摆在明面上
        for entry in harnesses:
            print(f"         {entry['path']}（profile {entry['profile'] or '?'}，{entry['origin']}）")
    stamp = payload["publish"]
    rejected = payload.get("stamp_rejected") or ""
    if rejected:
        # 「被拒」与「没有」必须分开说：前者判定能力降级了，后者只是还没发布过
        print(f"warn: 版本戳被忽略（{rejected}）；本次按两方比对，分不出 local-modified 与 upstream-newer")
    if stamp is None:
        if not rejected:
            print("publish: 没有版本戳（按两方比对；跑一次 publish 才会记下上游版本）")
    else:
        moved = "，上游 HEAD 已前进" if stamp["head_moved"] else ""
        dirty = "，发布时源有未提交改动" if stamp["source_dirty"] else ""
        slots = "、".join(f"{name} {value or '?'}" for name, value in stamp["profiles"].items())
        print(
            f"publish: {stamp['version'] or '未声明版本'} @ {(stamp['source_head'] or 'no-git')[:7]}"
            f"（{stamp['published_at']}，profile {slots or '?'}{moved}{dirty}）"
        )
    for row in payload["skills"] + payload["knowledge"]:
        if row["state"] == "same":
            continue
        target = row.get("target") if isinstance(row, dict) else None
        # 多 harness 时必须标明是哪一槽：`missing skills/mozi-mode` 在两条槽上都是
        # 同一行文字，读的人分不出该修哪个
        slot = row.get("harness") if len(harnesses) > 1 else None
        where = f"[{slot}] " if slot and slot != "." else ""
        print(f"{row['state']:16} {where}{row['path']}" + (f" -> {target}" if target else ""))
    for row in payload["directories"]:
        if row["state"] != "present":
            print(f"{row['state']:16} {row['path']}/")
    counts = payload["counts"]
    # 只列出现过的状态：全量列出会让 `grep local-modified` 在任何一次运行里都命中，
    # 于是「有 local-modified」这种断言恒真，漂移反而被假绿掩护。
    shown = [state for state, value in counts.items() if value]
    summary = "、".join(f"{state} {counts[state]}" for state in (shown or ["same"]))
    # 新判定不进 counts（它不在状态机里），摘要行必须自己带上，否则会出现
    # 「status: same 39」加退出 1 这种自相矛盾的输出
    if payload["undeclared_target"]:
        summary += f"、目标侧多余 {len(payload['undeclared_target'])}"
    drifted_dirs = [row["path"] for row in payload["directories"] if row["state"] != "present"]
    if drifted_dirs:
        summary += f"、目录漂移 {len(drifted_dirs)}"
    print(f"status: {summary}")
    seeded = sum(1 for row in payload["knowledge"] if row["ownership"] == "seeded")
    if seeded:
        print(f"        seeded 本地所有：{seeded} 项只比存在性，改内容不算漂移")
    for rel in payload["stale_templates"]:
        print(f"stale: {rel}（上游模板已变，目标副本保留；--seeded=overwrite 可重装）")
    for problem in payload["undeclared"]:
        print(f"error: {problem}", file=sys.stderr)
    for rel in payload["undeclared_target"]:
        print(
            f"error: 目标里有多余的未声明文件：{rel}（上游已不再发布它，publish 不会删）",
            file=sys.stderr,
        )
    for message in payload["dead_links"]:
        print(f"error: {message}", file=sys.stderr)
    for message in payload["manifest_problems"]:
        print(f"error: {message}", file=sys.stderr)
    for message in payload["source_problems"]:
        print(f"error: {message}", file=sys.stderr)
    for action in payload["actions"]:
        print(f"next: {action}", file=sys.stderr)
    return payload["exit_code"]


def cmd_publish(args: argparse.Namespace) -> int:
    """一次发布：技能链到 <技能根>/skills，知识拷到 <项目根>，最后写目标侧版本戳。

    以前要分开跑 `link -t .agents` 与 `copy -t .`，两条命令跑在不同根上，于是「技能已更新、
    知识还是旧的」这种状态既做不出来一条命令，也没人能判定——现在由同一次调用发出，
    由版本戳记下这一版的上游指纹。
    """
    try:
        managed_policy, seeded_policy = resolve_policies(args)
        manifest = load_manifest()
        sources = skill_sources()
        roots = resolve_roots(args)
        stamp, stamp_rejected = read_stamp(roots.project)
        slot = (stamp or {}).get("harnesses", {}).get(harness_key(roots)) or {}
        profile = getattr(args, "profile", None) or slot.get("profile")
        if profile and manifest.profiles and profile not in manifest.profiles:
            raise ValueError(f"版本戳记的 profile 已不在 manifest.json 里：{profile}（用 --profile 指定）")
        if not profile:
            candidate = infer_profile(manifest, roots.skills, sources)
            profile = candidate if candidate in manifest.profiles else "all"
        skills = profile_skills(manifest, profile)
    except ValueError as exc:
        return fail(str(exc))
    if stamp_rejected and not args.dry_run and not getattr(args, "no_stamp", False):
        # 戳不认就等于「这次发布的落点与历史记录对不上」：再往下走会先按推定布局写一堆
        # 东西，最后才在写戳处失败，留下半发布与一个没人要的目录。先停，让人处置戳。
        print(f"error: 目标已有版本戳但本版不认：{stamp_rejected}", file=sys.stderr)
        print(
            "error: 未做任何写入。删掉那份戳或加 --harness 显式指定技能根后再发布",
            file=sys.stderr,
        )
        return 1
    print(f"roots:   project={roots.project} harness={roots.harness}（{roots.origin}）")
    print(f"profile: {profile}")
    worktree = in_linked_worktree()
    if worktree:
        print(
            f"warn: 发布源是 git worktree（主 checkout：{worktree}）；"
            "目标的技能链接会指向这个 worktree，删掉它即全体死链",
            file=sys.stderr,
        )
    only = getattr(args, "only", None)
    conflicts: list[str] = []
    link = {"actioned": 0, "skipped": 0, "cleaned": 0, "pruned": 0}
    copied = {"actioned": 0, "skipped": 0, "created": 0, "kept": 0, "stale": 0, "replaced": 0}
    if only in (None, "link"):
        link = sync_links(
            roots.skills,
            sources,
            skills,
            prune=True,
            force=getattr(args, "force", False),
            dry_run=args.dry_run,
        )
        conflicts.extend(link["conflicts"])
        prefix = "would " if args.dry_run else ""
        print(
            f"{prefix}链接: {link['actioned']} 项，跳过 {link['skipped']} 项"
            f"，清理失效链接 {link['cleaned']} 项，清理 profile 外链接 {link['pruned']} 项"
        )
    if only in (None, "copy"):
        copied = sync_knowledge(roots.project, manifest, managed_policy, seeded_policy, args.dry_run)
        conflicts.extend(copied["conflicts"])
        prefix = "would " if args.dry_run else ""
        # seeded 保留数必须报出来：只写「拷贝 N 项」会让 15 项的发布看起来只有 8 项，
        # 读者无法从摘要判断剩下的条目是被跳过了还是根本没被看过
        tail = f"，创建目录 {copied['created']} 项" if copied["created"] else ""
        if copied["kept"]:
            tail += f"，seeded 保留 {copied['kept']} 项"
            tail += f"（其中上游模板已变 {copied['stale']} 项）" if copied["stale"] else ""
        print(f"{prefix}拷贝: {copied['actioned']} 项，跳过 {copied['skipped']} 项{tail}")
    if conflicts:
        for conflict in conflicts:
            print(f"error: 目标已存在且与源不一致：{conflict}", file=sys.stderr)
        print(
            "error: 确认丢弃目标本地内容后加 --force（或 --managed=overwrite / --seeded=overwrite）；"
            "版本戳未写入",
            file=sys.stderr,
        )
        return 1
    failed = link.get("failed", 0) + copied.get("failed", 0)
    if failed:
        # 写失败不能退出 0：退出 0 加一份新戳，等于把「没发出去」记成「已发布」，
        # 下一次 status 还会给那份没写成的文件贴上 local-modified 的错标签。
        print(f"error: {failed} 项写入失败；版本戳未写入", file=sys.stderr)
        return 1
    if getattr(args, "no_stamp", False):
        print("stamp: 跳过（--no-stamp）")
        return 0
    stamp_data = build_stamp(roots, manifest, sources, profile, previous=stamp)
    if only:
        # --only 只更新跑过的那一段：没跑的那一段的指纹仍代表目标上的实际内容，
        # 用本次源内容覆盖它会写下一份没人验证过的记录。没有旧戳时也照样删掉那一段，
        # 而不是留下本次源内容的指纹冒充「已发布」。
        if only == "copy":
            # 只拷知识：链接没动，所有 harness 的槽整体沿用上一份
            stamp_data["harnesses"] = dict((stamp or {}).get("harnesses") or {})
        else:
            # 只建链接：知识没动
            for key in ("managed", "seeded"):
                if stamp is not None and key in stamp:
                    stamp_data[key] = stamp[key]
                else:
                    stamp_data.pop(key, None)
    return write_stamp(roots, stamp_data, args.dry_run)


def sync_links(
    skills_dir: Path,
    sources: dict[str, Path],
    skills: list[str],
    prune: bool,
    force: bool,
    dry_run: bool,
) -> dict:
    """把技能链接同步进 skills_dir：清失效链接、按需裁剪 profile 外的本 checkout 链接、补链接。

    `link` 与 `publish` 共用这一段：发布器里「技能落哪个根」由布局决定，链接动作只有一份。
    """
    cleaned = clean_broken_links(skills_dir, dry_run)
    pruned = 0
    if prune and skills_dir.is_dir():
        # 只清指向本 checkout、但不属于该 profile 的链接；目标上链接平铺，按技能名逐个看
        for name in sorted(set(sources) - set(skills)):
            rel = sources[name]
            dest = skills_dir / rel.name
            if not dest.is_symlink() or dest.resolve() != SKILLS_DIR / rel:
                continue
            print(f"{'would unlink (not in profile)' if dry_run else 'unlink (not in profile)'}: {dest}")
            if dry_run or remove_entry(dest):
                pruned += 1
    if not dry_run:
        try:
            skills_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(f"error: 无法创建技能根 {skills_dir}：{exc}", file=sys.stderr)
            return {"conflicts": [], "actioned": 0, "skipped": 0, "cleaned": 0, "pruned": 0, "failed": 1}
    conflicts: list[str] = []
    actioned = skipped = failed = 0
    for name in skills:
        rel = sources[name]
        source = SKILLS_DIR / rel
        dest = skills_dir / rel.name
        state = skill_entry_state(source, dest)
        if state == "same":
            skipped += 1
            continue
        if state == "broken":
            # 失效链接已经由 clean_broken_links 处理；dry-run 时这里只报告重建
            if not dry_run and not remove_entry(dest):
                failed += 1
                continue
            state = "missing"
        if state in ("foreign", "checkout-mismatch") and not force:
            conflicts.append(str(dest))
            continue
        if state in ("foreign", "checkout-mismatch") and not dry_run and not remove_entry(dest):
            failed += 1
            continue
        print(f"{'would link' if dry_run else 'link'}: {dest} -> {source}")
        if not dry_run:
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.symlink_to(source)
            except OSError as exc:
                # 建链接失败不能计成成功：否则一次「发布成功」的报告下面什么都没有
                print(f"error: 无法创建链接 {dest}：{exc}", file=sys.stderr)
                failed += 1
                continue
        actioned += 1
    return {
        "conflicts": conflicts,
        "actioned": actioned,
        "skipped": skipped,
        "cleaned": cleaned,
        "pruned": pruned,
        "failed": failed,
    }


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
    result = sync_links(
        Path(args.target).expanduser().resolve() / "skills",
        sources,
        skills,
        prune=profile is not None,
        force=args.force,
        dry_run=args.dry_run,
    )
    return report(
        "链接",
        result["conflicts"],
        result["actioned"],
        result["skipped"],
        args.dry_run,
        result["cleaned"],
        pruned=result["pruned"],
        failed=result["failed"],
    )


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
    """条目发给目标项目的文本：剪掉 seed:cut 标记块，只留说明性文字。

    对 `managed` 与 `seeded` 一视同仁：标记说的是「这段不发给目标」，与条目归谁所有无关。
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

    `text` 给出时写入这段文本而不是源文件的字节：`managed` 与 `seeded` 条目都要先剪掉
    上游专有片段（`seed:cut`）。走文本路径时仍把源文件的权限位搬过去——`copy2` 会带，
    不补的话同一个文件会因为「里面有没有标记块」而拿到不同权限（755 变 644）。
    `replacing` 表示目标已有旧内容：打印 `overwrite:` 而不是 `copy:`，让覆盖在输出里可见。
    """
    verb = "overwrite" if replacing else "copy"
    if not dry_run:
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if (dest.is_symlink() or dest.is_dir()) and not remove_entry(dest):
                return False
            if text is None:
                shutil.copy2(source, dest)
            else:
                dest.write_text(text, encoding="utf-8")
                shutil.copymode(source, dest)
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


def sync_knowledge(
    project: Path,
    manifest: Manifest,
    managed_policy: str,
    seeded_policy: str,
    dry_run: bool,
) -> dict:
    """把知识层同步进 project：建 `directories`、升级 managed、只写一次 seeded。"""
    managed_files = expand_all(manifest.managed)
    seeded_files = expand_all(manifest.seeded)
    # 所有发布文本在**任何写入之前**算完：标记不配对时若等到写 managed 那一刻才抛出，
    # 目标会留下一个建好的目录与几份新文件，也是半发布。
    try:
        texts = {rel: published_text(ROOT / rel, rel) for rel in managed_files}
        seeds = {rel: seed_text(ROOT / rel, rel.as_posix()) for rel in seeded_files}
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return {
            "conflicts": [],
            "actioned": 0,
            "skipped": 0,
            "kept": 0,
            "kept_managed": 0,
            "created": 0,
            "replaced": 0,
            "stale": 0,
            "failed": 1,
        }
    conflicts: list[str] = []
    actioned = skipped = kept = kept_managed = created = 0
    replaced = stale = failed = 0
    # 目录先建：后面的 seeded/managed 条目与交接文件都要落在这些目录里
    for rel in manifest.directories:
        dest = project / rel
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
            verb = "would overwrite" if dry_run else "overwrite"
            print(f"{verb}: {dest}（非目录占位，按 --managed=overwrite 清掉重建）")
            if not dry_run and not remove_entry(dest):
                failed += 1
                continue
        if ensure_directory(dest, dry_run):
            created += 1
        else:
            failed += 1
    for rel in managed_files:
        source, dest = ROOT / rel, project / rel
        state = published_state(source, dest, rel)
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
        # 有 seed:cut 时只能写剪裁后的文本：直接 copy2 会把块一起发过去
        wanted = texts[rel]
        text = None if wanted == source.read_text(encoding="utf-8") else wanted
        ok = copy_entry(source, dest, dry_run, text=text, replacing=existing)
        actioned += ok
        replaced += 1 if ok and existing else 0
        failed += 0 if ok else 1
    for rel in seeded_files:
        source, dest = ROOT / rel, project / rel
        if same_file(source, dest):
            # 把墨子发布给墨子自己：目标上的「副本」就是模板本身，含 seed:cut 块。
            # 拿它跟剪裁后的文本比，必然报「上游模板已变」——那是假警报，不是漂移。
            print(f"skip: {dest}（源与目标同一份：自发布，seeded 不适用）")
            skipped += 1
            continue
        state = seeded_state(dest)
        if state == "missing":
            ok = copy_entry(source, dest, dry_run, seeds[rel])
            actioned += ok
            failed += 0 if ok else 1
            continue
        existing = state == "same"
        drift = existing and dest.read_text(encoding="utf-8", errors="ignore") != seeds[rel]
        if seeded_policy == "overwrite":
            ok = copy_entry(source, dest, dry_run, seeds[rel], replacing=existing)
            actioned += ok
            replaced += 1 if ok and existing else 0
            failed += 0 if ok else 1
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
    return {
        "conflicts": conflicts,
        "actioned": actioned,
        "skipped": skipped,
        "kept": kept,
        "kept_managed": kept_managed,
        "created": created,
        "replaced": replaced,
        "stale": stale,
        "failed": failed,
    }


def cmd_copy(args: argparse.Namespace) -> int:
    try:
        managed_policy, seeded_policy = resolve_policies(args)
        manifest = load_manifest()
    except ValueError as exc:
        return fail(str(exc))
    result = sync_knowledge(
        Path(args.target).expanduser().resolve(),
        manifest,
        managed_policy,
        seeded_policy,
        args.dry_run,
    )
    hint = " 或 ".join(
        f"--{name}=overwrite"
        for name, policy in (("managed", managed_policy), ("seeded", seeded_policy))
        if policy == "fail"
    )
    return report(
        "拷贝",
        result["conflicts"],
        result["actioned"],
        result["skipped"],
        args.dry_run,
        kept=result["kept"],
        kept_managed=result["kept_managed"],
        created=result["created"],
        replaced=result["replaced"],
        stale=result["stale"],
        hint=hint,
        failed=result["failed"],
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
        for category, dependency in skill_dependencies(rel, sources):
            if category is None:
                problems.append(f"skills/{rel.as_posix()} 引用了不存在的技能：{dependency}")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(
        description="把 skills/ 下的技能链接到目标的 skills 目录，或把 manifest.json 列出的条目拷贝到目标目录。",
        epilog=COMMANDS,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        child = sub.add_parser(name, help=help_text)
        child.add_argument("-t", "--target", required=True, help="目标目录（不存在则创建）")
        child.add_argument("--dry-run", action="store_true", help="只打印将要做的动作，不落盘")
        child.set_defaults(handler=HANDLERS[name])
        return child

    status = add("status", "只读门禁：清单、源技能树、技能根、知识层与版本戳，有漂移时退出码 1")
    status.add_argument("--format", choices=("text", "json"), default="text", help="输出格式（默认 text）")
    status.add_argument("--project", help="知识根（默认与 -t 相同）：docs/mozi/ 与根文档落在这一层")
    status.add_argument("--harness", help="技能根的相对路径（如 .agents）；默认按版本戳或 .agents 推定")
    publish = add("publish", "一次发布：技能链到 <技能根>/skills、知识拷到 <项目根>，并写版本戳")
    publish.add_argument("--project", help="知识根（默认与 -t 相同）：docs/mozi/ 与根文档落在这一层")
    publish.add_argument("--harness", help="技能根的相对路径（如 .agents）；默认按版本戳或 .agents 推定")
    publish.add_argument("--profile", help=f"技能 bundle：{profile_label()}")
    publish.add_argument("--only", choices=("link", "copy"), help="只做其中一段（版本戳只更新这一段）")
    publish.add_argument("--managed", choices=STRATEGIES, help="managed 冲突策略（默认 overwrite）")
    publish.add_argument("--seeded", choices=STRATEGIES, help="seeded 冲突策略（默认 preserve-local）")
    publish.add_argument("--strategy", choices=STRATEGIES, help="同时设定 --managed 与 --seeded 的简写")
    publish.add_argument("--force", action="store_true", help="覆盖目标里与源不一致的条目")
    publish.add_argument("--no-stamp", action="store_true", help="不写版本戳（默认写）")
    add("link", "先把技能符号链接进去；带 --profile 时只链接该 bundle")
    link = sub.choices["link"]
    link.add_argument("--profile", help=f"技能 bundle：{profile_label()}（默认全部）")
    link.add_argument("--force", action="store_true", help="覆盖目标里与源不一致的条目")
    copy = add("copy", "把 manifest.json 列出的条目拷贝到目标目录的对应路径")
    copy.add_argument("--managed", choices=STRATEGIES, help="managed 冲突策略（默认 overwrite）")
    copy.add_argument("--seeded", choices=STRATEGIES, help="seeded 冲突策略（默认 preserve-local）")
    copy.add_argument("--strategy", choices=STRATEGIES, help="同时设定 --managed 与 --seeded 的简写")
    copy.add_argument("--force", action="store_true", help="--strategy=overwrite 的兼容别名（会连 seeded 一起覆盖）")
    add("unlink", "只删除指向本 checkout 的技能符号链接")

    args = parser.parse_args()
    try:
        return args.handler(args)
    except BrokenPipeError:
        # 读取方提前关闭管道（`status | head`）：不是发布状态问题，安静退出而不是抛栈
        with contextlib.suppress(OSError, ValueError):
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


HANDLERS = {
    "status": cmd_status,
    "publish": cmd_publish,
    "link": cmd_link,
    "copy": cmd_copy,
    "unlink": cmd_unlink,
}


if __name__ == "__main__":
    raise SystemExit(main())
