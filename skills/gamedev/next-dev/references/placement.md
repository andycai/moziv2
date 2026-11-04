# 放置判定：这段代码/这个资源放哪

**读它的时机**：动手前不确定归属；要新建目录；要判断 AOT 还是热更；要判断进哪个资源包。
**不要读它**：已经知道目标文件，只是改实现。

权威依据是 `docs/CodeAndAssetLayout.md`。本文件只给判定顺序与最常错的分界；两者冲突时以那份为准（并顺手更新它）。

## 判定顺序（四问，问完就停）

```text
Q1 它会被 Unity 导入吗？
   会 → Assets/ 下，继续 Q2
   不会（Excel / FGUI 工程 / 服务端 / 脚本）→ 它对应的是哪个根？
        Configs/  FguiProject/  Server/  skynet/  tools/  docs/

Q2 它是代码吗？
   是 → Q3
   否（图、音、场景、面板、表字节）→ Game.Res 下按收集器归类，见「资源归包」

Q3 它每帧跑、或必须在 AOT 里（框架/平台/反射宿主）？
   是 → Game.AOT（Assets/Game.AOT/Runtime）
   否 → Game.HotUpdate（Assets/Game.HotUpdate/<模块>）—— 默认答案

Q4 只有编辑器会用吗？
   是 → Assets/Editor（构建/出包）或 Game.AOT/Editor（把本工程事实喂给框架）
```

## 代码归属表

| 目标 | 位置 | 判据 |
| --- | --- | --- |
| 业务逻辑、界面、协议处理、配置访问 | `Assets/Game.HotUpdate/<模块>/` | 默认落这里；模块目录见下表 |
| 应用事实（热更入口名、预载名、程序集清单） | `Assets/Game.AOT/Runtime/GameAppProfile.cs` | 框架只通过 `AppProfileRegistry` 读字符串 |
| 编辑器装配（把本工程目录喂给框架） | `Assets/Game.AOT/Editor/GameEditorLayout.cs` | 与 `Game.Editor.Build.GameBuildPaths` 必须一致 |
| 构建/出包/收集器配置 | `Assets/Editor/Build/`（`Game.Editor` 程序集） | 只在编辑器编译 |
| 用例 | `Assets/Tests/Editor/`（`Game.Editor.Tests`）、`Assets/Tests/Runtime/`（`Game.Tests`） | 运行时用例覆盖启动链与注册 |
| 框架机制 | `../next/packages/com.andycai.next/`（外部包） | 见「外部依赖」 |

热更层现存的命名空间即目录（`Assets/Game.HotUpdate/<同名>`）：`Base`（入口）、`Network`、`Config`、`UI`、`World`、`Battle`、`System`、`Debug`、`Proto`（生成物）。

- 新模块先建目录 → 加 `NamespaceMarker.cs`（占位，保住空目录与命名空间）→ 在同一次变更里登记到 `docs/CodeAndAssetLayout.md`。
- `Game.HotUpdate.Debug` 会遮蔽 `UnityEngine.Debug`：在热更层里写 `Debug.Log` 要写全名 `UnityEngine.Debug`（现网代码已经这么干）。
- 生成代码的命名空间不能落在 `Game.HotUpdate.*` 下：`Game.HotUpdate.System` 会把 `System.*` 遮蔽成 CS0234。配置表生成到 `Game.Config`。

## AOT / 热更分界

| 判据 | 归属 |
| --- | --- |
| 每帧执行、性能敏感、平台相关 | `Game.AOT` |
| 会被 HybridCLR 热更替换的业务 | `Game.HotUpdate` |
| 需要被框架按固定全名反射创建 | `Game.HotUpdate`（名字写进 `GameAppProfile`） |

依赖方向单向：`Game.HotUpdate → Next.*`，`Game.AOT → Next.*`；**`Game.AOT` 不得引用 `Game.HotUpdate`**（热更层只能被反射找到）。

## 资源归包（三包）

| 目录 | 包 | 内容 | 规则 |
| --- | --- | --- | --- |
| `Assets/Game.Res/{Entity,Scene,Effect,Audio,UIPanel...}` | `Art` | 常规资源 | 地址 = 文件名，全包唯一 |
| `Assets/Game.Res/Config/*.bytes` | `Config` | 表字节（原生文件） | 只由 `tools/config/gen.sh` 写 |
| `Assets/Game.Res/Code/*` | `Code` | 热更 DLL + AOT 元数据 | 只由构建流程写 |

放错目录的症状在 `docs/CodeAndAssetLayout.md` 7.5 的自查表里；不要用 `Resources.Load` 兜底。

## 外部依赖（不是本工程的一部分）

| 路径 | 归属 | 要改它怎么办 |
| --- | --- | --- |
| `packages/manifest.json` 里所有 `file:` 依赖 | 兄弟仓库（`next/`、`nextasset/`、`nexttask/`、`unipackages/`、`unity/`） | 改那个仓库并提交，再升 `manifest.json`；不要在本仓库就地覆盖 |
| `tools/luban/`、`tools/fantasy-exporter/` | 第三方发行包 | 整目录替换，版本与包版本成对 |
| `skynet/engine/`、`skynet/luaclib/` | 按 commit 取用的上游（不入库） | 改 pin 后重跑 `tools/skynet/sync-engine.sh` / `skynet/build.sh` |

`file:` 路径按工作树深度变化：本机用 `../unity` 这类同级符号链接把主树与 `.worktrees/<名>/` 拉平，manifest 因此只有一份写法。

## 新增/删除目录的收尾

1. 同一次变更更新 `docs/CodeAndAssetLayout.md` 的目录表与对应 2.x/5.x 小节。
2. 不建空目录占位：目录的前提是它要处理的东西已经存在（否则得到一个一跑就退 1 的死脚本）。
3. 不新开 `scripts/` 这类等价根；自研脚本按任务放 `tools/<任务>/`，入口名固定 `gen.sh` / `build.sh` / `<校验名>.sh`。
