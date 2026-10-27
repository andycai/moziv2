"""`USAGE.md` 的示例端到端复跑：接入、漂移、升级、回收，每步都对退出码下断言。

这是把一次性验证固化成可复跑命令的装置，不是测试用例（`unittest discover` 只收
`test*.py`）。它只跑在 `tempfile` 下的临时目录里，不碰本仓库、不碰任何真实项目。

```bash
python3 tests/usage_drill.py            # 跑完整场景，逐步打印实测退出码与判定
python3 tests/usage_drill.py --keep     # 保留临时目录，便于人工核对现场
```

两条纪律：

1. **场景顺序跟着文档走。** 计数是状态的函数（放过 `--profile unity` 之后的 `copy` 就该
   跳过 8 项 seeded），所以这里的步骤顺序与 §1/§2 的叙述顺序一致；不按文档复演，就验不出
   文档里那些数字。
2. **文档里每个可复现的事实行都必须在这里真实出现。** `done:`、`profile:`、`status:`、
   `OK `、`check:`、`migrate:` 开头的行就是「事实行」：文档写了一个数，这里就必须跑出
   逐字相同的一行。写死的计数靠人维护是不可靠的，靠这条对账才拦得住。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MOZI = REPO / "mozi.py"
GUIDE = REPO / "docs" / "USAGE.md"
MANIFEST = json.loads((REPO / "manifest.json").read_text(encoding="utf-8"))
VERSION = MANIFEST["version"]
# 事实行前缀：这些是「读者照着做会看到」的断言，不是叙述。
FACT_PREFIXES = ("done:", "profile:", "status:", "OK ", "check:", "migrate:")
# 占位写法（`拷贝 N 项`、带省略号的说明句）不是断言。
PLACEHOLDER_MARKS = (" N 项", " M 项", "…")

steps: list[tuple[str, bool, str]] = []
facts: list[str] = []


def run(*args: str, expect: int = 0, label: str = "") -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, str(MOZI), *args], capture_output=True, text=True, check=False
    )
    output = result.stdout + result.stderr
    ok = result.returncode == expect
    steps.append((label or " ".join(args), ok, f"exit={result.returncode} 期望={expect}"))
    print(f"{'ok  ' if ok else 'FAIL'} {label or ' '.join(args)}: exit={result.returncode}")
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith(FACT_PREFIXES):
            facts.append(stripped)
    return subprocess.CompletedProcess(result.args, result.returncode, output, "")


def check(label: str, condition: bool, detail: str = "") -> None:
    steps.append((label, condition, detail))
    print(f"{'ok  ' if condition else 'FAIL'} {label}{('：' + detail) if detail and not condition else ''}")


def documented_facts() -> list[str]:
    """文档里的断言行：去重后按出现顺序返回。"""
    seen: list[str] = []
    for raw in GUIDE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line.startswith(FACT_PREFIXES):
            continue
        if any(mark in line for mark in PLACEHOLDER_MARKS):
            continue
        if line not in seen:
            seen.append(line)
    return seen


def check_all_facts() -> None:
    documented = documented_facts()
    # 下界：只剩两三条说明文档解析与文档脱节了（正则或写法变了），不该静默通过。
    check(
        f"事实对账：文档里有足够多的可复现事实行（≥12，实际 {len(documented)}）",
        len(documented) >= 12,
        "；".join(documented[:3]),
    )
    missing = [line for line in documented if line not in facts]
    check(
        f"事实对账：文档的 {len(documented)} 条事实行都有逐字相同的实测输出",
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
        # 1 §1 接入：link core → copy → status → doctor
        run("link", "-t", str(target), "--profile", "core", label="接入：link core")
        run("copy", "-t", str(target), label="接入：copy")
        run("status", "-t", str(target), label="接入：status 干净")
        run("doctor", "-t", str(target), label="接入：doctor 通过")
        # 2 §2.2 幂等
        run("copy", "-t", str(target), label="幂等：第二次 copy 全跳过")
        # 3 §2.1 切到 unity：core 的 1 个链接保留，新增 8 个
        run("link", "-t", str(target), "--profile", "unity", label="profile：切到 unity")
        # 4 §2.3 managed 漂移（此时 profile 是 unity）
        (target / "docs/mozi/AGENTS.md").write_text("# 本地改动\n", encoding="utf-8")
        run("status", "-t", str(target), expect=1, label="漂移：managed 改动被报 differs")
        run("copy", "-t", str(target), label="漂移：copy 覆盖 managed")
        run("status", "-t", str(target), label="漂移：复验回到干净")
        # 5 §2.2 seeded 本地改动：只报 stale，不动手
        user = target / "docs/mozi/local/USER.md"
        user.write_text(user.read_text(encoding="utf-8") + "\n我的偏好\n", encoding="utf-8")
        run("status", "-t", str(target), label="seeded：本地改动不算漂移")
        stale = run("copy", "-t", str(target), label="seeded：copy 报 stale 但不动手")
        check("seeded：输出含 stale:", "stale:" in stale.stdout)
        check("seeded：本地内容仍在", "我的偏好" in user.read_text(encoding="utf-8"))
        # 6 §2.2 --seeded=overwrite 的现场：另一棵独立目标，按文档描述造同样的三处状态
        scene = work / "scene" / ".agents"
        run("copy", "-t", str(scene), label="现场：先建出干净目标")
        shutil.rmtree(scene / ".mozi/handoff")
        (scene / "docs/mozi/local/LESSONS.md").unlink()
        (scene / "docs/mozi/AGENTS.md").write_text("# edit1\n", encoding="utf-8")
        (scene / "docs/mozi/local/USER.md").write_text("# edit2\n", encoding="utf-8")
        run("copy", "-t", str(scene), "--seeded=overwrite", label="现场：seeded 重装")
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
        # 7 §2.3 custom profile：unity 下删掉一个技能，集合不再匹配任何 profile
        (target / "skills/ui-ugui").unlink()
        run("status", "-t", str(target), expect=1, label="custom：删技能后 profile 变 custom")
        run("link", "-t", str(target), "--profile", "unity", label="custom：link 补回")
        # 8 §2.1 冲突与 --force：目标位置被真实目录占着
        blocked = work / "blocked" / ".agents"
        (blocked / "skills" / "mozi-mode").mkdir(parents=True)
        run("link", "-t", str(blocked), "--profile", "core", expect=1, label="冲突：真实目录占位被拒")
        run("link", "-t", str(blocked), "--profile", "core", "--force", label="冲突：--force 覆盖")
        # 9 §2.1 裁剪回 core
        run("link", "-t", str(target), "--profile", "core", label="profile：切回 core 并裁剪")
        run("status", "-t", str(target), label="profile：core 一致")
        # 10 文件被删后补回
        (target / "docs/mozi/scripts/check.py").unlink()
        run("status", "-t", str(target), expect=1, label="删除：check.py 缺失被报 missing")
        run("copy", "-t", str(target), label="删除：copy 补回")
        run("status", "-t", str(target), label="删除：复验干净")
        # 11 §3.7 retired 残留
        residue = target / "docs/mozi/MEMORY.md"
        residue.write_text("# 旧位置\n", encoding="utf-8")
        run("status", "-t", str(target), expect=1, label="retired：残留被报错")
        removed = run("copy", "-t", str(target), label="retired：copy 清理")
        check("retired：输出含 remove:", "remove:" in removed.stdout and not residue.exists())
        # 12 §2.5 migrate：先造出文档示例描述的那三处差异（README 改动、缺 proposed/AGENTS、缺 handoff）
        (target / "docs/mozi/agent-notes/README.md").write_text("# drift\n", encoding="utf-8")
        (target / "docs/mozi/agent-notes/proposed/AGENTS.md").unlink()
        shutil.rmtree(target / ".mozi/handoff")
        run("migrate", "-t", str(target), "--from", "4.2.0", "--to", VERSION, "--dry-run",
            label="migrate：三处变更的预览")
        # 「需人工处理 1 项、变更 0 项」要在干净的树上才成立，用第 6 步的 scene
        run("migrate", "-t", str(scene), "--from", "2.0.0", "--to", VERSION, "--dry-run", expect=1,
            label="migrate：低于 min_compatible 退出 1")
        run("migrate", "-t", str(target), "--from", VERSION, "--to", VERSION, "--dry-run",
            label="migrate：同版本无需迁移")
        run("migrate", "-t", str(target), "--from", "4.2.0", "--to", VERSION, expect=2,
            label="migrate：缺 --dry-run 退出 2")
        run("migrate", "-t", str(target), "--from", "4.2.0", "--to", "9.9.9", "--dry-run", expect=2,
            label="migrate：--to 不等于当前版本退出 2")
        run("migrate", "-t", str(target), "--from", "9.9.9", "--to", VERSION, "--dry-run", expect=2,
            label="migrate：--from 高于 --to 退出 2")
        # 13 §2.3 json 可消费（先回到干净状态，文档里的 json 示例是 o​k: true）
        run("copy", "-t", str(target), label="json：先把 migrate 造的差异补回")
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
        # 14 §2.6 unlink：第三方链接必须被保留
        (target / "skills" / "other-tool").symlink_to(tempfile.gettempdir())
        run("unlink", "-t", str(target), label="unlink：回收链接")
        check("unlink：第三方链接仍在", (target / "skills" / "other-tool").is_symlink())
        check("unlink：本 checkout 的链接已清空", not any((target / "skills").glob("mozi-*")))
        run("unlink", "-t", str(target), label="unlink：重复调用无副作用")
        run("status", "-t", str(target), expect=1, label="unlink 后 status 报技能缺失")
        # 15 §5.4 check.py 的失败形态：造一份坏知识层，逐字核对文档引用的行
        bad = work / "badproj"
        shutil.copytree(REPO / "docs/mozi", bad / "docs/mozi")
        with (bad / "docs/mozi/local/LESSONS.md").open("a", encoding="utf-8") as handle:
            handle.write("- [2026-10-24｜缺陷] **坏条目：** 少了箭头和执行者\n")
        with (bad / "docs/mozi/local/MEMORY.md").open("a", encoding="utf-8") as handle:
            handle.write("\n见 [不存在的文件](missing.md)。\n")
        checker = subprocess.run(
            [sys.executable, str(bad / "docs/mozi/scripts/check.py")],
            capture_output=True, text=True, check=False,
        )
        output = checker.stdout + checker.stderr
        steps.append(("check.py：坏知识层退出 1", checker.returncode == 1, f"exit={checker.returncode}"))
        print(f"{'ok  ' if checker.returncode == 1 else 'FAIL'} check.py：坏知识层退出 1: exit={checker.returncode}")
        check(
            "check.py：FAIL [links] 行与文档引用的形态一致",
            re.search(r"^FAIL \[links\] docs/mozi/local/MEMORY\.md:\d+ -> missing\.md$", output, re.M) is not None,
        )
        check(
            "check.py：FAIL [lessons] 行含文档引用的两段文案",
            "FAIL [lessons]" in output
            and "条目不符合格式：- [YYYY-MM-DD｜来源] **标题：** 现象 -> 做法 ｜ 执行者: <check|test|type|doc|无>" in output,
        )
        check("check.py：末行为「2 项违规」", re.search(r"^check: 2 项违规（通过 \d+ 项）$", output, re.M) is not None)
        # 16 engineering profile：改进技能与 mozi-mode 的发布、依赖解析与计数
        engineering = work / "engineering" / ".agents"
        run("link", "-t", str(engineering), "--profile", "engineering", label="engineering：link")
        run("copy", "-t", str(engineering), label="engineering：copy")
        engineering_status = run("status", "-t", str(engineering), label="engineering：status 干净")
        check("engineering：profile 行为 engineering", "profile: engineering" in engineering_status.stdout)
        check(
            "engineering：2 个技能与知识层全部就位",
            "status: same 18、missing 0、differs 0、foreign 0、broken 0" in engineering_status.stdout,
        )
        check(
            "engineering：改进技能经 sibling 链接解析 mozi-mode playbook",
            (engineering / "skills/mozi-mode/playbooks/refactor.md").is_file(),
        )
        # 17 事实对账
        check_all_facts()
    finally:
        if args.keep:
            print(f"保留现场：{work}")
        else:
            shutil.rmtree(work, ignore_errors=True)

    failed = [row for row in steps if not row[1]]
    print(f"\n结论：{'通过' if not failed else f'失败 {len(failed)} 步'}（共 {len(steps)} 步）")
    print("证据等级：实测")
    print(f"证据：python3 tests/usage_drill.py；临时目录 {work}")
    print(
        "剩余不确定性：真实项目的构建与测试不在本脚本内；`gate.py` 的示例用占位符表示仓库路径，"
        "只由帮助输出与单测覆盖；并行切片的 git 配方由 `tests/parallel_drill.py` 端到端跑"
    )
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
