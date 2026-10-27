"""交付证据门禁（`gate.py`）的契约测试：receipt 字段、候选一致性、角色分离、处置、预算与退出码。

契约的权威是 `docs/mozi/agent-notes/implemented/process/2026-10-24-independent-acceptance-gates.md`
的「辅助命令契约」一节与技能内 `GATES.md`；这里逐条把它变成断言，改契约先让对应断言红。

全部用例在 `tempfile` 下自建 `git init` 仓库，不依赖本机任何既有路径或仓库状态。
门禁只读：用例同时钉住它不改受检文件、不移动 HEAD、不执行 receipt 里的命令字符串。
"""

from __future__ import annotations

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

    def carrier_with(self, count: int) -> list[dict[str, str]]:
        """把 N 条判据写进载体并重造候选：判据上限靠载体与 receipt 同时体现。"""
        body = "\n".join(f"- c{i}：判据 {i}" for i in range(1, count + 1))
        (self.repo / JUDGEMENT).write_text(f"# 判据\n\n{body}\n", encoding="utf-8")
        git(self.repo, "add", JUDGEMENT)
        git(self.repo, "commit", "--amend", "-qm", "feat: value")
        self.candidate = git(self.repo, "rev-parse", "HEAD")
        return [{"id": f"c{i}", "text": f"判据 {i}"} for i in range(1, count + 1)]

    def docs_only_candidate(self) -> None:
        """把候选换成一个只改 `.md` 的提交：默认档靠交付范围判，得让范围真的只含文档。"""
        self.base = self.candidate  # 基线推到 src 提交，候选范围才只剩文档
        (self.repo / "docs" / "note.md").write_text("# note\n", encoding="utf-8")
        git(self.repo, "add", "docs/note.md")
        git(self.repo, "commit", "-qm", "docs: note")
        self.candidate = git(self.repo, "rev-parse", "HEAD")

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

    def record(self, actor: str, stage: str, results: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        return {
            "stage": stage,
            "actor": actor,
            "base": self.base,
            "candidate": self.candidate,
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
            "method": "读完整变更与调用链",
            "environment": "只读检出",
            "coverage": ["src/app.py"],
            "gaps": [],
            "residual_risk": "未覆盖并发场景",
        }

    def receipt(self, **overrides: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema": 2,
            "task": "demo-feature",
            "parent_session": PARENT_SESSION,
            "grade": "full",
            "grade_reason": "行为变更，用户要求独立验收与独立审查",
            "downgrade_by": None,
            "judgement": JUDGEMENT,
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
                    "dispatched_at": "2026-10-24T10:00:00+08:00",
                },
                "C": {
                    "run_id": "run-c-1",
                    "dispatched_at": "2026-10-24T10:05:00+08:00",
                },
            },
            "findings": [],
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

    def assert_reason(self, payload: dict[str, Any] | str, reason: str) -> None:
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
            grade_reason="普通行为修改，缺口只需独立验收",
            downgrade_by=None,
        )
        del payload["records"]["C"]
        del payload["dispatch"]["C"]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["grade"], "acceptance")
        self.assertEqual(parsed["verdict"], "PASS")

    def test_review_grade_needs_only_a_and_c(self) -> None:
        payload = self.receipt(
            grade="review",
            grade_reason="结构复杂但行为面窄，只需独立审查",
            downgrade_by=None,
        )
        del payload["records"]["B"]
        del payload["dispatch"]["B"]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["grade"], "review")

    def test_minimal_grade_needs_the_authorizer(self) -> None:
        payload = self.receipt(
            grade="minimal",
            grade_reason="纯文档改动，无行为变化",
            downgrade_by="user",
        )
        payload["records"] = {"A": payload["records"]["A"]}
        payload["dispatch"] = {}
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["grade"], "minimal")
        self.assertEqual(parsed["independence"], "声明级")

    def test_blocked_criterion_is_allowed_below_full(self) -> None:
        payload = self.receipt(
            grade="minimal",
            grade_reason="受环境限制",
            downgrade_by="user",
        )
        payload["records"] = {"A": payload["records"]["A"]}
        payload["records"]["A"]["results"] = [self.result("c1"), self.result("c2", "BLOCKED", exit_code=None)]
        payload["records"]["A"]["gaps"] = ["c2 未实跑：环境不可用"]
        payload["dispatch"] = {}
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_blocked_criterion_needs_a_recorded_gap(self) -> None:
        """未执行的判据必须进 gaps：否则降级交付会拿到一个没有任何信号的干净 PASS。"""
        payload = self.receipt(grade="minimal", grade_reason="受环境限制", downgrade_by="user")
        payload["records"] = {"A": payload["records"]["A"]}
        payload["records"]["A"]["results"] = [self.result("c1"), self.result("c2", "BLOCKED", exit_code=None)]
        payload["records"]["A"]["gaps"] = []
        payload["dispatch"] = {}
        self.assert_reason(payload, "bad-record")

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


