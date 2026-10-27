"""交付证据门禁的一次行为试跑：真实仓库里从头走到「可交付」与「停止」。

这是把一次性验证固化成可复跑命令的装置，不是测试用例（`unittest discover` 只收
`test*.py`）。它跑在 `tempfile` 下的临时仓库里，不碰本仓库。

```bash
python3 tests/gate_drill.py            # 跑完整场景，打印每步判定
python3 tests/gate_drill.py --keep     # 保留临时目录，便于人工核对现场
python3 tests/gate_drill.py --json     # 只输出汇总 JSON
```

覆盖：C0 初次通过 → C1 修复后重跑 A/B/C → 旧 receipt 在新候选上被拒 →
C2 仍阻塞时停止并报告 → 格式错误被拒后补正 → 能力降级（minimal）→ 无槽位串行派发
（同一 worktree 被拒）→ 判据被改写。脚本只报自己看得到的事实：是否真的派生了
subagent 由父级回复记录，汇总里一律写 `parent-reported`。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
GATE = REPO / "skills/mozi/mozi-mode/scripts/gate.py"


def load_gate() -> Any:
    """直接从脚本加载 `SCHEMA`：receipt 形态只有一份事实源，drill 不另抄一个数。"""
    spec = importlib.util.spec_from_file_location("mozi_gate_drill", GATE)
    if spec is None or spec.loader is None:
        raise SystemExit(f"无法导入 {GATE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCHEMA = load_gate().SCHEMA

GIT_ENV = {
    "GIT_AUTHOR_NAME": "mozi-drill",
    "GIT_AUTHOR_EMAIL": "drill@example.com",
    "GIT_COMMITTER_NAME": "mozi-drill",
    "GIT_COMMITTER_EMAIL": "drill@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False, env={**os.environ, **GIT_ENV})
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 失败：{result.stderr.strip()}")
    return result.stdout.strip()


class Drill:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.repo = root / "proj"
        self.repo.mkdir()
        self.receipt_file = root / "receipt.json"
        self.candidate = ""
        self.log: list[dict[str, Any]] = []
        git(self.repo, "init", "-q")
        git(self.repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (self.repo / "docs").mkdir()
        (self.repo / "docs/judgement.md").write_text("# 判据\n\n- c1：行为正确\n- c2：边界安全\n", encoding="utf-8")
        (self.repo / "src").mkdir()
        (self.repo / "src/app.py").write_text("VALUE = 1\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "init")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.commit("feat: value", "src/app.py", "VALUE = 2\n")

    def commit(self, message: str, relative: str, content: str) -> str:
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        git(self.repo, "add", relative)
        git(self.repo, "commit", "-qm", message)
        return git(self.repo, "rev-parse", "HEAD")

    def result(self, cid: str, outcome: str = "PASS", exit_code: int | None = 0) -> dict[str, Any]:
        return {
            "id": cid,
            "result": outcome,
            "method": "command",
            "command": "python3 -m unittest",
            "exit_code": exit_code,
            "evidence": "Ran 1 test in 0.01s ... OK" if outcome == "PASS" else "断言失败：期望 2，实际 1（见完整日志）",
        }

    def record(self, actor: str, stage: str, candidate: str | None = None) -> dict[str, Any]:
        return {
            "stage": stage,
            "actor": actor,
            "base": self.base,
            "candidate": candidate or self.candidate,
            "method": "自测 / 独立运行",
            "environment": "python3.11，临时仓库",
            "results": [self.result("c1"), self.result("c2")],
            "gaps": [],
        }

    def receipt(self, **overrides: Any) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema": SCHEMA,
            "task": "drill",
            "parent_session": "sess-parent",
            "grade": "full",
            "grade_reason": "行为变更，走完整门禁",
            "downgrade_by": None,
            "judgement": "docs/judgement.md",
            "base": {"sha": self.base},
            "candidate": {"sha": self.candidate, "scope": ["src"]},
            "criteria": [{"id": "c1", "text": "行为正确"}, {"id": "c2", "text": "边界安全"}],
            "records": {
                "A": self.record("agent-author", "final"),
                "B": self.record("agent-verifier", "acceptance"),
                "C": {
                    **self.record("agent-reviewer", "review"),
                    "coverage": ["src/app.py"],
                    "residual_risk": "未覆盖并发",
                },
            },
            "sources": [],
            "dispatch": {
                "B": {"run_id": "run-b-1", "worktree": "/tmp/drill/b", "dispatched_at": "2026-10-24T10:00:00+08:00"},
                "C": {"run_id": "run-c-1", "worktree": "/tmp/drill/c", "dispatched_at": "2026-10-24T10:05:00+08:00"},
            },
            "findings": [],
        }
        payload.update(overrides)
        return payload

    def run(self, label: str, payload: dict[str, Any], expect: str) -> dict[str, Any]:
        self.receipt_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(GATE), "check", "--repo", str(self.repo), "--receipt", str(self.receipt_file)],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **GIT_ENV},
        )
        parsed = json.loads(result.stdout)
        verdict = parsed.get("verdict") or parsed.get("reason")
        entry = {"label": label, "exit": result.returncode, "verdict": verdict, "expected": expect}
        self.log.append(entry)
        if expect.startswith("!"):
            ok = result.returncode == 1 and parsed.get("reason") == expect[1:]
        else:
            ok = result.returncode == 0 and verdict == expect
        entry["ok"] = ok
        return entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="交付证据门禁的行为试跑")
    parser.add_argument("--keep", action="store_true", help="保留临时目录")
    parser.add_argument("--json", action="store_true", help="只输出汇总 JSON")
    args = parser.parse_args(argv)

    tmp = tempfile.mkdtemp()
    drill = Drill(Path(tmp))
    drill.candidate = git(drill.repo, "rev-parse", "HEAD")
    candidate_c0 = drill.candidate

    drill.run("C0 初次通过", drill.receipt(), "PASS")
    # 默认形态：判据只在会话内，没有载体。模板就是这么给的，必须能过。
    drill.run("无载体 receipt 通过", drill.receipt(judgement=None), "PASS")

    # C1：真实问题修复后产生新候选，旧 receipt 不得继续引用，重跑 A/B/C。
    c1 = drill.commit("fix: boundary", "src/app.py", "VALUE = 2\nGUARD = True\n")
    drill.candidate = c1
    drill.run("C1 候选变化拒绝旧证据", drill.receipt(candidate={"sha": candidate_c0, "scope": ["src"]}), "!stale-candidate")
    drill.run("C1 重跑 A/B/C 后通过", drill.receipt(), "PASS")

    # C2：仍阻塞则停止自动修复，报告恢复点。
    c2 = drill.commit("fix: still blocked", "src/app.py", "VALUE = 2\nGUARD = False\n")
    drill.candidate = c2
    blocked = drill.receipt()
    blocked["records"]["B"]["results"] = [drill.result("c1"), drill.result("c2", "FAIL", 1)]
    drill.run("C2 仍有阻塞项", blocked, "!criterion-failed")

    # 格式错误：先看到那次被拒的坏 receipt，补正后通过。
    malformed = drill.receipt()
    del malformed["records"]["C"]["coverage"]
    drill.run("格式错误被拒", malformed, "!missing-field")
    drill.run("补正后通过", drill.receipt(), "PASS")

    # 能力降级：环境不可用时按 minimal 交付，grade 如实写在结果里。
    blocked_env = drill.receipt(
        grade="minimal",
        grade_reason="环境不可用，用户接受只做自测",
        downgrade_by="user",
    )
    blocked_env["records"] = {"A": blocked_env["records"]["A"]}
    blocked_env["records"]["A"]["results"] = [drill.result("c1"), drill.result("c2", "BLOCKED", None)]
    blocked_env["records"]["A"]["gaps"] = ["c2 未实跑：环境不可用"]
    blocked_env["dispatch"] = {}
    drill.run("环境阻塞按 minimal 交付", blocked_env, "PASS")

    # 无槽位：B/C 串行派发可以，但两段共用同一 worktree 会被门禁拒绝。
    serial = drill.receipt()
    serial["dispatch"]["C"]["worktree"] = serial["dispatch"]["B"]["worktree"]
    drill.run("无槽位共用 worktree", serial, "!dispatch-conflict")

    # 判据放宽：载体在同一候选里换了说法就不能被旧证据授权。
    relaxed = drill.receipt()
    relaxed["criteria"] = [{"id": "c1", "text": "放宽后的判据"}, {"id": "c2", "text": "边界安全"}]
    drill.run("判据被改写", relaxed, "!bad-criteria")

    failures = [entry for entry in drill.log if not entry["ok"]]
    summary = {
        "scenario": "delivery-gate",
        "repo": str(drill.repo),
        "base": drill.base,
        "candidates": {"c0": candidate_c0, "c1": c1, "c2": c2},
        "steps": drill.log,
        "failures": failures,
        "dispatch": "parent-reported",
        "note": "是否真的派生了 subagent 由父级回复记录；脚本只跑 receipt 与门禁",
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        for entry in drill.log:
            mark = "ok  " if entry["ok"] else "FAIL"
            print(f"{mark} {entry['label']}: exit={entry['exit']} verdict={entry['verdict']} 期望={entry['expected']}")
        print(f"结论：{'通过' if not failures else '有失败'}（{len(drill.log)} 步）")
        print(f"证据等级：{'实测' if not failures else '推断（有步骤未按期望结束）'}")
        print(f"证据：python3 tests/gate_drill.py；临时仓库 {drill.repo}")
        print("剩余不确定性：真实 subagent 派发不在本脚本内验证；独立性为声明级")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
