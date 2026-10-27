#!/usr/bin/env bash
# 变异检查：证明冒烟里的断言真的会红，而不是空跑。
#
# 用法：scripts/mutation_check.sh
#
# 为什么需要它：断言「看起来在测」和「真的会红」是两件事。本项目已经两次踩到
# 空跑断言——一次是状态摘要行把全部状态名都列出来（于是 `grep local-modified`
# 恒真），一次是测试目录没有戳、被测函数在早退分支就返回（于是断言根本没执行）。
# 两次都通过了 review 之前的自测。唯一能分辨的办法是：故意把被测行为改坏，
# 看冒烟是否变红。
#
# 每条形如「把 A 改成 B，期望冒烟退出非 0」。新增一条断言时，在这里加一条能
# 证伪它的变异；加不出来，说明那条断言量不出任何东西。
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MUTANT="$ROOT/.mozi-mutant.py"
trap 'rm -f "$MUTANT"' EXIT
PASS=0
FAIL=0

# mutate <说明> <原文> <替换>
mutate() {
    local label=$1 original=$2 replacement=$3
    cp "$ROOT/mozi.py" "$MUTANT"
    python3 - "$MUTANT" "$original" "$replacement" <<'PY'
import sys
from pathlib import Path

path, original, replacement = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
text = path.read_text(encoding="utf-8")
if original not in text:
    sys.exit("变异点已不存在，先更新 scripts/mutation_check.sh")
path.write_text(text.replace(original, replacement, 1), encoding="utf-8")
PY
    if [ $? -ne 0 ]; then
        printf '  STALE %s（变异点找不到，断言可能已失效）\n' "$label"
        FAIL=$((FAIL + 1))
        return 0
    fi
    if MOZI_OVERRIDE="python3 $MUTANT" "$ROOT/scripts/smoke.sh" >/tmp/mozi-mutation.out 2>&1; then
        printf '  FAIL  %s（注入缺陷后冒烟仍全绿：断言空跑）\n' "$label"
        FAIL=$((FAIL + 1))
    else
        printf '  ok    %s（冒烟变红）\n' "$label"
        PASS=$((PASS + 1))
    fi
}

echo "== 目标侧漂移要被抓到：local-modified 退化成 differs"
mutate "local-modified" \
    'return "local-modified"  # 目标改过（含改后又落后于上游）' \
    'return "differs"  # MUTANT'

echo "== 兜底扫描的归属判据：短路 is_ours"
mutate "is_ours 归属判据" \
    'if sources is not None and not is_ours(candidate / "skills", sources):' \
    'if False and not is_ours(candidate / "skills", sources):'

echo "== 残缺戳不许假定旧单根：缺 harness 时退回 \".\""
mutate "缺 harness 的默认值" \
    'harness = roots.get("harness") or ""' \
    'harness = roots.get("harness") or "."'

echo "== 旧形状戳沿用唯一槽：去掉这条回退"
mutate "唯一槽回退" \
    'if not slot and len(slots) == 1:' \
    'if False and len(slots) == 1:'

echo "== 每个 harness 都要有自己的 profile：不要把最近槽的 profile 套给全部"
mutate "按槽取 profile" \
    'recorded_profile = (recorded_harnesses.get(key) or {}).get("profile") or ""' \
    'recorded_profile = ""'

echo
printf 'mutation_check: %d 条被抓住，%d 条没被抓住或已失效\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
