# 代理初始化

执行任何操作前，先读 [`docs/mozi/AGENTS.md`](docs/mozi/AGENTS.md)。

<!-- seed:cut -->
## 维护墨子仓库本身

改 `skills/**`、`docs/mozi/**`、`mozi.py` 或 `manifest.json` 后跑完三条：

```bash
grep -rn "check\.py\|gate\.py\|tests/" docs skills/mozi README.md   # 不该再有指向已删机制的死引用
python3 -m py_compile mozi.py                                        # 发布器语法
T=$(mktemp -d) && python3 mozi.py link -t "$T" --profile core \
  && python3 mozi.py copy -t "$T" && python3 mozi.py status -t "$T"  # 发布链端到端
```

本仓库没有 `tests/`，也没有自检脚本。这三条就是可复跑的全部回归：第一条防死引用，第二条防语法，第三条跑通发布链并让 `status` 判清单与文件的双向一致。改动必须在回复里附上这三条的真实输出。
<!-- /seed:cut -->
