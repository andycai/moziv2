"""交付证据门禁（`gate.py`）的契约测试：receipt 字段、候选一致性、角色分离、处置、预算与退出码。

契约的权威是 `docs/mozi/agent-notes/implemented/process/2026-10-24-independent-acceptance-gates.md`
的「辅助命令契约」一节与技能内 `GATES.md`；这里逐条把它变成断言，改契约先让对应断言红。

全部用例在 `tempfile` 下自建 `git init` 仓库，不依赖本机任何既有路径或仓库状态。
门禁只读：用例同时钉住它不改受检文件、不移动 HEAD、不执行 receipt 里的命令字符串。
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "skills/mozi/mozi-mode/scripts/gate.py"


def load_gate() -> Any:
    """直接导入门禁模块：阈值这类常量必须由实现提供，测试不另抄一份。"""
    spec = importlib.util.spec_from_file_location("mozi_gate", GATE)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法导入 {GATE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate_cli = load_gate()

GIT_ENV = {
    "GIT_AUTHOR_NAME": "mozi-test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "mozi-test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}

PARENT_SESSION = "sess-parent"
AUTHOR = "agent-author"
VERIFIER = "agent-verifier"
REVIEWER = "agent-reviewer"

JUDGEMENT = "docs/judgement.md"


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, **GIT_ENV}
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False, env=env)
    if result.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} 失败：{result.stderr.strip()}")
    return result.stdout.strip()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root: Path) -> dict[str, bytes | None]:
    state: dict[str, bytes | None] = {}
    for path in sorted(root.rglob("*")):
        key = path.relative_to(root).as_posix()
        if key.startswith(".git/"):
            continue
        if path.is_symlink():
            state[key] = ("link:" + str(path.resolve())).encode()
        elif path.is_file():
            state[key] = path.read_bytes()
        else:
            state[key] = None
    return state


class GateCase(unittest.TestCase):
    """一套独立仓库：基线提交（判据载体）→ 候选提交（改动 `src/`），HEAD 即候选。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "proj"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "docs").mkdir()
        (self.repo / JUDGEMENT).write_text("# 判据\n\n- c1：行为正确\n- c2：边界安全\n", encoding="utf-8")
        (self.repo / "src").mkdir()
        (self.repo / "src" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "init")
        self.base = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "src" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
        git(self.repo, "add", "src/app.py")
        git(self.repo, "commit", "-qm", "feat: value")
        self.candidate = git(self.repo, "rev-parse", "HEAD")
        self.receipt_file = self.root / "receipt.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ---- receipt 构造 -------------------------------------------------

    def result(self, criterion: str, result: str = "PASS", **extra: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "id": criterion,
            "result": result,
            "method": "command",
            "command": "python3 -m unittest",
            "exit_code": 0,
            "evidence": "Ran 208 tests ... OK",
        }
        base.update(extra)
        return base

    def operation(self, criterion: str, result: str = "PASS", **extra: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "id": criterion,
            "result": result,
            "method": "operation",
            "observation": "点击开关后主题切换，重启后保持",
            "evidence": "点击开关后主题切换，重启后仍保持深色",
        }
        base.update(extra)
        return base

    def judgement(self) -> dict[str, str]:
        return {"path": JUDGEMENT, "hash": sha256(self.repo / JUDGEMENT)}

    def record(self, actor: str, stage: str, results: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        return {
            "stage": stage,
            "actor": actor,
            "base": self.base,
            "candidate": self.candidate,
            "judgement": self.judgement(),
            "method": "作者自测 / 独立运行",
            "environment": "python3.11，macOS",
            "results": results if results is not None else [self.result("c1"), self.operation("c2")],
            "gaps": [],
        }

    def review(self, actor: str = REVIEWER) -> dict[str, Any]:
        return {
            "stage": "review",
            "actor": actor,
            "base": self.base,
            "candidate": self.candidate,
            "judgement": self.judgement(),
            "method": "读完整变更与调用链",
            "environment": "只读 worktree",
            "coverage": ["src/app.py"],
            "gaps": [],
            "residual_risk": "未覆盖并发场景",
        }

    def receipt(self, **overrides: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema": 1,
            "task": "demo-feature",
            "parent_session": PARENT_SESSION,
            "grade": "full",
            "grade_reason": "行为变更，用户要求独立验收与独立审查",
            "downgrade_by": None,
            "exemption": None,
            "judgement": self.judgement(),
            "base": {"sha": self.base},
            "candidate": {"sha": self.candidate, "scope": ["src"]},
            "criteria": [
                {"id": "c1", "text": "行为正确"},
                {"id": "c2", "text": "边界安全"},
            ],
            "records": {
                "A": self.record(AUTHOR, "final"),
                "B": self.record(VERIFIER, "acceptance"),
                "C": self.review(),
            },
            "sources": [],
            "dispatch": {
                "B": {
                    "run_id": "run-b-1",
                    "worktree": "/tmp/mozi-trial/b-verify",
                    "dispatched_at": "2026-10-24T10:00:00+08:00",
                },
                "C": {
                    "run_id": "run-c-1",
                    "worktree": "/tmp/mozi-trial/c-review",
                    "dispatched_at": "2026-10-24T10:05:00+08:00",
                },
            },
            "findings": [],
            "budget": {"fix_rounds": 1, "redispatch": {"B": 0, "C": 0}, "env_retries": 0},
        }
        payload.update(overrides)
        return payload

    def commit_file(self, relative: str, content: str, message: str = "chore: extra") -> str:
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        git(self.repo, "add", relative)
        git(self.repo, "commit", "-qm", message)
        return git(self.repo, "rev-parse", "HEAD")

    # ---- 执行 ---------------------------------------------------------

    def run_gate(self, payload: dict[str, Any] | str, *args: str) -> tuple[int, dict[str, Any]]:
        text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        self.receipt_file.write_text(text, encoding="utf-8")
        env = {**os.environ, **GIT_ENV}
        result = subprocess.run(
            [sys.executable, str(GATE), "check", "--repo", str(self.repo), "--receipt", str(self.receipt_file), *args],
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        stdout = result.stdout.strip()
        if not stdout:
            raise AssertionError(f"stdout 为空（退出码 {result.returncode}）：{result.stderr.strip()}")
        parsed = json.loads(stdout)
        if not isinstance(parsed, dict):
            raise AssertionError(f"stdout 必须是单个 JSON 对象，实际为 {type(parsed).__name__}")
        return result.returncode, parsed

    def assert_reason(self, payload: dict[str, Any], reason: str) -> None:
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 1, parsed)
        self.assertFalse(parsed["ok"], parsed)
        self.assertEqual(parsed["reason"], reason, parsed)
        self.assertIn("message", parsed)


class PassTest(GateCase):
    def test_full_receipt_passes_and_states_declared_independence(self) -> None:
        code, parsed = self.run_gate(self.receipt())
        self.assertEqual(code, 0, parsed)
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["verb"], "check")
        self.assertEqual(parsed["verdict"], "PASS")
        self.assertEqual(parsed["grade"], "full")
        self.assertEqual(parsed["candidate"], self.candidate)
        self.assertEqual(parsed["independence"], "声明级")
        self.assertTrue(parsed["checks"])

    def test_receipt_can_arrive_on_stdin(self) -> None:
        env = {**os.environ, **GIT_ENV}
        result = subprocess.run(
            [sys.executable, str(GATE), "check", "--repo", str(self.repo), "--receipt", "-"],
            input=json.dumps(self.receipt(), ensure_ascii=False),
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["verdict"], "PASS")

    def test_sources_keep_slice_evidence_with_their_own_sha(self) -> None:
        """不同切片的 A 保留原始候选；最终候选另有一份覆盖组合的复验记录。"""
        payload = self.receipt()
        source = self.record(AUTHOR, "final")
        source["stage"] = "slice"
        source["base"] = self.base
        source["candidate"] = self.base
        source["results"] = [self.result("c1")]
        payload["sources"] = [source]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_source_with_unknown_sha_is_rejected(self) -> None:
        """来源证据的 SHA 必须真在这个仓库里：`a`×40 是编造，不是切片历史。"""
        payload = self.receipt()
        source = self.record(AUTHOR, "final")
        source["stage"] = "slice"
        source["base"] = "a" * 40
        source["candidate"] = "b" * 40
        source["results"] = [self.result("c1")]
        payload["sources"] = [source]
        self.assert_reason(payload, "bad-source")

    def test_acceptance_grade_needs_only_a_and_b(self) -> None:
        payload = self.receipt(
            grade="acceptance",
            grade_reason="普通行为修改，风险缺口只需独立验收",
            downgrade_by="user",
            exemption={"authorized_by": "user", "reason": "用户接受只做验收", "gaps": ["未做独立审查"]},
        )
        del payload["records"]["C"]
        del payload["dispatch"]["C"]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["verdict"], "已按豁免交付")

    def test_review_grade_needs_only_a_and_c(self) -> None:
        payload = self.receipt(
            grade="review",
            grade_reason="结构复杂但行为面窄，只需独立审查",
            downgrade_by="user",
            exemption={"authorized_by": "user", "reason": "用户接受只做审查", "gaps": ["未做独立验收"]},
        )
        del payload["records"]["B"]
        del payload["dispatch"]["B"]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["verdict"], "已按豁免交付")

    def test_minimal_grade_requires_exemption_and_reports_it(self) -> None:
        payload = self.receipt(
            grade="minimal",
            grade_reason="纯文档改动，无行为变化",
            downgrade_by="user",
            exemption={"authorized_by": "user", "reason": "用户接受仅自测", "gaps": ["未做独立验收与审查"]},
        )
        payload["records"] = {"A": payload["records"]["A"]}
        payload["dispatch"] = {}
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["verdict"], "已按豁免交付")
        self.assertEqual(parsed["independence"], "声明级")

    def test_blocked_criterion_is_allowed_only_under_exemption(self) -> None:
        payload = self.receipt(
            grade="minimal",
            grade_reason="受环境限制",
            downgrade_by="user",
            exemption={"authorized_by": "user", "reason": "环境不可用", "gaps": ["c2 未能实跑"]},
        )
        payload["records"] = {"A": payload["records"]["A"]}
        payload["records"]["A"]["results"] = [self.result("c1"), self.result("c2", "BLOCKED", exit_code=None)]
        payload["dispatch"] = {}
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_p0_dismissed_with_checkable_false_positive_evidence_passes(self) -> None:
        payload = self.receipt(
            findings=[
                {
                    "id": "F1",
                    "location": "src/app.py:1",
                    "cause": "审查者怀疑覆盖旧值",
                    "impact": "可能读到旧值",
                    "severity": "P0",
                    "suggestion": "复现后修复",
                    "disposition": "舍弃",
                    "resolved": False,
                    "false_positive": True,
                    "reason": "该路径在候选里已删除",
                    "evidence": "git show <candidate>:src/app.py 无该分支；三次复现均不成立",
                    "reproduction": {
                        "reproduced": False,
                        "method": "command",
                        "command": "grep -n old_value src/app.py",
                        "exit_code": 1,
                        "evidence": "grep: no match in candidate tree (exit 1)",
                    },
                }
            ]
        )
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_p2_recorded_with_reason_passes(self) -> None:
        payload = self.receipt(
            findings=[
                {
                    "id": "F2",
                    "location": "src/app.py:1",
                    "cause": "命名可更清楚",
                    "impact": "可读性",
                    "severity": "P2",
                    "suggestion": "改名",
                    "disposition": "仅记录",
                    "resolved": False,
                    "reason": "下一步重构再处理",
                }
            ]
        )
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)


