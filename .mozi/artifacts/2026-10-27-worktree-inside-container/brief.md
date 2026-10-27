# 任务简报：切片 worktree 默认落在项目的 `.worktrees/` 容器里

- 状态：实施完成，待 B/C 与门禁
- 目标：`worktree.py create` 默认在当前工程的 `.worktrees/` 目录下建切片；目录不存在就先建；容器缺忽略规则时由工具让容器忽略自己，而不是把切片撒到仓库父目录或替用户改入库的 `.gitignore`。
- 基线：`af37d5b`

## 这次不做（exclude）

- 不改 `check` / `audit` / `status` / `remove` 的判定语义与拒绝原因闭集。
- 不迁移已存在的树外切片目录，不自动改写用户仓库的 `.gitignore`。
- 不动其他会话在改的 `RELAY.md` → `handoff` 迁移。

## 判据

- c1：`create` 默认落点等于 `<仓库根>/.worktrees/<切片ID>`，`location` 字段为 `inside`，`git worktree list` 登记该路径；`--location outside` 才落在 `<仓库父目录>/<仓库名>.worktrees/<切片ID>`
- c2：容器不存在时自动创建；仓库没有忽略容器时工具写 `<仓库根>/.worktrees/.gitignore`，此后 `git status --porcelain` 仍为空，且 `git add -A` 不会把切片当嵌入式仓库提交
- c3：`ignored_by` 说明最终是谁让**这个切片路径**被忽略，以建完后 `git check-ignore -v` 的来源文件判定：仓库规则（`.gitignore`、`.git/info/exclude`、全局排除文件）为 `repository`，容器自己的 `.gitignore` 为 `container`
- c4：容器里已存在的忽略文件从不被覆盖；该文件没让**这个切片路径**被忽略时，`create` 照建、`ignored_by` 报 `none`、`warnings` 说清「此刻 `git add -A` 会把它收成 gitlink」，文件内容与工作区状态不变。判据取「切片路径是否被忽略」而不是「文件是否覆盖整个容器」：仓库规则已排除该切片时用户文件不必覆盖全容器，按旧措辞会把这种正确配置误拒。旧版本在这里拒绝并回滚，现改为警告不阻塞（`ok` 仍为 `true`）
- c5：容器是符号链接、被同名文件占用、或目录不可写时以 `location-not-ignored` 拒绝；`git worktree add` 失败时以 `worktree-unsupported` 拒绝。回滚（两个分支都回滚）：按 `unlock → worktree remove --force → prune → branch -D` 收掉目录、注册与分支；收不干净（目录只读、locked、EBUSY）时 message 列出残留而不是声称已回收
- c6：`python3 -m unittest tests.test_worktree`、`python3 -m unittest tests.test_usage_guide`、`python3 docs/mozi/scripts/check.py`、`python3 tests/parallel_drill.py` 全部通过
- c7：`PARALLEL.md`、`docs/USAGE.md`（§7.4 与排障表）与 `docs/mozi/agent-notes/implemented/process/2026-10-23-parallel-slice-dispatch.md` 的「辅助命令契约」一致描述默认树内容器、`ignored_by` 与新增拒绝条件，不再有「默认树外」的残留表述
