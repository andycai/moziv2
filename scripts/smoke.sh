#!/usr/bin/env bash
# 发布链冒烟：把「可复跑的回归」从 CI YAML 里挪出来，本地与 CI 跑同一份。
#
# 用法：scripts/smoke.sh [--verbose]
#
# 覆盖七项：旧单根链、publish 两个根、单条 status 能绿、目标侧改动、
# 上游落后、技能指向别的 checkout、--dry-run 不落盘。
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MOZI="python3 $ROOT/mozi.py"
TMP=$(mktemp -d "${TMPDIR:-/tmp}/mozi-smoke.XXXXXX")
trap 'rm -rf "$TMP"' EXIT
VERBOSE=${1:-}
PASS=0
FAIL=0

ok() { PASS=$((PASS + 1)); printf '  ok   %s\n' "$1"; }
bad() { FAIL=$((FAIL + 1)); printf '  FAIL %s\n' "$1"; [ -n "${2:-}" ] && printf '       %s\n' "$2"; }

# want <退出码期望> <说明> <命令...>：退出码不符即记失败，命令输出进 $OUT
want() {
    local expect=$1 label=$2
    shift 2
    OUT=$("$@" 2>&1)
    local code=$?
    if [ "$code" -eq "$expect" ]; then ok "${label}（退出 ${code}）"; else
        bad "$label" "期望退出 ${expect}，实际 ${code}；输出：$(printf '%s' "$OUT" | tail -4 | tr '\n' '|')"
    fi
    [ "$VERBOSE" = "--verbose" ] && printf '%s\n' "$OUT" | sed 's/^/       /'
    return 0
}

# has <说明> <子串>：$OUT 里必须出现该子串
has() {
    local label=$1 needle=$2
    if printf '%s' "$OUT" | grep -qF -- "$needle"; then ok "$label"; else
        bad "$label" "输出里找不到「${needle}」：$(printf '%s' "$OUT" | tail -4 | tr '\n' '|')"
    fi
}

echo "== 1. 旧单根布局（v1：知识在 -t 目录内，技能在 -t/skills）"
LEGACY="$TMP/legacy"
want 0 "link -t legacy"  $MOZI link  -t "$LEGACY" --profile core
want 0 "copy -t legacy"  $MOZI copy  -t "$LEGACY"
want 0 "status -t legacy" $MOZI status -t "$LEGACY"
want 0 "unlink -t legacy" $MOZI unlink -t "$LEGACY"

echo "== 2. publish 两个根（v2：知识在项目根，技能在 .agents/skills）"
P="$TMP/project"
mkdir -p "$P/.agents" "$P/docs/mozi/local"
printf '# 我自己的入口\n' >"$P/AGENTS.md"
want 0 "publish -t project" $MOZI publish -t "$P" --profile core
if [ -L "$P/.agents/skills/mozi-mode" ]; then ok "技能落在 .agents/skills/"; else bad "技能落在 .agents/skills/" "$(ls -a "$P/.agents" 2>&1 | tr '\n' ' ')"; fi
if [ -f "$P/docs/mozi/AGENTS.md" ]; then ok "知识落在项目根 docs/mozi/"; else bad "知识落在项目根 docs/mozi/"; fi
if [ -f "$P/.mozi/publish.json" ]; then ok "写出 .mozi/publish.json"; else bad "写出 .mozi/publish.json"; fi
if [ -f "$P/.agents/skills" ]; then bad "技能没跑到知识根" "$P/.agents/skills 是文件"; fi

echo "== 3. 同一条 status 在项目根上能绿（单根 -t 判完两个根）"
want 0 "status -t project" $MOZI status -t "$P"
want 0 "publish 幂等第二次" $MOZI publish -t "$P" --profile core
has "第二次没有重写知识" "拷贝: 0 项"

echo "== 4. 目标改了 managed 文件 → local-modified，退出 1"
printf '\n本地补充\n' >>"$P/docs/mozi/AGENTS.md"
want 1 "status 报目标侧漂移" $MOZI status -t "$P"
has "报 local-modified" "local-modified"
want 0 "publish 修回目标侧漂移" $MOZI publish -t "$P" --profile core
want 0 "修回后 status 绿" $MOZI status -t "$P"