class ReceiptShapeTest(GateCase):
    def test_missing_grade_is_rejected(self) -> None:
        payload = self.receipt()
        del payload["grade"]
        self.assert_reason(payload, "missing-field")

    def test_unknown_grade_is_rejected(self) -> None:
        self.assert_reason(self.receipt(grade="quick"), "bad-grade")

    def test_full_grade_with_exemption_is_rejected(self) -> None:
        payload = self.receipt(exemption={"authorized_by": "user", "reason": "x", "gaps": ["y"]})
        self.assert_reason(payload, "bad-exemption")

    def test_non_full_grade_without_exemption_is_rejected(self) -> None:
        payload = self.receipt(grade="minimal", downgrade_by="user")
        self.assert_reason(payload, "missing-exemption")

    def test_exemption_authorizer_must_match_downgrade_by(self) -> None:
        payload = self.receipt(
            grade="minimal",
            downgrade_by="user",
            exemption={"authorized_by": "someone-else", "reason": "x", "gaps": ["y"]},
        )
        self.assert_reason(payload, "bad-exemption")

    def test_missing_b_record_for_full_grade_is_rejected(self) -> None:
        payload = self.receipt()
        del payload["records"]["B"]
        self.assert_reason(payload, "missing-field")

    def test_c_without_coverage_is_rejected(self) -> None:
        payload = self.receipt()
        del payload["records"]["C"]["coverage"]
        self.assert_reason(payload, "missing-field")

    def test_malformed_json_is_rejected(self) -> None:
        self.assert_reason("{not json", "bad-receipt")

    def test_non_object_receipt_is_rejected(self) -> None:
        self.assert_reason("[]", "bad-receipt")

    def test_unsupported_schema_is_rejected(self) -> None:
        self.assert_reason(self.receipt(schema=99), "schema-unsupported")


