# 大漠驱动层

> 源码位置：`src/GameBot/runner/driver/` + `src/GameBot/dm_bridge/`

## 职责

驱动层是项目与游戏窗口交互的「手和眼」。它屏蔽了大漠插件 COM 只支持 32 位 Python 的限制，
向上层提供一套统一的大漠客户端接口（截图、输入、窗口管理、找图找色），
底层通过 RPC 桥接子进程把调用转发到 32 位环境执行。

由两部分组成：
- **驱动层**（`runner/driver/`）：运行在主环境 3.12，是大漠客户端的抽象与 RPC 客户端
- **桥接子进程**（`dm_bridge/`）：运行在 32 位 Python 3.8，实际创建和调用大漠 COM 对象

## 对外能力

驱动层向业务逻辑层提供以下能力（通过大漠客户端对象）：

- **窗口管理**：查找/枚举窗口、绑定/解绑窗口（上下文管理器）、获取窗口矩形和状态、
  客户区坐标与屏幕坐标转换、layered 窗口强制刷新
- **截图**：截图统一走 WGC（Windows Graphics Capture，`runner/driver/wgc_capture.py`），
  按 hwnd 从 DWM 取帧，不进游戏进程；大漠不再承担截图职责。Windows 10 旧版本
  不支持显式关闭捕获边框/光标或设置最小出帧间隔时，启动参数会降级为系统默认行为，仍使用 WGC
- **输入**：键盘按键、鼠标移动/点击/双击、向窗口发送字符串
- **视觉**：找图（按名称在资源目录查找 BMP 模板）、找色、取色（均基于 WGC 帧
  numpy 实现）；`find_pic`/`ocr_lines` 等支持 `hwnd` 参数对未绑定窗口取帧
  （读图期/认领前的零操作检测）
- **调试截图**：保存截图到日志目录（带频率控制，避免刷屏）

## 依赖关系

- **配置系统**：读取大漠 DLL 路径、版本、桥接 Python 路径
- **资源管理器**：解析找图用的 BMP 模板路径
- **共享工具**：日志、异常（DmError）
- **桥接子进程**：依赖 pywin32（COM）、大漠插件 DLL、ctypes（DPI感知/管理员提权）
- **windows-capture**：WGC 截图库（仅主环境，按 hwnd 从 DWM 取帧）

## 关键约束

### 进程隔离
- 主环境（3.12，64位）通过 RPC 调用桥接子进程（3.8，32位）
- 每个大漠客户端实例独占一个桥接子进程，多开时互不干扰
- 通信协议：stdin/stdout 行式 JSON（请求-响应模式）

### 线程安全
- 大漠 COM 是线程亲和的，所有 COM 调用在桥接子进程主线程串行执行
- 驱动层客户端通过锁串行化请求，多线程调用安全但会排队

### layered 窗口刷新（重要）
- KK 平台 Qt 窗口是 `WS_EX_LAYERED`，后台输入/点击后画面不刷新
- 方案：1px 尺寸扰动（SetWindowPos w-1→w）触发 WM_SIZE 强制 Qt 全量重绘
  并重推 UpdateLayeredWindow 帧，全程保持 layered 不产生黑边；
  非 layered 窗口走 RedrawWindow
- 纯扰动不破坏大漠后台绑定状态（旧的取消/恢复 layered 兜底已删除）

### 子进程不自动重启
- 桥接子进程异常退出时不自动重启，避免静默丢失窗口绑定状态
- 调用方会收到错误，需显式处理

### DPI 感知
- 主进程和子进程都声明 DPI 感知，保证坐标系一致
- 所有坐标基于客户区（非屏幕坐标），无需转换

## 配置约定

