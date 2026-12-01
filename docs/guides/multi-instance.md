# 多开单任务（非组队）机制与用法

> 从 AGENTS.md 下沉的专题文档。仅在开发/调试多开、窗口认领、变体配置相关功能时需要阅读。
> 原始记录时间 2026-09-15，读图期定位为 2026-09-18 实机。

## 用法

同一台机器两个玩家各自跑同一任务、互不干扰，用"变体配置"模式
（支持变体的任务：endless/endless_single/fishing/patrol_loot/upgrade_stigmata/ingame_special）：

- 变体文件：`tasks/<组>/<任务>_<玩家名>.toml`，`extends` 基础任务，`[this]` 只写
  `target_player`，并用 `[war3]`/`[kk]` 段写 `bind_mode="background"` 覆盖命名空间默认
  （多开必须后台绑定；任务 `[this]` 不支持 bind_mode）；可加 `[base.float_window] y`
  错开浮窗、`[hero.xxx]` 覆盖账号差异配置（hero 浅合并，子键整表覆盖须写全字段）
- 英雄差异不得与玩家差异混写：需要切换英雄技能池时，先建 `<任务>_<英雄>.toml`
  英雄适配配置（继承基任务与英雄池并集中写英雄差异；补 `[this] name`，通常与
  基任务一致，保证其本身是完整可加载任务节点），玩家变体命名
  `<任务>_<英雄>_<玩家名>.toml` 且只 extends 该英雄适配配置
- 启动：`uv run python -m GameBot.runner.tasks.war3.jiubing2.<组>.<任务> <任务>_<玩家名>`
  （如 `...endless.endless endless_玩家名`）

## 隔离机制（注册表 + PPID 模型）

实现：`runner/driver/claim_registry.py` + `runner/business/claim.py::claim_window`

- 机器级共享注册表 `%LOCALAPPDATA%\GameBot\claim_registry.json`
  （`Local\GameBot_Registry` 互斥锁守护）：`instances` 存活实例注册
  （重复 target_player 拒绝启动）、`kk_owner` kk_pid→player 映射
  （进程启动时间戳防 PID 复用）、`windows` 已认领窗口 `kind:hwnd→kk_pid`
  （IsWindow + 归属复核防 hwnd 复用）；配置项 `base.toml [this.claim_registry]`
- 统一认领原语 `claim_window`：缓存复用 → 枚举候选 → IsWindow/最小化过滤 →
  per-hwnd 互斥锁 `Local\GameBot_{Kind}_{hwnd}` → 归属判定（只读）→
  未知时场景化自举 → 匹配持锁登记；超时抛 `ClaimError` 任务终止；
  单实例+单候选走快速路径跳过识别（仍持锁）
- KK 侧归属 = `窗口 PID == kk_pid`：注册表命中直接判定；kk_pid 未知时
  自举——房间启动发聊天 token（坐标 `kk.toml [this.multi_instance]`，
  仅自举用）、大厅启动走头像下拉框 OCR（保留
  `Local\GameBot_KK_Hall_Identify_PID_{pid}` 串行锁）
- war3 侧归属 = `ppid(war3_pid) == kk_pid`（Toolhelp32 直接父进程比对，
  纯只读零窗口操作，读图期/任意游戏阶段均可认领）；kk_pid 未知
  （游戏内启动且注册表未命中）时发聊天 token 自举（坐标
  `war3.toml [this.multi_instance]`，仅自举用），命中后由 ppid 推出
  kk_pid 写注册表
- 弹窗/掉线等 PID 过滤路径读注册表 `kk_pid`，任务层不再传 `owner_pid`
- 多局任务局间须 `release_war3_claim`，旧 hwnd 销毁后复领新窗口
- **认领失败抛 ClaimError 直接终止任务**——归属未确认时继续运行可能
  误操作另一账号窗口；绝不可对未认领窗口发退出键清场

## 读图期禁操作 war3 窗口（2026-09-18 实机定位）

两个实例读图重叠时，脚本在读图期对窗口做 `set_client_size`/`BindWindowEx`(dx2+active.api)
会导致其中一方卡死加载页——WGC 帧流正常（加载页动画在跑）但读条永不推进，
`wait_enter_game` 120s 超时。手动双开同刻读图无此问题 → 肇事者是注入操作
而非读图并发本身。新认领协议归属判定为纯只读（进程关系比对 + 互斥锁），
读图期天然零窗口操作；进游戏后仍按"等待 → 统一尺寸 → 绑定"顺序操作。

## 运行前提与注意事项

- 启动要求：账号停留在 **KK 房间**内（创建好密码房即可运行）
- **前提：多开场景必须保证各 KK 客户端未使用过"切换账号"功能**——切换账号后
  同一 Platform.exe 进程内登录的账号已变，但注册表 `kk_pid→player` 映射仍指向
  旧账号，归属判定会错认窗口；切换过账号须重启该客户端再跑
- 注意：浮窗停止键 NumPad- 是全局热键，两个脚本同时按会一起停；单独停用各浮窗 ✕ 按钮