class CandidateFreshnessTest(GateCase):
    def test_new_commit_makes_the_receipt_stale(self) -> None:
        self.commit_file("docs/extra.md", "x\n")
        self.assert_reason(self.receipt(), "stale-candidate")

    def test_bad_candidate_format_is_rejected(self) -> None:
        payload = self.receipt()
        payload["candidate"]["sha"] = "abc"
        self.assert_reason(payload, "bad-candidate")

    def test_uncommitted_change_in_scope_is_rejected(self) -> None:
        (self.repo / "src" / "app.py").write_text("VALUE = 3\n", encoding="utf-8")
        self.assert_reason(self.receipt(), "dirty-scope")

    def test_change_outside_declared_scope_is_rejected(self) -> None:
        new_candidate = self.commit_file("docs/notes.md", "x\n")
        payload = self.receipt()
        payload["candidate"]["sha"] = new_candidate
        for name in ("A", "B"):
            payload["records"][name]["candidate"] = new_candidate
        payload["records"]["C"]["candidate"] = new_candidate
        self.assert_reason(payload, "scope-mismatch")

    def test_changed_judgement_rejects_unchanged_evidence(self) -> None:
        payload = self.receipt()
        (self.repo / JUDGEMENT).write_text("# 判据\n\n- c1：放宽后的判据\n- c2：边界安全\n", encoding="utf-8")
        self.assert_reason(payload, "dirty-criteria")

    def test_committed_judgement_change_is_a_new_candidate(self) -> None:
        payload = self.receipt()
        self.commit_file(JUDGEMENT, "# 判据\n\n- c1：放宽后的判据\n- c2：边界安全\n", "docs: relax criteria")
        self.assert_reason(payload, "stale-candidate")

    def test_bad_judgement_hash_is_rejected(self) -> None:
        payload = self.receipt()
        payload["judgement"] = {**payload["judgement"], "hash": "f" * 64}
        for name in ("A", "B"):
            payload["records"][name]["judgement"] = payload["judgement"]
        payload["records"]["C"]["judgement"] = payload["judgement"]
        self.assert_reason(payload, "criteria-hash-mismatch")

    def test_record_with_different_judgement_version_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["B"]["judgement"]["hash"] = "f" * 64
        self.assert_reason(payload, "criteria-hash-mismatch")

    def test_absolute_scope_is_rejected(self) -> None:
        payload = self.receipt()
        payload["candidate"]["scope"] = [str(self.repo / "src")]
        self.assert_reason(payload, "bad-scope")


class EvidenceTest(GateCase):
    def test_pass_without_evidence_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0]["evidence"] = ""
        self.assert_reason(payload, "missing-evidence")

    def test_command_pass_with_nonzero_exit_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0]["exit_code"] = 1
        self.assert_reason(payload, "bad-result")

    def test_missing_criterion_result_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["B"]["results"] = [self.result("c1")]
        self.assert_reason(payload, "criterion-missing")

    def test_failed_criterion_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["B"]["results"] = [self.result("c1"), self.result("c2", "FAIL", exit_code=1)]
        self.assert_reason(payload, "criterion-failed")

    def test_blocked_criterion_in_full_grade_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["B"]["results"] = [self.result("c1"), self.result("c2", "BLOCKED", exit_code=None)]
        self.assert_reason(payload, "criterion-blocked")

    def test_pure_pass_string_is_not_evidence(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0] = {
            "id": "c1",
            "result": "PASS",
            "method": "command",
            "command": "python3 -m unittest",
            "exit_code": 0,
            "evidence": "PASS",
        }
        self.assert_reason(payload, "missing-evidence")

    def test_constant_command_is_not_evidence(self) -> None:
        """`true` 无论代码好坏都退出 0，不能充当判据证据。"""
        payload = self.receipt()
        payload["records"]["A"]["results"][0].update(
            {"command": "true", "exit_code": 0, "evidence": "Ran 208 tests in 15.6s ... OK"}
        )
        self.assert_reason(payload, "bad-result")

    def test_evidence_equal_to_command_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0]["evidence"] = payload["records"]["A"]["results"][0]["command"]
        self.assert_reason(payload, "missing-evidence")


