# 常见问题与踩坑

> 开发和运行中常见的问题及解决方案。

## 环境相关

### 大漠 COM 创建失败
- **原因**：在 64 位 Python 中直接创建大漠 COM 对象
- **解决**：大漠 COM 只能在 32 位 Python 3.8 中创建，主环境通过 dm_bridge 子进程调用
- **检查**：确认 `.venv-dm` 存在且是 32 位 Python 3.8

### 大漠 DLL 未注册
- **原因**：dm.dll 未注册或版本不匹配
- **解决**：运行 `.venv-dm\Scripts\python.exe -m GameBot.dm_bridge --register`（需 32 位 .venv-dm 环境 + 管理员权限）
- **检查**：确认 `external/dm/dm.dll` 存在

### Python 版本不匹配
- **原因**：主环境不是 Python 3.12
- **解决**：`main.py` 启动时校验 Python 3.12，不满足会报错退出
- **检查**：运行 `uv run python --version` 确认

### uv 启动器报 `trampoline failed to canonicalize script path`
- **原因**：项目目录移动/改名后，`.venv\Scripts\*.exe` 启动器仍嵌入旧 `.venv` 路径
- **解决**：运行 `uv sync --reinstall --inexact` 重建锁定依赖的启动器；`--inexact` 保留手动安装但不在锁文件内的打包工具
- **检查**：运行 `uv run pytest --version`；仍失败时检查 `.venv\Scripts\*.exe` 是否嵌入旧项目路径

## 窗口操作相关

### 后台输入后画面不刷新
- **原因**：KK 平台 Qt 窗口是 layered 窗口，后台输入后不重绘
- **解决**：调用 `force_refresh_layered(hwnd)` 刷新（1px 尺寸扰动触发 Qt 重绘）
- 详见 [KK平台特性](../domain/kk-platform.md)

### 后台操作落空（无报错但操作无效）
- **原因**：大漠绑定状态丢失或窗口句柄错误
- **解决**：确保每次操作前窗口已正确绑定
- **检查**：在 bind_window 上下文内操作

### 多开时窗口认领错误
- **原因**：多个 KK 实例窗口外观相同，操作了错误的窗口
- **解决**：通过 OCR 玩家名匹配窗口归属；认领失败任务会直接终止，
  避免误操作另一账号窗口
- **检查**：确认 `target_player` 与 KK 显示的玩家名一致、`multi_instance`
  坐标配置正确

### 多开读图卡死加载页
- **现象**：两个实例读图重叠时一方卡在加载页（加载动画在跑但读条不推进），
  `wait_enter_game` 超时
- **原因**：读图期对 war3 窗口做 `set_client_size`/`BindWindowEx`(dx2) 会干扰
  并发读图的另一实例（2026-09-18 实机定位）
- **解决**：读图期只允许只读检测（WGC `is_in_game(hwnd)`/OCR）与内核互斥锁；
  认领、等进游戏全部走无绑定接口，进游戏后才统一尺寸并绑定
- 详见 AGENTS.md「读图期禁操作 war3 窗口」

### 后台输入后 KK 画面不刷新（补充）
- token 发到房间聊天但 OCR 读不到：先确认已调 `force_refresh_layered(hwnd)`；
  KK 回显偶发较慢（实测可超 10s），认领逻辑内置每窗口每轮最多发 1 次
  token + 多次重读，无需手动重发

## 截图与 OCR 相关

### OCR 识别乱码
- **原因**：输入法非美式键盘
- **解决**：业务基类有输入法切换功能，确保调用
- **检查**：确认游戏窗口已绑定

### 坐标偏移
- **原因**：坐标系不一致（屏幕坐标 vs 客户区坐标）
- **解决**：项目截图已统一走 WGC，均使用客户区坐标，无需转换；若自定义代码引入其他截图方式需注意坐标系
- 详见 [大漠插件能力](../domain/dm-plugin.md) 的截图方式对比

### 找图失败
- **原因**：BMP 模板不存在或相似度阈值过高
- **解决**：确认模板文件在 `resources/images/`，调整相似度阈值
- **检查**：资源管理器日志会记录路径解析

## 配置相关

### 英雄配置不生效
- **原因**：英雄互斥，后加载的英雄覆盖了目标英雄
- **解决**：检查 `extends` 中英雄的加载顺序，最后加载的独占生效
- 详见 [配置系统](../modules/config.md)

### 配置字段丢失
- **原因**：`[hero]` 做浅合并，子键完全覆盖
- **解决**：任务配置只写需要覆盖的字段，英雄基础属性在英雄 TOML 中定义
- 详见 [配置系统](../modules/config.md)

### 循环依赖报错
- **原因**：TOML 的 `extends` 形成循环
- **解决**：检查继承链，消除循环

## 任务运行相关

### 任务无法停止
- **原因**：任务入口未用 `run_with_float_window` 包装
- **解决**：用 `run_with_float_window` 包装，支持浮窗停止键

### 原子任务不执行
- **原因**：原子任务未注册到 `ATOMIC_TASK_REGISTRY`
- **解决**：在 `atomic/__init__.py` 中注册

## 相关文档

- [AGENTS.md](../../AGENTS.md) —— 实机测试中发现的踩坑记录
- [驱动层](../modules/driver.md) —— 窗口操作和截图的约束
- [KK平台特性](../domain/kk-platform.md) —— layered 窗口问题
- [大漠插件能力](../domain/dm-plugin.md) —— 后台绑定模式
