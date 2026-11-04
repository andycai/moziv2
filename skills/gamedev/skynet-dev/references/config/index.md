# 配置与启动

读它的时机：首次拉起节点、改端口/线程/日志、或排查"服务找不到脚本"。

启动方式只有一个：`./skynet <config 文件>`。配置是一个 Lua 片段，逐行 `key = value`，可用 `include "other"` 拆分，值里写 `$ENV_NAME` 会被环境变量替换。

## 关键配置项

| 键 | 说明 |
| --- | --- |
| `thread` | worker 线程数，一般取核数；不是服务数量上限 |
| `root` | 相对路径的根，先设它再用 `root.."service/?.lua"` |
| `harbor` | 本节点 id，`0` = 单节点模式 |
| `address` | 本节点内部监听地址；端口冲突会让第二个节点起不来 |
| `master` / `standalone` | 集群中心地址 / 本节点是否提供中心 |
| `start` | 启动脚本名，相对 `luaservice` 搜索 |
| `bootstrap` | 引导服务，默认 `"snlua bootstrap"`，一般不动 |
| `luaservice` | 服务脚本搜索路径（`?.lua`，分号分隔） |
| `lualoader` | Lua 模块加载器，默认 `lualib/loader.lua` |
| `lua_path` / `lua_cpath` | `require` 的搜索路径 |
| `cpath` | C 服务 `.so` 的搜索路径 |
| `snax` | 遗留 snax 服务的搜索路径 |
| `cluster` | 集群节点名 → 地址的 Lua 文件；也可运行时 `cluster.reload` |
| `logger` | 日志服务名；`nil` 时输出到控制台 |
| `logpath` | 日志文件目录（配合 `logger`） |
| `profile` | 是否统计每服务 CPU 时间，默认开，影响少量性能 |
| `daemon` | 写 pid 文件并后台运行；需同时配置 `logger` |
| `preload` | 每个 Lua 服务加载前执行的脚本，慎用（全局污染） |

## 最小可用配置

见 [../../templates/config](../../templates/config)。要点：`root` 必须在其它路径之前赋值，`start` 与 `luaservice` 要能对上，`address` 端口不要和别的进程撞。

## 常见启动失败

| 现象 | 先查 |
| --- | --- |
| `Can't load .../xxx.lua` | `luaservice` 少了一段路径，或 `start` 名字写错 |
| 起来后立刻退出 | `start` 脚本里 `skynet.exit()` 之前没有拉起任何常驻服务 |
| 端口占用 / `bind error` | `address` 或 `standalone` 端口被别人占着 |
| 无日志 | `logger` 配了服务名但该服务没启动；`daemon` 模式下没有日志文件 |
| 第二个节点连不上 | 两节点 `address` 相同、`master` 指错、`harbor` 重复 |

## 运行期改配置

`skynet.getenv(key)` 读、`skynet.setenv(key, value)` 写（只在本节点内生效，不持久化）。改完不需要重启就能被后续读取者看到——正因为如此，运行期改配置是漂移的常见来源：改完要同步配置文件，否则重启即回滚。

## 下一步

- 配置项与代码的对应关系自检 → [config-check.md](config-check.md)
- 集群四字段的组合 → [../cluster/index.md](../cluster/index.md)
