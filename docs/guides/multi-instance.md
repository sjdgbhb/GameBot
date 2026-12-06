# 多开单任务（非组队）机制与用法

> 从 AGENTS.md 下沉的专题文档。仅在开发/调试多开、窗口认领、方案配置相关功能时需要阅读。
> 原始记录时间 2026-09-15，读图期定位为 2026-09-18 实机。
> 2026-12 更新：变体 YAML 机制废止，用户差异配置改为用户配置库方案（profile）+ 补丁。

## 用法

同一台机器两个玩家各自跑同一任务、互不干扰：为同一任务类型建多个**方案**，
每个方案绑定各自账号（`target_player` 即账号名），定制项以 dot-path 补丁落库。
全部在配置器（config_ui）里编辑，不碰任何文件：

- **建方案**：配置器侧栏选任务类型 → 新建任务，选账号、起名
  （如 `endless_善木木`、`endless_岁月神偷`）
- **账号差异**：物品栏/圣痕/神碎/卡牌/路线等在方案表单里直接改，
  保存时自动 diff 成补丁（打在原生持有该键的继承链节点）
- **多开必须后台绑定**：`bind_mode` 在表单的"高级配置"区
  （危险字段，修改有确认弹窗）；浮窗偏移随账号 `float_y` 自动注入错开，无需手配
- **英雄差异**：英雄适配任务是工厂层 YAML 节点（如 `wind_dragon.paladin_wind_dragon`），
  建方案时直接选它作任务类型即可——英雄差异与玩家差异天然分离
- **启动**：双击对应 exe → 方案选择窗口列出该任务类型的全部方案
  （按账号分互斥组排序）→ 选定后自动激活补丁上下文启动

## 隔离机制（注册表 + PPID 模型）

实现：`runner/driver/claim_registry.py` + `runner/business/claim.py::claim_window`

- 机器级共享注册表 `%LOCALAPPDATA%\GameBot\cache\claim_registry.json`
  （`Local\GameBot_Registry` 互斥锁守护）：`instances` 存活实例注册
  （重复 target_player 拒绝启动）、`kk_owner` kk_pid→player 映射
  （进程启动时间戳防 PID 复用）、`windows` 已认领窗口 `kind:hwnd→kk_pid`
  （IsWindow + 归属复核防 hwnd 复用）；配置项 `base.claim_registry`（base.yaml 的 `this.claim_registry`）
- 统一认领原语 `claim_window`：缓存复用 → 枚举候选 → IsWindow/最小化过滤 →
  per-hwnd 互斥锁 `Local\GameBot_{Kind}_{hwnd}` → 归属判定（只读）→
  未知时场景化自举 → 匹配持锁登记；超时抛 `ClaimError` 任务终止；
  单实例+单候选走快速路径跳过识别（仍持锁）
- KK 侧归属 = `窗口 PID == kk_pid`：注册表命中直接判定；kk_pid 未知时
  自举——房间启动发聊天 token（坐标 `kk.multi_instance`（kk.yaml 的 `this.multi_instance`），
  仅自举用）、大厅启动走头像下拉框 OCR（保留
  `Local\GameBot_KK_Hall_Identify_PID_{pid}` 串行锁）
- war3 侧归属 = `ppid(war3_pid) == kk_pid`（Toolhelp32 直接父进程比对，
  纯只读零窗口操作，读图期/任意游戏阶段均可认领）；kk_pid 未知
  （游戏内启动且注册表未命中）时发聊天 token 自举（坐标
  `war3.multi_instance`（war3.yaml 的 `this.multi_instance`），仅自举用），命中后由 ppid 推出
  kk_pid 写注册表
- 弹窗/掉线等 PID 过滤路径读注册表 `kk_pid`，任务层不再传 `owner_pid`
- 多局任务局间须 `release_war3_claim`，旧 hwnd 销毁后复领新窗口
- 缓存是可重建数据，且与用户配置库 `%LOCALAPPDATA%\GameBot\db\user_config.db` 分离：
  配置器“系统设置 → 运行缓存 → 清理缓存”会删除当前/旧版 `claim_registry` 及原子写临时文件，
  不会触碰账号、方案、路线数据库；清理前应先停止所有脚本，切换过 KK 账号或归属异常时尤其适用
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
