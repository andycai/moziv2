# 代理初始化

执行任何操作前，先读 [`docs/mozi/AGENTS.md`](docs/mozi/AGENTS.md)。

<!-- seed:cut -->
## 维护墨子仓库本身

改 `skills/**`、`docs/mozi/**`、`mozi.py` 或 `manifest.json` 后跑完这两条：

```bash
grep -rnE 'chec[k]\.py|gat[e]\.py|test[s]/' skills docs/mozi --include=*.md \
  | grep -vE 'agent-notes|docs/mozi/local/'                          # 活文档不许指向已删机制
python3 -m py_compile mozi.py                                       # 发布器语法
```

本仓库没有 `tests/`，也没有冒烟脚本。这两条就是可复跑的全部检查：第一条防死引用，第二条防语法。
**发布器的行为没有自动化回归**——改 `mozi.py` 必须自己在临时目录里跑一遍受影响的路径
（`publish` 的两个根、版本戳、四种漂移状态、`--dry-run`、`--only`、写入失败不写戳），把命令与输出附在回复里。
<!-- /seed:cut -->