class RoleSeparationTest(GateCase):
    def test_verifier_cannot_be_the_author(self) -> None:
        payload = self.receipt()
        payload["records"]["B"]["actor"] = AUTHOR
        self.assert_reason(payload, "role-conflict")

    def test_reviewer_cannot_be_the_verifier(self) -> None:
        payload = self.receipt()
        payload["records"]["C"]["actor"] = VERIFIER
        self.assert_reason(payload, "role-conflict")

    def test_parent_session_cannot_verify(self) -> None:
        payload = self.receipt()
        payload["records"]["B"]["actor"] = PARENT_SESSION
        self.assert_reason(payload, "role-conflict")

    def test_shared_run_id_is_rejected(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["C"]["run_id"] = payload["dispatch"]["B"]["run_id"]
        self.assert_reason(payload, "dispatch-conflict")

    def test_shared_worktree_is_rejected(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["C"]["worktree"] = payload["dispatch"]["B"]["worktree"]
        self.assert_reason(payload, "dispatch-conflict")

    def test_shared_dispatch_time_is_rejected(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["C"]["dispatched_at"] = payload["dispatch"]["B"]["dispatched_at"]
        self.assert_reason(payload, "dispatch-conflict")

    def test_dispatch_field_equal_to_parent_session_is_rejected(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["B"]["run_id"] = PARENT_SESSION
        self.assert_reason(payload, "dispatch-conflict")

    def test_relative_worktree_path_is_rejected(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["B"]["worktree"] = ".worktrees/b"
        self.assert_reason(payload, "dispatch-conflict")

    def test_unparseable_dispatch_time_is_rejected(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["B"]["dispatched_at"] = "昨天下午"
        self.assert_reason(payload, "dispatch-conflict")


class FindingTest(GateCase):
    def finding(self, **overrides: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": "F1",
            "location": "src/app.py:1",
            "cause": "原因",
            "impact": "影响",
            "severity": "P1",
            "suggestion": "建议",
            "disposition": "改",
            "resolved": True,
            "evidence": "复验命令输出：Ran 208 tests OK",
            "reproduction": {
                "reproduced": True,
                "method": "command",
                "command": "python3 -m unittest",
                "exit_code": 0,
                "evidence": "Ran 208 tests in 15.6s ... OK",
            },
        }
        payload.update(overrides)
        return payload

    def test_resolved_p1_passes(self) -> None:
        code, parsed = self.run_gate(self.receipt(findings=[self.finding()]))
        self.assertEqual(code, 0, parsed)

    def test_unresolved_p1_is_blocking(self) -> None:
        self.assert_reason(self.receipt(findings=[self.finding(resolved=False)]), "finding-blocking")

    def test_discussed_p0_is_blocking(self) -> None:
        payload = self.receipt(findings=[self.finding(severity="P0", disposition="讨论", resolved=False, reason="待定")])
        self.assert_reason(payload, "finding-blocking")

    def test_p0_false_positive_without_evidence_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[self.finding(severity="P0", disposition="舍弃", resolved=False, false_positive=True, evidence="")]
        )
        self.assert_reason(payload, "finding-undisposed")

    def test_finding_without_disposition_is_rejected(self) -> None:
        finding = self.finding()
        del finding["disposition"]
        self.assert_reason(self.receipt(findings=[finding]), "finding-undisposed")

    def test_p2_recorded_without_reason_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[self.finding(severity="P2", disposition="仅记录", resolved=False)]
        )
        self.assert_reason(payload, "finding-undisposed")


class BudgetTest(GateCase):
    def test_too_many_fix_rounds_is_rejected(self) -> None:
        payload = self.receipt()
        payload["budget"]["fix_rounds"] = 3
        self.assert_reason(payload, "budget-exceeded")

    def test_too_many_redispatches_is_rejected(self) -> None:
        payload = self.receipt()
        payload["budget"]["redispatch"]["B"] = 2
        self.assert_reason(payload, "budget-exceeded")

    def test_too_many_environment_retries_is_rejected(self) -> None:
        payload = self.receipt()
        payload["budget"]["env_retries"] = 2
        self.assert_reason(payload, "budget-exceeded")


class SafetyTest(GateCase):
    def test_not_a_git_repository_is_rejected(self) -> None:
        plain = self.root / "plain"
        plain.mkdir()
        env = {**os.environ, **GIT_ENV}
        result = subprocess.run(
            [sys.executable, str(GATE), "check", "--repo", str(plain), "--receipt", "-"],
            input=json.dumps(self.receipt()),
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(json.loads(result.stdout)["reason"], "not-a-git-repository")

    def test_read_only_check_leaves_repository_untouched(self) -> None:
        before = snapshot(self.repo)
        head_before = git(self.repo, "rev-parse", "HEAD")
        status_before = git(self.repo, "status", "--porcelain")
        code, parsed = self.run_gate(self.receipt())
        self.assertEqual(code, 0, parsed)
        self.assertEqual(snapshot(self.repo), before)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), head_before)
        self.assertEqual(git(self.repo, "status", "--porcelain"), status_before)

    def test_receipt_command_strings_are_never_executed(self) -> None:
        marker = self.root / "executed-by-gate"
        payload = self.receipt()
        payload["records"]["A"]["results"][0]["command"] = f"touch {marker}"
        payload["records"]["B"]["results"][0]["command"] = f"touch {marker}"
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertFalse(marker.exists(), "门禁执行了 receipt 里的命令字符串")

    def test_missing_argument_is_usage_error_with_json(self) -> None:
        env = {**os.environ, **GIT_ENV}
        result = subprocess.run(
            [sys.executable, str(GATE), "check"],
            input="",
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["reason"], "bad-argument")


class CriteriaBindingTest(GateCase):
    """判据载体与 receipt 必须一一对应：声明一套、载体里没有另一套，就是可被绕过的门。"""

    def test_criterion_missing_from_document_is_rejected(self) -> None:
        payload = self.receipt()
        payload["criteria"] = payload["criteria"] + [{"id": "c3", "text": "文档里没有的判据"}]
        self.assert_reason(payload, "bad-criteria")

    def test_criterion_text_must_match_document(self) -> None:
        payload = self.receipt()
        payload["criteria"][0]["text"] = "放宽后的判据"
        self.assert_reason(payload, "bad-criteria")

    def test_document_extra_criterion_is_rejected(self) -> None:
        payload = self.receipt()
        payload["criteria"] = [{"id": "c1", "text": "行为正确"}]
        payload["records"]["A"]["results"] = [self.result("c1")]
        payload["records"]["B"]["results"] = [self.result("c1")]
        self.assert_reason(payload, "bad-criteria")

    def test_document_without_entries_is_rejected(self) -> None:
        (self.repo / JUDGEMENT).write_text("# 判据\n\n没有列表项\n", encoding="utf-8")
        git(self.repo, "add", JUDGEMENT)
        git(self.repo, "commit", "-qm", "docs: no entries")
        candidate = git(self.repo, "rev-parse", "HEAD")
        payload = self.receipt()
        payload["candidate"]["sha"] = candidate
        payload["candidate"]["scope"] = ["src", "docs"]
        for name in ("A", "B"):
            payload["records"][name]["candidate"] = candidate
        payload["records"]["C"]["candidate"] = candidate
        payload["judgement"] = {"path": JUDGEMENT, "hash": sha256(self.repo / JUDGEMENT)}
        for name in ("A", "B", "C"):
            payload["records"][name]["judgement"] = payload["judgement"]
        self.assert_reason(payload, "bad-criteria")


class BypassTest(GateCase):
    """C 审查报告列出的绕法：逐条钉成断言，避免门禁只挡作者想到的那几种。"""

    def test_actor_trailing_space_does_not_create_a_second_role(self) -> None:
        payload = self.receipt()
        payload["records"]["C"]["actor"] = VERIFIER + " "
        self.assert_reason(payload, "role-conflict")

    def test_run_id_trailing_space_is_not_distinct(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["C"]["run_id"] = payload["dispatch"]["B"]["run_id"] + " "
        self.assert_reason(payload, "dispatch-conflict")

    def test_p0_dismissal_needs_checkable_reproduction(self) -> None:
        payload = self.receipt(
            findings=[
                {
                    "id": "F1",
                    "location": "src/app.py:1",
                    "cause": "怀疑覆盖旧值",
                    "impact": "可能读到旧值",
                    "severity": "P0",
                    "suggestion": "复现后修复",
                    "disposition": "舍弃",
                    "resolved": False,
                    "false_positive": True,
                    "reason": "x",
                    "evidence": "x",
                }
            ]
        )
        self.assert_reason(payload, "finding-undisposed")

    def test_p0_reproduction_without_exit_code_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[
                {
                    "id": "F1",
                    "location": "src/app.py:1",
                    "cause": "怀疑覆盖旧值",
                    "impact": "可能读到旧值",
                    "severity": "P0",
                    "suggestion": "复现后修复",
                    "disposition": "舍弃",
                    "resolved": False,
                    "false_positive": True,
                    "reason": "候选里已删除该分支",
                    "evidence": "git show 无该分支",
                    "reproduction": {
                        "reproduced": False,
                        "method": "command",
                        "command": "grep -n old src/app.py",
                        "evidence": "grep: no match in candidate tree",
                    },
                }
            ]
        )
        self.assert_reason(payload, "missing-evidence")

    def test_boolean_schema_is_rejected(self) -> None:
        self.assert_reason(self.receipt(schema=True), "schema-unsupported")

    def test_scope_with_dot_segment_is_normalized(self) -> None:
        payload = self.receipt()
        payload["candidate"]["scope"] = ["src/./"]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_coverage_cannot_escape_the_repository(self) -> None:
        payload = self.receipt()
        payload["records"]["C"]["coverage"] = ["../outside.py"]
        self.assert_reason(payload, "bad-record")

    def test_coverage_must_be_relative_paths(self) -> None:
        payload = self.receipt()
        payload["records"]["C"]["coverage"] = [str(self.repo / "src" / "app.py")]
        self.assert_reason(payload, "bad-record")

    def test_unreadable_judgement_still_returns_json(self) -> None:
        path = self.repo / JUDGEMENT
        payload = self.receipt()
        path.chmod(0o000)
        try:
            code, parsed = self.run_gate(payload)
        finally:
            path.chmod(0o644)
        self.assertEqual(code, 1, parsed)
        # 载体不可读时可能是读不出来（bad-criteria），也可能先被 git status 报成改动（dirty-criteria）：
        # 契约要的是「有明确原因码的 JSON」，不是某一条具体路径。
        self.assertIn(parsed["reason"], {"bad-criteria", "dirty-criteria"})
        self.assertIn("message", parsed)


class DrillTest(GateCase):
    def test_gate_drill_reports_no_failures(self) -> None:
        """试跑装置必须被测试执行：只放在 tests/ 里、discover 不收，它就静默失真。"""
        result = subprocess.run(
            [sys.executable, str(REPO / "tests/gate_drill.py"), "--json"],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **GIT_ENV},
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary["failures"], [], summary["failures"])
        self.assertGreaterEqual(len(summary["steps"]), 9)


class BlockingFindingTest(GateCase):
    """P0/P1 只允许「改 + 已解决」或「核实误报」：自填 resolved 不能把讨论/仅记录放行。"""

    def finding(self, **overrides: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": "F1",
            "location": "src/app.py:1",
            "cause": "怀疑覆盖旧值",
            "impact": "可能读到旧值",
            "severity": "P1",
            "suggestion": "复现后修复",
            "disposition": "改",
            "resolved": True,
            "evidence": "复验：Ran 208 tests OK（无 FAIL）",
            "reproduction": {
                "reproduced": True,
                "method": "command",
                "command": "python3 -m unittest",
                "exit_code": 0,
                "evidence": "Ran 208 tests in 16.1s ... OK",
            },
        }
        payload.update(overrides)
        return payload

    def test_p1_discussed_with_resolved_true_is_blocking(self) -> None:
        payload = self.receipt(findings=[self.finding(disposition="讨论", resolved=True, reason="先放着")])
        self.assert_reason(payload, "finding-blocking")

    def test_p1_recorded_only_is_blocking(self) -> None:
        payload = self.receipt(findings=[self.finding(disposition="仅记录", resolved=True, reason="记一笔")])
        self.assert_reason(payload, "finding-blocking")

    def test_p1_fix_with_hollow_evidence_is_rejected(self) -> None:
        payload = self.receipt(findings=[self.finding(evidence="x")])
        self.assert_reason(payload, "finding-undisposed")

    def test_p0_dismissal_with_hollow_evidence_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[
                self.finding(
                    severity="P0",
                    disposition="舍弃",
                    resolved=False,
                    false_positive=True,
                    reason="候选里已删除该分支",
                    evidence="x",
                    reproduction={
                        "reproduced": False,
                        "method": "command",
                        "command": "grep -n old src/app.py",
                        "exit_code": 1,
                        "evidence": "grep: no match in candidate tree",
                    },
                )
            ]
        )
        self.assert_reason(payload, "finding-undisposed")

    def test_p1_fixed_with_real_evidence_passes(self) -> None:
        code, parsed = self.run_gate(self.receipt(findings=[self.finding()]))
        self.assertEqual(code, 0, parsed)


class ScopeRenameTest(GateCase):
    def test_moving_outside_file_into_scope_is_rejected(self) -> None:
        """rename 检测只报新路径时，范围外的删除会藏在「移进 scope」后面。"""
        (self.repo / "outside").mkdir()
        (self.repo / "outside" / "old.py").write_text("OLD = 1\n", encoding="utf-8")
        git(self.repo, "add", "outside/old.py")
        git(self.repo, "commit", "-qm", "chore: outside file")
        moved_base = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "src").mkdir(exist_ok=True)
        git(self.repo, "mv", "outside/old.py", "src/old.py")
        git(self.repo, "commit", "-qm", "refactor: move into src")
        candidate = git(self.repo, "rev-parse", "HEAD")
        payload = self.receipt()
        payload["base"]["sha"] = moved_base
        payload["candidate"] = {"sha": candidate, "scope": ["src"]}
        for name in ("A", "B", "C"):
            payload["records"][name]["base"] = moved_base
            if name != "C":
                payload["records"][name]["candidate"] = candidate
            else:
                payload["records"][name]["candidate"] = candidate
        self.assert_reason(payload, "scope-mismatch")