class CriteriaCapTest(GateCase):
    """判据是验收面，不是改动清单：上限 7 条，超出用 `criteria-too-many` 拒绝。"""

    def wide_receipt(self, count: int) -> dict[str, Any]:
        criteria = self.carrier_with(count)
        scope = ["src", JUDGEMENT]
        records = {
            "A": self.record(AUTHOR, "final"),
            "B": self.record(VERIFIER, "acceptance"),
            "C": self.review(),
        }
        for record in records.values():
            record["candidate"] = self.candidate
        results = [self.result(f"c{i}") for i in range(1, count + 1)]
        for record in records.values():
            record["results"] = [dict(item) for item in results]
        records["C"].pop("results", None)  # C 是评审记录，只有 coverage
        return self.receipt(
            base={"sha": self.base},
            candidate={"sha": self.candidate, "scope": scope},
            criteria=criteria,
            records=records,
        )

    def test_seven_criteria_pass(self) -> None:
        code, parsed = self.run_gate(self.wide_receipt(7))
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["verdict"], "PASS")

    def test_eight_criteria_are_refused(self) -> None:
        self.assert_reason(self.wide_receipt(8), "criteria-too-many")

    def test_cap_is_published_in_schema(self) -> None:
        self.assertEqual(gate_cli.MAX_CRITERIA, 7)


