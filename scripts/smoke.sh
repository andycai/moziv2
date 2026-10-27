#!/usr/bin/env bash
# 发布链冒烟：把「可复跑的回归」从 CI YAML 里挪出来，本地与 CI 跑同一份。
#
# 用法：scripts/smoke.sh [--verbose]
#
# 逐段覆盖：旧单根链、publish 两个根、单条 status 能绿、目标侧改动、
# 上游落后、技能指向别的 checkout、--dry-run/--no-stamp/--harness/--only、
# 各类写入失败（不能退出 0）、坏掉的版本戳、用户自己的 skills/ 不被占、
# 旧布局识别的两个方向。
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
# MOZI_OVERRIDE 供 scripts/mutation_check.sh 指向被注入缺陷的副本
MOZI=${MOZI_OVERRIDE:-python3 $ROOT/mozi.py}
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

# hasre <说明> <ERE>：$OUT 里必须有一行匹配；用于按行首状态列断言，
# 免得「摘要行列出全部状态名」让任何一次运行都算命中
hasre() {
    local label=$1 pattern=$2
    if printf '%s\n' "$OUT" | grep -qE -- "$pattern"; then ok "$label"; else
        bad "$label" "没有行匹配 /$pattern/：$(printf '%s' "$OUT" | tail -4 | tr '\n' '|')"
    fi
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
if [ -L "$P/.agents/skills/mozi-mode" ]; then ok "技能落在 .agents/skills/"; else bad "技能落在 .agents/skills/" "$(find "$P/.agents" -maxdepth 2 2>&1 | tr '\n' ' ')"; fi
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
hasre "报 local-modified" "^local-modified +docs/mozi/AGENTS\\.md"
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
hasre "报 upstream-newer" "^upstream-newer +docs/mozi/AGENTS\\.md"
want 0 "publish 追上" $MOZI publish -t "$P" --profile core
want 0 "追上后 status 绿" $MOZI status -t "$P"

echo "== 6. 技能链指向别的 checkout → checkout-mismatch，退出 1"
mkdir -p "$TMP/elsewhere/skills/mozi-mode"
: >"$TMP/elsewhere/skills/mozi-mode/SKILL.md"
rm "$P/.agents/skills/mozi-mode"
ln -s "$TMP/elsewhere/skills/mozi-mode" "$P/.agents/skills/mozi-mode"
want 1 "status 报别的 checkout" $MOZI status -t "$P"
hasre "报 checkout-mismatch" "^checkout-mismatch +skills/mozi-mode -> "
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
slot = next(iter(data["harnesses"]))  # 戳按 harness 分槽，篡改要落在那一槽里
data["harnesses"][slot]["skills"]["mozi-mode"]["head"] = "deadbeef"  # 假装上一次是另一个 HEAD
stamp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY3
want 0 "publish --only copy" $MOZI publish -t "$O" --profile core --only copy
if grep -q deadbeef "$O/.mozi/publish.json"; then ok "--only copy 没动 skills 段"; else bad "--only copy 没动 skills 段" "skills 段被覆盖了"; fi

echo "== 10. 写入失败不写戳、退出非 0（P1：不能把「没发出去」记成「已发布」）"
W="$TMP/wfail"
mkdir -p "$W"
want 0 "publish 建基线" $MOZI publish -t "$W" --profile core
printf '\n本地改动\n' >>"$W/docs/mozi/AGENTS.md"
chmod 444 "$W/docs/mozi/AGENTS.md"
want 1 "managed 不可写时 publish 退出 1" $MOZI publish -t "$W" --profile core
has "报写入失败" "项写入失败；版本戳未写入"
chmod 644 "$W/docs/mozi/AGENTS.md"
want 0 "可写后 publish 恢复" $MOZI publish -t "$W" --profile core

echo "== 11. 版本戳坏掉时降级但不静默覆盖（P1/P2）"
S="$TMP/stamp"
mkdir -p "$S"
want 0 "publish 建基线" $MOZI publish -t "$S" --profile core
python3 - "$S" <<'PY3'
import json, sys
from pathlib import Path
stamp = Path(sys.argv[1]) / ".mozi/publish.json"
data = json.loads(stamp.read_text(encoding="utf-8"))
data["schema"] = 99
stamp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY3
want 0 "status 在戳不认时仍能判定" $MOZI status -t "$S"
has "说出戳被忽略" "版本戳被忽略"
want 1 "publish 拒绝覆盖不认的戳" $MOZI publish -t "$S" --profile core
has "拒绝理由写明 schema" "本版认 1..2"
if grep -q '"schema": 99' "$S/.mozi/publish.json"; then ok "原戳没被覆盖"; else bad "原戳没被覆盖" "戳被改写了"; fi
printf '{ not json' >"$S/.mozi/publish.json"
want 0 "status 在戳是非法 JSON 时仍能判定" $MOZI status -t "$S"
hasre "非法 JSON 也说出来" "^warn: 版本戳被忽略"

echo "== 12. 用户自己的 skills/ 不被当成技能根（P2）"
U="$TMP/userproj"
mkdir -p "$U/skills/myapp"
: >"$U/skills/myapp/main.py"
ln -s /nonexistent-target "$U/skills/stale-link"
# 退出 1 是对的：这个项目还没有知识层，status 报 missing 而不是跑去建链接
want 1 "status 在用户 skills/ 上只报缺知识" $MOZI status -t "$U"
hasre "技能根落 .agents" "^roots: .*harness=.*\\.agents"
# 用 -L：-e 会跟随符号链接，失效链接在 -e 下恒为假，会让这条断言永远通不过
if [ -L "$U/skills/stale-link" ]; then ok "没碰用户 skills/ 里的失效链接"; else bad "没碰用户 skills/ 里的失效链接"; fi
want 0 "publish 后用户 skills/ 仍是自己的" $MOZI publish -t "$U" --profile core
if [ -f "$U/skills/myapp/main.py" ] && [ -L "$U/skills/stale-link" ]; then ok "publish 没写进用户 skills/"; else bad "publish 没写进用户 skills/"; fi

echo "== 13. 无旧戳时 --only 不凭空造指纹（P2）"
N="$TMP/nostamp"
mkdir -p "$N"
want 0 "publish --only copy" $MOZI publish -t "$N" --profile core --only copy
if grep -q '"skills"' "$N/.mozi/publish.json"; then bad "--only copy 没造 skills 段" "skills 段出现了"; else ok "--only copy 没造 skills 段"; fi

echo "== 13b. 拷贝摘要要报出 seeded 保留数（否则 15 项的发布看起来只有 8 项）"
K="$TMP/kept"
mkdir -p "$K"
want 0 "publish 建基线" $MOZI publish -t "$K" --profile core
want 0 "幂等再发布" $MOZI publish -t "$K" --profile core
hasre "摘要含 seeded 保留" "^拷贝: 0 项，跳过 8 项，seeded 保留 8 项"

echo "== 13c. 自发布（源与目标是同一份）不报假 stale"
# 用本仓库自己当目标：seeded 条目的「目标副本」就是模板本身，含 seed:cut 块，
# 拿它跟剪裁后的文本比会恒报「上游模板已变」
want 0 "publish -t . --harness .agents --dry-run" $MOZI publish -t "$ROOT" --harness .agents --profile all --dry-run
hasre "seeded 报 skip 而不是 stale" "skip: .*（源与目标同一份：自发布，seeded 不适用）"
if printf '%s' "$OUT" | grep -qF "stale:"; then bad "自发布没有 stale 假警报" "出现了 stale:"; else ok "自发布没有 stale 假警报"; fi

echo "== 13d. 多个 harness：一条 status 判完全部（多 harness 门禁）"
M="$TMP/multi"
mkdir -p "$M"
want 0 "publish --harness .agents" $MOZI publish -t "$M" --harness .agents --profile core
want 0 "publish --harness .claude" $MOZI publish -t "$M" --harness .claude --profile core
slots=$(python3 -c "import json,sys;print(','.join(sorted((json.load(open(sys.argv[1])).get('harnesses') or {}))))" "$M/.mozi/publish.json" 2>&1)
if [ "$slots" = ".agents,.claude" ]; then ok "戳同时记下两个 harness"; else bad "戳同时记下两个 harness" "$slots"; fi
want 0 "不带 --harness 的 status 两个都绿" $MOZI status -t "$M"
hasre "报出两个 harness" "^roots: .*\\.agents.*\\.claude"
# 核心：只弄坏其中一个，不带 --harness 的门禁必须变红
rm "$M/.claude/skills/mozi-mode"
want 1 "弄坏 .claude 后不带 --harness 也红" $MOZI status -t "$M"
hasre "指名是哪个 harness 漂移" "^missing +\\[\\.claude\\] skills/mozi-mode"
want 0 "publish --harness .claude 修回" $MOZI publish -t "$M" --harness .claude --profile core
want 0 "修回后两个都绿" $MOZI status -t "$M"
# 反向：弄坏 .agents，同样必须红
rm "$M/.agents/skills/mozi-mode"
want 1 "弄坏 .agents 后不带 --harness 也红" $MOZI status -t "$M"
want 0 "publish --harness .agents 修回" $MOZI publish -t "$M" --harness .agents --profile core
want 0 "再修回后两个都绿" $MOZI status -t "$M"

echo "== 13d2. 戳里记的 profile 让「少了一个技能」也被发现"
# 按 engineering 发布后删掉其中一个：记着 profile 时它会报 missing；改成从链接
# 反推，剩下的 1 条恰好等于 core profile，漂移就被误判成「降级成 core」而全绿。
P2="$TMP/profiletruth"
mkdir -p "$P2"
want 0 "publish --harness .agents --profile engineering" $MOZI publish -t "$P2" --harness .agents --profile engineering
rm "$P2/.agents/skills/mozi-improve"
want 1 "删掉一个技能后 status 变红" $MOZI status -t "$P2"
# 单槽时不加 [槽] 前缀，只有多槽才加：断言按实际的单槽格式写
hasre "指名少的是哪一个" "^missing +skills/mozi-improve"
hasre "profile 仍是戳里记的 engineering" "^profile: engineering"

echo "== 13e. 旧 schema 1 的戳仍能读（不报错、不丢判定）"
S1="$TMP/schema1"
mkdir -p "$S1"
want 0 "publish 建基线" $MOZI publish -t "$S1" --harness .agents --profile core
python3 - "$S1" <<'PY3'
import json, sys
from pathlib import Path
path = Path(sys.argv[1]) / ".mozi/publish.json"
data = json.loads(path.read_text(encoding="utf-8"))
harness = next(iter(data["harnesses"]))
entry = data["harnesses"][harness]
legacy = {
    "schema": 1,
    "version": data["version"],
    "manifest_schema": data.get("manifest_schema"),
    "published_at": data["published_at"],
    "source": data["source"],
    "source_head": data["source_head"],
    "source_dirty": data["source_dirty"],
    "profile": entry["profile"],
    "roots": {"project": ".", "harness": harness},
    "managed": data["managed"],
    "seeded": data["seeded"],
    "skills": entry["skills"],
}
path.write_text(json.dumps(legacy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY3
want 0 "schema 1 的戳能读" $MOZI status -t "$S1"
hasre "schema 1 不报被拒" "^publish: "
if printf '%s' "$OUT" | grep -qF "版本戳被忽略"; then bad "schema 1 不报被拒" "报了被忽略"; else ok "schema 1 不报被拒"; fi
# schema 1 也保住了三方比对的能力：改目标文件必须报 local-modified
printf '\n本地改动\n' >>"$S1/docs/mozi/AGENTS.md"
want 1 "schema 1 仍能判 local-modified" $MOZI status -t "$S1"
hasre "schema 1 报 local-modified" "^local-modified +docs/mozi/AGENTS\\.md"

echo "== 13f. 槽的推定与绑定不越界（C 的 4 条 P1/P2）"
# F1: 只接过 .claude 的目标，不带 --harness 不能凭空在 .agents 建第二套
C1="$TMP/claudeonly"
mkdir -p "$C1"
want 0 "publish --harness .claude" $MOZI publish -t "$C1" --harness .claude --profile core
want 0 "不带 --harness 再发布" $MOZI publish -t "$C1" --profile core
hasre "推定到戳里最近的那一槽" "^roots: .*harness=.*\\.claude"
if [ -e "$C1/.agents" ]; then bad "没凭空建 .agents" "$C1/.agents 被建出来了"; else ok "没凭空建 .agents"; fi
# F2: 用户自己的 .claude/skills 不算墨子的槽
# 关键是**先建成一个只记 .agents 的戳**：没有戳时 resolve_harnesses 在「无槽」
# 分支就早退，兜底扫描与 is_ours 根本不会执行，断言会空跑通过（C 第 2 轮 P2-6）。
C2="$TMP/usercalude"
mkdir -p "$C2/.claude/skills/mytool"
: >"$C2/.claude/skills/mytool/SKILL.md"
want 0 "先给 C2 建一个只记 .agents 的戳" $MOZI publish -t "$C2" --harness .agents --profile core
slots2=$(python3 -c "import json,sys;print(','.join(sorted(json.load(open(sys.argv[1]))['harnesses'])))" "$C2/.mozi/publish.json" 2>&1)
if [ "$slots2" = ".agents" ]; then ok "戳里只有 .agents 一槽"; else bad "戳里只有 .agents 一槽" "$slots2"; fi
want 0 "status 不把用户 .claude 当槽（只判 .agents 时全绿）" $MOZI status -t "$C2"
if printf '%s' "$OUT" | grep -q "\.claude"; then bad "不把用户目录当槽" "输出里提到了 .claude"; else ok "不把用户目录当槽"; fi
if [ -L "$C2/.claude/skills/mozi-mode" ]; then bad "没往用户 harness 塞技能"; else ok "没往用户 harness 塞技能"; fi
# 反向：如果兜底扫描真被执行过（is_ours 失效），这里会多出 .claude 槽并报 missing
slots2b=$(python3 -c "import json,sys;print(','.join(sorted(json.load(open(sys.argv[1]))['harnesses'])))" "$C2/.mozi/publish.json" 2>&1)
if [ "$slots2b" = ".agents" ]; then ok "发布后戳里仍然只有 .agents"; else bad "发布后戳里仍然只有 .agents" "$slots2b"; fi
# F3: 两槽 profile 不同时，顶层 profile 稳定取最近那槽（不随哈希漂）
C3="$TMP/mixedprofile"
mkdir -p "$C3"
want 0 "publish .agents core" $MOZI publish -t "$C3" --harness .agents --profile core
want 0 "publish .claude engineering" $MOZI publish -t "$C3" --harness .claude --profile engineering
want 0 "status 混合 profile" $MOZI status -t "$C3"
first=$(printf '%s' "$OUT" | grep -m1 '^profile:')
want 0 "再判一次" $MOZI status -t "$C3"
second=$(printf '%s' "$OUT" | grep -m1 '^profile:')
if [ "$first" = "$second" ] && printf '%s' "$first" | grep -q "engineering"; then
    ok "顶层 profile 稳定且取最近槽"
else bad "顶层 profile 稳定且取最近槽" "$first vs $second"; fi
# F4: --harness 不许指到项目根之外（槽键会写进目标仓库的戳）
C4="$TMP/outside"
mkdir -p "$C4/proj"
want 2 "--harness ../shared 报用法错误" $MOZI publish -t "$C4/proj" --harness ../shared --profile core
has "理由写明必须在项目根之内" "必须在项目根之内"
want 0 "项目内的 --harness 仍可用" $MOZI publish -t "$C4/proj" --harness .claude --profile core

echo "== 13g. 旧形状戳 / 残缺戳 / 越界 harness（C 第 2 轮 3 条 P1）"
# P1-1: 戳里 roots 没有 harness 且只有一个槽 -> 必须沿用那一槽，不能凭空建 .agents
D1="$TMP/oldshape"
mkdir -p "$D1"
want 0 "publish --harness .claude" $MOZI publish -t "$D1" --harness .claude --profile core
python3 - "$D1" <<'PY3'
import json, sys
from pathlib import Path
p = Path(sys.argv[1]) / ".mozi/publish.json"
d = json.loads(p.read_text(encoding="utf-8"))
d["roots"] = {"project": "."}  # 旧形状：没有 harness
p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
PY3
want 0 "旧形状戳上不带 --harness 发布" $MOZI publish -t "$D1" --profile core
hasre "仍沿用唯一的那一槽" "^roots: .*harness=.*\\.claude"
if [ -e "$D1/.agents" ]; then bad "没凭空建 .agents" "$D1/.agents 被建出来了"; else ok "没凭空建 .agents"; fi
# P1-2: schema 1 且 roots 没有 harness -> 不许当旧单根，技能不能写进项目根 skills/
D2="$(mktemp -d)/proj"
mkdir -p "$D2/skills/user-tool" "$D2/.mozi"
printf '%s' '{"schema":1,"version":"6.0.0","manifest_schema":6,"published_at":"x","source":"/x","source_head":"deadbeef","source_dirty":false,"profile":"core","roots":{"project":"."},"managed":{},"seeded":{},"skills":{}}' >"$D2/.mozi/publish.json"
# 退出 1 是对的（这项目还没有知识层）；要断言的是不抛栈、且落点不是项目根
want 1 "残缺 schema1 戳上 status 只报缺知识" $MOZI status -t "$D2"
if printf '%s' "$OUT" | grep -q "Traceback"; then bad "status 没有抛栈" "$(printf '%s' "$OUT" | tail -3 | tr '\n' '|')"; else ok "status 没有抛栈"; fi
hasre "落点不是项目根" "^roots: .*harness=.*\\.agents"
want 0 "残缺 schema1 戳上 publish" $MOZI publish -t "$D2" --profile core
if [ -L "$D2/skills/mozi-mode" ]; then bad "没写进用户 skills/" "$D2/skills 被塞了墨子技能"; else ok "没写进用户 skills/"; fi
hasre "落点是 .agents 而不是项目根" "^roots: .*harness=.*\\.agents"
# P2-5: 戳里记的 harness 越界 -> 用法错误，且一行都不写
D3="$(mktemp -d)"
mkdir -p "$D3/proj/.mozi"
printf '%s' '{"schema":2,"roots":{"project":".","harness":"../escaped"},"harnesses":{"../escaped":{"profile":"core","skills":{}}},"managed":{},"seeded":{},"version":"6.0.0"}' >"$D3/proj/.mozi/publish.json"
want 2 "戳里 harness 越界报用法错误" $MOZI publish -t "$D3/proj" --profile core
has "理由写明在项目根之外" "在项目根之外"
if [ -e "$D3/escaped" ]; then bad "没在项目外建链接" "$D3/escaped 存在"; else ok "没在项目外建链接"; fi
# P1-3: --project 与 -t 相同时不该退化成单槽
D4="$TMP/sameproject"
mkdir -p "$D4"
want 0 "publish .agents" $MOZI publish -t "$D4" --harness .agents --profile core
want 0 "publish .claude" $MOZI publish -t "$D4" --harness .claude --profile core
rm "$D4/.agents/skills/mozi-mode"
want 1 "--project 等于 -t 时仍判全部槽" $MOZI status -t "$D4" --project "$D4"

echo "== 14. 写入失败一律非 0 退出（P1：不能打一堆 error 还退出 0）"
F="$TMP/fail"
mkdir -p "$F"
want 0 "publish 建基线" $MOZI publish -t "$F" --profile core
# 14a 目录建不出来
rm -rf "$F/.mozi/handoff"
chmod 555 "$F/.mozi"
want 1 "目录建不出时 publish 退出 1" $MOZI publish -t "$F" --profile core
chmod 755 "$F/.mozi"
# 14b copy 写不进去
printf '\n改\n' >>"$F/docs/mozi/AGENTS.md"
chmod 444 "$F/docs/mozi/AGENTS.md"
want 1 "copy 写失败退出 1" $MOZI copy -t "$F"
chmod 644 "$F/docs/mozi/AGENTS.md"
# 14c link 删不掉旧条目
mkdir -p "$TMP/other/skills/mozi-mode"
: >"$TMP/other/skills/mozi-mode/SKILL.md"
rm -f "$F/.agents/skills/mozi-mode"
ln -s "$TMP/other/skills/mozi-mode" "$F/.agents/skills/mozi-mode"
chmod 555 "$F/.agents/skills"
want 1 "link 删不掉旧条目时退出 1" $MOZI link -t "$F/.agents" --force
chmod 755 "$F/.agents/skills"

echo "== 15. -t 技能根 + --project 知识根（USAGE 主推的布局）"
G="$TMP/split"
mkdir -p "$G/.claude"
want 0 "publish -t .claude --project ." $MOZI publish -t "$G/.claude" --project "$G" --profile core
hasre "roots 认两个根" "^roots: .*harness=.*\\.claude（--project 与 -t 分开）"
if [ -L "$G/.claude/skills/mozi-mode" ] && [ -f "$G/docs/mozi/AGENTS.md" ]; then
    ok "技能在 .claude/skills、知识在项目根"
else bad "技能在 .claude/skills、知识在项目根" "$(find "$G" -maxdepth 2 2>&1 | tr '\n' ' ')"; fi
want 0 "status 复判同一组根" $MOZI status -t "$G/.claude" --project "$G"

echo "== 16. 旧布局识别的两个方向"
# 正方向：用户 skills/ 里那条链接长得像 skills/a/b，但落点不是墨子 checkout → 不能认
L1="$TMP/fakepkg"
mkdir -p "$L1/skills/ui/button" "$TMP/userlike/skills"
ln -s "$L1/skills/ui/button" "$TMP/userlike/skills/button"
want 1 "误伤构造：不认成旧单根" $MOZI status -t "$TMP/userlike"
hasre "仍然落到 .agents" "^roots: .*harness=.*\\.agents"
# 反方向：真 v1 目标但 checkout 没了（链接全失效）→ 仍要认成旧单根
L2="$TMP/oldharness/.agents"
mkdir -p "$L2/skills"
ln -s "$TMP/gone/skills/mozi/mozi-mode" "$L2/skills/mozi-mode"
want 1 "漏判构造：全失效仍认旧单根" $MOZI status -t "$L2"
hasre "认成旧单根布局" "^roots: .*旧单根布局"

echo
printf 'smoke: %d 项通过，%d 项失败\n' "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ]