| 配置项 | 位置 | 语义 |
|--------|------|------|
| `base.dm.version` | base.toml `[this.dm]` | 期望的大漠插件版本 |
| `base.dm.dll_path` | base.toml `[this.dm]` | 大漠 DLL 所在目录 |
| `base.dm.python_path` | base.toml `[this.dm]` | 可选：32位Python路径（默认自动检测 .venv-dm） |
| `war3.bind_mode` | war3.toml | 绑定模式开关：foreground / background（任务/变体写 [war3] 段 bind_mode 覆盖） |
| `war3.bind_foreground.*` | war3.toml | 前台绑定参数（normal 系鼠标/键盘；display 仅大漠输入注入配套用，截图走 WGC） |
| `war3.bind_background.*` | war3.toml | 后台绑定参数（dx 系鼠标/键盘 + windows 键盘；display 仅保留配套，截图走 WGC） |
| `war3.wgc_min_interval_ms` | war3.toml | WGC 最小出帧间隔（毫秒） |
| `base.paths.screenshot_path` | base.toml `[this.paths]` | 调试截图输出目录 |

## 禁忌

- ❌ 不要在 64 位主环境中直接创建大漠 COM 对象（会失败）
- ❌ 不要跨进程共享大漠客户端对象（每个实例独占子进程）
- ❌ 不要在桥接子进程中安装 Web/OCR/AI 依赖（仅 pywin32 + loguru）
- ❌ 不要假设子进程崩溃后会自动恢复（需调用方显式处理）
- ❌ 不要用大漠 Capture 截图（已废弃，与 dx 鼠标注入共用钩子会撕开注入锁卡帧）；截图统一走 WGC

## 关联文档

- [架构总览](../architecture/overview.md) —— 双环境隔离的设计理由
- [大漠插件能力](../domain/dm-plugin.md) —— 大漠 COM 的详细能力说明
- [KK平台特性](../domain/kk-platform.md) —— layered 窗口问题的背景
- [业务逻辑层](business.md) —— 驱动层的使用者

## war3 窗口操作铁律（实测定稿）

- 任务开始对窗口做输入/绑定前，统一走 `war3.prepare_game_window()`
  （查找/认领 + 按需对齐客户区尺寸；尺寸已正确时自动跳过 resize）；
  读图期/多局流程例外，须先 `find/claim + 无绑定 WGC` 等待进游戏后再对齐
- **禁止业务代码直接调 `dm.get_active_window`/`dm.find_window` 找 war3 窗口**——统一 `war3.find_game_window()`
- `set_client_size` 必须先于 `bind_window` 调用

## WGC 截图约束（实测定稿）

- 截图统一 WGC（`runner/driver/wgc_capture.py`，`windows-capture==2.0.1`，仅主环境）；大漠仅剩输入注入
- **禁止大漠 dx 截图**（并发 Capture 撕开鼠标注入锁）
- 找图找色 `visual.py`（WGC 帧 numpy 模板匹配，颜色串按大漠 RRGGBB 解析）；
  OCR RapidOCR 吃 WGC 帧 ndarray；AI 推理 ONNXRuntime
- 会话：`acquire()/release()` 引用计数（监测线程）、`for_hwnd(hwnd)` 常驻（war3/高频一次性调用）；
  KK 一次性 OCR 必须 `acquire()/release()` 临时串行会话，候选扫描不得积累多个并发 WGC 会话；
  KK 候选须做稳定性/真实 Win32 状态过滤，禁止对瞬态、半销毁、最小化窗口启动 WGC；
  监测线程出错记 monitor.error/event.error，watch/wait_for/stop 时抛出
- 帧停滞分两级：窗口销毁/最小化/锁屏（OpenInputDesktop 不可达）抛 CaptureError；
  窗口健康但应用忙（war3 加载地图单线程不产帧）沿用最后一帧继续轮询，不误杀任务
- Windows 10 旧版本可能不支持显式关闭捕获边框/光标或设置最小出帧间隔；
  启动时仅对这类明确的 unsupported 错误逐项降级为系统默认行为，其他 WGC 启动失败仍直接终止任务