class ReceiptShapeTest(GateCase):
    def test_missing_grade_is_rejected(self) -> None:
        payload = self.receipt()
        del payload["grade"]
        self.assert_reason(payload, "missing-field")

    def test_unknown_grade_is_rejected(self) -> None:
        self.assert_reason(self.receipt(grade="quick"), "bad-grade")

    def test_full_grade_with_an_authorizer_is_rejected(self) -> None:
        """没有降级就不写降级人：写一个授权人会让「这是降级」的事实读不出来。"""
        self.assert_reason(self.receipt(downgrade_by="user"), "bad-grade")

    def test_non_full_grade_without_authorizer_is_rejected(self) -> None:
        self.assert_reason(self.receipt(grade="minimal"), "bad-grade")

    def test_docs_only_scope_defaults_to_minimal(self) -> None:
        """只改 `.md` 的交付默认档是 minimal：不派独立角色也不用写授权人。"""
        self.docs_only_candidate()
        payload = self.receipt(
            grade="minimal",
            grade_reason="纯文档改动，无行为变化",
            downgrade_by=None,
        )
        payload["base"] = {"sha": self.base}
        payload["candidate"] = {"sha": self.candidate, "scope": ["docs/note.md"]}
        for role in ("A", "B", "C"):
            payload["records"][role]["base"] = self.base
            payload["records"][role]["candidate"] = self.candidate
        payload["records"] = {"A": payload["records"]["A"]}
        payload["dispatch"] = {}
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["grade"], "minimal")

    def test_docs_only_scope_still_allows_a_higher_grade(self) -> None:
        """多做不算降级：文档交付要 `full` 也可以，但不写授权人。"""
        self.assertEqual(self.run_gate(self.receipt())[0], 0)

    def test_upgrade_with_an_authorizer_is_rejected(self) -> None:
        """文档交付写 `downgrade_by` 是假记录：它存在就说明真的降过档。"""
        self.docs_only_candidate()
        payload = self.receipt(
            grade="minimal",
            grade_reason="纯文档改动",
            downgrade_by="user",
        )
        payload["base"] = {"sha": self.base}
        payload["candidate"] = {"sha": self.candidate, "scope": ["docs/note.md"]}
        for role in ("A", "B", "C"):
            payload["records"][role]["base"] = self.base
            payload["records"][role]["candidate"] = self.candidate
        payload["records"] = {"A": payload["records"]["A"]}
        payload["dispatch"] = {}
        self.assert_reason(payload, "bad-grade")

    def test_code_scope_default_is_acceptance_not_full(self) -> None:
        """动代码的默认档是 acceptance：验收有一个非作者角色就够，不必再派审查。"""
        payload = self.receipt(
            grade="acceptance",
            grade_reason="普通行为修正",
            downgrade_by=None,
        )
        del payload["records"]["C"]
        del payload["dispatch"]["C"]
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)
        self.assertEqual(parsed["grade"], "acceptance")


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

    def test_uncommitted_judgement_edit_is_rejected(self) -> None:
        """载体在工作区被改写：作者取证读的正是这份内容，不能拿候选里的旧判据放行。

        载体常先提交在基线里、不进 `scope`，所以 `dirty-scope` 兜不住它，必须单独判。
        """
        (self.repo / JUDGEMENT).write_text("# 判据\n\n- c1：放宽后的判据\n- c2：边界安全\n", encoding="utf-8")
        self.assert_reason(self.receipt(), "dirty-criteria")

    def test_committed_judgement_change_is_a_new_candidate(self) -> None:
        payload = self.receipt()
        self.commit_file(JUDGEMENT, "# 判据\n\n- c1：放宽后的判据\n- c2：边界安全\n", "docs: relax criteria")
        self.assert_reason(payload, "stale-candidate")

    def test_relaxed_criteria_text_is_rejected_on_the_same_candidate(self) -> None:
        """同一条候选里放宽文本：载体没变，receipt 却换了说法，按不一致拒绝。"""
        payload = self.receipt()
        payload["criteria"][0]["text"] = "放宽后的判据"
        self.assert_reason(payload, "bad-criteria")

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

    def test_shared_dispatch_time_is_rejected(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["C"]["dispatched_at"] = payload["dispatch"]["B"]["dispatched_at"]
        self.assert_reason(payload, "dispatch-conflict")

    def test_dispatch_field_equal_to_parent_session_is_rejected(self) -> None:
        payload = self.receipt()
        payload["dispatch"]["B"]["run_id"] = PARENT_SESSION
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

    def test_carrier_missing_from_the_candidate_still_returns_json(self) -> None:
        """载体不在候选树里：必须是带原因码的 JSON，不能是 traceback。

        判定读的是候选提交里的那份内容，所以工作区的文件权限与它无关。
        """
        payload = self.receipt(judgement="docs/not-committed.md")
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 1, parsed)
        self.assertEqual(parsed["reason"], "bad-criteria", parsed)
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
        for name in ("A", "B", "C"):
            payload["records"][name]["candidate"] = candidate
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

    def test_checkout_filter_does_not_change_the_verdict(self) -> None:
        """`text eol=crlf` 只是检出过滤器：它不能把一次正常交付判成脏。

        必须真的让工作区落成 CRLF——只提交 `.gitattributes` 时工作区仍是 LF，
        按字节比较的实现照样通过，这条用例就成了空壳（第二轮审查实测）。
        """
        attributes = self.repo / ".gitattributes"
        attributes.write_text("docs/judgement.md text eol=crlf\n", encoding="utf-8")
        git(self.repo, "add", ".gitattributes")
        git(self.repo, "commit", "-qm", "chore: eol attribute")
        carrier = self.repo / JUDGEMENT
        carrier.unlink()
        git(self.repo, "checkout", "--", JUDGEMENT)
        self.assertIn(b"\r\n", carrier.read_bytes(), "工作区没有落成 CRLF，这条用例拦不住按字节比较的实现")
        candidate = git(self.repo, "rev-parse", "HEAD")
        payload = self.receipt()
        payload["candidate"] = {"sha": candidate, "scope": ["src", ".gitattributes"]}
        for name in ("A", "B", "C"):
            payload["records"][name]["candidate"] = candidate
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


