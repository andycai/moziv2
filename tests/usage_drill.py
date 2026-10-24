"""`USAGE.md` 的示例端到端复跑：接入、漂移、升级、回收，每步都对退出码下断言。

这是把一次性验证固化成可复跑命令的装置，不是测试用例（`unittest discover` 只收
`test*.py`）。它只跑在 `tempfile` 下的临时目录里，不碰本仓库、不碰任何真实项目。

```bash
python3 tests/usage_drill.py            # 跑完整场景，逐步打印实测退出码与判定
python3 tests/usage_drill.py --keep     # 保留临时目录，便于人工核对现场
```

覆盖：core 接入 → 幂等复跑 → managed 漂移与覆盖 → seeded 本地改动只报 `stale:` →
`--seeded=overwrite` 重装 → 删文件后补回 → 技能缺失后按 profile 补回 → profile 切换与
裁剪 → retired 残留清理 → `migrate` 预览与三条用法错误 → `status --format json` 可消费 →
`unlink` 只回收自己的链接。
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

steps: list[tuple[str, bool, str]] = []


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
        run("copy", "-t", str(target), label="接入：copy")
        run("status", "-t", str(target), label="接入：status 干净")
        run("doctor", "-t", str(target), label="接入：doctor 通过")
        # 2 幂等
        run("copy", "-t", str(target), label="幂等：第二次 copy 全跳过")
        (target / "docs/mozi/AGENTS.md").write_text("# 本地改动\n", encoding="utf-8")
        run("status", "-t", str(target), expect=1, label="漂移：managed 改动被报 differs")
        run("copy", "-t", str(target), label="漂移：copy 覆盖 managed")
        run("status", "-t", str(target), label="漂移：复验回到干净")
        # 4 seeded 本地改动
        user = target / "docs/mozi/local/USER.md"
        user.write_text(user.read_text(encoding="utf-8") + "\n我的偏好\n", encoding="utf-8")
        run("status", "-t", str(target), label="seeded：本地改动不算漂移")
        stale = run("copy", "-t", str(target), label="seeded：copy 报 stale 但不动手")
        check("seeded：输出含 stale:", "stale:" in stale.stdout)
        run("copy", "-t", str(target), "--seeded=overwrite", label="seeded：重装模板")
        check("seeded：重装后本地内容被丢弃", "我的偏好" not in user.read_text(encoding="utf-8"))
        check(
            "seed:cut：目标模板不含上游专有块",
            "seed:cut" not in (target / "AGENTS.md").read_text(encoding="utf-8")
            and "seed:cut" not in user.read_text(encoding="utf-8"),
        )
        # 5 文件被删
        (target / "docs/mozi/scripts/check.py").unlink()
        run("status", "-t", str(target), expect=1, label="删除：check.py 缺失被报 missing")
        run("copy", "-t", str(target), label="删除：copy 补回")
        run("status", "-t", str(target), label="删除：复验干净")
        # 6 技能缺失与 profile
        (target / "skills/mozi-mode").unlink()
        run("status", "-t", str(target), expect=1, label="技能：缺失被报 missing")
        run("link", "-t", str(target), "--profile", "core", label="技能：link 按 profile 补回")
        run("status", "-t", str(target), label="技能：复验干净")
        run("link", "-t", str(target), "--profile", "unity", label="profile：切到 unity")
        run("status", "-t", str(target), label="profile：unity 一致")
        pruned = run("link", "-t", str(target), "--profile", "core", label="profile：切回 core 并裁剪")
        check("profile：提示 unlink (not in profile)", "unlink (not in profile)" in pruned.stdout)
        # 7 retired 残留
        residue = target / "docs/mozi/MEMORY.md"
        residue.write_text("# 旧位置\n", encoding="utf-8")
        run("status", "-t", str(target), expect=1, label="retired：残留被报错")
        removed = run("copy", "-t", str(target), label="retired：copy 清理")
        check("retired：输出含 remove:", "remove:" in removed.stdout and not residue.exists())
        # 8 migrate
        run("migrate", "-t", str(target), "--from", "4.2.0", "--to", "4.3.0", "--dry-run",
            label="migrate：预览")
        run("migrate", "-t", str(target), "--from", "4.2.0", "--to", "4.3.0", expect=2,
            label="migrate：缺 --dry-run 退出 2")
        run("migrate", "-t", str(target), "--from", "4.2.0", "--to", "9.9.9", "--dry-run", expect=2,
            label="migrate：--to 不等于当前版本退出 2")
        run("migrate", "-t", str(target), "--from", "4.4.0", "--to", "4.3.0", "--dry-run", expect=2,
            label="migrate：--from 高于 --to 退出 2")
        # 9 json 可消费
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
        # 10 unlink
        run("unlink", "-t", str(target), label="unlink：回收链接")
        check(
            "unlink：技能链接已清空",
            not any((target / "skills").glob("mozi-*")),
        )
        run("unlink", "-t", str(target), label="unlink：重复调用无副作用")
        run("status", "-t", str(target), expect=1, label="unlink 后 status 报技能缺失")
    finally:
        if args.keep:
            print(f"保留现场：{work}")
        else:
            shutil.rmtree(work, ignore_errors=True)

    failed = [row for row in steps if not row[1]]
    print(f"\n结论：{'通过' if not failed else f'失败 {len(failed)} 步'}（共 {len(steps)} 步）")
    print("证据等级：实测")
    print(f"证据：python3 tests/usage_drill.py；临时目录 {work}")
    print("剩余不确定性：真实项目的构建与测试不在本脚本内；本脚本只跑发布器与目标树")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
