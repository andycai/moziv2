"""并行切片的一次行为试跑：建 worktree、记录 SHA、串行集成、安全清理。

这是把一次性验证固化成可复跑命令的装置，不是测试用例（`unittest discover` 只收
`test*.py`）。它跑在 `tempfile` 下的临时仓库里，不碰本仓库。

```bash
python3 tests/parallel_drill.py                  # 默认两个切片并行准备 + 一个失败现场
python3 tests/parallel_drill.py --keep           # 保留临时目录，便于人工核对现场
python3 tests/parallel_drill.py --json           # 只输出汇总 JSON
```

覆盖：两片并行准备 → 串行 `merge --no-ff` → 集成后复验 → 安全清理；两片改同一文件的
冲突 → 不盲选一边的定界修复 → 返工后重新集成；一个失败现场（脏目录/未跟踪文件）被拒绝清理。

脚本负责的是**进程与外设**那半边：worktree 的建立与清理、基线/结果 SHA、集成冲突次数、
耗时与状态迁移。它**不伪造派发记录**：是否真的派生了 subagent 由父级在回复里给出调用证据，
所以汇总里 `dispatch` 一律写 `parent-reported`，不写次数。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
WORKTREE = REPO / "skills/mozi/mozi-mode/scripts/worktree.py"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "mozi-drill",
    "GIT_AUTHOR_EMAIL": "drill@example.com",
    "GIT_COMMITTER_NAME": "mozi-drill",
    "GIT_COMMITTER_EMAIL": "drill@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


def git(cwd: Path, *args: str) -> str:
    env = {**os.environ, **GIT_ENV}
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False, env=env)
    if result.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 失败：{result.stderr.strip()}")
    return result.stdout.strip()


def helper(*args: str) -> tuple[int, dict[str, Any]]:
    env = {**os.environ, **GIT_ENV}
    result = subprocess.run(
        [sys.executable, str(WORKTREE), *args], capture_output=True, text=True, check=False, env=env
    )
    payload = json.loads(result.stdout) if result.stdout.strip() else {"ok": False, "stdout": ""}
    return result.returncode, payload


def note(events: list[dict[str, Any]], kind: str, **fields: Any) -> None:
    events.append({"event": kind, **fields})


def main() -> int:
    parser = argparse.ArgumentParser(description="并行切片行为试跑")
    parser.add_argument("--keep", action="store_true", help="保留临时目录")
    parser.add_argument("--json", action="store_true", help="只输出汇总 JSON")
    args = parser.parse_args()

    def say(*parts: Any) -> None:
        if not args.json:
            print(*parts)

    events: list[dict[str, Any]] = []
    timings: dict[str, list[float]] = {"create": [], "integrate": [], "remove": []}
    conflicts = 0
    reworked = 0

    tmp = Path(tempfile.mkdtemp(prefix="mozi-drill-"))
    try:
        repo = tmp / "proj"
        repo.mkdir()
        git(repo, "init", "-q")
        git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
        (repo / "value.txt").write_text("base\n", encoding="utf-8")
        git(repo, "add", "value.txt")
        git(repo, "commit", "-qm", "base")
        base = git(repo, "rev-parse", "HEAD")

        say(f"仓库: {repo}")
        say(f"基线: {base}")

        code, payload = helper("check", "--repo", str(repo))
        say(f"前置检查: exit={code} ok={payload.get('ok')}")
        note(events, "check", code=code, ok=payload.get("ok"), reasons=payload.get("problems", []))
        assert code == 0 and payload.get("ok"), payload

        # 两个互不等待的切片：写不同的文件、吃同一个已验收基线
        slices = {}
        for slice_id, text in (("a", "from-a\n"), ("b", "from-b\n")):
            started = time.perf_counter()
            code, payload = helper("create", "--repo", str(repo), "--slice", slice_id, "--base", base)
            elapsed = time.perf_counter() - started
            timings["create"].append(elapsed)
            say(f"创建 {slice_id}: exit={code} path={payload.get('path')} branch={payload.get('branch')}")
            note(
                events,
                "create",
                slice=slice_id,
                code=code,
                path=payload.get("path"),
                branch=payload.get("branch"),
                base=payload.get("base"),
                seconds=round(elapsed, 3),
            )
            assert code == 0, payload
            slices[slice_id] = Path(payload["path"])
            (slices[slice_id] / f"{slice_id}.txt").write_text(text, encoding="utf-8")
            git(slices[slice_id], "add", f"{slice_id}.txt")
            git(slices[slice_id], "commit", "-qm", f"slice {slice_id}")
            code, status = helper(
                "status", "--repo", str(repo), "--path", str(slices[slice_id]), "--base", base
            )
            note(
                events,
                "status",
                slice=slice_id,
                code=code,
                head=status.get("head"),
                commits=status.get("commits"),
                dirty=status.get("dirty"),
            )
            say(f"状态 {slice_id}: commits={status.get('commits')} dirty={status.get('dirty')}")

        # 集成：父 agent 串行 merge --no-ff，报告的 SHA 在目标分支上保持可见
        results: dict[str, str] = {}
        integrated: dict[str, str] = {}
        for slice_id in ("a", "b"):
            started = time.perf_counter()
            branch = f"mozi-{slice_id}"
            before = git(repo, "rev-parse", "HEAD")
            result = subprocess.run(
                ["git", "merge", "--no-ff", "-m", f"merge {branch}", branch],
                cwd=repo,
                capture_output=True,
                text=True,
                env={**os.environ, **GIT_ENV},
                check=False,
            )
            elapsed = time.perf_counter() - started
            timings["integrate"].append(elapsed)
            if result.returncode != 0:
                conflicts += 1
                git(repo, "merge", "--abort")
                note(events, "integrate", slice=slice_id, conflict=True, seconds=round(elapsed, 3))
                say(f"集成 {slice_id}: 冲突，已 abort（目标分支保持 {before[:7]}）")
                continue
            head = git(repo, "rev-parse", "HEAD")
            visible = subprocess.run(
                ["git", "merge-base", "--is-ancestor", branch, "HEAD"],
                cwd=repo,
                capture_output=True,
                text=True,
                env={**os.environ, **GIT_ENV},
                check=False,
            )
            results[slice_id] = head
            integrated[slice_id] = head
            note(
                events,
                "integrate",
                slice=slice_id,
                conflict=False,
                head=head,
                branch_visible=visible.returncode == 0,
                seconds=round(elapsed, 3),
            )
            say(f"集成 {slice_id}: {before[:7]} -> {head[:7]} 分支可见={visible.returncode == 0}")

        merged = {name: (repo / f"{name}.txt").read_text(encoding="utf-8") for name in sorted(results)}
        say(f"集成后复验: {merged}")
        note(events, "verify", merged=merged, ok=merged == {"a": "from-a\n", "b": "from-b\n"})
        assert merged == {"a": "from-a\n", "b": "from-b\n"}, merged

        # 收尾审计：先列出所有切片，确认干净且已合入，再逐片清理
        code, audit = helper("audit", "--repo", str(repo), "--base", base)
        cleanup = {Path(path).resolve() for path in audit.get("cleanup", [])}
        say(f"收尾审计: exit={code} removable={len(cleanup)}")
        note(events, "audit", code=code, removable=len(cleanup))
        assert code == 0, audit
        assert {path.resolve() for path in slices.values()} <= cleanup, audit

        # 清理：已验收且干净 → 安全删除 worktree 与已合入分支
        for slice_id, path in slices.items():
            started = time.perf_counter()
            code, payload = helper(
                "remove", "--repo", str(repo), "--path", str(path), "--verified", "--delete-branch"
            )
            elapsed = time.perf_counter() - started
            timings["remove"].append(elapsed)
            say(f"清理 {slice_id}: exit={code} branch_deleted={payload.get('branch_deleted')}")
            note(
                events,
                "remove",
                slice=slice_id,
                code=code,
                branch_deleted=payload.get("branch_deleted"),
                seconds=round(elapsed, 3),
            )
            assert code == 0, payload

        # 冲突与定界修复：两片改同一个文件，父级不盲选一边，先在切片里合入已集成结果
        collision: dict[str, Path] = {}
        for slice_id, line in (("d", "from-d\n"), ("e", "from-e\n")):
            code, payload = helper("create", "--repo", str(repo), "--slice", slice_id, "--base", base)
            assert code == 0, payload
            collision[slice_id] = Path(payload["path"])
            (collision[slice_id] / "value.txt").write_text(f"base\n{line}", encoding="utf-8")
            git(collision[slice_id], "add", "value.txt")
            git(collision[slice_id], "commit", "-qm", f"slice {slice_id} touches value.txt")

        merged_d = subprocess.run(
            ["git", "merge", "--no-ff", "-m", "merge mozi-d", "mozi-d"],
            cwd=repo, capture_output=True, text=True, env={**os.environ, **GIT_ENV}, check=False,
        )
        note(events, "integrate", slice="d", conflict=merged_d.returncode != 0)
        assert merged_d.returncode == 0, merged_d.stderr
        integrated["d"] = git(repo, "rev-parse", "HEAD")

        started = time.perf_counter()
        clashed = subprocess.run(
            ["git", "merge", "--no-ff", "-m", "merge mozi-e", "mozi-e"],
            cwd=repo, capture_output=True, text=True, env={**os.environ, **GIT_ENV}, check=False,
        )
        elapsed = time.perf_counter() - started
        timings["integrate"].append(elapsed)
        if clashed.returncode != 0:
            conflicts += 1
            git(repo, "merge", "--abort")
        say(f"集成 e: 冲突={clashed.returncode != 0}，已 abort 目标分支")
        note(events, "integrate", slice="e", conflict=clashed.returncode != 0, seconds=round(elapsed, 3))
        assert clashed.returncode != 0, "两片改同一文件应当冲突"

        # 定界修复：在 e 的 worktree 里合入目标分支并只解决这一个文件（不盲选一边）
        repair = subprocess.run(
            ["git", "merge", "main", "-m", "integrate main into mozi-e"],
            cwd=collision["e"], capture_output=True, text=True, env={**os.environ, **GIT_ENV}, check=False,
        )
        assert repair.returncode != 0, repair.stdout
        (collision["e"] / "value.txt").write_text("base\nfrom-d\nfrom-e\n", encoding="utf-8")
        git(collision["e"], "add", "value.txt")
        git(collision["e"], "commit", "-qm", "resolve value.txt with both slices")
        reworked += 1
        code, payload = helper(
            "remove", "--repo", str(repo), "--path", str(collision["d"]), "--verified", "--delete-branch"
        )
        assert code == 0, payload
        merged_e = subprocess.run(
            ["git", "merge", "--no-ff", "-m", "merge mozi-e", "mozi-e"],
            cwd=repo, capture_output=True, text=True, env={**os.environ, **GIT_ENV}, check=False,
        )
        note(events, "integrate", slice="e", conflict=False, reworked=True)
        assert merged_e.returncode == 0, merged_e.stderr
        integrated["e"] = git(repo, "rev-parse", "HEAD")
        combined = (repo / "value.txt").read_text(encoding="utf-8")
        say(f"冲突修复后 value.txt={combined!r} 冲突 {conflicts} 次，返工 {reworked} 片")
        note(events, "verify", collision_resolved=True, value=combined)
        assert combined == "base\nfrom-d\nfrom-e\n", combined
        code, payload = helper(
            "remove", "--repo", str(repo), "--path", str(collision["e"]), "--verified", "--delete-branch"
        )
        assert code == 0, payload

        # 失败现场：worker 留下未跟踪文件，父级不得强清；再验收后按正常路径清理
        code, payload = helper("create", "--repo", str(repo), "--slice", "c", "--base", base)
        blocked = Path(payload["path"])
        (blocked / "scratch.txt").write_text("unfinished\n", encoding="utf-8")
        code_refuse, refused = helper("remove", "--repo", str(repo), "--path", str(blocked), "--verified")
        say(f"失败现场清理: exit={code_refuse} reason={refused.get('reason')} 保留={blocked.is_dir()}")
        note(
            events,
            "blocked",
            code=code_refuse,
            reason=refused.get("reason"),
            preserved=blocked.is_dir(),
        )
        assert code_refuse == 1 and refused.get("reason") == "dirty-worktree" and blocked.is_dir()
        (blocked / "scratch.txt").unlink()
        code, payload = helper("remove", "--repo", str(repo), "--path", str(blocked), "--verified")
        say(f"失败现场复核后清理: exit={code}")
        note(events, "remove", slice="c", code=code, reason=None)
        assert code == 0, payload

        # 收尾对账：worktree 全部回收；未合入的失败分支保留可见，等人决定，不自动强删
        worktrees = git(repo, "worktree", "list", "--porcelain")
        branches = git(repo, "branch", "--list", "mozi-*")
        say(f"对账: worktree 只剩主树={worktrees.count('worktree ') == 1} 未合入分支={branches!r}")
        note(events, "reconcile", worktrees=worktrees.count("worktree "), branches=branches)
        assert worktrees.count("worktree ") == 1
        assert "mozi-c" in branches, branches

        total = sum(sum(values) for values in timings.values())
        summary = {
            "ok": True,
            "repo": str(repo),
            "base": base,
            "slices": sorted(integrated),
            "result_shas": integrated,
            "create_seconds": round(sum(timings["create"]), 3),
            "integrate_seconds": round(sum(timings["integrate"]), 3),
            "remove_seconds": round(sum(timings["remove"]), 3),
            "total_seconds": round(total, 3),
            "integration_conflicts": conflicts,
            "reworked_slices": reworked,
            "state_changes": [event["event"] for event in events],
            "unmerged_branches": branches.replace("* ", "").split(),
            "leftover_note": "失败现场的分支保留可见：安全清理拒绝强删未合入分支，由父级对账后处置",
            "dispatch": "parent-reported",
            "exit_criteria_touched": False,
            "note": "是否真的派生了 subagent 由父级回复记录；脚本只跑 worktree 与集成",
        }
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print("\n汇总")
            print(f"  切片: {', '.join(summary['slices'])}  基线 {base[:7]}  结果 {', '.join(v[:7] for v in integrated.values())}")
            print(f"  耗时: 建 {summary['create_seconds']}s 集成 {summary['integrate_seconds']}s 清 {summary['remove_seconds']}s 合计 {summary['total_seconds']}s")
            print(f"  集成冲突 {conflicts} 次，返工 {reworked} 片")
            print(f"  派发次数: 父级回复记录（{summary['dispatch']}），本脚本不伪造")
        return 0
    finally:
        if args.keep:
            print(f"保留临时目录: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