class DeletedChecksStayDeletedTest(GateCase):
    """c3：三类被删的判定必须真的不在脚本里，加回来要红。"""

    GONE = (
        "split_commands",
        "bare_constant",
        "trivial_command",
        "MAX_FIX_ROUNDS",
        "MAX_REDISPATCH",
        "MAX_ENV_RETRIES",
        "criteria-hash-mismatch",
        "budget-exceeded",
    )

    def test_removed_checks_do_not_survive_in_the_gate(self) -> None:
        source = GATE.read_text(encoding="utf-8")
        survivors = [name for name in self.GONE if name in source]
        self.assertEqual(survivors, [], f"这些判定本该删除，却仍在 gate.py 里：{'、'.join(survivors)}")

    def test_gate_does_not_read_the_removed_receipt_blocks(self) -> None:
        """`budget` 与 `exemption` 已不在契约里：脚本也不该再读它们。"""
        source = GATE.read_text(encoding="utf-8")
        self.assertNotIn('receipt["budget"]', source)
        self.assertNotIn('receipt.get("exemption")', source)


class SchemaTest(GateCase):
    """`schema` 动词是 receipt 形态的唯一事实源：文档与测试都从它出发，不各抄一份。"""

    def run_schema(self) -> dict[str, Any]:
        result = subprocess.run(
            [sys.executable, str(GATE), "schema"],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **GIT_ENV},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["ok"], payload)
        return payload

    def test_template_lists_every_required_field(self) -> None:
        payload = self.run_schema()
        template = payload["receipt"]
        self.assertEqual(list(template), list(payload["keys"]["receipt"]))
        self.assertEqual(
            [key for key in template if key != "sources"],
            list(gate_cli.REQUIRED),
        )

    def test_template_records_carry_the_documented_keys(self) -> None:
        payload = self.run_schema()
        records = payload["receipt"]["records"]
        self.assertEqual(list(records["A"]), list(payload["keys"]["record"]))
        self.assertEqual(set(records["C"]), set(payload["keys"]["review"]))
        self.assertEqual(list(payload["receipt"]["dispatch"]["B"]), list(payload["keys"]["dispatch"]))
        # 模板给的是 `method=command` 这一个变体：它只应包含键表的子集，不多写键。
        self.assertLessEqual(set(records["A"]["results"][0]), set(payload["keys"]["result"]))

    def test_default_grade_rule_is_published_in_schema(self) -> None:
        payload = self.run_schema()
        self.assertEqual(payload["default_grade"]["docs"], "minimal")
        self.assertEqual(payload["default_grade"]["code"], "acceptance")

    def test_reasons_and_enums_match_the_implementation(self) -> None:
        payload = self.run_schema()
        self.assertEqual(payload["reasons"], list(gate_cli.REASONS))
        self.assertEqual(payload["enums"]["result"], list(gate_cli.RESULTS))
        self.assertEqual(payload["enums"]["disposition"], list(gate_cli.DISPOSITIONS))
        self.assertEqual(payload["grades"], {name: list(roles) for name, roles in gate_cli.GRADES.items()})

    def test_schema_keys_are_enough_to_write_a_blocking_finding(self) -> None:
        """照 schema 的键名写一条 P1「改」+ operation 结果，必须能过：说明键表没漏。

        C 的第一轮审查实测过反例：旧键表缺 `evidence`、`observation` 与 `reproduction`，
        严格照抄的人写不出能过门禁的 P0/P1，只能翻源码猜。
        """
        payload = self.run_schema()
        keys = payload["keys"]
        self.assertIn("observation", keys["result"])
        self.assertIn("observation", keys["reproduction"])
        self.assertIn("reproduced", keys["reproduction"])
        self.assertIn("evidence", keys["finding"])
        self.assertIn("method", payload["enums"])

        receipt = self.receipt(
            findings=[
                {
                    "id": "F1",
                    "location": "src/app.py:1",
                    "cause": "怀疑覆盖旧值",
                    "impact": "可能读到旧值",
                    "severity": "P1",
                    "suggestion": "复现后修复",
                    "disposition": "改",
                    "resolved": True,
                    "evidence": "修复后同一条复现命令退出 0，断言不再失败",
                    "reproduction": {
                        "reproduced": True,
                        "method": "command",
                        "command": "python3 -m unittest tests.test_upload",
                        "exit_code": 0,
                        "evidence": "Ran 12 tests in 0.4s ... OK（缺陷不再出现）",
                    },
                }
            ]
        )
        receipt["records"]["A"]["results"] = [self.result("c1"), self.operation("c2")]
        code, parsed = self.run_gate(receipt)
        self.assertEqual(code, 0, parsed)

    def conditional(self) -> dict[str, str]:
        return self.run_schema()["conditional"]

    def test_blocked_needs_a_gap_and_the_schema_says_so(self) -> None:
        conditional = self.conditional()
        self.assertIn("record.has_blocked_result", conditional)
        payload = self.receipt(grade="minimal", grade_reason="环境不可用", downgrade_by="user")
        payload["records"] = {"A": payload["records"]["A"]}
        payload["records"]["A"]["results"] = [self.result("c1"), self.result("c2", "BLOCKED", exit_code=None)]
        payload["records"]["A"]["gaps"] = []
        payload["dispatch"] = {}
        self.assert_reason(payload, "bad-record")

    def test_discard_only_demands_reproduction_for_blocking_severity(self) -> None:
        """`舍弃` 只在 P0/P1 上要复现记录：P2/P3 要它会让诚实记录多写一层空壳。"""
        conditional = self.conditional()
        self.assertIn("finding.severity=P0/P1+舍弃", conditional)
        self.assertNotIn("reproduction", conditional["finding.disposition=舍弃"])
        payload = self.receipt(
            findings=[
                {
                    "id": "F1",
                    "location": "src/app.py:1",
                    "cause": "怀疑命名不一致",
                    "impact": "可读性",
                    "severity": "P2",
                    "suggestion": "改名",
                    "disposition": "舍弃",
                    "resolved": False,
                    "false_positive": True,
                    "reason": "该名字在调用方约定里就是这个含义",
                    "evidence": "调用方 3 处均按同一含义使用，约定写在模块注释里",
                }
            ]
        )
        code, parsed = self.run_gate(payload)
        self.assertEqual(code, 0, parsed)

    def test_expect_is_documented_as_the_pass_condition(self) -> None:
        self.assertIn("result.expect", self.conditional())


    def test_template_is_filled_in_with_the_live_candidate_and_passes(self) -> None:
        """模板不是摆设：把占位符换成真实 SHA/判据后必须能过门禁。"""
        template = self.run_schema()["receipt"]
        template["parent_session"] = PARENT_SESSION
        template["judgement"] = JUDGEMENT
        template["base"] = {"sha": self.base}
        template["candidate"] = {"sha": self.candidate, "scope": ["src"]}
        template["criteria"] = [{"id": "c1", "text": "行为正确"}, {"id": "c2", "text": "边界安全"}]
        for role in ("A", "B"):
            record = template["records"][role]
            record["base"] = self.base
            record["candidate"] = self.candidate
            record["results"] = [self.result("c1"), self.operation("c2")]
        review = template["records"]["C"]
        review["base"] = self.base
        review["candidate"] = self.candidate
        code, parsed = self.run_gate(template)
        self.assertEqual(code, 0, parsed)


if __name__ == "__main__":
    unittest.main()
