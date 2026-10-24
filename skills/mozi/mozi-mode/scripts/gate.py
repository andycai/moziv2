#!/usr/bin/env python3
"""交付证据门禁：只读判 receipt 的字段、候选一致性、处置与预算。

契约（verb、参数、字段、退出码、JSON 字段、拒绝原因闭集）写在 Agent Note
`2026-10-24-independent-acceptance-gates` 的「辅助命令契约」一节与技能内 `GATES.md`；
本文件只填实现，不改契约。

它不派生 agent、不改源码、不合并、不清理现场，也不执行 receipt 里的任何命令字符串：
receipt 只被当作数据读，Git 调用一律用参数数组与固定 verb。
独立性只有声明级证据——门禁只判 B/C 的派发记录彼此一致，不证明记录未伪造。

判据载体必须列出与 receipt 一致的条目（`- <id>：<text>`，也接受 `1.` 编号与缩进续行），并且哈希取自
**候选提交**里的那份内容，不是工作区：工作区放宽判据而证据未变，同样要失败。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA = 1

# 分级决定需要哪几段记录；分级之外的取值一律拒绝，不给「漏写 grade」的默许空间。
GRADES: dict[str, tuple[str, ...]] = {
    "full": ("A", "B", "C"),
    "acceptance": ("A", "B"),
    "review": ("A", "C"),
    "minimal": ("A",),
}
RECORD_STAGES = {"A": "final", "B": "acceptance", "C": "review"}
SOURCE_STAGE = "slice"
RESULTS = ("PASS", "FAIL", "BLOCKED")
SEVERITIES = ("P0", "P1", "P2", "P3")
DISPOSITIONS = ("改", "讨论", "仅记录", "舍弃")
BLOCKING = ("P0", "P1")

# 预算写死在合同里：初始 C0 后最多两个自动修复轮；每个验证角色最多重派一次；
# 同一环境失败最多重试一次。换 agent、换阶段或换 SHA 都不重置。
MAX_FIX_ROUNDS = 2
MAX_REDISPATCH = 1
MAX_ENV_RETRIES = 1

SHA = re.compile(r"^[0-9a-f]{40}$")
HASH = re.compile(r"^[0-9a-f]{64}$")
TEXT = re.compile(r"\S")
# 判据载体的条目：`- c1：行为正确`、`* c1: 行为正确` 或 `1. c1：行为正确`；
# 缩进行并入上一条。只有 `## 判据`/`## 验收判据`/`## 完成判据` 小节存在时只读那一节。
DOC_CRITERION = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+([^\s：:]+)\s*[：:]\s*(\S.*?)\s*$")
DOC_SECTION = re.compile(r"^##\s+(判据|验收判据|完成判据|验收标准)\s*$")
# 载体里允许出现的非判据列表项（前言里的元信息），不参与一一对应
DOC_ID = re.compile(r"^[cC]-?\d+$")
DOC_META = {"日期", "状态", "作者", "来源", "范围", "目标", "背景", "备注"}
# 只有结果字面量或过短的「证据」不算证据。阈值与拒绝集合写在这里，
# GATES.md 用同一组数值说明；发布面测试核对两边，改一处不改另一处会失败。
HOLLOW_EVIDENCE = {
    "PASS", "FAIL", "BLOCKED", "OK", "TRUE", "FALSE", "通过", "已通过", "测试通过",
    "abcd", "abc", "x", "xx", "没复现", "未复现", "见上", "如题", "同上",
}
MIN_EVIDENCE_CHARS = 12
# 恒成功 / 恒失败：`||` 链上「任一恒定成功」就等于整条恒定成功（短路），
# 所以要把「恒定」再分成成功与失败两类，否则 `true || pytest` 会被漏掉。
CONSTANT_FAILURE = {"false", "/bin/false", "/usr/bin/false"}
CONSTANT_SUCCESS = {
    "true", "/bin/true", "/usr/bin/true", ":", "echo", "printf", "yes",
}
# 明确的空转命令：它们对任何代码都给同一个退出码，写进 receipt 连声明都算不上。
# 这是一份**列举**，不是完整判定——包装（`env true`、`sh -c`）可以绕过，门禁看不到执行，
# 也无法分辨证据真伪；它的职责是拦住明显空转的写法，不是证明记录未伪造。
TRIVIAL_COMMANDS = {
    "true", "false", ":", "/bin/true", "/usr/bin/true", "/bin/false", "/usr/bin/false",
    "echo", "printf", "yes", "sleep",
}
# 结果项可以声明「这条命令正常时应以什么状态结束」：否定式检查靠它表达。
EXPECTS = ("success", "failure")

REQUIRED = (
    "schema",
    "task",
    "parent_session",
    "grade",
    "grade_reason",
    "downgrade_by",
    "judgement",
    "base",
    "candidate",
    "criteria",
    "records",
    "findings",
    "budget",
)

# 拒绝原因闭集：测试逐条钉住取值，改代码先改契约。
REASONS = (
    "bad-argument",
    "not-a-git-repository",
    "no-head",
    "bad-receipt",
    "schema-unsupported",
    "missing-field",
    "bad-grade",
    "bad-exemption",
    "missing-exemption",
    "bad-criteria",
    "criteria-hash-mismatch",
    "dirty-criteria",
    "bad-base",
    "bad-candidate",
    "bad-source",
    "stale-candidate",
    "bad-scope",
    "dirty-scope",
    "scope-mismatch",
    "bad-record",
    "missing-evidence",
    "bad-result",
    "criterion-missing",
    "criterion-failed",
    "criterion-blocked",
    "role-conflict",
    "dispatch-conflict",
    "finding-undisposed",
    "finding-blocking",
    "budget-exceeded",
    "changed-during-check",
)


class Refused(Exception):
    """证据不成立：退出码 1，带闭集里的原因代码。"""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


class Usage(Exception):
    """用法错误：退出码 2。"""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message


# ---- Git 与文件（只读） ---------------------------------------------------


def git_try(repo: Path, *args: str) -> tuple[bool, str, str]:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )
    return result.returncode == 0, result.stdout.strip(), result.stderr.strip()


def git_bytes(repo: Path, *args: str) -> tuple[bool, bytes, str]:
    """按字节取内容：判据载体不假设是 UTF-8，也不把行尾改写算进哈希。"""
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=False
    )
    return result.returncode == 0, result.stdout, result.stderr.decode("utf-8", "replace").strip()


def git(repo: Path, *args: str) -> str:
    ok, out, err = git_try(repo, *args)
    if not ok:
        raise Refused("not-a-git-repository", f"git {' '.join(args)} 失败：{err or out}")
    return out


def repo_root(path: Path) -> Path:
    """用 Git 实际能力判断仓库，不只看 `.git` 目录是否存在。"""
    if not path.exists():
        raise Refused("not-a-git-repository", f"{path} 不存在")
    ok, out, _ = git_try(path, "rev-parse", "--show-toplevel")
    if not ok or not out:
        raise Refused("not-a-git-repository", f"{path} 不是 Git 仓库的工作树")
    return Path(out).resolve()


def head_sha(repo: Path) -> str:
    ok, out, _ = git_try(repo, "rev-parse", "--verify", "HEAD")
    if not ok or not out:
        raise Refused("no-head", "仓库还没有任何提交，没有可交付的候选")
    return out


def read_bytes(repo: Path, relative: str, where: str, reason: str) -> bytes:
    try:
        return (repo / relative).read_bytes()
    except OSError as exc:
        raise Refused(reason, f"{where} 无法读取 {relative}：{exc.strerror or exc}") from exc


def candidate_bytes(repo: Path, candidate: str, relative: str, where: str, reason: str) -> bytes:
    """候选快照里的内容：工作区放宽判据时，这份内容不会跟着变。"""
    ok, out, err = git_bytes(repo, "cat-file", "blob", f"{candidate}:{relative}")
    if not ok:
        raise Refused(reason, f"{where} 的 {relative} 不在候选 {candidate[:12]}… 的提交树里：{err}")
    return out


# ---- receipt 取值 ---------------------------------------------------------


def text_field(obj: dict[str, Any], key: str, where: str, reason: str = "missing-field") -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not TEXT.search(value):
        raise Refused(reason, f"{where} 缺少非空字符串 {key}")
    return value


def identity(obj: dict[str, Any], key: str, where: str, reason: str) -> str:
    """身份与派发记录按去空白后的值比较：一个尾随空格不能把同一 agent 变成两个角色。"""
    value = text_field(obj, key, where, reason)
    return " ".join(value.split())


def mapping_field(obj: dict[str, Any], key: str, where: str) -> dict[str, Any]:
    value = obj.get(key)
    if not isinstance(value, dict):
        raise Refused("bad-receipt", f"{where} 的 {key} 必须是对象")
    return value


def string_list(value: Any, where: str, reason: str = "bad-record", allow_empty: bool = True) -> list[str]:
    if not isinstance(value, list):
        raise Refused(reason, f"{where} 必须是字符串数组")
    if not allow_empty and not value:
        raise Refused(reason, f"{where} 不能为空")
    for item in value:
        if not isinstance(item, str) or not TEXT.search(item):
            raise Refused(reason, f"{where} 的每一项都必须是非空字符串")
    return value


def check_relative(repo: Path, raw: str, where: str, reason: str) -> str:
    """receipt 里的路径只能是仓库内相对路径：不接受绝对路径、`..`、路径魔法与通配符。

    判据载体、交付路径清单与 C 的覆盖范围共用这一份校验：两处各写一份时，总有一边会漏掉符号链接。
    """
    if not isinstance(raw, str) or not TEXT.search(raw):
        raise Refused(reason, f"{where} 必须是非空相对路径")
    if raw.startswith(("-", ":")) or any(ch in raw for ch in "*?["):
        raise Refused(reason, f"{where} 不允许路径魔法或通配符：{raw!r}")
    path = Path(raw)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise Refused(reason, f"{where} 必须是仓库内相对路径：{raw!r}")
    normalized = posixpath.normpath(raw)
    if normalized in (".", "") or normalized.startswith("../"):
        raise Refused(reason, f"{where} 归一化后不是仓库内路径：{raw!r}")
    resolved = (repo / normalized).resolve()
    if resolved != repo and repo not in resolved.parents:
        raise Refused(reason, f"{where} 的真实落点不在仓库内：{raw!r}")
    return normalized


def repo_path(repo: Path, raw: str, where: str, reason: str) -> Path:
    return repo / check_relative(repo, raw, where, reason)


def load_receipt(source: str) -> dict[str, Any]:
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    except OSError as exc:
        raise Refused("bad-receipt", f"无法读取 receipt：{exc.strerror or exc}") from exc
    except UnicodeDecodeError as exc:
        raise Refused("bad-receipt", f"receipt 不是 UTF-8 文本：{exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise Refused("bad-receipt", f"receipt 不是合法 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise Refused("bad-receipt", "receipt 必须是单个 JSON 对象")
    return data


# ---- 校验 -----------------------------------------------------------------


def validate_grading(receipt: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    grade = receipt["grade"]
    if not isinstance(grade, str):
        raise Refused("bad-grade", f"grade 必须是字符串，实际是 {type(grade).__name__}")
    if grade not in GRADES:
        raise Refused("bad-grade", f"grade 必须是 {'、'.join(GRADES)} 之一，实际 {grade!r}")
    text_field(receipt, "grade_reason", "receipt", "bad-grade")
    downgrade_by = receipt["downgrade_by"]
    exemption = receipt.get("exemption")
    if grade == "full":
        if downgrade_by not in (None, ""):
            raise Refused("bad-grade", "grade=full 不接受 downgrade_by：没有降级就不写降级人")
        if exemption is not None:
            raise Refused("bad-exemption", "grade=full 不接受豁免字段：豁免只用于非完整门禁")
        return grade, None
    if not isinstance(downgrade_by, str) or not TEXT.search(downgrade_by):
        raise Refused("missing-exemption", "grade != full 必须写明降级授权人 downgrade_by")
    if not isinstance(exemption, dict):
        raise Refused("missing-exemption", "grade != full 必须带 exemption 字段")
    authorized_by = text_field(exemption, "authorized_by", "exemption", "bad-exemption")
    text_field(exemption, "reason", "exemption", "bad-exemption")
    string_list(exemption.get("gaps"), "exemption.gaps", "bad-exemption", allow_empty=False)
    if " ".join(authorized_by.split()) != " ".join(downgrade_by.split()):
        raise Refused("bad-exemption", "exemption.authorized_by 与 downgrade_by 必须是同一个人")
    return grade, exemption


def doc_criteria(content: bytes, relative: str, declared: list[str]) -> dict[str, str]:
    """判据载体里的条目：`- <id>：<text>`（也接受 `1.` 编号与缩进续行）。

    载体可以就是需求文档，所以只把两类行当作判据：id 已在 receipt 里声明的，
    或 id 形如 `c1`/`C1` 这种判据编号。`- 日期：…` 之类的元信息不算判据。
    文档里有 `## 判据` 一类小节时只看那一节，避免把正文例子误收进来。
    """
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Refused("bad-criteria", f"判据载体 {relative} 不是 UTF-8 文本") from exc
    lines = text.splitlines()
    start, end = 0, len(lines)
    for index, line in enumerate(lines):
        if DOC_SECTION.match(line.strip()):
            start = index + 1
            end = next(
                (i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines)
            )
            break
    entries: dict[str, str] = {}
    current: str | None = None
    for line in lines[start:end]:
        match = DOC_CRITERION.match(line)
        if match:
            cid, description = match.group(1), match.group(2).strip()
            if cid in DOC_META or not (cid in declared or DOC_ID.match(cid)):
                current = None
                continue
            if cid in entries:
                raise Refused("bad-criteria", f"判据载体 {relative} 里 id 重复：{cid}")
            entries[cid] = description
            current = cid
            continue
        if current and line.strip() and line.startswith((" ", "\t")):
            entries[current] = f"{entries[current]} {line.strip()}"
    if not entries:
        raise Refused(
            "bad-criteria",
            f"判据载体 {relative} 没有条目：写 `- <id>：<描述>`（或 `1. <id>：<描述>`），与 receipt.criteria 一一对应",
        )
    return entries


def validate_judgement(
    repo: Path, receipt: dict[str, Any], candidate: str
) -> tuple[dict[str, str], dict[str, str]]:
    judgement = mapping_field(receipt, "judgement", "receipt")
    relative = text_field(judgement, "path", "judgement", "bad-criteria")
    expected = text_field(judgement, "hash", "judgement", "bad-criteria")
    if not HASH.fullmatch(expected):
        raise Refused("bad-criteria", "判据版本 hash 必须是 64 位小写十六进制（内容 SHA256）")
    normalized = check_relative(repo, relative, "判据载体", "bad-criteria")
    committed = candidate_bytes(repo, candidate, normalized, "判据载体", "bad-criteria")
    actual = hashlib.sha256(committed).hexdigest()
    if actual != expected:
        raise Refused(
            "criteria-hash-mismatch",
            f"判据载体 {normalized} 的内容哈希与 receipt 不符"
            f"（receipt {expected[:12]}…，候选 {actual[:12]}…）："
            "判据被改写或放宽后，旧证据不得授权新判据",
        )
    declared = [
        str(item.get("id"))
        for item in receipt.get("criteria", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    ]
    return {"path": normalized, "hash": expected}, doc_criteria(committed, normalized, declared)


def criteria_worktree_dirty(repo: Path, relative: str) -> bool:
    """判据载体是否有未提交改动：交给 `git status` 判，不看工作区原始字节。

    比字节会把 `text eol=crlf` 这类 checkout 过滤器造成的差异当成改判据，
    让一个干净的工作区被 `dirty-criteria` 误杀。
    """
    ok, out, err = git_try(repo, "status", "--porcelain", "--", relative)
    if not ok:
        raise Refused("bad-receipt", f"无法读取判据载体状态：{err or out}")
    return bool(out)


def resolve_commit(repo: Path, value: Any, where: str, reason: str) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise Refused(reason, f"{where} 必须是完整 40 位提交 SHA")
    ok, out, _ = git_try(repo, "rev-parse", "--verify", f"{value}^{{commit}}")
    if not ok or not out:
        raise Refused(reason, f"{where} {value} 不是这个仓库里可解析的提交")
    return out


def validate_scope(repo: Path, raw: Any) -> list[str]:
    if not isinstance(raw, list) or not raw:
        raise Refused("bad-scope", "candidate.scope 必须是非空的交付路径清单")
    scope: list[str] = []
    for item in raw:
        normalized = check_relative(repo, item, "candidate.scope", "bad-scope")
        if normalized not in scope:
            scope.append(normalized)
    return scope


def covers(scope: list[str], path: str) -> bool:
    return any(path == entry or path.startswith(entry + "/") for entry in scope)


def changed_paths(repo: Path, base: str, candidate: str) -> list[str]:
    ok, out, err = git_try(repo, "diff", "--no-renames", "--name-only", "-z", f"{base}..{candidate}")
    if not ok:
        raise Refused("bad-base", f"无法比较基线与候选：{err or out}")
    return [path for path in out.split("\0") if path]


def scope_state(repo: Path, scope: list[str]) -> str:
    """失败就抛出：把「问不出来」当成「干净」，正是门禁最不该有的静默降级。"""
    ok, out, err = git_try(repo, "status", "--porcelain", "--", *scope)
    if not ok:
        raise Refused("bad-receipt", f"无法读取交付范围状态：{err or out}")
    return out


def validate_candidate(repo: Path, receipt: dict[str, Any]) -> tuple[str, str, list[str]]:
    base = resolve_commit(repo, mapping_field(receipt, "base", "receipt").get("sha"), "base", "bad-base")
    candidate_block = mapping_field(receipt, "candidate", "receipt")
    candidate = resolve_commit(repo, candidate_block.get("sha"), "candidate", "bad-candidate")
    head = head_sha(repo)
    if candidate != head:
        raise Refused(
            "stale-candidate",
            f"候选 {candidate[:12]}… 不是当前 HEAD {head[:12]}…：新提交之后旧证据不得继续引用",
        )
    ok, _, _ = git_try(repo, "merge-base", "--is-ancestor", base, candidate)
    if not ok:
        raise Refused("bad-base", f"基线 {base[:12]}… 不是候选 {candidate[:12]}… 的祖先")
    scope = validate_scope(repo, candidate_block.get("scope"))
    changed = changed_paths(repo, base, candidate)
    uncovered = [path for path in changed if not covers(scope, path)]
    if uncovered:
        raise Refused(
            "scope-mismatch",
            f"提交范围里有交付路径清单之外的改动：{uncovered[0]}（共 {len(uncovered)} 项）",
        )
    dirty = scope_state(repo, scope)
    if dirty:
        raise Refused("dirty-scope", f"交付范围有未提交改动或未跟踪文件：{dirty.splitlines()[0]}")
    return base, candidate, scope


def validate_criteria(receipt: dict[str, Any], documented: dict[str, str]) -> list[str]:
    criteria = receipt["criteria"]
    if not isinstance(criteria, list) or not criteria:
        raise Refused("bad-criteria", "criteria 必须是非空数组")
    ids: list[str] = []
    for index, item in enumerate(criteria):
        if not isinstance(item, dict):
            raise Refused("bad-criteria", f"criteria[{index}] 必须是对象")
        cid = text_field(item, "id", f"criteria[{index}]", "bad-criteria")
        description = " ".join(text_field(item, "text", f"criteria[{index}]", "bad-criteria").split())
        if cid in ids:
            raise Refused("bad-criteria", f"判据 id 重复：{cid}")
        ids.append(cid)
        if cid not in documented:
            raise Refused(
                "bad-criteria",
                f"判据 {cid} 没有出现在判据载体里：receipt 与载体必须一一对应，不能各写一套",
            )
        if " ".join(documented[cid].split()) != description:
            raise Refused("bad-criteria", f"判据 {cid} 的文本与判据载体不一致")
    extra = [cid for cid in documented if cid not in ids]
    if extra:
        raise Refused("bad-criteria", f"判据载体里有 receipt 未声明的条目：{'、'.join(extra)}")
    return ids


def evidence_problem(evidence: str, command: str | None) -> str | None:
    """结果字面量、填充词或与命令相同的文本都不算证据。

    这是信息量门槛，不是真实性证明：门禁看不到执行过程，只能拒绝明显没内容的记录。
    """
    stripped = " ".join(evidence.split())
    if stripped.upper() in HOLLOW_EVIDENCE or stripped in HOLLOW_EVIDENCE:
        return "证据只是结果字面量或填充词"
    if len(stripped) < MIN_EVIDENCE_CHARS:
        return f"证据过短（少于 {MIN_EVIDENCE_CHARS} 个字符）"
    if command is not None and stripped == " ".join(command.split()):
        return "证据与命令相同：没有记录输出"
    return None


WRAPPERS = {"env", "command", "nohup", "stdbuf", "time", "xargs", "sudo", "exec"}
SHELLS = {"sh", "bash", "zsh", "dash"}
# 解释器里能直接写常量逻辑的开关：`python3 -c 'pass'` 与 `true` 等价
INTERPRETER_EXEC = {"python", "python3", "perl", "ruby", "node"}


def split_commands(command: str) -> tuple[list[str], list[str]]:
    """切分命令，同时返回相邻两段之间的算符。

    返回 `(segments, operators)`，`operators[i]` 连接 `segments[i]` 与 `segments[i+1]`。
    算符与段在同一遍扫描里成对记录，空段被丢掉时不会错位——按「保留段之间的最后一个
    算符」拼接是最容易写错的地方，这里不做近似。

    引号里的分隔符不算：`grep -nE 'a|echo' file`、`git commit -m 'fix; echo bug'`
    都是一条命令，不先配对引号就切会把它们当成复合命令误杀。
    """
    segments: list[str] = []
    operators: list[str] = []
    pending: list[str] = []
    current: list[str] = []
    quote = ""
    index = 0
    while index < len(command):
        char = command[index]
        if quote:
            current.append(char)
            if char == quote:
                quote = ""
            index += 1
            continue
        if char in "'\"":
            quote = char
            current.append(char)
            index += 1
            continue
        operator = ""
        if command.startswith("&&", index) or command.startswith("||", index):
            operator = command[index : index + 2]
        elif char in ";|":
            operator = char
        if not operator:
            current.append(char)
            index += 1
            continue
        segments.append("".join(current).strip())
        operators.append(operator)
        current = []
        index += len(operator)
    segments.append("".join(current).strip())
    # 丢掉空段：每段继承「它前面那串算符里的最后一个」，这样 `a ;; b` 仍对齐到 `;`
    kept_segments: list[str] = []
    kept_operators: list[str] = []
    last_operator = ""
    for position, segment in enumerate(segments):
        if position:
            last_operator = operators[position - 1] if position - 1 < len(operators) else last_operator
        if not segment:
            continue
        if kept_segments:
            kept_operators.append(last_operator)
        kept_segments.append(segment)
    return kept_segments, kept_operators


def trivial_segment(segment: str) -> bool:
    tokens = [token.strip("'\"") for token in segment.split()]
    if not tokens:
        return True
    index = 0
    # 剥掉 `env -i`、`/usr/bin/env`、`nohup`、`stdbuf -oL` 这类前缀
    while index < len(tokens) and tokens[index].lower().rsplit("/", 1)[-1] in WRAPPERS:
        index += 1
        while index < len(tokens) and tokens[index].startswith("-"):
            index += 1
            # 带值的短选项（`-i`、`-u NAME`）由下一轮循环继续跳过
    if index >= len(tokens):
        return True
    head = tokens[index].lower()
    head = head.rsplit("/", 1)[-1]  # `/bin/echo`、`/usr/bin/env` 与裸命令同判
    rest = tokens[index + 1 :]
    if head in TRIVIAL_COMMANDS:
        return True
    if head in SHELLS and any(token in ("-c", "-lc", "-ic") for token in rest):
        inner = [token for token in rest if not token.startswith("-")]
        return recursive_trivial(" ".join(inner)) if inner else True
    if head in INTERPRETER_EXEC and "-c" in rest:
        # `python3 -c <body>`：body 只是一段常量时与 `true` 等价
        body = rest[rest.index("-c") + 1 :]
        text = " ".join(body).strip("'\"")
        return not text or text in {"pass", "None", "0", "print()"} or text.startswith("raise SystemExit")
    if head in {"test", "[", "!["}:
        # 只把「拿常量判真假」当空转：`test -n ""`、`test -z ''`、`test x`、`[ x ]`。
        # `test -f src/app.py` 真的读仓库文件，不能一并拒掉。
        operands = [token.strip("'\"") for token in rest if not token.startswith("-") and token != "]"]
        flags = [token for token in rest if token.startswith(("-n", "-z", "-N"))]
        if flags:
            return all(operand == "" for operand in operands)
        # 没有 -n/-z 时，只有「常量字符串」这种单操作数写法是空转
        return len(operands) == 1 and not any(
            rest_index and rest[rest_index - 1].startswith("-") for rest_index in [rest.index(next(
                token for token in rest if not token.startswith("-") and token != "]"
            ))] if operands
        )
    return False


def trivial_command(command: str) -> bool:
    """命令是否「对任何代码都给同一个退出码」。

    退出状态从哪来，取决于算符：

    - `a; b` 与 `a | b`：取最后一段；
    - `a && b`：最后一段决定结论，但前面每段都必须恒定，整条才恒定；
    - `a || b`：任何一段恒定成功，整条就恒定（`pytest || true` 永远是 0）。

    只做枚举与常见包装的归一化。`env true` 能拦住，`bash -c 'exit $RANDOM'` 拦不住——
    门禁不执行命令、也看不到执行，这一点在 GATES.md 与 Agent Note 里如实写明。
    """
    segments, operators = split_commands(command)
    if not segments:
        return True
    if operators and operators[-1] in (";", "|"):
        # 只看最后一段；但前面若有 `|| <恒成功>`，失败已被吞掉
        if any(
            op == "||" and constant_outcome(segments[index]) is True
            for index, op in enumerate(operators[:-1])
        ):
            return True
        return trivial_segment(segments[-1])
    if operators and operators[-1] == "||":
        # 短路：任一恒成功段都会让整条恒为 0
        return any(constant_outcome(segment) is True for segment in segments) or all(
            trivial_segment(segment) for segment in segments
        )
    # `&&` 或单段：每段都必须恒定
    return all(trivial_segment(segment) for segment in segments)


def constant_outcome(segment: str) -> bool | None:
    """这一段是否恒定成功（True）/ 恒定失败（False）/ 取决于代码（None）。"""
    tokens = [token.strip("'\"") for token in segment.split()]
    index = 0
    while index < len(tokens) and tokens[index].lower().rsplit("/", 1)[-1] in WRAPPERS:
        index += 1
        while index < len(tokens) and tokens[index].startswith("-"):
            index += 1
    if index >= len(tokens):
        return True
    head = tokens[index].lower().rsplit("/", 1)[-1]
    rest = tokens[index + 1 :]
    if head in CONSTANT_FAILURE:
        return False
    if head in CONSTANT_SUCCESS:
        return True
    if head in {"test", "[", "!["}:
        operands = [token.strip("'\"") for token in rest if not token.startswith("-") and token != "]"]
        if len(operands) == 1:
            return bool(operands[0])
    return None


def recursive_trivial(inner: str) -> bool:
    """`bash -c '...'` 里的整条命令：与顶层同一套规则，不能内层更松或更严。"""
    return trivial_command(inner)


def validate_result(
    result: Any, where: str, criteria_ids: list[str], seen: list[str], reason_prefix: str = ""
) -> str:
    if not isinstance(result, dict):
        raise Refused(f"{reason_prefix}bad-result", f"{where} 必须是对象")
    cid = text_field(result, "id", where, f"{reason_prefix}bad-result")
    if cid not in criteria_ids:
        raise Refused(f"{reason_prefix}bad-result", f"{where} 引用了未声明的判据 {cid}")
    if cid in seen:
        raise Refused(f"{reason_prefix}bad-result", f"{where} 重复报告判据 {cid}")
    seen.append(cid)
    outcome = result.get("result")
    if outcome not in RESULTS:
        raise Refused(f"{reason_prefix}bad-result", f"{where} 的 result 必须是 {'、'.join(RESULTS)}")
    evidence = result.get("evidence")
    if not isinstance(evidence, str) or not TEXT.search(evidence):
        raise Refused(f"{reason_prefix}missing-evidence", f"{where} 缺证据：只有一个 PASS 字符串不算证据")
    check_evidence_shape(result, where, reason_prefix, outcome)
    return outcome


def check_evidence_shape(item: dict[str, Any], where: str, reason_prefix: str, outcome: str | None) -> None:
    """方法、退出码与证据的形态检查；`outcome` 为 None 时只看形态，不套结果语义。

    结果项与复现记录共用前半段（method / command / exit_code / observation / evidence），
    但只有结果项有 `result`：复现记录用 `reproduced` 表达观察到什么，两者语义不同，
    硬套同一套算术会把「诚实记录一条正常通过的测试」判成矛盾。
    """
    evidence = item["evidence"]
    method = item.get("method")
    command: str | None = None
    if method == "command":
        command = text_field(item, "command", where, f"{reason_prefix}missing-evidence")
        if trivial_command(command):
            raise Refused(
                f"{reason_prefix}bad-result",
                f"{where} 用的是空转命令 {command!r}：它对任何代码都给同一个退出码，证明不了判据",
            )
        expect = item.get("expect", "success")
        if expect not in EXPECTS:
            raise Refused(f"{reason_prefix}bad-result", f"{where} 的 expect 必须是 {'、'.join(EXPECTS)}")
        exit_code = item.get("exit_code")
        if outcome == "BLOCKED":
            if exit_code is not None and (not isinstance(exit_code, int) or isinstance(exit_code, bool)):
                raise Refused(f"{reason_prefix}bad-result", f"{where} 的 exit_code 必须是整数或 null")
        else:
            if not isinstance(exit_code, int) or isinstance(exit_code, bool):
                raise Refused(f"{reason_prefix}missing-evidence", f"{where} 是命令结果但没有整数 exit_code")
            if outcome is not None:
                # 「通过」的含义取决于这条命令正常时该以什么状态结束：否定式检查靠 expect=failure 表达。
                wanted_pass = exit_code == 0 if expect == "success" else exit_code != 0
                if outcome == "PASS" and not wanted_pass:
                    raise Refused(
                        f"{reason_prefix}bad-result",
                        f"{where} 标记 PASS 但命令退出码是 {exit_code}（expect={expect}）",
                    )
                if outcome == "FAIL" and wanted_pass:
                    raise Refused(
                        f"{reason_prefix}bad-result",
                        f"{where} 标记 FAIL 但命令退出码是 {exit_code}（expect={expect}）",
                    )
    elif method == "operation":
        observation = text_field(item, "observation", where, f"{reason_prefix}missing-evidence")
        problem = evidence_problem(observation, None)
        if problem:
            raise Refused(f"{reason_prefix}missing-evidence", f"{where} 的操作记录不可核对：{problem}")
    else:
        raise Refused(
            f"{reason_prefix}missing-evidence",
            f"{where} 缺方法：必须是 command 或 operation，并附命令或操作记录",
        )
    problem = evidence_problem(evidence, command)
    if problem:
        raise Refused(f"{reason_prefix}missing-evidence", f"{where} {problem}：{evidence[:40]!r}")


def validate_record(
    repo: Path,
    role: str,
    record: Any,
    *,
    expected_stage: str,
    top_base: str,
    top_candidate: str,
    top_judgement: dict[str, str],
    criteria_ids: list[str],
    grade: str,
    where: str,
    sources: bool = False,
) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise Refused("bad-record", f"{where} 必须是对象")
    stage = text_field(record, "stage", where, "bad-record")
    if stage != expected_stage:
        raise Refused("bad-record", f"{where} 的 stage 必须是 {expected_stage}，实际 {stage!r}")
    record["_actor"] = identity(record, "actor", where, "bad-record")
    base = text_field(record, "base", where, "bad-record")
    candidate = text_field(record, "candidate", where, "bad-record")
    if not SHA.fullmatch(base):
        raise Refused("bad-record", f"{where} 的 base 必须是完整提交 SHA")
    if sources:
        # 来源证据来自各切片：它们有自己的基线与候选，但必须是这个仓库里的真实提交。
        resolve_commit(repo, base, f"{where}.base", "bad-source")
        resolve_commit(repo, candidate, f"{where}.candidate", "bad-source")
    else:
        if not SHA.fullmatch(candidate):
            raise Refused("bad-record", f"{where} 的 candidate 必须是完整提交 SHA")
        if base != top_base:
            raise Refused("stale-candidate", f"{where} 的基线 {base[:12]}… 不是最终候选的基线")
        if candidate != top_candidate:
            raise Refused("stale-candidate", f"{where} 的候选 {candidate[:12]}… 不是最终候选")
    if record.get("judgement") != top_judgement:
        raise Refused("criteria-hash-mismatch", f"{where} 用的判据版本与当前判据载体不一致")
    text_field(record, "method", where, "bad-record")
    text_field(record, "environment", where, "bad-record")
    string_list(record.get("gaps"), f"{where}.gaps")
    if role == "C":
        if "coverage" not in record:
            raise Refused("missing-field", f"{where} 缺必填字段：coverage")
        coverage = string_list(record["coverage"], f"{where}.coverage", "bad-record", allow_empty=False)
        record["coverage"] = [
            check_relative(repo, item, f"{where}.coverage[{index}]", "bad-record")
            for index, item in enumerate(coverage)
        ]
        text_field(record, "residual_risk", where, "missing-field")
        return record
    results = record.get("results")
    if not isinstance(results, list) or not results:
        raise Refused("missing-evidence", f"{where} 必须有逐条判据结果")
    seen: list[str] = []
    outcomes: list[str] = []
    for index, result in enumerate(results):
        outcomes.append(validate_result(result, f"{where}.results[{index}]", criteria_ids, seen))
    if not sources:
        missing = [cid for cid in criteria_ids if cid not in seen]
        if missing:
            raise Refused("criterion-missing", f"{where} 缺判据结果：{'、'.join(missing)}")
    if "FAIL" in outcomes:
        raise Refused("criterion-failed", f"{where} 有未通过的判据")
    if "BLOCKED" in outcomes and grade == "full":
        raise Refused("criterion-blocked", f"{where} 有 BLOCKED 判据：完整门禁不接受未测项")
    return record


def validate_roles(records: dict[str, Any], dispatch: dict[str, Any], parent: str, grade: str) -> None:
    actors = {role: record["_actor"] for role, record in records.items()}
    if "B" in actors and actors["B"] == actors["A"]:
        raise Refused("role-conflict", "验收者不能是作者本人")
    if "C" in actors and actors["C"] == actors["A"]:
        raise Refused("role-conflict", "审查者不能是作者本人")
    if "B" in actors and "C" in actors and actors["B"] == actors["C"]:
        raise Refused("role-conflict", "验收者与审查者必须是两个不同的 agent")
    for role in ("B", "C"):
        if role in actors and actors[role] == parent:
            raise Refused("role-conflict", f"{role} 不能是父级会话：独立角色必须由父级派发")
    needed = [role for role in GRADES[grade] if role in ("B", "C")]
    entries: dict[str, tuple[str, str, datetime]] = {}
    for role in needed:
        entry = dispatch.get(role)
        if not isinstance(entry, dict):
            raise Refused("missing-field", f"dispatch.{role} 缺失：派发记录 id、worktree 路径与时间都必填")
        run_id = identity(entry, "run_id", f"dispatch.{role}", "dispatch-conflict")
        worktree = identity(entry, "worktree", f"dispatch.{role}", "dispatch-conflict")
        when_raw = text_field(entry, "dispatched_at", f"dispatch.{role}", "dispatch-conflict")
        if not Path(worktree).is_absolute():
            raise Refused("dispatch-conflict", f"dispatch.{role}.worktree 必须是绝对路径")
        try:
            when = datetime.fromisoformat(when_raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise Refused("dispatch-conflict", f"dispatch.{role}.dispatched_at 不是 ISO 8601 时间") from exc
        for value in (run_id, worktree, when_raw):
            if value == parent:
                raise Refused("dispatch-conflict", f"dispatch.{role} 的字段不能是父级会话")
        entries[role] = (run_id, os.path.normpath(worktree), when)
    if "B" in entries and "C" in entries:
        b, c = entries["B"], entries["C"]
        if b[0] == c[0]:
            raise Refused("dispatch-conflict", "B 与 C 的派发记录 id 相同")
        if b[1] == c[1]:
            raise Refused("dispatch-conflict", "B 与 C 使用同一个 worktree")
        if b[2] == c[2]:
            raise Refused("dispatch-conflict", "B 与 C 的派发时间相同")


def validate_reproduction(finding: dict[str, Any], where: str, expected: bool) -> None:
    """P0/P1 必须带复现记录，并显式声明这次运行观察到了什么。

    `reproduced` 是独立字段，不再借用结果项的 `result`：借用会让「诚实记录一条
    正常通过的测试」被另一层语义判成矛盾。`舍弃` 要求 `reproduced: false`
    （缺陷没能重现），`改` 要求 `reproduced: true`（复现后修好了）。
    """
    reproduction = finding.get("reproduction")
    if not isinstance(reproduction, dict):
        raise Refused(
            "finding-undisposed",
            f"{where} 是 P0/P1 的「{finding.get('disposition')}」：必须带 reproduction"
            "（method + command/exit_code 或 observation + evidence），无法只凭一段说明放行",
        )
    reproduced = reproduction.get("reproduced")
    if not isinstance(reproduced, bool):
        raise Refused(
            "finding-undisposed",
            f"{where}.reproduction 必须写明 reproduced 布尔值："
            "舍弃要 false（缺陷没能重现），改要 true（复现后已修好）",
        )
    if reproduced is not expected:
        raise Refused(
            "finding-undisposed",
            f"{where}.reproduction.reproduced 必须是 {str(expected).lower()}"
            f"（{'舍弃＝缺陷没能重现' if expected is False else '改＝复现后已修好'}），实际 {reproduced}",
        )
    # 复现记录只校验形态：它用 `reproduced` 表达观察到什么，没有结果项的 result 语义。
    if not isinstance(reproduction.get("evidence"), str) or not TEXT.search(reproduction.get("evidence", "")):
        raise Refused(f"{where}.reproduction 缺证据：只写结论不算复现记录")
    check_evidence_shape(reproduction, f"{where}.reproduction", "", None)


def validate_findings(findings: Any) -> None:
    if not isinstance(findings, list):
        raise Refused("bad-record", "findings 必须是数组（可以无发现）")
    ids: list[str] = []
    for index, finding in enumerate(findings):
        where = f"findings[{index}]"
        if not isinstance(finding, dict):
            raise Refused("bad-record", f"{where} 必须是对象")
        fid = text_field(finding, "id", where, "finding-undisposed")
        if fid in ids:
            raise Refused("bad-record", f"finding id 重复：{fid}")
        ids.append(fid)
        for key in ("location", "cause", "impact", "suggestion"):
            text_field(finding, key, where, "finding-undisposed")
        severity = text_field(finding, "severity", where, "finding-undisposed")
        if severity not in SEVERITIES:
            raise Refused("bad-record", f"{where} 的严重度必须是 {'、'.join(SEVERITIES)}")
        disposition = finding.get("disposition")
        if disposition not in DISPOSITIONS:
            raise Refused("finding-undisposed", f"{where} 没有明确处置（{'、'.join(DISPOSITIONS)}）")
        resolved = finding.get("resolved")
        if not isinstance(resolved, bool):
            raise Refused("finding-undisposed", f"{where} 必须写明 resolved 布尔值")
        if disposition == "改":
            evidence = text_field(finding, "evidence", where, "finding-undisposed")
            problem = evidence_problem(evidence, None)
            if problem:
                raise Refused("finding-undisposed", f"{where} 的修复证据不可核对：{problem}")
        if disposition == "舍弃":
            if finding.get("false_positive") is not True:
                raise Refused("finding-undisposed", f"{where} 舍弃必须注明 false_positive: true")
            evidence = text_field(finding, "evidence", where, "finding-undisposed")
            problem = evidence_problem(evidence, None)
            if problem:
                raise Refused("finding-undisposed", f"{where} 的误报证据不可核对：{problem}")
            text_field(finding, "reason", where, "finding-undisposed")
            if severity in BLOCKING:
                validate_reproduction(finding, where, False)
        if disposition in ("讨论", "仅记录"):
            text_field(finding, "reason", where, "finding-undisposed")
        dismissed = disposition == "舍弃" and finding.get("false_positive") is True
        if severity in BLOCKING:
            # 「讨论」与「仅记录」与阻塞严重度语义互斥：自填 resolved=true 不能把它们放行。
            if disposition in ("讨论", "仅记录"):
                raise Refused(
                    "finding-blocking",
                    f"{where} 是 {severity}：只能修复或用可核对证据证明误报，不能只「{disposition}」",
                )
            if disposition == "改" and not resolved:
                raise Refused("finding-blocking", f"{where} 是 {severity}：处置为改但尚未解决")
            if disposition == "舍弃" and not dismissed:
                raise Refused("finding-blocking", f"{where} 是 {severity}：舍弃必须核实为误报")
            if not resolved and not dismissed:
                raise Refused(
                    "finding-blocking",
                    f"{where} 是未解决的 {severity}：必须修复，或用可核对证据证明误报",
                )
            if disposition == "改" and resolved:
                # 修复过的阻塞 finding 要能证明修好了：同样的复现记录，结论必须是 PASS。
                validate_reproduction(finding, where, True)
        if disposition == "改" and not resolved:
            raise Refused("finding-undisposed", f"{where} 处置为改但尚未解决")


def validate_budget(budget: Any) -> None:
    if not isinstance(budget, dict):
        raise Refused("bad-record", "budget 必须是对象")
    rounds = budget.get("fix_rounds")
    if not isinstance(rounds, int) or isinstance(rounds, bool) or rounds < 0:
        raise Refused("bad-record", "budget.fix_rounds 必须是非负整数")
    if rounds > MAX_FIX_ROUNDS:
        raise Refused("budget-exceeded", f"修复轮次 {rounds} 超过上限 {MAX_FIX_ROUNDS}（C0 + C1 + C2）")
    redispatch = budget.get("redispatch")
    if not isinstance(redispatch, dict):
        raise Refused("bad-record", "budget.redispatch 必须是对象")
    for role in ("B", "C"):
        count = redispatch.get(role)
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise Refused("bad-record", f"budget.redispatch.{role} 必须是非负整数")
        if count > MAX_REDISPATCH:
            raise Refused("budget-exceeded", f"角色 {role} 重派 {count} 次，超过上限 {MAX_REDISPATCH}")
    retries = budget.get("env_retries")
    if not isinstance(retries, int) or isinstance(retries, bool) or retries < 0:
        raise Refused("bad-record", "budget.env_retries 必须是非负整数")
    if retries > MAX_ENV_RETRIES:
        raise Refused("budget-exceeded", f"环境重试 {retries} 次，超过上限 {MAX_ENV_RETRIES}")


def snapshot_state(repo: Path, candidate: str, judgement: dict[str, str], scope: list[str]) -> tuple[str, str, str]:
    """检查前后各取一次：HEAD、判据内容与交付范围状态。

    HEAD 必须仍然是候选——只在开头比一次候选，检查期间的新提交就会被算成旧候选的 PASS。
    判据内容按候选 blob 取，工作区是否被改写由 `criteria_dirty` 单独判定。
    """
    current = head_sha(repo)
    if current != candidate:
        raise Refused(
            "changed-during-check",
            f"检查期间 HEAD 变成 {current[:12]}…，不再是候选 {candidate[:12]}…",
        )
    committed = candidate_bytes(repo, candidate, judgement["path"], "判据载体", "bad-criteria")
    return current, hashlib.sha256(committed).hexdigest(), scope_state(repo, scope)


def validate(repo: Path, receipt: dict[str, Any]) -> dict[str, Any]:
    schema = receipt.get("schema")
    if not isinstance(schema, int) or isinstance(schema, bool):
        raise Refused("schema-unsupported", f"receipt schema 必须是整数 {SCHEMA}")
    missing = [key for key in REQUIRED if key not in receipt]
    if missing:
        raise Refused("missing-field", f"receipt 缺必填字段：{'、'.join(missing)}")
    if schema != SCHEMA:
        raise Refused("schema-unsupported", f"receipt schema 必须是 {SCHEMA}")
    parent = identity(receipt, "parent_session", "receipt", "bad-receipt")
    text_field(receipt, "task", "receipt", "bad-receipt")
    grade, _ = validate_grading(receipt)
    base, candidate, scope = validate_candidate(repo, receipt)
    top_judgement, documented = validate_judgement(repo, receipt, candidate)
    criteria_ids = validate_criteria(receipt, documented)
    # 校验一开始就取快照：读完记录后再比，中间的窗口才可能被新提交或改写填上。
    before = snapshot_state(repo, candidate, top_judgement, scope)
    criteria_dirty = criteria_worktree_dirty(repo, top_judgement["path"])

    records = receipt["records"]
    if not isinstance(records, dict):
        raise Refused("bad-record", "records 必须是对象")
    for role in GRADES[grade]:
        if role not in records:
            raise Refused("missing-field", f"grade={grade} 需要 records.{role}")
    validated: dict[str, Any] = {}
    for role in ("A", "B", "C"):
        if role not in records:
            continue
        validated[role] = validate_record(
            repo,
            role,
            records[role],
            expected_stage=RECORD_STAGES[role],
            top_base=base,
            top_candidate=candidate,
            top_judgement=top_judgement,
            criteria_ids=criteria_ids,
            grade=grade,
            where=f"records.{role}",
        )

    sources = receipt.get("sources", [])
    if not isinstance(sources, list):
        raise Refused("bad-record", "sources 必须是数组")
    for index, source in enumerate(sources):
        validate_record(
            repo,
            "A",
            source,
            expected_stage=SOURCE_STAGE,
            top_base=base,
            top_candidate=candidate,
            top_judgement=top_judgement,
            criteria_ids=criteria_ids,
            grade=grade,
            where=f"sources[{index}]",
            sources=True,
        )

    dispatch = receipt.get("dispatch", {})
    if not isinstance(dispatch, dict):
        raise Refused("dispatch-conflict", "dispatch 必须是对象")
    validate_roles(validated, dispatch, parent, grade)
    validate_findings(receipt["findings"])
    validate_budget(receipt["budget"])

    # 检查期间候选或受检内容发生变化：旧结果不能继续引用。
    after = snapshot_state(repo, candidate, top_judgement, scope)
    if before != after:
        raise Refused("changed-during-check", "检查期间候选、判据载体或交付范围发生变化")
    if criteria_dirty:
        raise Refused(
            "dirty-criteria",
            f"判据载体 {top_judgement['path']} 在工作区有未提交改动：那份内容不是候选里的判据",
        )

    verdict = "PASS" if grade == "full" else "已按豁免交付"
    return {
        "ok": True,
        "verb": "check",
        "verdict": verdict,
        "grade": grade,
        "candidate": candidate,
        "base": base,
        "independence": "声明级",
        "checks": [
            "receipt",
            "judgement",
            "criteria",
            "candidate",
            "scope",
            "records",
            "sources",
            "roles",
            "dispatch",
            "findings",
            "budget",
        ],
    }


def cmd_check(args: argparse.Namespace) -> dict[str, Any]:
    repo = repo_root(Path(args.repo))
    receipt = load_receipt(args.receipt)
    return validate(repo, receipt)


class Parser(argparse.ArgumentParser):
    """参数错误也走 JSON 出口：契约要求 stdout 恒为一个 JSON 对象。"""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise Usage("bad-argument", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="gate.py", description="交付证据门禁：只读判 receipt 的一致性")
    verbs = parser.add_subparsers(dest="verb", required=True, parser_class=Parser)
    check = verbs.add_parser("check", help="检查 receipt 是否足以授权当前候选交付")
    check.add_argument("--repo", required=True, help="候选所在的 Git 仓库")
    check.add_argument("--receipt", default="-", help="receipt 路径；`-` 表示标准输入（默认）")
    check.set_defaults(func=cmd_check)
    return parser


def emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    verb = ""
    try:
        parser = build_parser()
        try:
            args = parser.parse_args(argv)
        except Usage as exc:
            verb = next((token for token in (argv or sys.argv[1:]) if not token.startswith("-")), "")
            if verb not in {"check"}:
                verb = ""
            emit({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message})
            return 2
        verb = args.verb
        payload = args.func(args)
    except Usage as exc:
        emit({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message})
        return 2
    except Refused as exc:
        emit({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message})
        return 1
    except OSError as exc:
        # 读不到文件也不能让 stdout 空着：消费方靠 JSON 判定，traceback 不是契约。
        emit({"ok": False, "verb": verb, "reason": "bad-receipt", "message": f"读取失败：{exc.strerror or exc}"})
        return 1
    except Exception as exc:  # noqa: BLE001 - 契约是 stdout 恒为 JSON，兜底比 traceback 有用
        emit(
            {
                "ok": False,
                "verb": verb,
                "reason": "bad-receipt",
                "message": f"receipt 形态导致内部错误：{type(exc).__name__}: {exc}",
            }
        )
        return 1
    emit(payload)
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
