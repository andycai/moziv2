# 代理初始化

执行任何操作前，先读 [`docs/mozi/AGENTS.md`](docs/mozi/AGENTS.md)。

<!-- seed:cut -->
## 维护墨子仓库本身

改 `skills/**`、`docs/mozi/**`、`mozi.py` 或 `manifest.json` 后跑完三条：

```bash
grep -rnE 'chec[k]\.py|gat[e]\.py|test[s]/' skills docs/mozi --include=*.md \
  | grep -vE 'agent-notes|docs/mozi/local/'                          # 活文档不许指向已删机制
python3 -m py_compile mozi.py                                       # 发布器语法
./scripts/smoke.sh                                                  # 发布链冒烟（CI 跑同一份）
./scripts/mutation_check.sh                                         # 证明冒烟里的断言真会红
```

本仓库没有 `tests/`。这三条就是可复跑的全部回归：第一条防死引用，第二条防语法，第三条在临时目录里跑通
`publish` 的两个根、版本戳、三种漂移状态、`--dry-run` 与旧单根链。改动必须在回复里附上这三条的真实输出。
<!-- /seed:cut -->
