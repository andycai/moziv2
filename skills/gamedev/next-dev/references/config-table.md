# 配置表：Luban 源、生成物、运行时加载

**读它的时机**：加/改一张表、加载报「缺少配置表」、表名对不上、要分桶、`Game.Config` 命名空间问题。
**不要读它**：只是读一张已有表的数据 —— 直接看 `Assets/Game.HotUpdate/Config/` 的访问器。

唯一规范是 `docs/CodeAndAssetLayout.md` 第 9 节；本文件只给顺序与最容易错的三处名字。

## 流水线

```text
Configs/                                  # 唯一数据源（入库）
├── luban.conf                            # groups / targets / 输出目录
├── Defines/schema.xml                    # enum / bean / table 的唯一声明处
└── Excel/<表名>.xlsx                      # 一模块一个表文件
        │ tools/config/gen.sh [--check]
        ├──> UnityProject/Assets/Game.Res/Config/<module>_<表名小写>.bytes   # 表字节（Config 包，原生文件）
        └──> UnityProject/Assets/Game.HotUpdate/Config/Generated/[<target>/]  # 表类型（热更程序集）
```

- `Configs/` 是唯一源：禁止直接改 `Game.Res/Config/*.bytes`，禁止在别处放 xlsx。
- 表字节不进 AssetBundle：改一张表只重发 `Config` 包，字节级 diff 可审查。
- 生成代码与源表同一提交；调试用 `.json` 只落 `tools/_out/`，不入库。

## 三处必须逐字一致的名字

| 位置 | 例子 | 改错的表象 |
| --- | --- | --- |
| `schema.xml` 的 `<module name="config">` | `config` | 产物文件名变，运行时找不到 |
| 生成代码里的 `loader("<表名>")` | `loader("config_tbitem")` | 表未加载 |
| `Game.Res/Config/` 下的文件名 | `config_tbitem.bytes` | 表未加载 |
| 桶声明里的表名（分桶时） | `config_tbitem` | 某个桶永远加载失败 |

表名带 `Tb` 前缀（`TbItem`）、bean 名不带；两者同名时 Luban 报 `type:'…' is duplicated`。

## 新增一张表（顺序固定）

1. `Configs/Defines/schema.xml` 写 `bean`（必须有 `id`）与 `table`；要分桶时加 `group=`。
2. `Configs/Excel/<表名>.xlsx`：`##var` 行、`##type` 行、`##` 注释行，之后才是数据。
3. `tools/config/gen.sh`；产物应出现在 `Game.Res/Config/` 与 `Config/Generated/`。
4. 分桶时把表名登记进桶清单（当前单桶，不需要）。
5. 编译客户端确认生成代码可引用；`ConfigLoadResult.Ok` 才是「表真的读到了」的判据。

跳过第 4 步（分桶后）的表象是运行时「缺少配置表：<表名>」。

## 生成代码的命名空间

- 形如 `<根命名空间>.Config`（当前 `Game.Config`）；分桶时 `<根命名空间>.Config.<桶名>`。
- **不能落在 `Game.HotUpdate.*` 下**：那棵树里有 `Game.HotUpdate.System`，会把生成代码里的 `System.Collections` 遮蔽成 CS0234。
- 生成代码目录单桶平铺在 `Config/Generated/`，多桶每个 target 一个子目录。手写访问器放 `Config/` 根，不与 `Generated/` 混放。

## 运行期加载

```text
GameApp.InitializeAsync
  → ConfigPrelude.LoadStartupBucketsAsync(ITableSource)     # 热更侧决定「启动期要哪些桶」
       ITableSource.LoadBytesAsync(表名) → byte[]（缺表返回 null，不抛）
       ConfigLoadResult.CreateReader() → Func<string, ByteBuf>
       new Game.Config.Tables(reader)                        # Luban 生成的管理器
```

- `ConfigBucket` 是 schema `group` 的运行时镜像：改 schema 的 group 而不改桶清单，表现是「某个桶永远加载失败」。
- `ByteBuf` 每次新建：Luban 会推进读指针，复用同一实例会让第二次读从表尾开始。
- 桶的划分在热更侧决定，`Game.AOT` 不该知道启动要读哪些表。
- 业务代码只走 `Config/` 的访问器；禁止直接解析 bytes 或读 `Resources`。

## 版本成对

`tools/luban/`（入库的 CLI）必须与 `com.code-philosophy.luban` 包版本匹配。错配不报编译错，表象是运行时解析表就崩。升级 = 替换整个 `tools/luban/` 目录 + 改 `manifest.json` 的包版本，同一次变更。

## 判据

```bash
tools/config/gen.sh --check     # 能生成、不写产物；生成物为空时脚本非 0 退出
tools/config/gen.sh             # 真生成：检查 *.bytes 与 Generated/ 的 diff 只含预期变化
```

`gen.sh` 的检查只证明「能生成」，不证明「表被读到」——后者要么跑客户端启动链看 `ConfigLoadResult.Ok`，要么在 EditMode 用例里直接构造 `Tables(reader)`。改 schema 后先跑 `--check` 比读 Luban 文档快：它把语法错误定位到行（`type:'x' is duplicated`、`list#sep=` 会被读成分隔符）。