class CriteriaCarrierTest(GateCase):
    """判据载体可以就是需求文档：元信息 bullet、编号列表与折行都不该把它判死。"""

    def commit_carrier(self, body: str) -> str:
        path = self.repo / JUDGEMENT
        path.write_text(body, encoding="utf-8")
        git(self.repo, "add", JUDGEMENT)
        git(self.repo, "commit", "-qm", "docs: carrier")
        return git(self.repo, "rev-parse", "HEAD")

    def rebind(self, candidate: str) -> dict[str, Any]:
        payload = self.receipt()
        payload["candidate"] = {"sha": candidate, "scope": ["src", "docs"]}
        payload["judgement"] = {"path": JUDGEMENT, "hash": sha256(self.repo / JUDGEMENT)}
        for name in ("A", "B", "C"):
            payload["records"][name]["candidate"] = candidate
            payload["records"][name]["judgement"] = payload["judgement"]
        return payload

    def test_meta_bullets_and_ordered_list_are_accepted(self) -> None:
        candidate = self.commit_carrier(
            "# 需求\n\n- 日期：2026-10-24\n- 状态：已确认\n\n## 判据\n\n"
            "1. c1：行为正确\n2. c2：边界安全\n"
        )
        code, parsed = self.run_gate(self.rebind(candidate))
        self.assertEqual(code, 0, parsed)

    def test_section_scoped_parsing_ignores_examples(self) -> None:
        candidate = self.commit_carrier(
            "# 需求\n\n## 判据\n\n- c1：行为正确\n- c2：边界安全\n\n"
            "## 例子\n\n- c9：这是例子，不是判据\n"
        )
        code, parsed = self.run_gate(self.rebind(candidate))
        self.assertEqual(code, 0, parsed)

    def test_wrapped_criterion_is_accepted(self) -> None:
        candidate = self.commit_carrier(
            "# 需求\n\n## 判据\n\n- c1：行为正确\n- c2：边界安全，\n  并且不破坏既有调用方\n"
        )
        payload = self.rebind(candidate)
        payload["criteria"][1]["text"] = "边界安全， 并且不破坏既有调用方"
        payload["records"]["A"]["results"] = [self.result("c1"), self.operation("c2")]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)


