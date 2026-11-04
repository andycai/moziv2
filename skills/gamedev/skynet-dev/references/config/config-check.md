# 配置复审清单

读它的时机：改启动配置、加节点、或新增依赖环境变量的项之后。

- [ ] `root` 在其它路径拼接之前赋值；路径项不依赖当前工作目录。
- [ ] `thread`、`address`、`harbor`、`master`、`standalone` 五个字段组合符合节点角色（详见 [../cluster/index.md](../cluster/index.md)）。
- [ ] 两个节点的 `address` / `harbor` 不重复，端口在全机器上唯一。
- [ ] `start` 脚本存在于 `luaservice` 的某个搜索路径里，且它拉起的是常驻服务。
- [ ] `luaservice` / `lua_path` / `cpath` / `snax` 覆盖了项目里所有 `newservice` / `require` 的目标。
- [ ] `logger` 指向真实存在的日志服务；`daemon` 模式下 `logpath` 可写。
- [ ] 敏感项（数据库密码、内部地址）来自环境变量或外部文件，不进仓库。
- [ ] 环境变量替换写法 `$VAR` 的变量在部署环境里确实存在，缺失时有默认值或显式报错。
- [ ] `profile` 的开关与观测需求一致（关掉后 `stat("cpu")` 无意义）。
- [ ] 配置文件本身不包含业务逻辑（除 `include` 与简单计算外）。
- [ ] 运行期用 `skynet.setenv` 改过的值，已同步回配置文件（否则重启即回滚）。
- [ ] 新增配置项在 README / 部署说明里有说明，且没有和既有键重名。
