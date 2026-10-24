"""`USAGE.md` 的示例端到端复跑：接入、漂移、升级、回收，每步都对退出码下断言。

这是把一次性验证固化成可复跑命令的装置，不是测试用例（`unittest discover` 只收
`test*.py`）。它只跑在 `tempfile` 下的临时目录里，不碰本仓库、不碰任何真实项目。

```bash
python3 tests/usage_drill.py            # 跑完整场景，逐步打印实测退出码与判定
python3 tests/usage_drill.py --keep     # 保留临时目录，便于人工核对现场
```

覆盖：core 接入 → 幂等复跑 → managed 漂移与覆盖 → seeded 本地改动只报 `stale:` →
文档里 `--seeded=overwrite` 那一节的现场复现（删 handoff 与 LESSONS、改 AGENTS 与 USER，
摘要必须逐字对上）→ 删文件后补回 → 技能缺失后按 profile 补回 → profile 切换与裁剪 →
retired 残留清理 → `migrate` 预览与三条用法错误 → `status --format json` 可消费 →
`unlink` 只回收自己的链接。

文档里写的每个 `done:` 摘要都必须出现在本脚本的真实输出里：数字写错就是文档在撒谎，
而这个装置是唯一能发现它的地方。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MOZI = REPO / "mozi.py"
GUIDE = REPO / "USAGE.md"
GUIDE_LINES = {line.strip() for line in GUIDE.read_text(encoding="utf-8").splitlines()}

steps: list[tuple[str, bool, str]] = []
summaries: list[str] = []


def run(*args: str, expect: int = 0, label: str = "") -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, str(MOZI), *args], capture_output=True, text=True, check=False
    )
    output = result.stdout + result.stderr
    ok = result.returncode == expect
    steps.append((label or " ".join(args), ok, f"exit={result.returncode} 期望={expect}"))
    print(f"{'ok  ' if ok else 'FAIL'} {label or ' '.join(args)}: exit={result.returncode}")
    return subprocess.CompletedProcess(result.args, result.returncode, output, "")


def check(label: str, condition: bool, detail: str = "") -> None:
    steps.append((label, condition, detail))
    print(f"{'ok  ' if condition else 'FAIL'} {label}{('：' + detail) if detail and not condition else ''}")


def summary_line(output: str) -> str:
    """输出里最后一行 `done:`：它是本例唯一能直接对账的数。"""
    for line in reversed(output.splitlines()):
        if line.startswith("done:"):
            return line.strip()
    return ""


def record(output: str) -> None:
    """记下这次真实产生的摘要行，最后统一与文档对账。"""
    line = summary_line(output)
    if line:
        summaries.append(line)


def check_all_numbers() -> None:
    """文档里出现的每条 `done:` 摘要都必须被本脚本真实跑到过，且逐字一致。

    只查「文档里出现过这一行」不够：一个被四处复制的旧数字也能通过。反向查——文档
    写了哪条摘要，就必须有一条实测摘要与它完全相同——才拦得住抄错的计数。
    """
    # 只查「文档 → 实测」这一个方向：文档写了什么数字，就必须有一次实测与它逐字相同。
    # 反方向不查——本脚本会跑一些文档没有引用的中间状态（例如本地改过 seeded 之后的
    # copy），它们出现的额外计数不是缺陷，强行要求文档收录只会逼着文档贴流水账。
    # 占位行（`拷贝 N 项`、带 `…` 的说明句）不是断言，跳过。
    documented = sorted(
        line
        for line in GUIDE_LINES
        if line.startswith("done:") and "_" not in line and " N 项" not in line and "M 项" not in line and "…" not in line
    )
    missing = [line for line in documented if line not in summaries]
    check(
        f"计数对账：文档的每条 done: 摘要都有实测输出与它逐字相同（共 {len(documented)} 条）",
        not missing,
        "；".join(missing[:3]),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="USAGE.md 的示例端到端复跑")
    parser.add_argument("--keep", action="store_true", help="保留临时目录")
    args = parser.parse_args()

    work = Path(tempfile.mkdtemp(prefix="mozi-usage-"))
    target = work / "demo" / ".agents"
    try:
        print(f"临时目录：{work}")
        # 1 core 接入
        run("link", "-t", str(target), "--profile", "core", label="接入：link core")
        record(run("copy", "-t", str(target), label="接入：copy").stdout)
        run("status", "-t", str(target), label="接入：status 干净")
        run("doctor", "-t", str(target), label="接入：doctor 通过")
        # 2 幂等
        record(run("copy", "-t", str(target), label="幂等：第二次 copy 全跳过").stdout)
        # 3 managed 漂移
        (target / "docs/mozi/AGENTS.md").write_text("# 本地改动\n", encoding="utf-8")
        run("status", "-t", str(target), expect=1, label="漂移：managed 改动被报 differs")
        record(run("copy", "-t", str(target), label="漂移：copy 覆盖 managed").stdout)
        run("status", "-t", str(target), label="漂移：复验回到干净")
        # 4 seeded 本地改动
        user = target / "docs/mozi/local/USER.md"
        user.write_text(user.read_text(encoding="utf-8") + "\n我的偏好\n", encoding="utf-8")
        run("status", "-t", str(target), label="seeded：本地改动不算漂移")
        stale = run("copy", "-t", str(target), label="seeded：copy 报 stale 但不动手")
        record(stale.stdout)
        check("seeded：输出含 stale:", "stale:" in stale.stdout)
        check("seeded：本地内容仍在", "我的偏好" in user.read_text(encoding="utf-8"))
        # 5 文档里 --seeded=overwrite 那一节的现场复现（独立目标，逐字照做）
        scene = work / "scene" / ".agents"
        run("copy", "-t", str(scene), label="现场：先建出干净目标")
        shutil.rmtree(scene / ".mozi/handoff")
        (scene / "docs/mozi/local/LESSONS.md").unlink()
        (scene / "docs/mozi/AGENTS.md").write_text("# edit1\n", encoding="utf-8")
        (scene / "docs/mozi/local/USER.md").write_text("# edit2\n", encoding="utf-8")
        relink = run("copy", "-t", str(scene), "--seeded=overwrite", label="现场：seeded 重装")
        record(relink.stdout)
        check(
            "现场：本地改动被丢弃（文档承诺「丢弃本地改动」）",
            "edit1" not in (scene / "docs/mozi/AGENTS.md").read_text(encoding="utf-8")
            and "edit2" not in (scene / "docs/mozi/local/USER.md").read_text(encoding="utf-8"),
        )
        check(
            "seed:cut：目标模板不含上游专有块",
            "seed:cut" not in (scene / "AGENTS.md").read_text(encoding="utf-8")
            and "seed:cut" not in (scene / "docs/mozi/local/USER.md").read_text(encoding="utf-8"),
        )
        # 6 文件被删
        (target / "docs/mozi/scripts/check.py").unlink()
        run("status", "-t", str(target), expect=1, label="删除：check.py 缺失被报 missing")
        record(run("copy", "-t", str(target), label="删除：copy 补回").stdout)
        run("status", "-t", str(target), label="删除：复验干净")
        # 7 技能缺失与 profile
        (target / "skills/mozi-mode").unlink()
        run("status", "-t", str(target), expect=1, label="技能：缺失被报 missing")
        record(run("link", "-t", str(target), "--profile", "core", label="技能：link 按 profile 补回").stdout)
        run("status", "-t", str(target), label="技能：复验干净")
        record(run("link", "-t", str(target), "--profile", "unity", label="profile：切到 unity").stdout)
        run("status", "-t", str(target), label="profile：unity 一致")
        pruned = run("link", "-t", str(target), "--profile", "core", label="profile：切回 core 并裁剪")
        record(pruned.stdout)
        check("profile：提示 unlink (not in profile)", "unlink (not in profile)" in pruned.stdout)
        # 8 retired 残留
        residue = target / "docs/mozi/MEMORY.md"
        residue.write_text("# 旧位置\n", encoding="utf-8")
        run("status", "-t", str(target), expect=1, label="retired：残留被报错")
        removed = run("copy", "-t", str(target), label="retired：copy 清理")
        record(removed.stdout)
        check("retired：输出含 remove:", "remove:" in removed.stdout and not residue.exists())
        # 9 migrate（--to 从清单读，避免与发布版本脱节）
        version = json.loads((REPO / "manifest.json").read_text(encoding="utf-8"))["version"]
        preview = run(
            "migrate", "-t", str(target), "--from", "4.2.0", "--to", version, "--dry-run",
            label="migrate：预览",
        )
        check("migrate：预览输出含 migrate: 摘要", "migrate:" in preview.stdout)
        run("migrate", "-t", str(target), "--from", "4.2.0", "--to", version, expect=2,
            label="migrate：缺 --dry-run 退出 2")
        run("migrate", "-t", str(target), "--from", "4.2.0", "--to", "9.9.9", "--dry-run", expect=2,
            label="migrate：--to 不等于当前版本退出 2")
        run("migrate", "-t", str(target), "--from", "9.9.9", "--to", version, "--dry-run", expect=2,
            label="migrate：--from 高于 --to 退出 2")
        run("migrate", "-t", str(target), "--from", "2.0.0", "--to", version, "--dry-run", expect=1,
            label="migrate：低于 min_compatible 退出 1")
        record(
            run("migrate", "-t", str(target), "--from", version, "--to", version, "--dry-run",
                label="migrate：同版本无需迁移").stdout
        )
        # 10 json 可消费
        payload = run("status", "-t", str(target), "--format", "json", label="json：status 可解析")
        try:
            data = json.loads(payload.stdout)
        except json.JSONDecodeError:
            data = {}
        check(
            "json：关键字段齐全",
            all(key in data for key in ("ok", "exit_code", "counts", "skills", "knowledge")),
            ", ".join(sorted(data)),
        )
        # 11 unlink（先放一个第三方链接，验证它被保留而不是被删）
        (target / "skills" / "other-tool").symlink_to(tempfile.gettempdir())
        record(run("unlink", "-t", str(target), label="unlink：回收链接").stdout)
        check("unlink：第三方链接仍在", (target / "skills" / "other-tool").is_symlink())
        check("unlink：本 checkout 的链接已清空", not any((target / "skills").glob("mozi-*")))
        run("unlink", "-t", str(target), label="unlink：重复调用无副作用")
        run("status", "-t", str(target), expect=1, label="unlink 后 status 报技能缺失")
        # 12 文档数字对账
        check_all_numbers()
    finally:
        if args.keep:
            print(f"保留现场：{work}")
        else:
            shutil.rmtree(work, ignore_errors=True)

    failed = [row for row in steps if not row[1]]
    print(f"\n结论：{'通过' if not failed else f'失败 {len(failed)} 步'}（共 {len(steps)} 步）")
    print("证据等级：实测")
    print(f"证据：python3 tests/usage_drill.py；临时目录 {work}")
    print("剩余不确定性：真实项目的构建与测试不在本脚本内；文档里未被本脚本跑到的示例（历史版本迁移、gate/worktree 的失败分支）仍靠人工复核")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