class MalformedGradeTest(GateCase):
    def test_object_grade_returns_json(self) -> None:
        code, parsed = self.run_gate(self.receipt(grade={"name": "full"}))
        self.assertEqual(code, 1, parsed)
        self.assertEqual(parsed["reason"], "bad-grade")

    def test_list_grade_returns_json(self) -> None:
        code, parsed = self.run_gate(self.receipt(grade=["full"]))
        self.assertEqual(code, 1, parsed)
        self.assertEqual(parsed["reason"], "bad-grade")


class FreshnessWindowTest(GateCase):
    def make_shim(self, trigger: int, name: str) -> Path:
        """在第 `trigger` 次 `git ... status` 时插入一个提交，用来覆盖检查窗口。"""
        shim_dir = self.root / name
        shim_dir.mkdir()
        real_git = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, check=True).stdout.strip()
        counter = self.root / f"{name}-count"
        shim = shim_dir / "git"
        shim.write_text(
            "#!/bin/sh\n"
            f'case "$*" in *" status"*) n=$(cat "{counter}" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "{counter}";\n'
            f'  if [ "$n" -eq {trigger} ]; then command git -C "{self.repo}" commit -qm "late commit" --allow-empty; fi ;; esac\n'
            f'exec "{real_git}/git" "$@"\n',
            encoding="utf-8",
        )
        shim.chmod(0o755)
        return shim_dir

    def run_with_shim(self, shim_dir: Path) -> tuple[int, dict[str, Any]]:
        self.receipt_file.write_text(json.dumps(self.receipt(), ensure_ascii=False), encoding="utf-8")
        env = {**os.environ, **GIT_ENV, "PATH": f"{shim_dir}:{os.environ['PATH']}"}
        result = subprocess.run(
            [sys.executable, str(GATE), "check", "--repo", str(self.repo), "--receipt", str(self.receipt_file)],
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        return result.returncode, json.loads(result.stdout)

    def test_commit_inside_the_check_window_is_caught(self) -> None:
        """第二次 status 时提交：早快照已经取过 HEAD，只有「结束时再比一次」能抓住它。

        只保留结束快照（把开头的快照删掉）时，这条用例必须变红——否则 N2 的修复没有回归保护。
        """
        code, parsed = self.run_with_shim(self.make_shim(2, "shim-late"))
        self.assertEqual(code, 1, parsed)
        self.assertEqual(parsed["reason"], "changed-during-check")

    def test_commit_before_validation_is_a_stale_candidate(self) -> None:
        code, parsed = self.run_with_shim(self.make_shim(1, "shim-early"))
        self.assertEqual(code, 1, parsed)
        self.assertIn(parsed["reason"], {"stale-candidate", "changed-during-check"})

    def test_clean_worktree_with_eol_filter_is_not_dirty_criteria(self) -> None:
        """`text eol=crlf` 只是检出过滤器：git status 干净时不能报 dirty-criteria。"""
        attributes = self.repo / ".gitattributes"
        attributes.write_text("docs/judgement.md text eol=crlf\n", encoding="utf-8")
        git(self.repo, "add", ".gitattributes")
        git(self.repo, "commit", "-qm", "chore: eol attribute")
        candidate = git(self.repo, "rev-parse", "HEAD")
        payload = self.receipt()
        payload["candidate"] = {"sha": candidate, "scope": ["src", ".gitattributes"]}
        payload["judgement"] = {"path": JUDGEMENT, "hash": sha256(self.repo / JUDGEMENT)}
        for name in ("A", "B"):
            payload["records"][name]["candidate"] = candidate
            payload["records"][name]["judgement"] = payload["judgement"]
        payload["records"]["C"]["candidate"] = candidate
        payload["records"]["C"]["judgement"] = payload["judgement"]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)