echo "== 5. 戳停在旧版本（上游已前进）→ upstream-newer，退出 1"
# 目标上留住「上一版发布的内容」、戳也记那一版，才等于「发布后上游又前进了」
python3 - "$P" <<'PY'
import hashlib, json, sys
from pathlib import Path
project = Path(sys.argv[1])
target = project / "docs/mozi/AGENTS.md"
target.write_text("上一版的知识层\n", encoding="utf-8")
digest = hashlib.sha256(target.read_bytes()).hexdigest()
stamp = project / ".mozi/publish.json"
data = json.loads(stamp.read_text(encoding="utf-8"))
data["managed"]["docs/mozi/AGENTS.md"] = digest
stamp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY
want 1 "status 报版本落后" $MOZI status -t "$P"
has "报 upstream-newer" "upstream-newer"
want 0 "publish 追上" $MOZI publish -t "$P" --profile core
want 0 "追上后 status 绿" $MOZI status -t "$P"

echo "== 6. 技能链指向别的 checkout → checkout-mismatch，退出 1"
mkdir -p "$TMP/elsewhere/skills/mozi-mode"
: >"$TMP/elsewhere/skills/mozi-mode/SKILL.md"
rm "$P/.agents/skills/mozi-mode"
ln -s "$TMP/elsewhere/skills/mozi-mode" "$P/.agents/skills/mozi-mode"
want 1 "status 报别的 checkout" $MOZI status -t "$P"
has "报 checkout-mismatch" "checkout-mismatch"
has "报出链接落点" "elsewhere/skills/mozi-mode"
want 0 "publish 换回本 checkout" $MOZI publish -t "$P" --profile core --force

echo "== 7. --dry-run 不落盘"
D="$TMP/dry"
mkdir -p "$D"
want 0 "publish --dry-run" $MOZI publish -t "$D" --profile core --dry-run
if [ -e "$D/.mozi/publish.json" ]; then bad "--dry-run 没写戳" "$D/.mozi/publish.json 存在"; else ok "--dry-run 没写戳"; fi
if [ -e "$D/.agents/skills/mozi-mode" ]; then bad "--dry-run 没建链接"; else ok "--dry-run 没建链接"; fi
if [ -e "$D/docs/mozi/AGENTS.md" ]; then bad "--dry-run 没拷知识"; else ok "--dry-run 没拷知识"; fi

echo "== 8. --harness / --only / --no-stamp"
H="$TMP/claude"
mkdir -p "$H"
want 0 "publish --harness .claude --no-stamp" $MOZI publish -t "$H" --harness .claude --profile core --no-stamp
if [ -L "$H/.claude/skills/mozi-mode" ]; then ok "技能落在 .claude/skills/"; else bad "技能落在 .claude/skills/"; fi
if [ -e "$H/.mozi/publish.json" ]; then bad "--no-stamp 没写戳"; else ok "--no-stamp 没写戳"; fi
want 0 "publish --only copy" $MOZI publish -t "$H" --harness .claude --profile core --only copy
has "--only copy 只拷知识" "拷贝: 0 项"
want 0 "status 认 --harness .claude" $MOZI status -t "$H" --harness .claude

echo "== 9. --only 只更新跑过的那一段版本戳"
O="$TMP/only"
mkdir -p "$O"
want 0 "publish 全量" $MOZI publish -t "$O" --profile core
python3 - "$O" <<'PY3'
import json, sys
from pathlib import Path
stamp = Path(sys.argv[1]) / ".mozi/publish.json"
data = json.loads(stamp.read_text(encoding="utf-8"))
data["skills"]["mozi-mode"]["head"] = "deadbeef"  # 假装上一次是另一个 HEAD
stamp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY3
want 0 "publish --only copy" $MOZI publish -t "$O" --profile core --only copy
if grep -q deadbeef "$O/.mozi/publish.json"; then ok "--only copy 没动 skills 段"; else bad "--only copy 没动 skills 段" "skills 段被覆盖了"; fi

echo
printf 'smoke: %d 项通过，%d 项失败\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
