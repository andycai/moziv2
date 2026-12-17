#!/usr/bin/env python3
"""自主长跑协议的可复跑验证实验。

在临时 git 仓库里跑 6 片 DAG：S1 → {S2, S3} → {S4, S5} → S6，
其中 S2/S3 与 S4/S5 可并行；S3 触发一张人类决策票；中途模拟中断、重复 resume、
第二驱动者、已答票与一次 git 漂移（删除分支与 worktree 后由 status/resume 报出）。
另回归 `run_ledger.py append` 的 JSON/seq/租约校验，以及 done 后遗留 worktree 的收尾检查。

用法：python3 scripts/verify_run_ledger.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = ROOT / "skills/mozi/mozi-mode/scripts/run_ledger.py"
RUN_ID = "exp"
ACTOR = "conductor"


def sh(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=False)
    if check and proc.returncode != 0:
        raise AssertionError(
            f"命令失败（{proc.returncode}）：{' '.join(cmd)}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def ledger(run_dir: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = sh(
        [sys.executable, str(LEDGER), *args, "--run-dir", str(run_dir)],
        cwd=run_dir,
        check=False,
    )
    if check and proc.returncode != 0:
        raise AssertionError(
            f"账本命令失败（{proc.returncode}）：ledger.py {' '.join(args)}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def add_event(run_dir: Path, event_type: str, **fields) -> dict:
    path = run_dir / "events.jsonl"
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    seq = len(lines) + 1
    event = {
        "seq": seq,
        "type": event_type,
        "at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "lease": ACTOR,
        "run": RUN_ID,
    }
    event.update(fields)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


def append_cli(
    run_dir: Path,
    event_type: str,
    fields: dict | None = None,
    *,
    actor: str = ACTOR,
    data: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess:
    payload_text = data if data is not None else json.dumps(fields or {}, ensure_ascii=False)
    return ledger(
        run_dir,
        "append",
        "--actor",
        actor,
        "--type",
        event_type,
        "--data",
        payload_text,
        check=check,
    )


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AssertionError(f"读取 JSON 失败：{path}：{exc}") from exc


def events(run_dir: Path) -> list[dict]:
    try:
        lines = (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]
    except (OSError, json.JSONDecodeError) as exc:
        raise AssertionError(f"读取 events.jsonl 失败：{exc}") from exc


def count_events(run_dir: Path, event_type: str) -> int:
    return sum(1 for e in events(run_dir) if e["type"] == event_type)


def new_worktree(repo: Path, base: str, branch: str, name: str) -> Path:
    wt = repo / ".worktrees" / name
    sh(["git", "-C", str(repo), "worktree", "add", "-b", branch, str(wt), base], cwd=repo)
    return wt


def commit_in_worktree(wt: Path, name: str) -> str:
    (wt / f"{name}.txt").write_text(f"{name}\n", encoding="utf-8")
    sh(["git", "-C", str(wt), "add", f"{name}.txt"], cwd=wt)
    sh(["git", "-C", str(wt), "commit", "-q", "-m", f"slice {name}"], cwd=wt)
    return sh(["git", "-C", str(wt), "rev-parse", "HEAD"], cwd=wt).stdout.strip()


def commit_slice(repo: Path, base: str, branch: str, name: str) -> tuple[Path, str]:
    wt = new_worktree(repo, base, branch, name)
    return wt, commit_in_worktree(wt, name)


def assert_contains(text: str, needle: str, label: str) -> None:
    if needle not in text:
        raise AssertionError(f"{label}：期望输出含 {needle!r}，实际：\n{text}")


def main() -> int:
    if not LEDGER.is_file():
        raise AssertionError(f"找不到账本脚本：{LEDGER}")
    with tempfile.TemporaryDirectory(prefix="mozi-run-exp-") as tmp:
        repo = Path(tmp)
        sh(["git", "init", "-q"], cwd=repo)
        sh(["git", "config", "user.email", "verify@example.com"], cwd=repo)
        sh(["git", "config", "user.name", "verify"], cwd=repo)
        (repo / "base.txt").write_text("base\n", encoding="utf-8")
        sh(["git", "add", "base.txt"], cwd=repo)
        sh(["git", "commit", "-q", "-m", "base"], cwd=repo)
        base = sh(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()

        run_dir = repo / ".mozi" / "run" / RUN_ID
        run_dir.mkdir(parents=True)
        (run_dir / "events.jsonl").write_text("", encoding="utf-8")

        add_event(
            run_dir,
            "run.created",
            goal="验证 6 片 DAG 的可恢复长跑",
            acceptance=["6 片全部 accepted", "只停在决策票", "漂移被报出"],
            exclude=["不做跨会话自动拉起"],
            policy={
                "parallel_limit": 2,
                "retry_budget": 2,
                "evidence_grade": "acceptance",
                "suspension_triggers": ["irreversible", "criteria_missing", "real_choice", "retry_exhausted", "scope_creep"],
            },
            base_sha=base,
        )
        specs = [
            ("S1", [], ["base.txt"]),
            ("S2", ["S1"], ["s2.txt"]),
            ("S3", ["S1"], ["s3.txt"]),
            ("S4", ["S2", "S3"], ["s4.txt"]),
            ("S5", ["S2"], ["s5.txt"]),
            ("S6", ["S4", "S5"], ["s6.txt"]),
        ]
        for sid, deps, scope in specs:
            add_event(
                run_dir,
                "slice.added",
                id=sid,
                goal=f"切片 {sid}",
                deps=deps,
                write_scope=scope,
                acceptance=[f"{sid} verify 通过"],
                verify=f"test -f {sid.lower()}.txt",
            )

        out = ledger(run_dir, "next").stdout
        assert_contains(out, "STATUS running", "初始状态")
        assert_contains(out, "READY S1", "初始就绪集")
        assert_contains(out, "WINDOW S1", "初始窗口")
        print("PASS 初始就绪集只有 S1")

        # S1 完成
        wt1, sha1 = commit_slice(repo, base, "slice-s1", "s1")
        add_event(run_dir, "slice.dispatched", id="S1", base_sha=base, branch="slice-s1", worktree=str(wt1))
        add_event(run_dir, "slice.handed_back", id="S1", handed_back_sha=sha1, evidence_refs=[f"git:{sha1}"])
        add_event(run_dir, "slice.accepted", id="S1", evidence_refs=[f"git:{sha1}"])

        out = ledger(run_dir, "next").stdout
        assert_contains(out, "READY S2,S3", "S1 后两片可并行")
        assert_contains(out, "WINDOW S2,S3", "并行上限 2")
        print("PASS S1 后 S2/S3 两片同时就绪（可并行）")

        # S3 触发人类确认票，运行挂起
        add_event(
            run_dir,
            "ticket.opened",
            ticket={
                "id": "T1",
                "question": "S3 包含不可逆动作，是否允许按推荐执行？",
                "options": ["A: 按推荐执行", "B: 跳过 S3"],
                "recommendation": "A",
                "why": "完成判据要求 S3 产出",
                "on_recommend": "执行 S3 并继续验收",
                "blocked_slices": ["S3"],
                "resume_point": "S3 解除 needs_human 后重算就绪集",
                "default_on_timeout": "off",
            },
        )
        proc = ledger(run_dir, "resume", "--actor", ACTOR)
        assert_contains(proc.stdout, "RUN waiting_human", "出票后挂起")
        assert_contains(proc.stdout, "OPEN_TICKET T1", "未答票")
        assert_contains(proc.stdout, "SLICE S3 needs_human", "被阻塞切片")
        ticket_file = run_dir / "tickets" / "T1.md"
        if not ticket_file.is_file():
            raise AssertionError("resume 没有渲染决策票文件")
        assert_contains(ticket_file.read_text(encoding="utf-8"), "- 回答：<未答>", "票模板")
        assert_contains(ticket_file.read_text(encoding="utf-8"), "- 推荐：A — 完成判据要求 S3 产出", "票推荐")

        # 中断后重复 resume：仍停在票，不重复出票
        out = ledger(run_dir, "resume", "--actor", ACTOR).stdout
        assert_contains(out, "RUN waiting_human", "重复 resume 仍挂起")
        if count_events(run_dir, "ticket.opened") != 1:
            raise AssertionError("重复 resume 重复开了票")
        nxt = ledger(run_dir, "next").stdout
        assert_contains(nxt, "STATUS waiting_human", "挂起时不派发")
        assert_contains(nxt, "WINDOW -", "挂起时窗口为空")
        print("PASS 中断后 resume 只停在票，不重复出票")

        # 第二驱动者被拒绝
        intruder = ledger(run_dir, "resume", "--actor", "intruder", check=False)
        if intruder.returncode != 3:
            raise AssertionError(f"第二驱动者应退出 3，实际 {intruder.returncode}\n{intruder.stdout}\n{intruder.stderr}")
        assert_contains(intruder.stderr, "拒绝接管", "第二驱动者拒绝")
        print("PASS 第二驱动者被写者租约拒绝")

        # 人类回答票
        ticket_file.write_text(
            ticket_file.read_text(encoding="utf-8").replace("- 回答：<未答>", "- 回答：A"),
            encoding="utf-8",
        )
        proc = ledger(run_dir, "resume", "--actor", ACTOR)
        assert_contains(proc.stdout, "EVENT ticket.answered:T1=A", "记录回答事件")
        assert_contains(proc.stdout, "RUN running", "答票后继续")
        assert_contains(proc.stdout, "OPEN_TICKET -", "票已答")
        if count_events(run_dir, "ticket.answered") != 1:
            raise AssertionError("ticket.answered 应只记录一次")
        assert_contains(ticket_file.read_text(encoding="utf-8"), "- 状态：已答（A）", "票文件更新")
        out = ledger(run_dir, "resume", "--actor", ACTOR).stdout
        if "ticket.answered" in out:
            raise AssertionError("已答票在后续 resume 被再次记录/重问")
        if count_events(run_dir, "ticket.answered") != 1:
            raise AssertionError("后续 resume 不应重复记录 ticket.answered")
        print("PASS 票回答后恢复运行，且后续 resume 不重问已答问题")

        # S2/S3 并行派发；在 S2 handed_back 后制造 git 漂移（删分支与 worktree）
        wt2, sha2 = commit_slice(repo, base, "slice-s2", "s2")
        wt3 = new_worktree(repo, base, "slice-s3", "s3")
        add_event(run_dir, "slice.dispatched", id="S2", base_sha=base, branch="slice-s2", worktree=str(wt2))
        add_event(run_dir, "slice.dispatched", id="S3", base_sha=base, branch="slice-s3", worktree=str(wt3))
        add_event(run_dir, "slice.handed_back", id="S2", handed_back_sha=sha2, evidence_refs=[f"git:{sha2}"])

        sh(["git", "-C", str(repo), "worktree", "remove", "--force", str(wt2)], cwd=repo)
        sh(["git", "-C", str(repo), "branch", "-D", "slice-s2"], cwd=repo)
        status = ledger(run_dir, "status", check=False)
        if status.returncode != 1:
            raise AssertionError(f"有漂移时 status 应退出 1，实际 {status.returncode}\n{status.stdout}")
        assert_contains(status.stdout, "DRIFT slice S2: branch slice-s2 不存在", "漂移报告分支缺失")
        assert_contains(status.stdout, "DRIFT slice S2: worktree", "漂移报告工作树缺失")
        blocked = ledger(run_dir, "resume", "--actor", ACTOR, check=False)
        if blocked.returncode != 1:
            raise AssertionError(f"有漂移时 resume 应停下（1），实际 {blocked.returncode}\n{blocked.stdout}")
        assert_contains(blocked.stdout, "DRIFT slice S2", "resume 报漂移")
        assert_contains(blocked.stderr, "先修复以上 DRIFT", "resume 停下提示")
        print("PASS git 漂移被 status/resume 报出且 resume 不推进")

        # 修复漂移后继续
        sh(["git", "-C", str(repo), "branch", "slice-s2", sha2], cwd=repo)
        sh(["git", "-C", str(repo), "worktree", "add", str(wt2), "slice-s2"], cwd=repo)
        status = ledger(run_dir, "status")
        assert_contains(status.stdout, "DRIFT -", "漂移修复后干净")

        sha3 = commit_in_worktree(wt3, "s3")
        add_event(run_dir, "slice.handed_back", id="S3", handed_back_sha=sha3, evidence_refs=[f"git:{sha3}"])
        add_event(run_dir, "slice.accepted", id="S2", evidence_refs=[f"git:{sha2}"])
        add_event(run_dir, "slice.accepted", id="S3", evidence_refs=[f"git:{sha3}"])
        out = ledger(run_dir, "next").stdout
        assert_contains(out, "READY S4,S5", "S2/S3 后 S4/S5 并行")
        assert_contains(out, "WINDOW S4,S5", "第二轮并行")
        print("PASS 修复漂移后继续，S4/S5 两片就绪")

        # S4/S5 完成
        for sid, branch in (("S4", "slice-s4"), ("S5", "slice-s5")):
            wt, sha = commit_slice(repo, base, branch, sid.lower())
            add_event(run_dir, "slice.dispatched", id=sid, base_sha=base, branch=branch, worktree=str(wt))
            add_event(run_dir, "slice.handed_back", id=sid, handed_back_sha=sha, evidence_refs=[f"git:{sha}"])
            add_event(run_dir, "slice.accepted", id=sid, evidence_refs=[f"git:{sha}"])
        out = ledger(run_dir, "next").stdout
        assert_contains(out, "READY S6", "S4/S5 后 S6")
        print("PASS S4/S5 完成后 S6 就绪")

        # S6 完成，运行到 done
        wt6, sha6 = commit_slice(repo, base, "slice-s6", "s6")
        add_event(run_dir, "slice.dispatched", id="S6", base_sha=base, branch="slice-s6", worktree=str(wt6))
        add_event(run_dir, "slice.handed_back", id="S6", handed_back_sha=sha6, evidence_refs=[f"git:{sha6}"])
        add_event(run_dir, "slice.accepted", id="S6", evidence_refs=[f"git:{sha6}"])
        # 收尾清理已合入/已验收切片的工作树，再 resume 验 done。
        for wt_path in (wt1, wt2, wt3, repo / ".worktrees" / "s4", repo / ".worktrees" / "s5", wt6):
            if wt_path.exists():
                sh(["git", "-C", str(repo), "worktree", "remove", "--force", str(wt_path)], cwd=repo)
        sh(["git", "-C", str(repo), "worktree", "prune"], cwd=repo)
        proc = ledger(run_dir, "resume", "--actor", ACTOR)
        assert_contains(proc.stdout, "RUN done", "完成")
        assert_contains(proc.stdout, "OPEN_TICKET -", "完成时无未答票")
        for sid, _, _ in specs:
            assert_contains(proc.stdout, f"SLICE {sid} accepted", f"{sid} 已验收")
        state = load_json(run_dir / "state.json")
        if state["status"] != "done" or state["drift"]:
            raise AssertionError(f"state.json 不符合预期：{state['status']}, drift={state['drift']}")
        if count_events(run_dir, "ticket.answered") != 1 or count_events(run_dir, "ticket.opened") != 1:
            raise AssertionError("票事件计数不符合预期")
        seqs = [e["seq"] for e in events(run_dir)]
        if seqs != list(range(1, len(seqs) + 1)):
            raise AssertionError(f"events.jsonl seq 不连续：{seqs}")
        if not all(e.get("lease") for e in events(run_dir)):
            raise AssertionError("存在缺 lease 的事件")
        print("PASS 答票后到 done，不重问，事件带连续 seq 与 lease")

        # 回归：needs_human 切片同样要对账账本里的 branch/worktree
        nh_run = repo / ".mozi" / "run" / "needs-human-check"
        nh_run.mkdir(parents=True)
        (nh_run / "events.jsonl").write_text("", encoding="utf-8")
        add_event(
            nh_run,
            "run.created",
            run="needs-human-check",
            goal="needs_human 漂移回归",
            acceptance=["漂移被报出"],
            exclude=[],
            policy={"parallel_limit": 1, "retry_budget": 1},
        )
        add_event(
            nh_run,
            "slice.added",
            run="needs-human-check",
            id="S1",
            goal="S1",
            deps=[],
            write_scope=["nh.txt"],
            acceptance=["pass"],
            verify="test -f nh.txt",
        )
        nh_wt, _ = commit_slice(repo, base, "slice-nh", "nh")
        add_event(
            nh_run,
            "slice.dispatched",
            run="needs-human-check",
            id="S1",
            base_sha=base,
            branch="slice-nh",
            worktree=str(nh_wt),
        )
        add_event(
            nh_run,
            "ticket.opened",
            run="needs-human-check",
            ticket={
                "id": "T1",
                "question": "暂停",
                "options": ["A: 继续"],
                "recommendation": "A",
                "why": "回归测试",
                "on_recommend": "继续",
                "blocked_slices": ["S1"],
                "resume_point": "S1",
                "default_on_timeout": "off",
            },
        )
        sh(["git", "-C", str(repo), "worktree", "remove", "--force", str(nh_wt)], cwd=repo)
        sh(["git", "-C", str(repo), "branch", "-D", "slice-nh"], cwd=repo)
        nh_status = ledger(nh_run, "status", check=False)
        if nh_status.returncode != 1:
            raise AssertionError(
                f"needs_human 切片漂移时 status 应退出 1，实际 {nh_status.returncode}\n{nh_status.stdout}"
            )
        assert_contains(nh_status.stdout, "DRIFT slice S1: branch slice-nh 不存在", "needs_human 分支漂移")
        assert_contains(nh_status.stdout, "DRIFT slice S1: worktree", "needs_human 工作树漂移")
        print("PASS needs_human 切片损坏 branch/worktree 时 status 报 DRIFT")

        # 回归：存在未完成切片时 run.done 应被拒绝，而不是派生为 done
        done_run = repo / ".mozi" / "run" / "done-invariant"
        done_run.mkdir(parents=True)
        (done_run / "events.jsonl").write_text("", encoding="utf-8")
        add_event(
            done_run,
            "run.created",
            run="done-invariant",
            goal="done 不变量回归",
            acceptance=["S1 完成"],
            exclude=[],
            policy={"parallel_limit": 1},
        )
        add_event(
            done_run,
            "slice.added",
            run="done-invariant",
            id="S1",
            goal="S1",
            deps=[],
            write_scope=["s1.txt"],
            acceptance=["pass"],
            verify="test -f s1.txt",
        )
        add_event(done_run, "run.done", run="done-invariant")
        done_status = ledger(done_run, "status", check=False)
        if done_status.returncode != 2:
            raise AssertionError(
                f"run.done 存在未完成切片时 status 应退出 2，实际 {done_status.returncode}\n"
                f"stdout:\n{done_status.stdout}\nstderr:\n{done_status.stderr}"
            )
        assert_contains(done_status.stderr, "run.done", "run.done 不变量错误")
        print("PASS run.done 拒绝未完成切片")

        # 回归：受校验的 append 入口拒绝损坏 JSON、保留键、错误语义与越权写者，且不写坏账本。
        append_run = repo / ".mozi" / "run" / "append-check"
        append_run.mkdir(parents=True)
        # 账本文件缺席时，首条 run.created 由 append 初始化；其他类型必须拒绝。
        missing_run = repo / ".mozi" / "run" / "append-missing"
        missing_run.mkdir(parents=True)
        missing = append_cli(missing_run, "decision.recorded", {"summary": "没有账本"}, check=False)
        if missing.returncode != 2 or (missing_run / "events.jsonl").exists():
            raise AssertionError(
                f"缺账本时非 run.created 应退出 2 且不建文件，实际 {missing.returncode}"
            )
        bad_init_run = repo / ".mozi" / "run" / "append-bad-init"
        bad_init_run.mkdir(parents=True)
        bad_init = append_cli(bad_init_run, "run.created", data='{"goal": ', check=False)
        if bad_init.returncode != 2 or (bad_init_run / "events.jsonl").exists():
            raise AssertionError(
                f"首个 run.created 校验失败不应留下空账本，实际 {bad_init.returncode}"
            )
        proc = append_cli(
            append_run,
            "run.created",
            {
                "goal": "append 安全回归",
                "acceptance": ["坏 JSON 不落盘", "嵌套票内容原样保存"],
                "exclude": [],
                "policy": {"parallel_limit": 1},
            },
        )
        assert_contains(proc.stdout, "EVENT 1 run.created", "append 首条事件")
        before_bad = (append_run / "events.jsonl").read_text(encoding="utf-8")
        bad_json = append_cli(append_run, "decision.recorded", data='{"summary": ', check=False)
        if bad_json.returncode != 2:
            raise AssertionError(
                f"损坏 JSON 应被 append 拒绝（2），实际 {bad_json.returncode}\n"
                f"stdout:\n{bad_json.stdout}\nstderr:\n{bad_json.stderr}"
            )
        if (append_run / "events.jsonl").read_text(encoding="utf-8") != before_bad:
            raise AssertionError("损坏 JSON 被 append 写入了 events.jsonl")
        reserved = append_cli(
            append_run,
            "decision.recorded",
            {"seq": 99, "summary": "篡改保留键"},
            check=False,
        )
        if reserved.returncode != 2:
            raise AssertionError(f"保留键应被 append 拒绝（2），实际 {reserved.returncode}")
        if (append_run / "events.jsonl").read_text(encoding="utf-8") != before_bad:
            raise AssertionError("保留键事件被 append 写入了 events.jsonl")
        intruder_append = append_cli(
            append_run,
            "decision.recorded",
            {"summary": "越权追加"},
            actor="intruder",
            check=False,
        )
        if intruder_append.returncode != 3:
            raise AssertionError(
                f"第二写者应被 append 拒绝（3），实际 {intruder_append.returncode}"
            )
        if (append_run / "events.jsonl").read_text(encoding="utf-8") != before_bad:
            raise AssertionError("越权事件被 append 写入了 events.jsonl")
        append_cli(
            append_run,
            "slice.added",
            {
                "id": "S1",
                "goal": "S1",
                "deps": [],
                "write_scope": ["s1.txt"],
                "acceptance": ["pass"],
                "verify": "test -f s1.txt",
            },
        )
        invalid_done = append_cli(append_run, "run.done", {}, check=False)
        if invalid_done.returncode != 2:
            raise AssertionError(
                f"未完成切片的 run.done 应被 append 拒绝（2），实际 {invalid_done.returncode}"
            )
        if count_events(append_run, "run.done") != 0:
            raise AssertionError("非法 run.done 被 append 写入了 events.jsonl")
        ticket_payload = {
            "ticket": {
                "id": "T1",
                "question": "含引号 \"与换行\n的票是否原样落盘？",
                "options": ["A: 是", "B: 否"],
                "recommendation": "A",
                "why": "嵌套 JSON 不能靠手拼",
                "on_recommend": "继续",
                "blocked_slices": ["S1"],
                "resume_point": "S1",
                "default_on_timeout": "off",
            }
        }
        payload_file = repo / "ticket-payload.json"
        payload_file.write_text(json.dumps(ticket_payload, ensure_ascii=False), encoding="utf-8")
        proc = append_cli(
            append_run,
            "ticket.opened",
            data="@" + str(payload_file),
        )
        assert_contains(proc.stdout, "EVENT 3 ticket.opened", "append 嵌套票事件")
        appended_events = events(append_run)
        if appended_events[-1]["ticket"] != ticket_payload["ticket"]:
            raise AssertionError("append 后嵌套票内容未能原样读回")
        print("PASS append 入口校验 JSON/保留键/租约/语义，嵌套票原样落盘")

        # 回归：done 后已验收切片仍遗留 worktree，status 应报收尾漂移；清理后转绿。
        cleanup_run = repo / ".mozi" / "run" / "cleanup-check"
        cleanup_run.mkdir(parents=True)
        (cleanup_run / "events.jsonl").write_text("", encoding="utf-8")
        append_cli(
            cleanup_run,
            "run.created",
            {
                "goal": "worktree 收尾检查",
                "acceptance": ["done 后遗留 worktree 被报出"],
                "exclude": [],
                "policy": {"parallel_limit": 1},
            },
        )
        append_cli(
            cleanup_run,
            "slice.added",
            {
                "id": "S1",
                "goal": "S1",
                "deps": [],
                "write_scope": ["cleanup.txt"],
                "acceptance": ["pass"],
                "verify": "test -f cleanup.txt",
            },
        )
        cleanup_wt, cleanup_sha = commit_slice(repo, base, "slice-cleanup", "cleanup")
        append_cli(
            cleanup_run,
            "slice.dispatched",
            {
                "id": "S1",
                "base_sha": base,
                "branch": "slice-cleanup",
                "worktree": str(cleanup_wt),
            },
        )
        append_cli(
            cleanup_run,
            "slice.handed_back",
            {"id": "S1", "handed_back_sha": cleanup_sha, "evidence_refs": [f"git:{cleanup_sha}"]},
        )
        append_cli(
            cleanup_run,
            "slice.accepted",
            {"id": "S1", "evidence_refs": [f"git:{cleanup_sha}"]},
        )
        leftover = ledger(cleanup_run, "status", check=False)
        if leftover.returncode != 1:
            raise AssertionError(
                f"done 后遗留 worktree 时 status 应退出 1，实际 {leftover.returncode}\n"
                f"stdout:\n{leftover.stdout}\nstderr:\n{leftover.stderr}"
            )
        assert_contains(leftover.stdout, "DRIFT slice S1: 已验收且运行已 done，worktree", "收尾漂移报告")
        assert_contains(leftover.stdout, "收尾清理缺失", "收尾漂移原因")
        sh(["git", "-C", str(repo), "worktree", "remove", "--force", str(cleanup_wt)], cwd=repo)
        sh(["git", "-C", str(repo), "branch", "-D", "slice-cleanup"], cwd=repo)
        cleaned = ledger(cleanup_run, "status")
        assert_contains(cleaned.stdout, "DRIFT -", "清理后不再报收尾漂移")
        print("PASS done 后遗留 worktree 被 status 报出，清理后转绿")
        print("RESULT PASS 6 片 DAG + 决策票 + 中断恢复 + git 漂移 + append/收尾回归验证通过")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
