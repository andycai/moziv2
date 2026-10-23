#!/usr/bin/env python3
"""交付证据门禁：只读判 receipt 的字段、候选一致性、处置与预算。

契约（verb、参数、字段、退出码、JSON 字段、拒绝原因闭集）写在 Agent Note
`2026-10-24-independent-acceptance-gates` 的「辅助命令契约」一节与技能内 `GATES.md`；
本文件只填实现，不改契约。

它不派生 agent、不改源码、不合并、不清理现场，也不执行 receipt 里的任何命令字符串：
receipt 只被当作数据读，Git 调用一律用参数数组与固定 verb。
独立性只有声明级证据——门禁只判 B/C 的派发记录彼此一致，不证明记录未伪造。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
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
    "bad-base",
    "bad-candidate",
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


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- receipt 取值 ---------------------------------------------------------


def text_field(obj: dict[str, Any], key: str, where: str, reason: str = "missing-field") -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not TEXT.search(value):
        raise Refused(reason, f"{where} 缺少非空字符串 {key}")
    return value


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


def repo_path(repo: Path, raw: str, where: str, reason: str) -> Path:
    """receipt 里的路径只能是仓库内相对路径：不接受绝对路径、`..`、路径魔法与通配符。"""
    if raw.startswith(("-", ":")) or any(ch in raw for ch in "*?["):
        raise Refused(reason, f"{where} 不允许路径魔法或通配符：{raw!r}")
    path = Path(raw)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise Refused(reason, f"{where} 必须是仓库内相对路径：{raw!r}")
    target = repo / path
    resolved = target.resolve()
    if resolved != repo and repo not in resolved.parents:
        raise Refused(reason, f"{where} 的真实落点不在仓库内：{raw!r}")
    return target


def load_receipt(source: str) -> dict[str, Any]:
    try:
        text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    except OSError as exc:
        raise Refused("bad-receipt", f"无法读取 receipt：{exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise Refused("bad-receipt", f"receipt 不是合法 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise Refused("bad-receipt", "receipt 必须是单个 JSON 对象")
    return data


# ---- 校验 -----------------------------------------------------------------


def validate_grading(receipt: dict[str, Any]) -> tuple[str, str, dict[str, Any] | None, str]:
    grade = receipt["grade"]
    if grade not in GRADES:
        raise Refused("bad-grade", f"grade 必须是 {'、'.join(GRADES)} 之一，实际 {grade!r}")
    grade_reason = text_field(receipt, "grade_reason", "receipt", "bad-grade")
    downgrade_by = receipt["downgrade_by"]
    exemption = receipt.get("exemption")
    if grade == "full":
        if downgrade_by not in (None, ""):
            raise Refused("bad-grade", "grade=full 不接受 downgrade_by：没有降级就不写降级人")
        if exemption is not None:
            raise Refused("bad-exemption", "grade=full 不接受豁免字段：豁免只用于非完整门禁")
        return grade, grade_reason, None, ""
    if not isinstance(downgrade_by, str) or not TEXT.search(downgrade_by):
        raise Refused("missing-exemption", "grade != full 必须写明降级授权人 downgrade_by")
    if not isinstance(exemption, dict):
        raise Refused("missing-exemption", "grade != full 必须带 exemption 字段")
    authorized_by = text_field(exemption, "authorized_by", "exemption", "bad-exemption")
    text_field(exemption, "reason", "exemption", "bad-exemption")
    string_list(exemption.get("gaps"), "exemption.gaps", "bad-exemption", allow_empty=False)
    if authorized_by != downgrade_by:
        raise Refused("bad-exemption", "exemption.authorized_by 与 downgrade_by 必须是同一个人")
    return grade, grade_reason, exemption, downgrade_by


def validate_judgement(repo: Path, receipt: dict[str, Any]) -> tuple[dict[str, str], Path]:
    judgement = mapping_field(receipt, "judgement", "receipt")
    relative = text_field(judgement, "path", "judgement", "bad-criteria")
    expected = text_field(judgement, "hash", "judgement", "bad-criteria")
    if not HASH.fullmatch(expected):
        raise Refused("bad-criteria", "判据版本 hash 必须是 64 位小写十六进制（内容 SHA256）")
    path = repo_path(repo, relative, "判据载体", "bad-criteria")
    if not path.is_file():
        raise Refused("bad-criteria", f"判据载体不存在：{relative}")
    actual = file_hash(path)
    if actual != expected:
        raise Refused(
            "criteria-hash-mismatch",
            f"判据载体 {relative} 的内容哈希已变（receipt {expected[:12]}…，当前 {actual[:12]}…）："
            "判据被改写或放宽后，旧证据不得授权新判据",
        )
    return {"path": relative, "hash": expected}, path


def resolve_commit(repo: Path, value: Any, where: str) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise Refused("bad-candidate" if where == "candidate" else "bad-base", f"{where} 必须是完整 40 位提交 SHA")
    ok, out, _ = git_try(repo, "rev-parse", "--verify", f"{value}^{{commit}}")
    if not ok or not out:
        raise Refused("bad-candidate" if where == "candidate" else "bad-base", f"{where} {value} 不是这个仓库里可解析的提交")
    return out


def validate_candidate(repo: Path, receipt: dict[str, Any]) -> tuple[str, str, list[str]]:
    base = resolve_commit(repo, mapping_field(receipt, "base", "receipt").get("sha"), "base")
    candidate_block = mapping_field(receipt, "candidate", "receipt")
    candidate = resolve_commit(repo, candidate_block.get("sha"), "candidate")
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
    status = git(repo, "status", "--porcelain", "--", *scope)
    if status:
        raise Refused("dirty-scope", f"交付范围有未提交改动或未跟踪文件：{status.splitlines()[0]}")
    return base, candidate, scope


def validate_scope(repo: Path, raw: Any) -> list[str]:
    if not isinstance(raw, list) or not raw:
        raise Refused("bad-scope", "candidate.scope 必须是非空的交付路径清单")
    scope: list[str] = []
    for item in raw:
        if not isinstance(item, str) or not TEXT.search(item):
            raise Refused("bad-scope", "candidate.scope 的每一项都必须是非空字符串")
        trimmed = item.strip().rstrip("/")
        relative = Path(trimmed)
        if trimmed.startswith(("-", ":")) or any(ch in trimmed for ch in "*?["):
            raise Refused("bad-scope", f"candidate.scope 不允许路径魔法或通配符：{item!r}")
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise Refused("bad-scope", f"candidate.scope 必须是仓库内相对路径：{item!r}")
        scope.append(trimmed)
    return scope


def covers(scope: list[str], path: str) -> bool:
    return any(path == entry or path.startswith(entry + "/") for entry in scope)


def changed_paths(repo: Path, base: str, candidate: str) -> list[str]:
    ok, out, err = git_try(repo, "diff", "--name-only", "-z", f"{base}..{candidate}")
    if not ok:
        raise Refused("bad-base", f"无法比较基线与候选：{err or out}")
    return [path for path in out.split("\0") if path]


def validate_criteria(receipt: dict[str, Any]) -> list[str]:
    criteria = receipt["criteria"]
    if not isinstance(criteria, list) or not criteria:
        raise Refused("bad-criteria", "criteria 必须是非空数组")
    ids: list[str] = []
    for index, item in enumerate(criteria):
        if not isinstance(item, dict):
            raise Refused("bad-criteria", f"criteria[{index}] 必须是对象")
        cid = text_field(item, "id", f"criteria[{index}]", "bad-criteria")
        text_field(item, "text", f"criteria[{index}]", "bad-criteria")
        if cid in ids:
            raise Refused("bad-criteria", f"判据 id 重复：{cid}")
        ids.append(cid)
    return ids


def validate_result(
    result: Any, where: str, criteria_ids: list[str], seen: list[str]
) -> str:
    if not isinstance(result, dict):
        raise Refused("bad-result", f"{where} 必须是对象")
    cid = text_field(result, "id", where, "bad-result")
    if cid not in criteria_ids:
        raise Refused("bad-result", f"{where} 引用了未声明的判据 {cid}")
    if cid in seen:
        raise Refused("bad-result", f"{where} 重复报告判据 {cid}")
    seen.append(cid)
    outcome = result.get("result")
    if outcome not in RESULTS:
        raise Refused("bad-result", f"{where} 的 result 必须是 {'、'.join(RESULTS)}")
    evidence = result.get("evidence")
    if not isinstance(evidence, str) or not TEXT.search(evidence):
        raise Refused("missing-evidence", f"{where} 缺证据：只有一个 PASS 字符串不算证据")
    method = result.get("method")
    if method == "command":
        text_field(result, "command", where, "missing-evidence")
        exit_code = result.get("exit_code")
        if outcome == "BLOCKED":
            if exit_code is not None and (not isinstance(exit_code, int) or isinstance(exit_code, bool)):
                raise Refused("bad-result", f"{where} 的 exit_code 必须是整数或 null")
        else:
            if not isinstance(exit_code, int) or isinstance(exit_code, bool):
                raise Refused("missing-evidence", f"{where} 是命令结果但没有整数 exit_code")
            if outcome == "PASS" and exit_code != 0:
                raise Refused("bad-result", f"{where} 标记 PASS 但命令退出码是 {exit_code}")
            if outcome == "FAIL" and exit_code == 0:
                raise Refused("bad-result", f"{where} 标记 FAIL 但命令退出码是 0")
    elif method == "operation":
        text_field(result, "observation", where, "missing-evidence")
    else:
        raise Refused("missing-evidence", f"{where} 缺方法：必须是 command 或 operation，并附命令或操作记录")
    return outcome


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
    sources: bool = False,
) -> dict[str, Any]:
    where = f"records.{role}" if not sources else "sources[]"
    if not isinstance(record, dict):
        raise Refused("bad-record", f"{where} 必须是对象")
    stage = text_field(record, "stage", where, "bad-record")
    if stage != expected_stage:
        raise Refused("bad-record", f"{where} 的 stage 必须是 {expected_stage}，实际 {stage!r}")
    text_field(record, "actor", where, "bad-record")
    base = text_field(record, "base", where, "bad-record")
    candidate = text_field(record, "candidate", where, "bad-record")
    if not SHA.fullmatch(base) or not SHA.fullmatch(candidate):
        raise Refused("bad-record", f"{where} 的 base/candidate 必须是完整提交 SHA")
    if not sources and base != top_base:
        raise Refused("stale-candidate", f"{where} 的基线 {base[:12]}… 不是最终候选的基线")
    if not sources and candidate != top_candidate:
        raise Refused("stale-candidate", f"{where} 的候选 {candidate[:12]}… 不是最终候选")
    if record.get("judgement") != top_judgement:
        raise Refused("criteria-hash-mismatch", f"{where} 用的判据版本与当前判据载体不一致")
    text_field(record, "method", where, "bad-record")
    text_field(record, "environment", where, "bad-record")
    string_list(record.get("gaps"), f"{where}.gaps")
    if role == "C":
        if "coverage" not in record:
            raise Refused("missing-field", f"{where} 缺必填字段：coverage")
        string_list(record.get("coverage"), f"{where}.coverage", "bad-record", allow_empty=False)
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
    actors = {role: record["actor"] for role, record in records.items()}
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
        run_id = text_field(entry, "run_id", f"dispatch.{role}", "dispatch-conflict")
        worktree = text_field(entry, "worktree", f"dispatch.{role}", "dispatch-conflict")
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
            text_field(finding, "evidence", where, "finding-undisposed")
        if disposition == "舍弃":
            if finding.get("false_positive") is not True:
                raise Refused("finding-undisposed", f"{where} 舍弃必须注明 false_positive: true")
            text_field(finding, "evidence", where, "finding-undisposed")
            text_field(finding, "reason", where, "finding-undisposed")
        if disposition in ("讨论", "仅记录"):
            text_field(finding, "reason", where, "finding-undisposed")
        dismissed = disposition == "舍弃" and finding.get("false_positive") is True
        if severity in BLOCKING and not resolved and not dismissed:
            raise Refused(
                "finding-blocking",
                f"{where} 是未解决的 {severity}：必须修复，或用可核对证据证明误报",
            )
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


def validate(repo: Path, receipt: dict[str, Any]) -> dict[str, Any]:
    missing = [key for key in REQUIRED if key not in receipt]
    if missing:
        raise Refused("missing-field", f"receipt 缺必填字段：{'、'.join(missing)}")
    if receipt["schema"] != SCHEMA:
        raise Refused("schema-unsupported", f"receipt schema 必须是 {SCHEMA}")
    parent = text_field(receipt, "parent_session", "receipt", "bad-receipt")
    text_field(receipt, "task", "receipt", "bad-receipt")
    grade, _, _, _ = validate_grading(receipt)
    top_judgement, judgement_path = validate_judgement(repo, receipt)
    criteria_ids = validate_criteria(receipt)
    base, candidate, scope = validate_candidate(repo, receipt)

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
        )

    sources = receipt.get("sources", [])
    if not isinstance(sources, list):
        raise Refused("bad-record", "sources 必须是数组")
    for source in sources:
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
            sources=True,
        )

    dispatch = receipt.get("dispatch", {})
    if not isinstance(dispatch, dict):
        raise Refused("dispatch-conflict", "dispatch 必须是对象")
    validate_roles(validated, dispatch, parent, grade)
    validate_findings(receipt["findings"])
    validate_budget(receipt["budget"])

    # 检查期间候选或受检内容发生变化：旧结果不能继续引用。
    if head_sha(repo) != candidate:
        raise Refused("changed-during-check", "检查期间 HEAD 发生变化")
    if file_hash(judgement_path) != top_judgement["hash"]:
        raise Refused("changed-during-check", "检查期间判据载体内容发生变化")
    if git(repo, "status", "--porcelain", "--", *scope):
        raise Refused("changed-during-check", "检查期间交付范围出现未提交改动")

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
            print(json.dumps({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message}, ensure_ascii=False))
            return 2
        verb = args.verb
        payload = args.func(args)
    except Usage as exc:
        print(json.dumps({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message}, ensure_ascii=False))
        return 2
    except Refused as exc:
        print(json.dumps({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message}, ensure_ascii=False))
        return 1
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
