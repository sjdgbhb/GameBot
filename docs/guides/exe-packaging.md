# EXE 打包规范与踩坑（exe/build_all.py）

> 从 AGENTS.md 下沉的专题文档。仅在涉及 EXE 打包、产物发布、版本更新时需要阅读。

## 结构与流程

- 任务定义在 `exe/build_all.py` 的 TASKS；各任务 spec/入口在 `exe/<task>/`
- spec 不打包 `config/data/`；组装时按任务 `task_ns` 的 extends 闭包复制最小集
  （含依赖的英雄/场景/原子任务，未打包任务不进包）
- 用户层 TOML 机制已废：用户配置统一在用户配置库（SQLite，`%LOCALAPPDATA%\GameBot\db\user_config.db`），安装包不含任何
  用户层 config.toml/变体 TOML；所有打包 TOML 的 `hero.shard.is_absorb` 强制改写为 `false`
- EXE 方案选择窗口与浮窗共用 `runner/ui/theme.py` 暗黑配色；选择窗口/实例互斥锁
  统一在 `runner/ui/config_select.py`（读配置库列方案），exe 入口共用
  `runner/exe_entry.py::exe_entry_setup`（选择 → activate_profile → 合并 cfg）
- 配置器分发：`python exe/build_all.py --config-ui`（前端构建 → PyInstaller config_server
  → electron-builder 便携 exe）

## 产物与版本溯源

- 组装/单任务更新时写包根目录 `build_info.json`
  （`pyproject.toml` version + git commit/branch/tag/dirty + 构建时间），并生成
  `exe/dist/SHA256SUMS.txt`；7z 使用 LZMA2 高压缩以减小分发体积。
- 精确版本 tag 上的干净构建产物名为 `GameBot-v<version>-windows-x64.7z`；
  开发/诊断构建保留 commit/dirty 后缀。GitHub Release 资产统一使用 ASCII 文件名
  （GitHub 会剥离资产文件名里的中文字符）
- 版本与更新说明：用户可见变更须在 `CHANGELOG.md` 为当前 `pyproject.toml` version 写简洁重点小节；
  打包只提取当前版本生成包根 `版本更新说明.txt`，缺少对应小节会让构建失败；版本号变更后同步 `uv lock`

## 踩坑与禁忌

- **坑（2026-09-22）**：PyInstaller 从 Python 安装目录打包 VC 运行库，版本过旧
  （14.28）会让 onnxruntime_pybind11_state 初始化失败（"DLL 初始化例程失败"）；
  `build_all.py` 的 `_fix_vc_runtime` 在组装/更新时用 System32 较新版覆盖 `_internal/`
- `windows_capture`（WGC）是惰性导入的 Rust pyd，spec 里须 `collect_all` 收集
- exe 入口无旧全局配置：用户覆盖与 exe 路径补丁写进任务闭包 + 常用自加载闭包缓存
  （base/kk/war3.jiubing2）；多开用用户配置 `[tasks.<组>.<任务>] target_player = "玩家名"`，
  入口 `_remap_user_cfg` 的 NS 顶层键必须合并而非整表赋值（否则 `[war3]` 段会吞掉
  排在它前面的 `[tasks.*]` 段）
- 物品名写法 `item = "名称"`：inventory 与 `type="item"` 动作统一在 load_task 时解析为
  `item_id`（`resolve_item_names` / `resolve_action_item_names`）；exe 入口用户覆盖后须
  再补一次解析；业务侧只读 `item_id`，无 id 兼容兜底