class BlockingEvidenceStructureTest(GateCase):
    """C3-1：P0/P1 的处置必须配一份结论正确的复现记录，纯文本证据不够。"""

    def finding(self, **overrides: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": "F1",
            "location": "src/app.py:1",
            "cause": "怀疑覆盖旧值",
            "impact": "可能读到旧值",
            "severity": "P0",
            "suggestion": "复现后修复",
            "disposition": "舍弃",
            "resolved": False,
            "false_positive": True,
            "reason": "候选里已删除该分支",
            "evidence": "候选树里没有该分支代码",
            "reproduction": {
                "reproduced": False,
                "method": "command",
                "command": "grep -n old_value src/app.py",
                "exit_code": 1,
                "evidence": "grep: no match in candidate tree",
            },
        }
        payload.update(overrides)
        return payload

    def test_always_true_command_does_not_prove_a_false_positive(self) -> None:
        """一条恒成功的 `true` 加 4 个字符的「证据」不能清掉 P0。"""
        payload = self.receipt(
            findings=[
                self.finding(
                    evidence="abcd",
                    reproduction={
                        "reproduced": True,
                        "method": "command",
                        "command": "true",
                        "exit_code": 0,
                        "evidence": "abcd",
                    },
                )
            ]
        )
        self.assert_reason(payload, "finding-undisposed")

    def test_dismissal_must_record_that_the_defect_did_not_reproduce(self) -> None:
        payload = self.receipt(
            findings=[
                self.finding(
                    reproduction={
                        "reproduced": True,
                        "method": "command",
                        "command": "grep -n old_value src/app.py",
                        "exit_code": 0,
                        "evidence": "grep: found old_value in src/app.py:12",
                    }
                )
            ]
        )
        self.assert_reason(payload, "finding-undisposed")

    def test_fixed_blocking_finding_needs_a_passing_reverification(self) -> None:
        payload = self.receipt(
            findings=[
                self.finding(
                    disposition="改",
                    resolved=True,
                    false_positive=None,
                    reproduction={
                        "reproduced": False,
                        "method": "command",
                        "command": "python3 -m unittest",
                        "exit_code": 1,
                        "evidence": "FAIL: test_value (expected 2, got 1)",
                    },
                )
            ]
        )
        self.assert_reason(payload, "finding-undisposed")

    def test_operation_reproduction_is_accepted(self) -> None:
        payload = self.receipt(
            findings=[
                self.finding(
                    evidence="三次手动复现均未出现报告中的闪退，进程正常退出",
                    reproduction={
                        "reproduced": False,
                        "method": "operation",
                        "observation": "按复现步骤操作三次，均未出现报告中的闪退",
                        "evidence": "三次手动复现记录，进程均正常退出，无崩溃日志",
                    }
                )
            ]
        )
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)


class EvidenceThresholdTest(GateCase):
    """阈值写进文档就要有边界断言，否则文档与实现会再次各走一条。"""

    def test_short_evidence_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0]["evidence"] = "exit 0"
        self.assert_reason(payload, "missing-evidence")

    def test_evidence_at_the_threshold_is_accepted(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0]["evidence"] = "x" * (gate_cli.MIN_EVIDENCE_CHARS - 1) + "!"
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_filler_words_are_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0]["evidence"] = "没复现"
        self.assert_reason(payload, "missing-evidence")


class NegativeEvidenceTest(GateCase):
    """否定式检查：命令「正常」时应以非零结束，`expect: failure` 表达它，不能逼作者写 `false`。"""

    def test_negative_check_with_expect_failure_passes(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0] = {
            "id": "c1",
            "result": "PASS",
            "method": "command",
            "expect": "failure",
            "command": "grep -n old_value src/app.py",
            "exit_code": 1,
            "evidence": "grep: no match in src/app.py (exit 1)",
        }
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_negative_check_with_wrong_exit_code_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0] = {
            "id": "c1",
            "result": "PASS",
            "method": "command",
            "expect": "failure",
            "command": "grep -n old_value src/app.py",
            "exit_code": 0,
            "evidence": "grep: found old_value in src/app.py:12",
        }
        self.assert_reason(payload, "bad-result")

    def test_unknown_expect_is_rejected(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0]["expect"] = "maybe"
        self.assert_reason(payload, "bad-result")

    def test_dismissal_can_use_a_negative_check(self) -> None:
        """舍弃一个 P0：用「复现命令现在成功（缺陷没出现）」证明，不必写 false。"""
        payload = self.receipt(
            findings=[
                {
                    "id": "F1",
                    "location": "src/app.py:1",
                    "cause": "怀疑覆盖旧值",
                    "impact": "可能读到旧值",
                    "severity": "P0",
                    "suggestion": "复现后修复",
                    "disposition": "舍弃",
                    "resolved": False,
                    "false_positive": True,
                    "reason": "候选里已删除该分支",
                    "evidence": "候选树里没有该分支代码，复现脚本正常结束",
                    "reproduction": {
                        "reproduced": False,
                        "method": "command",
                        "expect": "failure",
                        "command": "python3 -m unittest tests.test_upload",
                        "exit_code": 0,
                        "evidence": "Ran 12 tests in 0.4s ... OK（缺陷未出现）",
                    },
                }
            ]
        )
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)


class BlockingJunkEvidenceTest(GateCase):
    """C4-1：`false`/`true`/填充词/自相矛盾的复现记录都不能清掉阻塞 finding。"""

    def base_finding(self, **overrides: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": "F1",
            "location": "src/app.py:1",
            "cause": "怀疑覆盖旧值",
            "impact": "可能读到旧值",
            "severity": "P0",
            "suggestion": "复现后修复",
            "disposition": "舍弃",
            "resolved": False,
            "false_positive": True,
            "reason": "候选里已删除该分支",
            "evidence": "候选树里没有该分支代码，复现脚本正常结束",
            "reproduction": {
                "reproduced": False,
                "method": "command",
                "command": "python3 tools/reproduce.py",
                "exit_code": 0,
                "evidence": "reproduce.py: no crash after 3 runs (exit 0)",
            },
        }
        payload.update(overrides)
        return payload

    def test_dismissal_with_false_command_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[self.base_finding(reproduction={
                "reproduced": False, "method": "command", "command": "false",
                "exit_code": 1, "evidence": "abcdabcdabcd",
            })]
        )
        self.assert_reason(payload, "bad-result")

    def test_fix_with_true_command_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[self.base_finding(
                disposition="改",
                resolved=True,
                false_positive=None,
                reproduction={
                    "reproduced": True, "method": "command", "command": "true",
                    "exit_code": 0, "evidence": "abcdabcdabcd",
                },
            )]
        )
        self.assert_reason(payload, "bad-result")

    def test_observation_filler_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[self.base_finding(reproduction={
                "reproduced": False, "method": "operation",
                "observation": "没复现", "evidence": "abcdabcdabcd",
            })]
        )
        self.assert_reason(payload, "missing-evidence")

    def test_contradictory_reproduction_evidence_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[self.base_finding(reproduction={
                "reproduced": False, "method": "command",
                "command": "python3 tools/reproduce.py", "exit_code": 0,
                "evidence": "abcd",
            })]
        )
        # 复现记录不再套结果项的退出码算术（改用 reproduced 表达语义），
        # 但 4 个字符的填充证据本身过不了信息量门槛。
        self.assert_reason(payload, "missing-evidence")


