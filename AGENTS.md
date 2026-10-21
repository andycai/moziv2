# 代理初始化

执行任何操作前，先读 [`docs/mozi/AGENTS.md`](docs/mozi/AGENTS.md)。

<!-- seed:cut -->
## 维护墨子仓库本身

改 `skills/**`、`docs/mozi/**`、`mozi.py` 或 `manifest.json` 前先跑完三条：

```bash
python3 docs/mozi/scripts/check.py            # 知识层形态
python3 mozi.py status -t <目标目录>           # 清单与文件双向一致
python3 -m unittest discover -s tests         # 发布面与发布器的行为
```

墨子仓库把这四条自检（frontmatter、行数、触发表双向索引、相对链接）做成了 `tests/test_release_surface.py`（随仓库走，不随技能发布）：在本仓库跑 `python3 -m unittest discover -s tests`；目标项目没有它，按这四条逐项核。
<!-- /seed:cut -->
