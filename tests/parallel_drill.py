"""并行切片的一次行为试跑：直接执行 PARALLEL.md 里那段配方。

这是把一次性验证固化成可复跑命令的装置，不是测试用例（`unittest discover` 只收
`test*.py`）。它跑在 `tempfile` 下的临时仓库里，不碰本仓库。

```bash
python3 tests/parallel_drill.py                  # 全流程 + 四个失败现场
python3 tests/parallel_drill.py --keep           # 保留临时目录，便于人工核对现场
python3 tests/parallel_drill.py --json           # 只输出汇总 JSON
```

关键点：创建与删除**不是**脚本自己写死的命令，而是从
`skills/mozi/mozi-mode/PARALLEL.md` 的 worktree 生命周期一节把 bash 段落抽出来执行
（替换 `<id>` 与 `<基线SHA>`）。文档与这段命令一旦分叉，这里就红——它验的正是读者会
照抄的那几行。

覆盖：容器忽略先于创建（否则 `git add -A` 收成 gitlink）→ 两片并行 → 串行
`merge --no-ff` → 集成后复验 → 冲突定界修复 → 脏目录被 git 拒绝 → 被忽略文件先归档
→ 既有忽略文件不被覆写 → 符号链接容器被拒 → `add` 失败后的分支回收 → 收尾对账。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
RECIPE_DOC = REPO / "skills/mozi/mozi-mode/PARALLEL.md"
SECTION = "## worktree 生命周期"
REMOVE_PREFIX = "git worktree remove"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "mozi-drill",
    "GIT_AUTHOR_EMAIL": "drill@example.com",
    "GIT_COMMITTER_NAME": "mozi-drill",
    "GIT_COMMITTER_EMAIL": "drill@example.com",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}
ENV = {**os.environ, **GIT_ENV}


def recipe_lines() -> tuple[list[str], list[str]]:
    """从文档抽出创建段与删除段；抽不到就红——文档与装置分叉比没有装置更坏。"""
    text = RECIPE_DOC.read_text(encoding="utf-8")
    start = text.index(SECTION)
    section = text[start:]
    block = re.search(r"```bash\n(.*?)```", section, re.S)
    if not block:
        raise SystemExit(f"{RECIPE_DOC} 的「{SECTION[3:]}」里没有 bash 配方")
    lines = [line for line in block.group(1).splitlines() if line.strip()]
    create = [line for line in lines if not line.lstrip().startswith(REMOVE_PREFIX)]
    remove = [line for line in lines if line.lstrip().startswith(REMOVE_PREFIX)]
    if len(remove) != 1:
        raise SystemExit(f"配方里的删除段必须恰好一行，实际 {len(remove)} 行")
    return create, remove


def run(script: list[str], cwd: Path, slice_id: str, base: str) -> tuple[int, str, str]:
    """按文档原样执行：只替换占位符，不加任何脚本自己的判断。"""
    text = "\n".join(script)
    for key, value in (("<id>", slice_id), ("<基线SHA>", base), ("<基线>", base)):
        text = text.replace(key, value)
    result = subprocess.run(
        ["bash", "-c", "set -e\n" + text], cwd=cwd, capture_output=True, text=True, check=False, env=ENV
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def git(cwd: Path, *args: str) -> str:
    code, out, err = git_code(cwd, *args)
    if code != 0:
        raise SystemExit(f"git {' '.join(args)} 失败：{err or out}")
    return out


def git_code(cwd: Path, *args: str, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    result = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=False, env=env or ENV
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def ignored(cwd: Path, *flags: str) -> str:
    code, out, _ = git_code(cwd, "status", "--porcelain", "--ignored", *flags)
    return out if code == 0 else ""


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

    create_script, remove_script = recipe_lines()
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
        say(f"配方: {RECIPE_DOC.relative_to(REPO)} 的 {SECTION[3:]}（{len(create_script) + 1} 行）")

        container = repo / ".worktrees"

        # 2. 两个互不等待的切片，用文档里的创建段
        slices: dict[str, Path] = {}
        for slice_id, text in (("a", "from-a\n"), ("b", "from-b\n")):
            started = time.perf_counter()
            code, out, err = run(create_script, repo, slice_id, base)
            timings["create"].append(time.perf_counter() - started)
            assert code == 0, err or out
            slices[slice_id] = container / slice_id
            (slices[slice_id] / f"{slice_id}.txt").write_text(text, encoding="utf-8")
            git(slices[slice_id], "add", f"{slice_id}.txt")
            git(slices[slice_id], "commit", "-qm", f"slice {slice_id}")
            say(f"创建 {slice_id}: {slices[slice_id]} 分支 mozi-{slice_id}")
            note(events, "create", slice=slice_id, path=str(slices[slice_id]))

        # 守卫一：配方自己写下 `*`，主树因此保持干净
        preserved = (container / ".gitignore").read_text(encoding="utf-8").strip() == "*"
        status = git(repo, "status", "--porcelain", "-uall")
        git(repo, "add", "-A")
        staged = git(repo, "status", "--porcelain", "-uall")
        say(f"守卫一: 忽略文件保留={preserved} 主树 status={status!r} add -A 之后={staged!r}")
        note(events, "ignore", preserved=preserved, clean=status == "", no_gitlink=staged == "")
        assert preserved, "配方没有写下容器忽略文件"
        assert status == "", f"容器没被忽略，主树变脏：{status!r}"
        assert staged == "", f"git add -A 把切片收了进去：{staged!r}"

        # 3. 串行集成（父级动作，不在配方里）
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
        assert merged == {"a": "from-a\n", "b": "from-b\n"}, merged
        say(f"集成后复验: {merged}")
        note(events, "verify", merged=merged, ok=True)

        # 4. 用文档里的删除段清理，主树保持干净
        for slice_id, path in slices.items():
            started = time.perf_counter()
            code, out, err = run(remove_script, repo, slice_id, base)
            timings["remove"].append(time.perf_counter() - started)
            say(f"清理 {slice_id}: exit={code} 目录还在={path.exists()}")
            note(events, "remove", slice=slice_id, code=code, gone=not path.exists())
            assert code == 0, err or out
            assert not path.exists()
        branches = git(repo, "branch", "--list", "mozi-*")
        assert branches == "", f"已合入分支应当被删掉：{branches!r}"
        # 5. 失败现场：脏目录交给 git 拒绝（配方里没有 --force）
        blocked = container / "c"
        code, _, err = run(create_script, repo, "c", base)
        assert code == 0, err
        (blocked / "c.txt").write_text("unmerged\n", encoding="utf-8")
        git(blocked, "add", "c.txt")
        git(blocked, "commit", "-qm", "slice c never integrated")
        (blocked / "scratch.txt").write_text("unfinished\n", encoding="utf-8")
        code, _, err = run(remove_script, repo, "c", base)
        say(f"脏现场: 删除 exit={code} 目录保留={blocked.is_dir()}")
        note(events, "blocked", code=code, preserved=blocked.is_dir())
        assert code != 0 and blocked.is_dir(), "git 应当拒绝删除脏目录"
        (blocked / "scratch.txt").unlink()
        code, _, err = run(remove_script, repo, "c", base)
        say(f"未合入分支: 删除 exit={code} 分支保留={git(repo, 'branch', '--list', 'mozi-c')!r}")
        assert code != 0, "未合入分支应让 branch -d 失败"

        # 6. 守卫二：被忽略文件先归档，且 -uall 不能省
        risky = container / "f"
        code, _, err = run(create_script, repo, "f", base)
        assert code == 0, err
        (risky / "build.log").write_text("artifact\n", encoding="utf-8")
        seen = ignored(risky, "-uall")
        no_untracked = {
            **ENV,
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "status.showUntrackedFiles",
            "GIT_CONFIG_VALUE_0": "no",
        }
        code_blind, out_blind, _ = git_code(risky, "status", "--porcelain", "--ignored", env=no_untracked)
        blind = out_blind if code_blind == 0 else ""
        say(f"守卫二: 带 -uall 看到={seen!r} 不带 -uall 看到={blind!r}")
        note(events, "ignored-guard", with_uall=bool(seen), without_uall=bool(blind))
        assert seen, "守卫二看不到被忽略文件"
        assert not blind, "-uall 在这台机器上不必要，换一种构造再断言"

        archive = tmp / "archive"
        archive.mkdir()
        shutil.copy2(risky / "build.log", archive / "build.log")
        code, _, err = run(remove_script, repo, "f", base)
        say(f"守卫二: 归档后删除 exit={code} 归档在={(archive / 'build.log').is_file()}")
        note(events, "ignored", archived=True, code=code)
        assert code == 0, err
        assert (archive / "build.log").read_text(encoding="utf-8") == "artifact\n"

        # 7. 冲突与定界修复：两片改同一个文件，父级不盲选一边
        collision: dict[str, Path] = {}
        for slice_id, line in (("d", "from-d\n"), ("e", "from-e\n")):
            code, _, err = run(create_script, repo, slice_id, base)
            assert code == 0, err
            collision[slice_id] = container / slice_id
            (collision[slice_id] / "value.txt").write_text(f"base\n{line}", encoding="utf-8")
            git(collision[slice_id], "add", "value.txt")
            git(collision[slice_id], "commit", "-qm", f"slice {slice_id} touches value.txt")

        merged_d = subprocess.run(
            ["git", "merge", "--no-ff", "-m", "merge mozi-d", "mozi-d"],
            cwd=repo, capture_output=True, text=True, check=False, env=ENV,
        )
        assert merged_d.returncode == 0, merged_d.stderr
        clashed = subprocess.run(
            ["git", "merge", "--no-ff", "-m", "merge mozi-e", "mozi-e"],
            cwd=repo, capture_output=True, text=True, check=False, env=ENV,
        )
        if clashed.returncode != 0:
            conflicts += 1
            git(repo, "merge", "--abort")
        note(events, "integrate", slice="e", conflict=clashed.returncode != 0)
        assert clashed.returncode != 0, "两片改同一文件应当冲突"
        say("集成 e: 冲突，已 abort 目标分支")

        repair = subprocess.run(
            ["git", "merge", "main", "-m", "integrate main into mozi-e"],
            cwd=collision["e"], capture_output=True, text=True, check=False, env=ENV,
        )
        assert repair.returncode != 0, repair.stdout
        (collision["e"] / "value.txt").write_text("base\nfrom-d\nfrom-e\n", encoding="utf-8")
        git(collision["e"], "add", "value.txt")
        git(collision["e"], "commit", "-qm", "resolve value.txt with both slices")
        reworked += 1
        assert run(remove_script, repo, "d", base)[0] == 0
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
        assert run(remove_script, repo, "e", base)[0] == 0

        # 8. 失败恢复：目标路径已被占，add 失败后那条 || 收尾要清掉孤儿分支
        stuck = container / "g"
        stuck.mkdir()
        (stuck / "keep.txt").write_text("occupied\n", encoding="utf-8")
        code, _, err = run(create_script, repo, "g", base)
        orphan = git_code(repo, "branch", "--list", "mozi-g")[1]
        say(f"add 失败恢复: exit={code} 孤儿分支={orphan!r}")
        note(events, "rollback", code=code, orphan=orphan)
        assert code != 0, "路径已存在时 add 必须失败"
        assert orphan == "", "add 失败后收尾没清掉它刚建的分支"
        shutil.rmtree(stuck)

        # 9. 既有忽略文件不被覆写：它不管这个切片时，status 必须如实报出来（配方不改它）
        own = tmp / "own-ignore"
        own.mkdir()
        git(own, "init", "-q")
        git(own, "symbolic-ref", "HEAD", "refs/heads/main")
        (own / "f.txt").write_text("x\n", encoding="utf-8")
        git(own, "add", "-A")
        git(own, "commit", "-qm", "base")
        (own / ".worktrees").mkdir()
        custom = "!keep/\n# mine\n"
        (own / ".worktrees" / ".gitignore").write_text(custom, encoding="utf-8")
        code, _, err = run(create_script, own, "i", git(own, "rev-parse", "HEAD"))
        assert code == 0, err
        kept = (own / ".worktrees" / ".gitignore").read_text(encoding="utf-8") == custom
        visible = git(own, "status", "--porcelain", "-uall") != ""
        say(f"守卫一（既有忽略文件）: 保留={kept} status 如实报出未忽略={visible}")
        note(events, "own-ignore", preserved=kept, status_speaks=visible)
        assert kept, "配方覆写了容器里已有的忽略文件"
        assert visible, "忽略文件没管住切片时 status 必须报出来，否则 gitlink 会静默进库"

        # 10. 符号链接容器：第一条就得拒绝，而不是把切片建到仓库外
        outside = tmp / "outside"
        outside.mkdir()
        (outside / "real").mkdir()
        linked = tmp / "linked"
        linked.mkdir()
        git(linked, "init", "-q")
        git(linked, "symbolic-ref", "HEAD", "refs/heads/main")
        (linked / "f.txt").write_text("x\n", encoding="utf-8")
        git(linked, "add", "-A")
        git(linked, "commit", "-qm", "base")
        (linked / ".worktrees").symlink_to(outside / "real", target_is_directory=True)
        code, _, err = run(create_script, linked, "h", git(linked, "rev-parse", "HEAD"))
        untouched = not list((outside / "real").iterdir())
        say(f"符号链接容器: exit={code} 仓库外没被写入={untouched}")
        note(events, "symlink", code=code, untouched=untouched)
        assert code != 0, "符号链接容器必须被拒绝"
        assert untouched, "切片被建到了仓库外"

        # 10. 收尾对账：只剩主工作树；未合入的失败分支保留可见
        worktrees = git(repo, "worktree", "list", "--porcelain")
        branches = git(repo, "branch", "--list", "mozi-*").replace("* ", "").split()
        git(repo, "worktree", "prune")
        say(f"对账: worktree 只剩主树={worktrees.count('worktree ') == 1} 保留分支={branches}")
        note(events, "reconcile", worktrees=worktrees.count("worktree "), branches=branches)
        assert worktrees.count("worktree ") == 1
        assert "mozi-c" in branches, branches
        assert git(repo, "status", "--porcelain", "-uall") == "", "收尾后主工作树必须干净"

        total = sum(sum(values) for values in timings.values())
        summary = {
            "ok": True,
            "repo": str(repo),
            "base": base,
            "recipe": str(RECIPE_DOC.relative_to(REPO)),
            "slices": sorted(integrated),
            "result_shas": integrated,
            "create_seconds": round(sum(timings["create"]), 3),
            "integrate_seconds": round(sum(timings["integrate"]), 3),
            "remove_seconds": round(sum(timings["remove"]), 3),
            "total_seconds": round(total, 3),
            "integration_conflicts": conflicts,
            "reworked_slices": reworked,
            "state_changes": [event["event"] for event in events],
            "unmerged_branches": branches,
            "leftover_note": "失败现场的分支保留可见：安全清理拒绝强删未合入分支，由父级对账后处置",
            "dispatch": "parent-reported",
            "note": "脚本执行的是 PARALLEL.md 里那段配方；是否真的派生了 subagent 由父级回复记录",
        }
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print("\n汇总")
            print(f"  切片: {', '.join(summary['slices'])}  基线 {base[:7]}")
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
