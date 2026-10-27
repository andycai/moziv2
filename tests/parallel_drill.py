"""并行切片的一次行为试跑：用四条 git 命令跑通建树、隔离、集成与清理。

这是把一次性验证固化成可复跑命令的装置，不是测试用例（`unittest discover` 只收
`test*.py`）。它跑在 `tempfile` 下的临时仓库里，不碰本仓库。

```bash
python3 tests/parallel_drill.py                  # 默认两个切片并行准备 + 一个失败现场
python3 tests/parallel_drill.py --keep           # 保留临时目录，便于人工核对现场
python3 tests/parallel_drill.py --json           # 只输出汇总 JSON
```

覆盖：容器忽略先于创建（少了它 `git add -A` 会把切片收成 gitlink）→ 两片并行准备 →
串行 `merge --no-ff` → 集成后复验 → 两片改同一文件的冲突与定界修复 → 脏目录被 git 拒绝清理
→ 被忽略文件先归档再清理 → 收尾对账（只剩主工作树，未合入分支保留）。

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

GIT_ENV = {
    "GIT_AUTHOR_NAME": "mozi-drill",
    "GIT_AUTHOR_EMAIL": "drill@example.com",
    "GIT_COMMITTER_NAME": "mozi-drill",
    "GIT_COMMITTER_EMAIL": "drill@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}
ENV = {**os.environ, **GIT_ENV}


def git(cwd: Path, *args: str) -> str:
    code, out, err = git_code(cwd, *args)
    if code != 0:
        raise SystemExit(f"git {' '.join(args)} 失败：{err or out}")
    return out


def git_code(cwd: Path, *args: str) -> tuple[int, str, str]:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False, env=ENV)
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def create_slice(repo: Path, slice_id: str, base: str) -> Path:
    """配方第 1–2 条：先让容器被忽略，再建切片。"""
    container = repo / ".worktrees"
    container.mkdir(parents=True, exist_ok=True)
    ignore = container / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    path = container / slice_id
    git(repo, "worktree", "add", "-q", "-b", f"mozi-{slice_id}", str(path), base)
    return path


def ignored_files(path: Path) -> list[str]:
    """配方第 4 条：remove 会连这些文件一起删，且不提示。"""
    code, out, _ = git_code(path, "status", "--porcelain", "--ignored")
    return [line[3:] for line in out.splitlines() if line.startswith("!! ")] if code == 0 else []


def remove_slice(repo: Path, path: Path, branch: str, *, archived: bool = False) -> bool:
    """配方第 4 条：脏目录交给 git 拒绝；被忽略文件先归档；分支只删已合入的。

    `archived=True` 表示人已把被忽略文件拷出切片——`remove` 随后会把它们一起删掉。
    """
    if ignored_files(path) and not archived:
        return False
    code, _, _ = git_code(repo, "worktree", "remove", str(path))
    if code != 0:
        return False
    git_code(repo, "branch", "-d", branch)
    return True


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
        (repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "base")
        base = git(repo, "rev-parse", "HEAD")
        say(f"仓库: {repo}")
        say(f"基线: {base}")

        # 两个互不等待的切片：写不同的文件、吃同一个已验收基线
        slices: dict[str, Path] = {}
        for slice_id, text in (("a", "from-a\n"), ("b", "from-b\n")):
            started = time.perf_counter()
            path = create_slice(repo, slice_id, base)
            timings["create"].append(time.perf_counter() - started)
            slices[slice_id] = path
            (path / f"{slice_id}.txt").write_text(text, encoding="utf-8")
            git(path, "add", f"{slice_id}.txt")
            git(path, "commit", "-qm", f"slice {slice_id}")
            say(f"创建 {slice_id}: {path} 分支 mozi-{slice_id}")
            note(events, "create", slice=slice_id, path=str(path), branch=f"mozi-{slice_id}")

        # 容器忽略先于创建：主树必须仍然干净，且切片没有被收成 gitlink
        status = git(repo, "status", "--porcelain", "-uall")
        git(repo, "add", "-A")
        staged = git(repo, "status", "--porcelain", "-uall")
        say(f"容器忽略: 主树 status={status!r} add -A 之后={staged!r}")
        note(events, "ignore", clean=status == "", no_gitlink=staged == "")
        assert status == "", f"容器没被忽略，主树变脏：{status!r}"
        assert staged == "", f"git add -A 把切片收了进去：{staged!r}"

        # 集成：父级串行 merge --no-ff，报告的 SHA 在目标分支上保持可见
        integrated: dict[str, str] = {}
        for slice_id in ("a", "b"):
            started = time.perf_counter()
            branch = f"mozi-{slice_id}"
            result = subprocess.run(
                ["git", "merge", "--no-ff", "-m", f"merge {branch}", branch],
                cwd=repo, capture_output=True, text=True, check=False, env=ENV,
            )
            timings["integrate"].append(time.perf_counter() - started)
            assert result.returncode == 0, result.stderr
            head = git(repo, "rev-parse", "HEAD")
            visible = git_code(repo, "merge-base", "--is-ancestor", branch, "HEAD")[0] == 0
            integrated[slice_id] = head
            say(f"集成 {slice_id}: -> {head[:7]} 分支可见={visible}")
            note(events, "integrate", slice=slice_id, head=head, branch_visible=visible)

        merged = {name: (repo / f"{name}.txt").read_text(encoding="utf-8") for name in sorted(integrated)}
        say(f"集成后复验: {merged}")
        note(events, "verify", merged=merged, ok=merged == {"a": "from-a\n", "b": "from-b\n"})
        assert merged == {"a": "from-a\n", "b": "from-b\n"}, merged

        # 清理：已验收且干净 → 删 worktree 与已合入分支，主树保持干净
        for slice_id, path in slices.items():
            started = time.perf_counter()
            removed = remove_slice(repo, path, f"mozi-{slice_id}")
            timings["remove"].append(time.perf_counter() - started)
            say(f"清理 {slice_id}: removed={removed}")
            note(events, "remove", slice=slice_id, removed=removed)
            assert removed, path

        # 冲突与定界修复：两片改同一个文件，父级不盲选一边，先在切片里合入已集成结果
        collision: dict[str, Path] = {}
        for slice_id, line in (("d", "from-d\n"), ("e", "from-e\n")):
            path = create_slice(repo, slice_id, base)
            collision[slice_id] = path
            (path / "value.txt").write_text(f"base\n{line}", encoding="utf-8")
            git(path, "add", "value.txt")
            git(path, "commit", "-qm", f"slice {slice_id} touches value.txt")

        merged_d = subprocess.run(
            ["git", "merge", "--no-ff", "-m", "merge mozi-d", "mozi-d"],
            cwd=repo, capture_output=True, text=True, check=False, env=ENV,
        )
        assert merged_d.returncode == 0, merged_d.stderr
        integrated["d"] = git(repo, "rev-parse", "HEAD")

        started = time.perf_counter()
        clashed = subprocess.run(
            ["git", "merge", "--no-ff", "-m", "merge mozi-e", "mozi-e"],
            cwd=repo, capture_output=True, text=True, check=False, env=ENV,
        )
        timings["integrate"].append(time.perf_counter() - started)
        if clashed.returncode != 0:
            conflicts += 1
            git(repo, "merge", "--abort")
        say(f"集成 e: 冲突={clashed.returncode != 0}，已 abort 目标分支")
        note(events, "integrate", slice="e", conflict=clashed.returncode != 0)
        assert clashed.returncode != 0, "两片改同一文件应当冲突"

        repair = subprocess.run(
            ["git", "merge", "main", "-m", "integrate main into mozi-e"],
            cwd=collision["e"], capture_output=True, text=True, check=False, env=ENV,
        )
        assert repair.returncode != 0, repair.stdout
        (collision["e"] / "value.txt").write_text("base\nfrom-d\nfrom-e\n", encoding="utf-8")
        git(collision["e"], "add", "value.txt")
        git(collision["e"], "commit", "-qm", "resolve value.txt with both slices")
        reworked += 1
        assert remove_slice(repo, collision["d"], "mozi-d")
        merged_e = subprocess.run(
            ["git", "merge", "--no-ff", "-m", "merge mozi-e", "mozi-e"],
            cwd=repo, capture_output=True, text=True, check=False, env=ENV,
        )
        assert merged_e.returncode == 0, merged_e.stderr
        integrated["e"] = git(repo, "rev-parse", "HEAD")
        combined = (repo / "value.txt").read_text(encoding="utf-8")
        say(f"冲突修复后 value.txt={combined!r} 冲突 {conflicts} 次，返工 {reworked} 片")
        note(events, "verify", collision_resolved=True, value=combined)
        assert combined == "base\nfrom-d\nfrom-e\n", combined
        assert remove_slice(repo, collision["e"], "mozi-e")

        # 失败现场：worker 留下未跟踪文件，git 拒绝删除，父级不得强清
        blocked = create_slice(repo, "c", base)
        (blocked / "c.txt").write_text("unmerged\n", encoding="utf-8")
        git(blocked, "add", "c.txt")
        git(blocked, "commit", "-qm", "slice c never integrated")
        (blocked / "scratch.txt").write_text("unfinished\n", encoding="utf-8")
        code, _, err = git_code(repo, "worktree", "remove", str(blocked))
        say(f"脏现场清理: exit={code} 保留={blocked.is_dir()}")
        note(events, "blocked", code=code, preserved=blocked.is_dir(), stderr=err.splitlines()[-1:])
        assert code != 0 and blocked.is_dir(), "git 应当拒绝删除脏目录"
        (blocked / "scratch.txt").unlink()
        assert remove_slice(repo, blocked, "mozi-c")
        say("失败现场复核后清理: removed=True（分支未合入，保留）")

        # 被忽略文件：remove 会静默删掉它们，配方要求先归档
        risky = create_slice(repo, "f", base)
        (risky / "build.log").write_text("artifact\n", encoding="utf-8")
        refused = not remove_slice(repo, risky, "mozi-f")
        fresh = remove_slice(repo, risky, "mozi-f")  # 同一个调用再试一次：仍然拒绝
        assert not fresh, "守卫每次都要挡住未归档的删除"
        archive = tmp / "archive"
        archive.mkdir()
        shutil.copy2(risky / "build.log", archive / "build.log")
        say(f"被忽略文件: 守卫拒绝={refused} 已归档到 {archive / 'build.log'}")
        note(events, "ignored", refused=refused, archived=(archive / "build.log").is_file())
        assert refused and (archive / "build.log").is_file(), "被忽略文件必须先归档"
        assert remove_slice(repo, risky, "mozi-f", archived=True)

        # 收尾对账：worktree 全部回收；未合入的失败分支保留可见，等人决定，不自动强删
        worktrees = git(repo, "worktree", "list", "--porcelain")
        branches = git(repo, "branch", "--list", "mozi-*")
        git(repo, "worktree", "prune")
        say(f"对账: worktree 只剩主树={worktrees.count('worktree ') == 1} 未合入分支={branches!r}")
        note(events, "reconcile", worktrees=worktrees.count("worktree "), branches=branches)
        assert worktrees.count("worktree ") == 1
        assert "mozi-c" in branches, branches
        assert git(repo, "status", "--porcelain", "-uall") == "", "收尾后主工作树必须干净"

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
            "note": "是否真的派生了 subagent 由父级回复记录；脚本只跑 git 配方与集成",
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
