#!/usr/bin/env python3
"""并行切片的 Git 隔离辅助命令：前置检查、创建、审计、状态、安全清理。

契约（verb、参数、退出码、JSON 字段、拒绝原因闭集）写在 Agent Note
`parallel-slice-dispatch` 的「辅助命令契约」一节；本文件只填实现，不改契约。

命令不派生 agent，也不写任何报告文件：它只回答「能不能并行」「worktree 在哪」
「这片干净且已合入吗」。stdout 恒为一个 JSON 对象，退出码 0 就绪/成功、1 拒绝、2 用法错误。

锚点是**主工作树**，不是「任意工作树根」：从链接 worktree 也能 `rev-parse --show-toplevel`，
若以它为基准，脏主目录检查、`<仓库>.worktrees` 命名与清理判定都会各自长出一套。

默认落点是树内容器 `<仓库>/.worktrees/<切片ID>`：容器缺就建，仓库没忽略它时由容器自己
忽略自己（写 `<仓库>/.worktrees/.gitignore`），不动仓库那份入库的 `.gitignore`。
树外同级 `<仓库名>.worktrees/<切片ID>` 仍可用 `--location outside` 选择。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

SLICE_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")
BRANCH_PREFIX = "mozi-"
WORKTREE_DIR = ".worktrees"
CONTAINER_IGNORE = "# 由 worktree.py 建：切片 worktree 不随仓库入库\n*\n"


class Refused(Exception):
    """前置或安全条件不满足：退出码 1，带闭集里的原因代码。"""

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


def git_ok(repo: Path, *args: str) -> tuple[bool, str]:
    ok, out, _ = git_try(repo, *args)
    return ok, out


def repo_root(path: Path) -> Path:
    """任意工作树的根：用 Git 判断，不只看 `.git` 目录是否存在。"""
    if not path.exists():
        raise Refused("not-a-git-repository", f"{path} 不存在")
    ok, out = git_ok(path, "rev-parse", "--show-toplevel")
    if not ok or not out:
        raise Refused("not-a-git-repository", f"{path} 不是 Git 仓库的工作树")
    return Path(out).resolve()


def main_worktree(repo: Path) -> Path:
    """主工作树：`git worktree list` 的第一条记录，不是「调用者所在的工作树」。"""
    for entry in worktree_entries(repo):
        path = entry.get("worktree", "")
        if path:
            return Path(path).resolve()
    raise Refused("not-a-git-repository", f"{repo} 没有可识别的主工作树")


def anchored_root(path: Path) -> Path:
    """所有 verb 的唯一锚点：`--repo` 必须指向主工作树。

    用链接 worktree 当 `--repo` 会让脏主目录检查与树外命名各自漂移，等于绕过隔离纪律。
    """
    found = repo_root(path)
    main = main_worktree(found)
    if found != main:
        raise Refused(
            "not-main-worktree",
            f"{found} 是链接 worktree，不是主工作树 {main}：并行基线只能从主工作树建立",
        )
    return main


def head_sha(repo: Path) -> str:
    ok, out = git_ok(repo, "rev-parse", "--verify", "HEAD")
    if not ok or not out:
        raise Refused("no-head", "仓库还没有任何提交，无法作为基线")
    return out


def current_branch(repo: Path) -> str:
    ok, out = git_ok(repo, "symbolic-ref", "--short", "--quiet", "HEAD")
    if not ok or not out:
        return "HEAD"
    return out


def dirty_state(repo: Path, *paths: str) -> str:
    """`git status` 的 porcelain 输出，未跟踪项按 `-uall` 逐项列出。

    `status.showUntrackedFiles=no`（大仓库常见的省时设置，可来自 `~/.gitconfig`）会把未跟踪项
    整体隐掉，而 `--porcelain` 不覆盖它——只有 `-uall` 覆盖。少了它，「工作树脏不脏」与「切片
    有没有被忽略」两个判据都会静默变成「干净」，基线纪律与 gitlink 防护一起失效。
    """
    return git_try(repo, "status", "--porcelain", "--ignored=no", "-uall", "--", *paths)


def is_dirty(repo: Path) -> bool:
    ok, out, _ = dirty_state(repo)
    return not ok or bool(out)


def has_ignored_files(repo: Path) -> bool:
    """被忽略的文件也算待回收成果：`git worktree remove` 会连它们一起删掉。"""
    ok, out = git_ok(repo, "status", "--porcelain", "--ignored")
    return not ok or any(line.startswith("!! ") for line in out.splitlines())


def check_worktree_support(repo: Path) -> None:
    ok, _ = git_ok(repo, "worktree", "list", "--porcelain")
    if not ok:
        raise Refused("worktree-unsupported", "这个 Git 版本没有可用的 `git worktree`")


def worktree_entries(repo: Path) -> list[dict[str, str]]:
    """解析 `git worktree list --porcelain`：每个 worktree 一条记录。"""
    entries: list[dict[str, str]] = []
    current: dict[str, str] = {}
    ok, out = git_ok(repo, "worktree", "list", "--porcelain")
    if not ok:
        raise Refused("worktree-unsupported", "这个 Git 版本没有可用的 `git worktree`")
    for line in out.splitlines():
        if not line.strip():
            if current:
                entries.append(current)
                current = {}
            continue
        key, _, value = line.partition(" ")
        current[key] = value
    if current:
        entries.append(current)
    return entries


def outside_location(repo: Path, slice_id: str) -> Path:
    return repo.parent / f"{repo.name}{WORKTREE_DIR}" / slice_id


def inside_location(repo: Path, slice_id: str) -> Path:
    return repo / WORKTREE_DIR / slice_id


def branch_exists(repo: Path, branch: str) -> bool:
    ok, _ = git_ok(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    return ok


def resolve_base(repo: Path, base: str) -> str:
    ok, out = git_ok(repo, "rev-parse", "--verify", "--quiet", f"{base}^{{commit}}")
    if not ok or not out:
        raise Refused("bad-base", f"基线 {base!r} 不是这个仓库里可解析的提交")
    return out


def ignore_source(repo: Path, path: Path) -> str:
    """命中 `path` 的忽略规则来自哪个文件（仓库相对路径），未命中返回空串。

    探测的是 `path` **本身**：Git 只按「目录是否被忽略」决定它算不算未跟踪，`!keep*` 这种把
    目录重新纳入的规则下，内容虽全被忽略，`git status` 仍报 `?? .worktrees/keep1/`。

    这只是**预检**，不是权威：`git check-ignore` 对尚不存在的路径按「非目录」匹配，最后一段
    的**仅目录负则**（`!keep/`）在路径存在前既不匹配也不被报告，于是预检会漏掉它；反过来
    仓库规则写着 `.worktrees/<切片>/` 时预检又看不到该匹配而误判「没被忽略」。真正的判据是
    建完之后的 `git status`（见 `cmd_create`），预检只用来决定要不要写容器自己的忽略文件。
    """
    ok, out, _ = git_try(repo, "check-ignore", "-v", path.relative_to(repo).as_posix())
    if not ok or not out:
        return ""
    # 输出形如 `<来源>:<行号>:<模式>\t<路径>`；`-v` 对**否定**匹配也返回 0 并照实打印，
    # 所以 `!keep/**` 这种把切片重新纳入的规则必须当「没被忽略」。
    pattern = out.split("\t", 1)[0].rsplit(":", 2)
    if len(pattern) < 3 or pattern[2].startswith("!"):
        return ""
    return pattern[0]


def lands_inside(repo: Path, path: Path) -> bool:
    """按真实落点判断：`<仓库>.worktrees` 若是指向仓库的符号链接，outside 会落进工作树。

    Python ≥3.13 的 `resolve()` 对成环不再抛异常，而是把没解开的部分原样留在结果里，
    所以「成环」不靠这里拦：`lands_inside` 会返回 False，随后 `mkdir` 撞上 EEXIST/ELOOP，
    由调用点的 `except OSError` 转成 JSON 拒绝。`except` 分支只兜权限不足这类真异常。
    """
    try:
        resolved = path.parent.resolve() if not path.exists() else path.resolve()
    except (OSError, RuntimeError):
        return True
    return resolved == repo or repo in resolved.parents


def prepare_container(repo: Path, path: Path) -> None:
    """备好树内容器 `<仓库>/.worktrees/`，预检没看到忽略规则时由容器自己忽略自己。

    忽略判定按切片路径本身，不按容器：只证明容器里某个哨兵被忽略，`!.worktrees/<切片>`
    这类否定规则就会让 `create` 假成功。预检只是预检——`!keep/` 这种仅目录负则在目录存在前
    看不见，权威判据是建完之后的 `git status`，见 `cmd_create`。容器是符号链接就拒绝：
    `audit` 的 `managed` 按字面父目录判定，穿链接的切片永远不可回收。
    """
    container = repo / WORKTREE_DIR
    if container.is_symlink():
        raise Refused(
            "location-not-ignored",
            f"{WORKTREE_DIR}/ 是符号链接：容器必须是仓库里的普通目录，改用普通目录或 --location outside",
        )
    if container.exists() and not container.is_dir():
        raise Refused(
            "location-not-ignored",
            f"{WORKTREE_DIR} 已被同名文件占用：先挪走它，名称是这个工具与清理判定共用的",
        )
    try:
        container.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Refused("location-not-ignored", f"建不了 {WORKTREE_DIR}/：{exc}") from exc
    if ignore_source(repo, path):
        return
    gitignore = container / ".gitignore"
    if gitignore.exists():
        # 用户自己的忽略文件不覆盖；它管不管这个切片，由建完之后的权威判据裁决。
        return
    write_container_ignore(gitignore)


def discard_own_file(path: Path, handle: int) -> bool:
    """写入失败时只删自己刚建的那个 inode；返回是否确认没留下自己的文件。

    路径可能已被别人换成新文件（按路径删会删错），也可能删不掉（目录只读）：两种情况都不算
    「清干净了」，调用方要把残留写进 message。
    """
    try:
        opened = os.fstat(handle)
        current = os.stat(path)
    except OSError:
        return True  # 文件已经不在，没有可留的
    if (opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino):
        return True  # 那个路径现在装的是别人的文件，我们的已经不存在
    try:
        path.unlink()
    except OSError:
        return False
    return True



def ignore_layer(repo: Path, path: Path) -> str:
    """最终让这个切片路径被忽略的是哪一层：`container`（容器自己的忽略文件）或 `repository`。

    按**解析后的完整路径**比对来源文件，不用后缀猜：全局 `core.excludesFile` 可能恰好也叫
    `<某仓库>/.worktrees/.gitignore`，后缀相同却不是本仓库的容器。判不出源码时说明切片被
    跟踪（不在忽略规则里），报 `repository` 只会让人误以为规则已就位，所以直接拒绝。
    """
    source = ignore_source(repo, path)
    if not source:
        raise Refused(
            "location-not-ignored",
            f"{path.relative_to(repo).as_posix()}/ 不在任何忽略规则里（可能已被版本控制跟踪）",
        )
    container_ignore = (repo / WORKTREE_DIR / ".gitignore").resolve()
    # `check-ignore` 报的是仓库相对路径或绝对路径；`repo / 绝对路径` 在 pathlib 里就是那个绝对路径。
    return "container" if (repo / source).resolve() == container_ignore else "repository"

def write_container_ignore(gitignore: Path) -> None:
    """独占创建容器自己的忽略文件：不覆写既有文件，也不在 ENOSPC 下留半截内容。

    写入必须循环到写完：POSIX 允许 `os.write` 短写，只调一次可能落半截注释、丢掉那条 `*`。
    """
    try:
        handle = os.open(gitignore, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError as exc:
        raise Refused(
            "location-not-ignored",
            f"{gitignore} 刚刚被别的进程写入：重跑一次或先确认它忽略整个 {WORKTREE_DIR}/",
        ) from exc
    except OSError as exc:
        raise Refused("location-not-ignored", f"写不了 {gitignore}：{exc}") from exc
    try:
        data = CONTAINER_IGNORE.encode("utf-8")
        written = 0
        while written < len(data):
            step = os.write(handle, data[written:])
            if step <= 0:  # 兜底：返回 0 会让 while 变成死循环
                raise OSError("写入没有进展")
            written += step
    except OSError as exc:
        residue = "" if discard_own_file(gitignore, handle) else f"；残留半截文件 {gitignore}，请手工删除"
        raise Refused("location-not-ignored", f"写不了 {gitignore}：{exc}{residue}") from exc
    finally:
        os.close(handle)


def require_slice(args: argparse.Namespace) -> str:
    if not SLICE_ID.match(args.slice):
        raise Usage("bad-slice-id", f"切片 ID {args.slice!r} 必须匹配 [a-z0-9][a-z0-9-]*")
    return args.slice


def cmd_check(args: argparse.Namespace) -> dict[str, Any]:
    repo = anchored_root(Path(args.repo))
    problems: list[str] = []
    head = ""
    branch = ""
    try:
        head = head_sha(repo)
        branch = current_branch(repo)
    except Refused as exc:
        problems.append(exc.reason)
    dirty = is_dirty(repo)
    if dirty:
        problems.append("dirty-worktree")
    try:
        check_worktree_support(repo)
    except Refused as exc:
        problems.append(exc.reason)
    order = ("no-head", "dirty-worktree", "worktree-unsupported")
    problems.sort(key=lambda item: order.index(item) if item in order else len(order))
    payload: dict[str, Any] = {
        "ok": not problems,
        "verb": "check",
        "repo_root": str(repo),
        "head": head,
        "branch": branch,
        "dirty": dirty,
        "problems": problems,
    }
    if problems:
        payload["reason"] = problems[0]
        payload["message"] = "；".join(problems)
    return payload


def cmd_create(args: argparse.Namespace) -> dict[str, Any]:
    slice_id = require_slice(args)
    repo = anchored_root(Path(args.repo))
    head_sha(repo)
    check_worktree_support(repo)
    if is_dirty(repo):
        raise Refused("dirty-worktree", "主工作目录有未提交改动：先处理改动再建立基线")
    base = resolve_base(repo, args.base)
    branch = f"{BRANCH_PREFIX}{slice_id}"
    if branch_exists(repo, branch):
        raise Refused("branch-exists", f"分支 {branch} 已存在，不接管别人的成果")
    if args.location == "inside":
        path = inside_location(repo, slice_id)
        if path.exists():
            raise Refused("path-exists", f"{path} 已存在，不覆盖既有目录")
        prepare_container(repo, path)
    else:
        path = outside_location(repo, slice_id)
        if path.exists():
            raise Refused("path-exists", f"{path} 已存在，不覆盖既有目录")
        if lands_inside(repo, path):
            raise Refused(
                "location-not-ignored",
                f"{path} 的真实落点在仓库工作树内（符号链接）：改用树内位置，或修正链接",
            )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Refused("location-not-ignored", f"建不了 {path.parent}：{exc}") from exc
    add_slice_worktree(repo, path, branch, base)
    if args.location == "inside" and slice_status(repo, path):
        # 权威判据：`git check-ignore` 对不存在的路径按「非目录」匹配，`!<切片>/` 这类仅目录
        # 负则在建之前根本看不见。切片自己进了版本控制就当它没被忽略——回滚，再用容器自己的
        # 忽略文件重建一次。判据限定到切片：别处的脏改动不算在这里。
        repair_container_ignore(repo, path, branch, base)
    payload: dict[str, Any] = {
        "ok": True,
        "verb": "create",
        "slice": slice_id,
        "path": str(path.resolve()),
        "branch": branch,
        "base": base,
        "location": args.location,
    }
    if args.location == "inside":
        try:
            payload["ignored_by"] = ignore_layer(repo, path)
        except Refused as exc:
            # 走到这里说明建完的切片没有被任何规则忽略：拒绝之前必须把成果收回，
            # 否则「拒绝」变成「现场留着未跟踪切片」，正是 gitlink 的入口。
            leftovers = drop_slice(repo, path, branch)
            raise Refused(exc.reason, f"{exc.message}{rollback_note(leftovers)}") from exc
    return payload



def slice_status(repo: Path, path: Path) -> str:
    """只看这个切片路径的未跟踪/改动，不看整个工作树。

    权威判据必须限定到切片：全仓库 `git status` 会把别处的脏改动（并发会话、钩子写出物）
    误算成「切片没被忽略」，于是正确的切片被回滚，或者反过来把「主树本来就脏」当成成功。
    """
    ok, out, err = dirty_state(repo, path.relative_to(repo).as_posix())
    if not ok:
        raise Refused("not-a-git-repository", f"无法读取切片状态：{err or out}")
    return out


def slice_residue(repo: Path, path: Path, branch: str) -> list[str]:
    """回滚之后现场还剩下什么。按**收尾时的实际状态**量，不按某一步的返回码叙述。"""
    leftovers: list[str] = []
    if find_worktree(repo, path) is not None:
        leftovers.append(f"worktree 注册 {path}")
    if path.exists():
        leftovers.append(f"目录 {path}")
    if branch and branch_exists(repo, branch):
        leftovers.append(f"分支 {branch}")
    return leftovers


def drop_slice(repo: Path, path: Path, branch: str) -> list[str]:
    """回滚一次 create：注销、删目录、删分支，返回没收干净的部分（空表=全部收干净）。

    顺序不能省：`remove --force` 会被 locked worktree 拒绝（先 unlock），而目录删不掉时分支
    也删不掉（它还检出在那里）。吞掉这些失败就会「报告已回滚、现场留着半成品」，所以最后
    一律按真实状态回话。
    """
    if find_worktree(repo, path) is not None:
        git_try(repo, "worktree", "unlock", str(path))
        ok, _, _ = git_try(repo, "worktree", "remove", "--force", str(path))
        if not ok:
            # 只清理这个已失效的登记项，不顺手 prune 全仓库的 worktree 元数据。
            git_try(repo, "worktree", "prune")
    if branch and branch_exists(repo, branch):
        git_try(repo, "branch", "-D", branch)
    return slice_residue(repo, path, branch)


def rollback_note(leftovers: list[str]) -> str:
    if not leftovers:
        return "；目录与分支已回滚"
    return "；未收干净（需要人工清理）：" + "、".join(leftovers)


def add_slice_worktree(repo: Path, path: Path, branch: str, base: str) -> None:
    """建 worktree 与分支；失败时回滚到建之前，收不干净就在 message 里如实列出残留。

    `git worktree add` 可能在建完目录、登记完 worktree、建好分支之后才失败（钩子非零退出、
    中断、ENOSPC）。那时分支正被那个 worktree 检出，单纯 `branch -D` 必然失败，所以回滚
    必须按 `unlock → remove --force → prune → branch -D` 的顺序走。
    """
    ok, out, err = git_try(repo, "worktree", "add", "-b", branch, str(path), base)
    if ok:
        return
    leftovers = drop_slice(repo, path, branch)
    raise Refused("worktree-unsupported", f"git worktree add 失败：{err or out}{rollback_note(leftovers)}")


def repair_container_ignore(repo: Path, path: Path, branch: str, base: str) -> None:
    """切片没被忽略时：能接管容器忽略文件就补写并重建，否则回滚并拒绝。

    先判「能不能接管」再动手删，免得「先删后拒绝」把现场拆掉却不给结果。
    """
    gitignore = repo / WORKTREE_DIR / ".gitignore"
    rel = path.relative_to(repo).as_posix()
    if gitignore.exists():
        leftovers = drop_slice(repo, path, branch)
        raise Refused(
            "location-not-ignored",
            f"切片 {rel}/ 没被忽略（既有 {gitignore} 不管它，或仓库规则用 `!` 把目录重新纳入）："
            f"给它补一条 `*` 并去掉针对切片的否定规则，或挪走让工具自己写（不覆盖既有文件）"
            f"{rollback_note(leftovers)}",
        )
    leftovers = drop_slice(repo, path, branch)
    if leftovers:
        raise Refused(
            "location-not-ignored",
            f"切片 {rel}/ 没被忽略，且回滚没走完，不能接着重建{rollback_note(leftovers)}",
        )
    write_container_ignore(gitignore)
    add_slice_worktree(repo, path, branch, base)
    if slice_status(repo, path):
        leftovers = drop_slice(repo, path, branch)
        raise Refused(
            "location-not-ignored",
            f"补写 {gitignore} 之后切片 {rel}/ 仍进版本控制（仓库规则把它重新纳入，"
            f"或忽略文件被同时改写）：去掉那些规则再试{rollback_note(leftovers)}",
        )


def find_worktree(repo: Path, target: Path) -> dict[str, str] | None:
    wanted = target.resolve()
    for entry in worktree_entries(repo):
        if Path(entry.get("worktree", "")).resolve() == wanted:
            return entry
    return None


def cmd_status(args: argparse.Namespace) -> dict[str, Any]:
    repo = anchored_root(Path(args.repo))
    target = Path(args.path)
    entry = find_worktree(repo, target)
    if entry is None:
        raise Refused("unknown-worktree", f"{target} 不是这个仓库登记的工作树")
    base = resolve_base(repo, args.base)
    branch = entry.get("branch", "").removeprefix("refs/heads/") or "HEAD"
    target = target.resolve()
    head = git(target, "rev-parse", "HEAD")
    ok, ahead = git_ok(repo, "rev-list", "--count", f"{base}..{head}")
    commits = int(ahead) if ok and ahead.isdigit() else 0
    return {
        "ok": True,
        "verb": "status",
        "path": str(target),
        "branch": branch,
        "head": head,
        "base": base,
        "commits": commits,
        "dirty": is_dirty(target),
    }



def cmd_audit(args: argparse.Namespace) -> dict[str, Any]:
    """列出所有切片 worktree 的干净/合入状态，供交付后逐一清理。

    `removable` 只表示机械条件成立（干净且 head 已合入当前 HEAD），
    不等于验收；真正删除仍要 `remove --verified`。
    """
    repo = anchored_root(Path(args.repo))
    base = resolve_base(repo, args.base)
    head = head_sha(repo)
    items: list[dict[str, Any]] = []
    for entry in worktree_entries(repo):
        path = Path(entry.get("worktree", "")).resolve()
        if path == repo:
            continue
        branch = entry.get("branch", "").removeprefix("refs/heads/")
        target_head = ""
        ok, value = git_ok(path, "rev-parse", "HEAD")
        if ok:
            target_head = value
        clean = bool(target_head) and not is_dirty(path)
        ignored = bool(target_head) and has_ignored_files(path)
        merged = bool(target_head) and git_ok(repo, "merge-base", "--is-ancestor", target_head, head)[0]
        managed = bool(branch) and branch == f"{BRANCH_PREFIX}{path.name}" and path.parent in {
            repo.parent / f"{repo.name}{WORKTREE_DIR}",
            repo / WORKTREE_DIR,
        }
        ahead_ok, ahead = git_ok(repo, "rev-list", "--count", f"{base}..{target_head}") if target_head else (False, "")
        items.append(
            {
                "path": str(path),
                "slice": path.name,
                "branch": branch,
                "head": target_head,
                "commits": int(ahead) if ahead_ok and ahead.isdigit() else 0,
                "clean": clean,
                "ignored": ignored,
                "merged": merged,
                "managed": managed,
                "removable": clean and merged and not ignored and managed,
            }
        )
    items.sort(key=lambda item: item["path"])
    return {
        "ok": True,
        "verb": "audit",
        "repo_root": str(repo),
        "base": base,
        "head": head,
        "worktrees": items,
        "cleanup": [item["path"] for item in items if item["removable"]],
    }


def detach_has_reachable_ref(repo: Path, head: str) -> bool:
    """游离 HEAD 的提交是否有分支可达：没有就等于删目录即丢提交。"""
    ok, out = git_ok(repo, "for-each-ref", "--contains", head, "--format=%(refname)", "refs/heads/")
    return ok and bool(out)


def cmd_remove(args: argparse.Namespace) -> dict[str, Any]:
    repo = anchored_root(Path(args.repo))
    target = Path(args.path)
    entry = find_worktree(repo, target)
    if entry is None:
        raise Refused("unknown-worktree", f"{target} 不是这个仓库登记的工作树")
    target = target.resolve()
    if target == repo:
        raise Refused("main-worktree", "主工作目录不是切片 worktree，拒绝清理")
    if is_dirty(target):
        raise Refused("dirty-worktree", f"{target} 有未提交改动或未跟踪文件：先回收成果")
    if has_ignored_files(target) and not args.allow_ignored:
        raise Refused(
            "ignored-files",
            f"{target} 含被忽略文件（构建产物、本地缓存）：先归档，再加 --allow-ignored 才会删除",
        )
    if not args.verified:
        raise Refused("not-verified", "父级尚未验收：确认范围检查、集成复验与审查都已通过后再加 --verified")
    branch = entry.get("branch", "").removeprefix("refs/heads/")
    head = git(target, "rev-parse", "HEAD")
    if args.delete_branch:
        if branch:
            if branch != f"{BRANCH_PREFIX}{target.name}":
                raise Refused(
                    "not-slice-branch",
                    f"分支 {branch} 与切片路径 {target.name} 不对应：只删除本工具建立的分支",
                )
            merged, _ = git_ok(repo, "merge-base", "--is-ancestor", branch, "HEAD")
            if not merged:
                raise Refused("branch-not-merged", f"分支 {branch} 未合入当前 HEAD：先串行集成再删除")
        elif not detach_has_reachable_ref(repo, head):
            raise Refused(
                "branch-not-merged",
                f"{target} 处于游离 HEAD 且提交 {head[:7]} 没有分支可达：先建分支保留成果",
            )
    ok, out, err = git_try(repo, "worktree", "remove", str(target))
    if not ok:
        raise Refused("dirty-worktree", f"git worktree remove 失败：{err or out}")
    branch_deleted = False
    if args.delete_branch and branch:
        ok, out, err = git_try(repo, "branch", "-d", branch)
        if not ok:
            raise Refused("branch-not-merged", f"安全删除分支 {branch} 失败：{err or out}")
        branch_deleted = True
    return {
        "ok": True,
        "verb": "remove",
        "path": str(target),
        "branch": branch,
        "branch_deleted": branch_deleted,
    }


class Parser(argparse.ArgumentParser):
    """参数错误也走 JSON 出口：契约要求 stdout 恒为一个 JSON 对象。"""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise Usage("bad-argument", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="worktree.py", description="并行切片的 Git 隔离辅助命令")
    verbs = parser.add_subparsers(dest="verb", required=True, parser_class=Parser)

    check = verbs.add_parser("check", help="判断能否作为并行基线")
    check.add_argument("--repo", required=True)
    check.set_defaults(func=cmd_check)

    create = verbs.add_parser("create", help="在确定 SHA 上建分支与 worktree")
    create.add_argument("--repo", required=True)
    create.add_argument("--slice", required=True)
    create.add_argument("--base", required=True)
    create.add_argument("--location", choices=("inside", "outside"), default="inside")
    create.set_defaults(func=cmd_create)

    audit = verbs.add_parser("audit", help="列出所有切片 worktree 的干净/合入状态")
    audit.add_argument("--repo", required=True)
    audit.add_argument("--base", required=True)
    audit.set_defaults(func=cmd_audit)

    status = verbs.add_parser("status", help="回报分支、基线、领先提交与脏状态")
    status.add_argument("--repo", required=True)
    status.add_argument("--path", required=True)
    status.add_argument("--base", required=True)
    status.set_defaults(func=cmd_status)

    remove = verbs.add_parser("remove", help="安全清理已验收的 worktree")
    remove.add_argument("--repo", required=True)
    remove.add_argument("--path", required=True)
    remove.add_argument("--verified", action="store_true")
    remove.add_argument("--allow-ignored", action="store_true")
    remove.add_argument("--delete-branch", action="store_true")
    remove.set_defaults(func=cmd_remove)

    return parser


def main(argv: list[str] | None = None) -> int:
    verb = ""
    try:
        parser = build_parser()
        try:
            args = parser.parse_args(argv)
        except Usage as exc:
            verb = next((token for token in (argv or sys.argv[1:]) if not token.startswith("-")), "")
            if verb not in {"check", "create", "status", "audit", "remove"}:
                verb = ""
            print(json.dumps({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message}))
            return 2
        verb = args.verb
        payload = args.func(args)
    except Usage as exc:
        print(json.dumps({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message}))
        return 2
    except Refused as exc:
        print(json.dumps({"ok": False, "verb": verb, "reason": exc.reason, "message": exc.message}))
        return 1
    print(json.dumps(payload))
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
