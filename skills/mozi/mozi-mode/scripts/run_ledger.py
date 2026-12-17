#!/usr/bin/env python3
"""自主长跑运行账本的最小 resume 入口。

子命令：
  status --run-dir DIR [--json]        只读：运行状态、就绪集、未答票与 git 漂移报告
  next   --run-dir DIR [--json]        只读：就绪集与并行窗口
  append --run-dir DIR --actor NAME --type TYPE [--data JSON|@FILE|-]
        校验租约、字段与派生状态后追加一条事件；禁止手写或改写已有事件行
  resume --run-dir DIR --actor NAME [--answer ID=CHOICE]
        校验租约与 git 对账；记录已答票；重算 state.json；渲染票文件

真相是 events.jsonl 与 git；state.json 是派生视图。有 DRIFT 时 status/resume 退出 1 并停下；
第二个驱动者（actor 不是当前 lease 持有者）退出 3。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

EVENT_TYPES = {
    "lease.acquired",
    "run.created",
    "slice.added",
    "slice.dispatched",
    "slice.handed_back",
    "slice.accepted",
    "slice.failed",
    "slice.retried",
    "slice.abandoned",
    "decision.recorded",
    "ticket.opened",
    "ticket.answered",
    "run.done",
    "run.aborted",
}
RESERVED_EVENT_KEYS = {"seq", "type", "at", "lease", "run"}


def now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def load_events(run_dir: Path) -> list[dict]:
    path = run_dir / "events.jsonl"
    if not path.exists():
        raise ValueError(f"账本不存在：{path}")
    events = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"events.jsonl 第 {n} 行不是 JSON：{exc}") from exc
        if event.get("seq") != len(events) + 1:
            raise ValueError(
                f"events.jsonl 第 {n} 行 seq={event.get('seq')}，应为 {len(events) + 1}"
            )
        if not event.get("type"):
            raise ValueError(f"events.jsonl 第 {n} 行缺 type")
        if not event.get("lease"):
            raise ValueError(f"events.jsonl 第 {n} 行缺 lease（写者租约）")
        events.append(event)
    return events


def append_event(run_dir: Path, run_id: str, actor: str, event_type: str, **fields) -> dict:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"未知事件类型：{event_type}")
    reserved = sorted(RESERVED_EVENT_KEYS.intersection(fields))
    if reserved:
        raise ValueError(f"事件字段不能包含保留键：{', '.join(reserved)}")
    events = load_events(run_dir)
    event = {
        "seq": len(events) + 1,
        "type": event_type,
        "at": now(),
        "lease": actor,
        "run": run_id,
    }
    event.update(fields)
    # 先按完整候选事件派生一次状态，保证非法事件不会落进只追加的账本。
    derive_state(run_dir, events + [event])
    path = run_dir / "events.jsonl"
    line = json.dumps(event, ensure_ascii=False) + "\n"
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line)
        fh.flush()
        os.fsync(fh.fileno())
    return event


def current_lease(events: list[dict]) -> str | None:
    holder = None
    for event in events:
        if event["type"] == "lease.acquired":
            holder = event["lease"]
    if holder is None and events:
        holder = events[-1]["lease"]
    return holder


def derive_state(run_dir: Path, events: list[dict]) -> dict:
    run_id = run_dir.name
    created: dict | None = None
    slices: dict[str, dict] = {}
    order: list[str] = []
    tickets: dict[str, dict] = {}
    decisions: list[dict] = []
    run_status: str | None = None
    explicit_run: str | None = None

    def slice_row(sid: str) -> dict:
        if sid not in slices:
            raise ValueError(f"事件引用了未声明的切片：{sid}")
        return slices[sid]

    for event in events:
        etype = event["type"]
        if etype == "lease.acquired":
            continue
        if etype == "run.created":
            created = event
        elif etype == "slice.added":
            sid = event["id"]
            if sid in slices:
                raise ValueError(f"切片重复声明：{sid}")
            slices[sid] = {
                "id": sid,
                "goal": event.get("goal", ""),
                "deps": list(event.get("deps", [])),
                "write_scope": list(event.get("write_scope", [])),
                "acceptance": list(event.get("acceptance", [])),
                "verify": event.get("verify", ""),
                "status": "blocked",
                "raw_state": None,
                "attempts": 0,
                "base_sha": event.get("base_sha"),
                "branch": event.get("branch"),
                "worktree": event.get("worktree"),
                "handed_back_sha": event.get("handed_back_sha"),
                "evidence_refs": list(event.get("evidence_refs", [])),
                "last_failure": None,
            }
            order.append(sid)
        elif etype == "slice.dispatched":
            row = slice_row(event["id"])
            row["raw_state"] = "dispatched"
            row["attempts"] += 1
            for key in ("base_sha", "branch", "worktree"):
                if event.get(key) is not None:
                    row[key] = event[key]
        elif etype == "slice.handed_back":
            row = slice_row(event["id"])
            row["raw_state"] = "verifying"
            row["handed_back_sha"] = event.get("handed_back_sha")
            row["evidence_refs"] = list(
                dict.fromkeys(row["evidence_refs"] + list(event.get("evidence_refs", [])))
            )
        elif etype == "slice.accepted":
            row = slice_row(event["id"])
            row["raw_state"] = "accepted"
            row["evidence_refs"] = list(
                dict.fromkeys(row["evidence_refs"] + list(event.get("evidence_refs", [])))
            )
        elif etype == "slice.failed":
            row = slice_row(event["id"])
            row["raw_state"] = "failed"
            row["last_failure"] = event.get("reason")
            row["evidence_refs"] = list(
                dict.fromkeys(row["evidence_refs"] + list(event.get("evidence_refs", [])))
            )
        elif etype == "slice.retried":
            slice_row(event["id"])["raw_state"] = None
        elif etype == "slice.abandoned":
            slice_row(event["id"])["raw_state"] = "abandoned"
        elif etype == "decision.recorded":
            decisions.append(
                {
                    "seq": event["seq"],
                    "summary": event.get("summary", ""),
                    "reason": event.get("reason", ""),
                }
            )
        elif etype == "ticket.opened":
            ticket = dict(event.get("ticket") or {})
            tid = ticket.get("id") or event.get("ticket_id")
            if not tid:
                raise ValueError(f"seq {event['seq']} 的 ticket.opened 缺 ticket.id")
            ticket["id"] = tid
            ticket["status"] = "open"
            ticket["opened_seq"] = event["seq"]
            ticket.setdefault("blocked_slices", [])
            ticket.setdefault("default_on_timeout", "off")
            tickets[tid] = ticket
            for sid in ticket["blocked_slices"]:
                slice_row(sid)
            run_status = "waiting_human"
        elif etype == "ticket.answered":
            tid = event.get("ticket_id") or event.get("id")
            if tid not in tickets:
                raise ValueError(f"ticket.answered 引用了未开的票：{tid}")
            tickets[tid]["status"] = "answered"
            tickets[tid]["choice"] = event.get("choice", "")
            tickets[tid]["answered_by"] = event.get("answered_by", event.get("lease"))
            tickets[tid]["answered_seq"] = event["seq"]
            if run_status == "waiting_human" and not any(
                t["status"] == "open" for t in tickets.values()
            ):
                run_status = "running"
        elif etype == "run.done":
            explicit_run = "done"
        elif etype == "run.aborted":
            explicit_run = "aborted"
        else:
            raise ValueError(f"未知事件类型：{etype}（seq {event['seq']}）")

    if created is None:
        raise ValueError("账本缺 run.created 事件")

    open_tickets = [t for t in tickets.values() if t["status"] == "open"]
    blocked_by_ticket = {
        sid
        for ticket in open_tickets
        for sid in ticket.get("blocked_slices", [])
    }

    for sid in order:
        row = slices[sid]
        status = row["raw_state"]
        if sid in blocked_by_ticket and status not in ("accepted", "abandoned"):
            row["status"] = "needs_human"
        elif status is not None:
            row["status"] = status
        elif all(slices[d]["status"] == "accepted" for d in row["deps"]):
            row["status"] = "ready"
        else:
            row["status"] = "blocked"

    if explicit_run == "done":
        unfinished = [
            sid for sid in order if slices[sid]["status"] not in ("accepted", "abandoned")
        ]
        if unfinished:
            detail = ", ".join(f"{sid}={slices[sid]['status']}" for sid in unfinished)
            raise ValueError(
                f"run.done 要求全部切片 accepted/abandoned，仍有未完成切片：{detail}"
            )

    if explicit_run:
        effective = explicit_run
    elif open_tickets:
        effective = "waiting_human"
    elif order and all(slices[s]["status"] in ("accepted", "abandoned") for s in order):
        effective = "done"
    else:
        effective = run_status or "running"

    ready = [sid for sid in order if slices[sid]["status"] == "ready"]

    return {
        "run_id": run_id,
        "status": effective,
        "goal": created.get("goal", ""),
        "acceptance": created.get("acceptance", []),
        "exclude": created.get("exclude", []),
        "policy": created.get("policy", {}),
        "slices": slices,
        "slice_order": order,
        "ready": ready,
        "tickets": tickets,
        "open_tickets": [t["id"] for t in open_tickets],
        "decisions": decisions,
        "last_seq": events[-1]["seq"] if events else 0,
        "lease": current_lease(events),
    }


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        text=True,
        capture_output=True,
        check=False,
    )


def reconcile_git(state: dict, run_dir: Path) -> list[str]:
    drift: list[str] = []
    repo_proc = git(run_dir, "rev-parse", "--show-toplevel")
    if repo_proc.returncode != 0:
        return [f"git 仓库不可用：{repo_proc.stderr.strip() or 'not a git repository'}"]
    repo = Path(repo_proc.stdout.strip())

    def commit_exists(sha: str) -> bool:
        return git(repo, "cat-file", "-e", f"{sha}^{{commit}}").returncode == 0

    for sid in state["slice_order"]:
        row = state["slices"][sid]
        status = row["status"]
        if row.get("base_sha") and not commit_exists(row["base_sha"]):
            drift.append(f"slice {sid}: base_sha {row['base_sha']} 不存在")
        branch = row.get("branch")
        handback = row.get("handed_back_sha")
        if handback and not commit_exists(handback):
            drift.append(f"slice {sid}: handed_back_sha {handback} 不存在")
        active = status in ("dispatched", "verifying", "needs_human")
        if branch and active:
            ref = git(repo, "rev-parse", "--verify", f"refs/heads/{branch}")
            if ref.returncode != 0:
                drift.append(f"slice {sid}: branch {branch} 不存在")
            else:
                tip = ref.stdout.strip()
                if handback and tip != handback:
                    drift.append(
                        f"slice {sid}: branch {branch} 尖端 {tip} 与账本 handed_back_sha {handback} 不一致"
                    )
                if not handback and tip != row.get("base_sha"):
                    drift.append(
                        f"slice {sid}: 账本未记 handed_back_sha，但 branch {branch} 已有提交 {tip}"
                    )
        worktree = row.get("worktree")
        if worktree:
            wt = Path(worktree)
            if not wt.is_absolute():
                wt = (run_dir / wt).resolve()
            if active:
                if not wt.is_dir():
                    drift.append(f"slice {sid}: worktree {worktree} 不存在")
                else:
                    wt_head = git(wt, "rev-parse", "--abbrev-ref", "HEAD")
                    if wt_head.returncode != 0:
                        drift.append(f"slice {sid}: worktree {worktree} 不是有效 git 工作树")
                    elif branch and wt_head.stdout.strip() != branch:
                        drift.append(
                            f"slice {sid}: worktree {worktree} 当前分支 {wt_head.stdout.strip()} 与账本 branch {branch} 不一致"
                        )
            elif state["status"] == "done" and status == "accepted" and wt.exists():
                drift.append(
                    f"slice {sid}: 已验收且运行已 done，worktree {worktree} 仍存在（收尾清理缺失）"
                )
    return drift


def parse_ticket_answer(path: Path) -> str | None:
    if not path.exists():
        return None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*-\s*回答：\s*(.*)$", line)
        if m:
            value = m.group(1).strip()
            if value and value not in ("<未答>", "未答", "（未答）"):
                return value
    return None


def render_ticket(ticket: dict) -> str:
    options = ticket.get("options", [])
    if isinstance(options, list):
        options_text = "；".join(str(o) for o in options)
    else:
        options_text = str(options)
    blocked = ",".join(ticket.get("blocked_slices", [])) or "—"
    status = ticket.get("status", "open")
    if status == "answered":
        status_text = f"已答（{ticket.get('choice', '')}）"
        answer = ticket.get("choice", "")
    else:
        status_text = "待答"
        answer = "<未答>"
    return "\n".join(
        [
            f"# 决策票 {ticket['id']}",
            "",
            f"- 问题：{ticket.get('question', '')}",
            f"- 选项：{options_text}",
            f"- 推荐：{ticket.get('recommendation', '')} — {ticket.get('why', '')}",
            f"- 选「按推荐」后的动作：{ticket.get('on_recommend', '')}",
            f"- 被阻塞的切片：{blocked}",
            f"- 恢复点：{ticket.get('resume_point', '')}",
            f"- default_on_timeout：{ticket.get('default_on_timeout', 'off')}",
            f"- 状态：{status_text}",
            f"- 回答：{answer}",
            "",
        ]
    )


def write_state(run_dir: Path, state: dict, drift: list[str]) -> None:
    payload = dict(state)
    payload["drift"] = drift
    payload["updated_at"] = now()
    tmp = run_dir / ".state.json.tmp"
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, run_dir / "state.json")


def write_tickets(run_dir: Path, state: dict) -> list[tuple[str, Path]]:
    ticket_dir = run_dir / "tickets"
    ticket_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for tid, ticket in state["tickets"].items():
        path = ticket_dir / f"{tid}.md"
        path.write_text(render_ticket(ticket), encoding="utf-8")
        written.append((tid, path))
    return written


def print_status(state: dict, drift: list[str], as_json: bool) -> None:
    if as_json:
        payload = dict(state)
        payload["drift"] = drift
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(f"RUN {state['status']}")
    print(f"LEASE {state['lease'] or '-'}")
    print(f"READY {','.join(state['ready']) or '-'}")
    print(f"OPEN_TICKET {','.join(state['open_tickets']) or '-'}")
    for sid in state["slice_order"]:
        row = state["slices"][sid]
        print(f"SLICE {sid} {row['status']} attempts={row['attempts']}")
    for tid, ticket in state["tickets"].items():
        print(f"TICKET {tid} {ticket['status']} choice={ticket.get('choice', '-')}")
    for item in state["decisions"]:
        print(f"DECISION {item['summary']}")
    if drift:
        for line in drift:
            print(f"DRIFT {line}")
    else:
        print("DRIFT -")


def cmd_status(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).resolve()
    events = load_events(run_dir)
    state = derive_state(run_dir, events)
    drift = reconcile_git(state, run_dir)
    print_status(state, drift, args.json)
    return 1 if drift else 0


def cmd_next(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).resolve()
    events = load_events(run_dir)
    state = derive_state(run_dir, events)
    limit = int(state.get("policy", {}).get("parallel_limit", 2) or 2)
    window = [] if state["status"] != "running" else state["ready"][:limit]
    if args.json:
        print(
            json.dumps(
                {
                    "status": state["status"],
                    "ready": state["ready"],
                    "window": window,
                    "open_tickets": state["open_tickets"],
                    "parallel_limit": limit,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"STATUS {state['status']}")
        print(f"READY {','.join(state['ready']) or '-'}")
        print(f"WINDOW {','.join(window) or '-'}")
        print(f"OPEN_TICKET {','.join(state['open_tickets']) or '-'}")
    return 0


def cmd_append(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).resolve()
    ledger_path = run_dir / "events.jsonl"
    raw = args.data
    try:
        if raw == "-":
            raw = sys.stdin.read()
        elif raw.startswith("@"):
            raw = Path(raw[1:]).read_text(encoding="utf-8")
        fields = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: --data 不是合法 JSON 或文件不可读：{exc}", file=sys.stderr)
        return 2
    if not isinstance(fields, dict):
        print("error: --data 必须是 JSON 对象", file=sys.stderr)
        return 2
    created_ledger = False
    if not ledger_path.exists():
        if args.event_type != "run.created":
            print(
                f"error: 账本不存在：{ledger_path}（首条事件必须是 run.created）",
                file=sys.stderr,
            )
            return 2
        run_dir.mkdir(parents=True, exist_ok=True)
        ledger_path.touch()
        created_ledger = True
    events = load_events(run_dir)
    lease = current_lease(events)
    if lease and args.actor != lease:
        print(
            f"拒绝接管：写者租约属于 {lease}（actor={args.actor}），第二个驱动者默认不接管",
            file=sys.stderr,
        )
        return 3
    try:
        event = append_event(run_dir, run_dir.name, args.actor, args.event_type, **fields)
    except ValueError:
        if created_ledger and ledger_path.exists() and ledger_path.stat().st_size == 0:
            ledger_path.unlink()
        raise
    print(f"EVENT {event['seq']} {event['type']}")
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir).resolve()
    events = load_events(run_dir)
    state = derive_state(run_dir, events)
    lease = state["lease"]
    if lease and args.actor != lease:
        print(
            f"拒绝接管：写者租约属于 {lease}（actor={args.actor}），第二个驱动者默认不接管",
            file=sys.stderr,
        )
        return 3

    drift = reconcile_git(state, run_dir)
    if drift:
        write_state(run_dir, state, drift)
        print_status(state, drift, args.json)
        print("恢复停下：先修复以上 DRIFT 再 resume", file=sys.stderr)
        return 1

    appended: list[str] = []
    if not any(e["type"] == "lease.acquired" for e in events):
        append_event(run_dir, run_dir.name, args.actor, "lease.acquired")
        appended.append("lease.acquired")

    cli_answers: dict[str, str] = {}
    for item in args.answer or []:
        if "=" not in item:
            print(f"用法错误：--answer 需要 <id>=<choice>，收到 {item!r}", file=sys.stderr)
            return 2
        tid, choice = item.split("=", 1)
        cli_answers[tid.strip()] = choice.strip()

    for tid, ticket in list(state["tickets"].items()):
        if ticket["status"] != "open":
            continue
        ticket_path = run_dir / "tickets" / f"{tid}.md"
        choice = cli_answers.get(tid) or parse_ticket_answer(ticket_path)
        if choice:
            append_event(
                run_dir,
                run_dir.name,
                args.actor,
                "ticket.answered",
                ticket_id=tid,
                choice=choice,
                answered_by=args.actor,
            )
            appended.append(f"ticket.answered:{tid}={choice}")

    events = load_events(run_dir)
    state = derive_state(run_dir, events)
    drift = reconcile_git(state, run_dir)
    write_state(run_dir, state, drift)
    written = write_tickets(run_dir, state)

    if args.json:
        print_status(state, drift, True)
    else:
        for item in appended:
            print(f"EVENT {item}")
        for tid, path in written:
            print(f"TICKET_FILE {tid} {path}")
        print_status(state, drift, False)
    return 1 if drift else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="自主长跑运行账本最小入口")
    sub = parser.add_subparsers(dest="command", required=True)

    status = sub.add_parser("status")
    status.add_argument("--run-dir", required=True)
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    nxt = sub.add_parser("next")
    nxt.add_argument("--run-dir", required=True)
    nxt.add_argument("--json", action="store_true")
    nxt.set_defaults(func=cmd_next)

    append = sub.add_parser("append")
    append.add_argument("--run-dir", required=True)
    append.add_argument("--actor", required=True)
    append.add_argument("--type", dest="event_type", required=True)
    append.add_argument(
        "--data",
        default="{}",
        help="事件字段 JSON 对象；'-' 从 stdin 读，'@PATH' 从文件读",
    )
    append.set_defaults(func=cmd_append)

    resume = sub.add_parser("resume")
    resume.add_argument("--run-dir", required=True)
    resume.add_argument("--actor", required=True)
    resume.add_argument("--answer", action="append", default=[])
    resume.add_argument("--json", action="store_true")
    resume.set_defaults(func=cmd_resume)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