class TrivialCommandWrapperTest(GateCase):
    """C5-1：换一个包装不能把空转命令变成证据。"""

    WRAPPED = (
        "true",
        "env true",
        "sh -c true",
        "bash -lc 'true'",
        "python3 -c 'pass'",
        "python3 -c 'raise SystemExit(1)'",
        "true;",
        "true && true",
        "true; false",
        "env -i /bin/true",
        "xargs true",
        "nohup true",
        "stdbuf -oL true",
        "test -n \"\"",
        "/bin/echo hi",
        "/usr/bin/false",
    )

    def test_wrapped_constant_commands_are_rejected(self) -> None:
        for command in self.WRAPPED:
            with self.subTest(command=command):
                payload = self.receipt()
                payload["records"]["A"]["results"][0].update(
                    {"command": command, "exit_code": 0, "evidence": "Ran 208 tests in 15.6s ... OK"}
                )
                self.assert_reason(payload, "bad-result")

    def test_quoting_and_file_checks_are_not_mistaken_for_constant_commands(self) -> None:
        """引号里的分隔符不算切段；`test -f` 与 `&& echo` 报告的结论仍取决于真实命令。"""
        for command in (
            "grep -nE 'a|echo' src/app.py",
            "git log --grep='fix|echo' -n 5",
            "git commit -m 'fix; echo bug'",
            "test -f src/app.py",
            "test -x ./run.sh && ./run.sh",
            "python3 -m unittest tests.test_gate && echo ALL_GREEN",
        ):
            with self.subTest(command=command):
                payload = self.receipt()
                payload["records"]["A"]["results"][0].update(
                    {"command": command, "exit_code": 0, "evidence": "Ran 208 tests in 15.6s ... OK"}
                )
                code, parsed = self.run_gate(payload)
                self.assertEqual(code, 0, parsed)

    def test_arguments_mentioning_true_are_still_fine(self) -> None:
        payload = self.receipt()
        payload["records"]["A"]["results"][0].update(
            {"command": "python3 -m unittest --true", "exit_code": 0,
             "evidence": "Ran 208 tests in 15.6s ... OK"}
        )
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)


class ReproductionSemanticsTest(GateCase):
    """C5-2：`reproduced` 是独立字段，诚实记录「跑正常的测试，缺陷没出现」必须能过。"""

    def test_dismissal_with_a_normally_passing_test_passes(self) -> None:
        payload = self.receipt(
            findings=[
                {
                    "id": "F1",
                    "location": "src/app.py:1",
                    "cause": "怀疑覆盖旧值",
                    "impact": "可能读到旧值",
                    "severity": "P0",
                    "suggestion": "复现后修复",
                    "disposition": "舍弃",
                    "resolved": False,
                    "false_positive": True,
                    "reason": "候选里该分支已删除，复现脚本不再崩溃",
                    "evidence": "三次运行复现脚本都没有崩溃，缺陷无法重现",
                    "reproduction": {
                        "reproduced": False,
                        "method": "command",
                        "command": "python3 -m unittest tests.test_upload",
                        "exit_code": 0,
                        "evidence": "Ran 12 tests in 0.4s ... OK（缺陷未出现）",
                    },
                }
            ]
        )
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_missing_reproduced_field_is_rejected(self) -> None:
        payload = self.receipt(
            findings=[
                {
                    "id": "F1",
                    "location": "src/app.py:1",
                    "cause": "c",
                    "impact": "i",
                    "severity": "P0",
                    "suggestion": "s",
                    "disposition": "舍弃",
                    "resolved": False,
                    "false_positive": True,
                    "reason": "候选里已删除该分支",
                    "evidence": "三次运行都没有崩溃，缺陷无法重现",
                    "reproduction": {
                        "method": "command",
                        "command": "python3 tools/reproduce.py",
                        "exit_code": 0,
                        "evidence": "reproduce.py: no crash after 3 runs (exit 0)",
                    },
                }
            ]
        )
        self.assert_reason(payload, "finding-undisposed")


class OperatorPrecedenceTest(GateCase):
    """F7-1/F7-2：`;` 与 `|` 只看最后一段，`||` 的短路会吞掉失败，引号里的竖线不算管道。"""

    REJECTED = (
        "pytest || true",
        "python3 -m unittest || true",
        "grep x f || true",
        "true || pytest",
        "pytest; true",
        "pytest; false",
        "false || true",
        "true && true",
        "test x",
        "test \"\"",
        "[ x ]",
    )
    ACCEPTED = (
        "python3 -m unittest",
        "false || pytest",
        "pytest && echo ALL_GREEN",
        "pytest | tee log.txt",
        "pytest && echo 'PASS|FAIL'",
        "grep -nE 'a|b' src/app.py && echo FOUND",
        "test -f src/app.py",
        "test -x ./run.sh && ./run.sh",
        "git commit -m 'fix; echo bug'",
        "bash -c 'true; pytest'",
        "bash -lc 'echo start && pytest'",
    )

    def run_command(self, command: str) -> tuple[int, dict[str, Any]]:
        payload = self.receipt()
        payload["records"]["A"]["results"][0].update(
            {"command": command, "exit_code": 0, "evidence": "Ran 322 tests in 50.2s ... OK"}
        )
        return self.run_gate(payload)

    def test_masked_failures_are_rejected(self) -> None:
        for command in self.REJECTED:
            with self.subTest(command=command):
                code, parsed = self.run_command(command)
                self.assertEqual(code, 1, parsed)
                self.assertEqual(parsed["reason"], "bad-result", parsed)

    def test_honest_commands_are_accepted(self) -> None:
        for command in self.ACCEPTED:
            with self.subTest(command=command):
                code, parsed = self.run_command(command)
                self.assertEqual(code, 0, parsed)


    def test_operator_alignment_survives_empty_segments(self) -> None:
        """连续算符与空段不能把算符和段错配：解释器按「保留段之间的最后一个算符」连接。"""
        cases = {
            "pytest;;;true": (["pytest", "true"], [";"]),
            "pytest ; ; true": (["pytest", "true"], [";"]),
            "a ; b && c": (["a", "b", "c"], [";", "&&"]),
            "pytest | grep x || true": (["pytest", "grep x", "true"], ["|", "||"]),
            "; pytest": (["pytest"], []),
            "pytest ;": (["pytest"], []),
            "pytest && ": (["pytest"], []),
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(gate_cli.split_commands(command), expected)


if __name__ == "__main__":
    unittest.main()
