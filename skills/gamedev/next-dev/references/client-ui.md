# 客户端界面：Next.UI + FairyGUI

**读它的时机**：要加一个界面/面板、把 FGUI 工程发布到客户端、界面打不开、UI 与资源包的关系。
**不要读它**：uGUI 相关（本工程不用，见 `ui-ugui` 技能）；只改 `Game.Res` 收集器归 `docs/CodeAndAssetLayout.md` 第 6–8 节。

## 现状（截至 2026-11）

- `Game.HotUpdate/UI/` 目前只有 `NamespaceMarker.cs`：**还没有任何面板、没有 `UIWindowConfig`、没有注册桥接**。
- 框架侧能力是有的：`Next.UI.UIManager`（`Instance`、`Init(IUIWindowBridge, UIWindowConfigAsset)`、`OpenAsync`、`Close`、`CloseLayer`、`Tick`、`ClearAll`）、`Next.UI.FairyGUI.FairyGuiWindowBridge`（含静态 `Register(windowName, factory)` 与 `ClearFactories()`）、`FairyGuiViewBinder`（值/点击/可交互绑定）。
- 所以「加一个界面」在当前仓库是一次**接入**，不是照着现成面板复制。

## 接入顺序

```text
1. FGUI 工程（FguiProject/，非 Unity 工程）里做包与组件
2. 发布产物到 Assets/Game.Res/UIPanel（UI 包，Art 资源）
3. 确认收集器：UI 组进 Art 包，地址 = 文件名（见 CodeAndAssetLayout 第 7 节）
4. 客户端创建 UIWindowConfigAsset（编辑器资产，走 unity-pipeline，不用文件工具改）
5. 启动期 UIManager.Instance.Init(new FairyGuiWindowBridge(), config)
6. 为每个窗口 FairyGuiWindowBridge.Register("<窗口名>", () => new <面板类>())
7. OpenAsync("<窗口名>") 打开；面板生命周期里加载/释放资源句柄
8. 判据：PlayMode 打开一次，截图或日志确认窗口出现、关闭后句柄释放
```

第 4–6 步的顺序不能倒：`UIManager.Init` 只接受已就绪的桥与配置，未注册的窗口名打开会失败。

## 本轮必须先确认的三件事

1. `UIWindowConfigAsset` 放在哪个目录、由谁生成（当前仓库没有任何实例可参照）——先定位置再写代码，避免建出一个只在本机存在的资产。
2. FGUI 包名与 `FairyGuiRules` 的路径约定（`TrySplitPath` / `ResolveComponentName` / `DescriptorAddress`）怎么映射到本工程的发布目录。
3. 面板基类（`UIPanelBase` + MVVM 绑定）在本工程用哪一层：全用框架的，还是本工程再包一层访问器。

这三条没有在 `docs/CodeAndAssetLayout.md` 与 `docs/mozi/local/ARCHITECTURE.md` 里写死之前，先别把范式固化进代码。

## 资源与生命周期红线

- 资源操作经项目的资源门面（封装 `ResourcePackage`），业务代码不直接 `YooAssets.GetPackage`；包对象在初始化阶段注入，未注入即抛。
- 每个 `AssetHandle` 必须成对 `Release()`，`MonoBehaviour` 在 `OnDestroy` 释放；句柄字段统一 `_xxxHandle`，释放后置 `null`。
- 面板内完成加载与释放，不在 `Update` 里反复加载。
- 界面资源落 `Game.Res/UIPanel`（源）与 `Game.Res/UIPanelArt`（美术图）；放错目录的症状见 `docs/CodeAndAssetLayout.md` 7.5。
- 不使用 `Resources.Load`；3.x 的 `LoadRawFileAsync` / `GetRawFileData` 已废弃且直接抛异常。

## 编辑器操作边界

- FGUI 发布产物是二进制包：不要手工编辑、不要改 `.meta`、不要复用 GUID。
- 移动/重命名/删除 `Assets/` 下的文件必须走 `unity-pipeline`；批量导入前先查路径与覆盖。
- `UIWindowConfigAsset` 这类序列化资产由编辑器创建并持久化，不用文本工具写。
