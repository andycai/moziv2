#!/usr/bin/env bash
# 交接文件核对：只判能机械判的三件事，判据质量与措辞归复审。
#   FAIL（退出 1）：文件头缺 `状态截至`；编号未闭合（有 #n 提及但台账无行）；会话悬挂引用
#   WARN（--strict 才退出 1）：反引号里的仓库相对路径取不到（未跟踪 / 不存在）；`#10–16` 这类范围引用
# 用法：check_handoff.sh <交接文件> [--strict]     必须在交接文件所属仓库内运行
set -uo pipefail

file="${1:-}"
strict=0
for arg in "$@"; do [ "$arg" = "--strict" ] && strict=1; done
[ -n "${file}" ] && [ -f "${file}" ] || { echo "用法：check_handoff.sh <交接文件> [--strict]" >&2; exit 2; }
git rev-parse --git-dir >/dev/null 2>&1 || { echo "FAIL 不在 git 仓库内：路径可寻址检查无从判定" >&2; exit 2; }

fails=0
warns=0
fail() { echo "FAIL $*"; fails=$((fails + 1)); }
warn() { echo "WARN $*"; warns=$((warns + 1)); }

grep -q '状态截至' "${file}" || fail "文件头缺 \`状态截至 <SHA>\`（没有它，过期判定没有锚）"

# 围栏代码块里的内容是在**引用**别人的写法（脚本注释、旧文档样本），不是在提任务。
# 不剔掉它们，一份合规交接就会因为贴了一段示例在 --strict 下变红。
body=$(awk '/^[[:space:]]*```/{fence=!fence; next} !fence' "${file}")

# 编号闭合：提及过的 `<ns>#n` 必须有台账行。命名空间**不剥离**——剥了 `improve#1` 与
# `task#1` 会塔缩成同一个 `1`，恰好绕过本节要防的撞号；范围引用先剔掉，端点不是具体提及
# （展开是人做的，见下一条 WARN）。区间允许带命名空间：`#10–16`、`improve#9–#14`、
# `improve#9–improve#14` 都是同一类，否则合规文件会因为最常见的写法被误红。
RANGE='[A-Za-z0-9_-]*#[0-9]+[[:space:]]*[–—―-][[:space:]]*([A-Za-z0-9_-]*#)?[0-9]+'
tokens=$(echo "${body}" | sed -E "s/${RANGE}//g" | grep -oE '[A-Za-z0-9_-]*#[0-9]+' | sort -u)
rows=$(grep -oE '^[[:space:]]*\|[[:space:]]*[A-Za-z0-9_-]*#[0-9]+' "${file}" | grep -oE '[A-Za-z0-9_-]*#[0-9]+' | sort -u)
missing=$(comm -23 <(echo "${tokens}") <(echo "${rows}") | sort -V)
[ -n "${missing}" ] && fail "台账缺行，提及但无行：$(echo "${missing}" | tr '\n' ' ')"

# 范围引用：`#10–16` 判不了哪些编号该有行，交给人展开。
ranges=$(echo "${body}" | grep -oE "${RANGE}" | sort -u | tr '\n' ' ')
[ -n "${ranges}" ] && warn "范围引用需展开成台账行：${ranges}"

# 会话悬挂引用：指向读不到的东西。
suspend=$(echo "${body}" | grep -nE '本次会话|本会话|上一个会话|见会话|会话里的清单' | cut -d: -f1 | tr '\n' ' ')
[ -n "${suspend}" ] && fail "第 ${suspend} 行把判据指向会话——会话不是载体，判据原文进文件或指向已入库路径"

# 路径可寻址：反引号里的仓库相对路径必须至少被一条索引条目覆盖。
# 只认像路径的 token：含 `/`、含字母、且带扩展名或以 `/` 结尾。`10702/8400`（行数比）
# 与 `Release/Destroy`（方法对）因此不报；代价是 `Assets/Samples` 这类无扩展名目录会漏报。
paths=$(grep -oE '`[^`]+`' "${file}" | tr -d '`' \
        | grep -E '^[A-Za-z0-9._/-]+$' | grep '/' | grep -v '^/' | grep -E '[A-Za-z]' \
        | grep -E '\.|/$' | sort -u)
for path in $paths; do
    git ls-files --error-unmatch -- "${path}" >/dev/null 2>&1 && continue
    [ -n "$(git ls-files -- "${path}")" ] && continue   # 目录
    warn "取不到：${path}（未跟踪或不存在；未跟踪等于不存在）"
done

echo "结果：FAIL ${fails}、WARN ${warns}（${file}）"
[ "${fails}" -gt 0 ] && exit 1
[ "${strict}" -eq 1 ] && [ "${warns}" -gt 0 ] && exit 1
exit 0
