"""配置系统核心 — Config 单例类，组合所有 mixin，提供配置加载和访问接口。

继承规则：
1. 依赖继承：配置文件通过 name 声明自身命名空间、extends = ["tasks.xxx", "heroes.yyy"] 声明继承，
   按深度优先后序展开为线性加载顺序（每个文件只加载一次，类似 Python import），
   同名可继承节点深度合并（未覆盖的字段从父配置继承，已覆盖的字段递归覆盖）。
   文件内使用 [this] 简写代替完整命名空间前缀。
2. 命名空间约定：config 目录下的一级文件夹名和顶层 .toml 文件名构成命名空间根
   （如 war3、base、kk、web）。TOML 顶层键命中命名空间根的（如 [war3]）
   保留在路径下；hero 是唯一保留在顶层的键（局内唯一英雄，任务层横向覆盖英雄层）。
   其余裸键不再提升到顶层（旧"共享区"已废弃）——请用 [this.xxx] 归入自身命名空间。
   不递归扫描子目录——新建子目录不会改变现有 TOML 的合并语义。
3. 英雄互斥：一场游戏只能玩一个英雄。heroes.* 配置互斥生效——加载顺序中最后一个
   英雄配置整体替换之前英雄贡献的顶层节点。
4. [hero] 浅合并：[hero] 是顶层键但做浅合并处理——合并顶层子键（skills/
   inventory/stigma/cards 等），每个子键完全覆盖（不递归）。任务配置只写
   inventory 不会丢失英雄的 skills 等属性。
5. 结果结构：类 JSON 字典。hero 在顶层，其余配置保留在各自命名空间路径下
   （如 result["war3"]["jiubing2"]["tasks"]["atomic"]["xxx"]）。
   result["_extends"] 记录各配置文件的 extends 依赖映射，供 get_task_view 沿链
   合并任务视图（变体不写的参数自动从基任务继承）。
- 不硬编码任何配置文件名，用户配置了哪些依赖就导入哪些

模块结构：
- base.py     — ConfigurationError 异常 + 常量
- loader.py   — 文件加载 & 命名空间拆分
- resolver.py — 依赖解析（DFS 后序展开）
- builder.py  — 合并构建 & 深度合并
- user.py     — 用户配置覆盖
- core.py     — Config 类 + 单例 + load_task + 访问方法（本文件）
"""

import copy
import os
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .base import CONTROL_KEYS, EXCLUSIVE_NAMESPACES, ConfigurationError
from .builder import ConfigBuilderMixin
from .derive import resolve_action_item_names, resolve_item_names
from .loader import ConfigLoaderMixin
from .resolver import ConfigResolverMixin
from .user import ConfigUserMixin


class Config(ConfigLoaderMixin, ConfigResolverMixin, ConfigBuilderMixin, ConfigUserMixin):
    """全局配置单例 — 通过多继承组合各 mixin 的能力。

    职责划分（mixin 模块）：
    - ConfigLoaderMixin   — TOML 文件加载缓存、命名空间拆分
    - ConfigResolverMixin — DFS 后序依赖解析、循环依赖检测
    - ConfigBuilderMixin  — 合并构建、深度合并、英雄互斥
    - ConfigUserMixin     — user_configs.json 加载与覆盖应用

    本类自身保留：单例控制、load_task 编排、路径解析（project_root/resolve_path）。

    设计约束：load_task 返回的合并字典是唯一真相，本类不保留"当前配置"全局状态；
    消费方持有返回的 dict（业务层注入各命名空间子树，工具/子进程自行 load_task）。
    """

    _EXCLUSIVE_NAMESPACES = EXCLUSIVE_NAMESPACES
    _CONTROL_KEYS = CONTROL_KEYS

    _instance: Optional["Config"] = None
    _instance_lock = threading.Lock()  # 单例创建锁，保证多线程下只创建一个实例
    _loaded_files: Dict[str, dict]  # 配置名 -> 原始 TOML 解析结果（缓存）
    _task_configs: Dict[
        str, Tuple[dict, Dict[str, List[str]], list]
    ]  # 任务名 -> (合并后配置快照, provenance, 写入事件日志)

    def __new__(cls, config_path: Optional[str] = None):
        # 双重检查锁：第一次检查避免已创建后每次加锁的开销，
        # 锁内第二次检查防止两个线程同时通过第一次检查后重复创建。
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._loaded_files = {}
                    cls._instance._task_configs = {}
                    cls._instance._ns_roots = None
                    cls._instance._project_root_override = None
                    cls._instance._user_ctx = None  # 进程级用户层上下文（set_user_context）
                    if config_path is not None:
                        cls._instance.config_path = Path(config_path)
                    else:
                        # 默认指向 src/GameBot/config/data/
                        cls._instance.config_path = Path(__file__).parent.parent / "data"
        return cls._instance

    @property
    def config_dir(self) -> Path:
        """配置目录路径（即 config_path 本身）。"""
        return self.config_path

    @property
    def project_root(self) -> Path:
        """项目根目录 = config_path 上溯四级（data/ → config/ → GameBot/ → src/ → 项目根）。

        若设置了 _project_root_override（exe 打包环境），直接返回该值。
        """
        if self._project_root_override is not None:
            return self._project_root_override
        return self.config_path.parent.parent.parent.parent

    def resolve_path(self, value: str) -> Path:
        """将配置中的路径值解析为绝对路径（相对路径以 project_root 为基准）。"""
        path = Path(value)
        return path if path.is_absolute() else self.project_root / path

    def set_user_context(
        self,
        *,
        conn=None,
        task: Optional[str] = None,
        account: Optional[str] = None,
        profile_id: Optional[int] = None,
        hero: str = "",
        patches: Optional[list] = None,
        account_float_y: Optional[int] = None,
    ) -> None:
        """设置进程级用户层上下文——任务进程启动时调用一次，随后所有
        load_task 自动合并四级作用域补丁快照。

        快照语义（spec config-resolution）：补丁在设置上下文时一次性收集固化，
        任务运行期间不回读用户配置库；校验失效标记不写回（任务进程对库只读，
        写回是配置器路径 load_task_with_profile 的职责）。

        :param patches: 测试/工具可直接注入补丁列表；缺省从 conn 收集
        """
        if patches is None and conn is not None:
            from ..patches import collect_patches  # 延迟导入避免循环依赖
            patches = collect_patches(conn, task=task, account=account, profile_id=profile_id)
        self._user_ctx = {
            "task": task,
            "account": account,
            "profile_id": profile_id,
            "hero": hero or "",
            "patches": list(patches or []),
            "account_float_y": account_float_y,
        }
        self._task_configs.clear()  # 上下文变更，缓存全部失效

    def clear_user_context(self) -> None:
        """清除用户层上下文（恢复纯 TOML 继承链加载）。"""
        self._user_ctx = None
        self._task_configs.clear()

    def load_task(self, task_name: str) -> dict:
        """按需加载配置及其依赖，返回该配置依赖闭包的合并结果（缓存）。

        入参是任意配置名（任务、命名空间均可，如 "kk"、"base"）；返回的字典
        是唯一真相——调用方自行持有并分发命名空间子树，无全局"当前配置"。

        用户层补丁：进程经 set_user_context 设置上下文后，合并链末尾自动
        应用四级作用域补丁快照（global→task→account→profile）并注入
        target_player/英雄替换；无上下文时返回纯 TOML 继承链结果。
        """
        if task_name in self._task_configs:
            return self._task_configs[task_name][0]

        ctx = self._user_ctx or {}
        result, prov, events = self._load_merged(
            task_name,
            hero=ctx.get("hero", ""),
            patches=ctx.get("patches") or [],
            account=ctx.get("account"),
            account_float_y=ctx.get("account_float_y"),
            conn=None,  # 任务进程对库只读——失效校验执行但不写回 orphaned
        )
        # 缓存任务结果（含 provenance 与写入事件日志，供 explain/来源链查询）
        self._task_configs[task_name] = (result, prov, events)
        return result

    def _load_merged(
        self,
        task_name: str,
        *,
        hero: str = "",
        patches: Optional[list] = None,
        account: Optional[str] = None,
        account_float_y: Optional[int] = None,
        conn=None,
    ) -> Tuple[dict, Dict[str, List[str]], list]:
        """合并管线（load_task 与配置器 load_task_with_profile 共用的唯一真相）：

        DFS 依赖解析 → 英雄替换 → TOML 合并（provenance+事件）→ route 引用注入
        → 用户层补丁（含失效校验）→ target_player 派生 → 派生步骤。

        :param conn: 提供时补丁校验结果（orphaned/复活）写回库——仅配置器路径；
            任务进程传 None 保持只读
        :return: (合并配置, provenance, 写入事件日志)
        """
        # 第一步：DFS 解析依赖，得到线性加载顺序
        order: List[str] = []
        self._resolve_order(task_name, order, [], set())

        # 第二步：用户层英雄替换——方案 hero 覆盖任务配置中声明的 heroes.* 依赖
        if hero:
            hero_config_name = f"war3.jiubing2.heroes.{hero}"
            hero_path = self._file_path_for(hero_config_name)
            if hero_path.exists():
                # 将加载顺序中所有 war3.jiubing2.heroes.* 替换为方案指定的英雄
                order = [hero_config_name if name.startswith("war3.jiubing2.heroes.") else name for name in order]
                if hero_config_name not in self._loaded_files:
                    self._load_file(hero_config_name)

        # 第三步：按加载顺序合并配置（同时记录 provenance 与写入事件日志）
        prov: Dict[str, List[str]] = {}
        events: list = []
        result = self._build(order, prov, events)

        # 第三步半：解析任务节点的 route 路线引用，注入路线 points
        self._resolve_route_references(result, prov)

        # 第四步：应用用户层补丁（global→task→account→profile）
        if patches:
            from ..patches import apply_patches  # 延迟导入避免循环依赖
            apply_patches(result, patches, prov=prov, conn=conn, events=events)

        # 第五步：target_player 派生注入（方案账号即 KK 平台昵称）
        if account:
            node = result
            for seg in task_name.split("."):
                nxt = node.get(seg) if isinstance(node, dict) else None
                if not isinstance(nxt, dict):
                    nxt = {}
                    if isinstance(node, dict):
                        node[seg] = nxt
                node = nxt
            if isinstance(node, dict):
                node["target_player"] = account
                prov.setdefault(f"{task_name}.target_player", []).append("<派生:profile.account>")

        # 第五步半：账号浮窗 y 派生注入——多开错位属账号级属性（accounts.float_y），
        # 运行时只读 base.float_window.y，此处与 target_player 同机制派生
        if account_float_y is not None:
            base_node = result.setdefault("base", {})
            if isinstance(base_node, dict):
                fw = base_node.setdefault("float_window", {})
                if isinstance(fw, dict):
                    fw["y"] = account_float_y
                    prov.setdefault("base.float_window.y", []).append("<派生:account.float_y>")

        # 将 kk.inventory_slots 注入 hero_cfg，供 get_inventory_hotkey(s) 查找快捷键
        self._inject_inventory_slots(result, prov)
        # 将 inventory 中的 item 物品名解析为 item_id、路径点 actions 中 item 名解析为 id
        self._resolve_inventory_item_names(result, prov)
        # 神碎互斥规则校验：激活与吸收覆盖同位置非法（非法配置直接拒绝加载）
        self._validate_shard_rules(result)

        return result, prov, events

    def _resolve_route_references(self, config: dict, prov=None):
        """将任务节点的 route 路线引用解析为路线 points 注入（原地修改）。

        路线是一等实体：系统路线定义在 war3/jiubing2/routes/<id>.toml（纯数据文件，
        不参与 extends 合并闭包，按引用按需加载）。任务以 route = "<id>" 引用，
        禁止再内联 points。变体覆盖 route 键时各自节点注入各自路线的 points，
        get_task_view 沿链合并后末位节点生效——与现有标量覆盖语义一致。
        """
        tasks = config.get("war3", {}).get("jiubing2", {}).get("tasks")
        if not isinstance(tasks, dict):
            return

        def walk(node, path: str):
            if not isinstance(node, dict):
                return
            route_id = node.get("route")
            if route_id is not None:
                if not isinstance(route_id, str) or not route_id or "." in route_id:
                    raise ConfigurationError(f"{path}: route 引用须为单段路线 id，实际: {route_id!r}")
                if "points" in node:
                    raise ConfigurationError(
                        f"{path}: 同时存在 route 引用与内联 points——内联 points 已废弃，"
                        "路线内容请编辑 routes/ 下的路线文件"
                    )
                node["points"] = self._load_execution_route(route_id, path)
                self._prov_mark(prov, f"{path}.points", "<派生:route引用>")
            for key, value in node.items():
                if key != "points":
                    walk(value, f"{path}.{key}")

        walk(tasks, "war3.jiubing2.tasks")

    def _load_execution_route(self, route_id: str, task_path: str) -> list:
        """加载系统执行路线文件，返回 points 深拷贝。

        路线文件为纯数据：禁止 extends（不进入合并闭包，extends 不会生效）；
        任务只能引用执行路线（type = execution），导航路线由 EntityRegistry 消费。
        """
        cfg_name = f"war3.jiubing2.routes.{route_id}"
        try:
            raw = self._load_file(cfg_name)
        except ConfigurationError:
            raise ConfigurationError(
                f"任务 {task_path} 引用的路线 '{route_id}' 不存在"
                f"（预期文件：{self._file_path_for(cfg_name)}）"
            ) from None
        if raw.get("extends"):
            raise ConfigurationError(f"路线 {cfg_name} 禁止非空 extends：路线是纯数据实体，不参与继承")
        node = raw.get("war3", {}).get("jiubing2", {}).get("routes", {}).get(route_id)
        if not isinstance(node, dict) or "points" not in node:
            raise ConfigurationError(f"路线 {cfg_name} 缺少 points 定义")
        rtype = node.get("type", "execution")
        if rtype != "execution":
            raise ConfigurationError(
                f"任务 {task_path} 引用的路线 '{route_id}' 类型为 {rtype}，任务只能引用执行路线（execution）"
            )
        return copy.deepcopy(node["points"])

    @staticmethod
    def _validate_shard_rules(config: dict):
        """神碎互斥规则校验：不能在激活的位置上吸收覆盖神碎。

        规则（地图机制）：已激活的神碎位置不能作为吸收覆盖目标；
        吸收覆盖会顶掉该位置原有神碎，若该位置神碎已激活则行为矛盾。
        非法配置直接抛 ValueError 拒绝加载——异常配置不应流入运行时。
        """
        shard = config.get("hero", {}).get("shard", {})
        if not isinstance(shard, dict):
            return
        use_index = shard.get("use_index") or []
        absorb_index = shard.get("absorb_index")
        if not absorb_index or not isinstance(absorb_index, (list, tuple)):
            return
        for pair in use_index:
            if isinstance(pair, (list, tuple)) and len(pair) == 2 and len(absorb_index) == 2 \
                    and pair[0] == absorb_index[0] and pair[1] == absorb_index[1]:
                raise ValueError(
                    f"神碎配置非法：第{absorb_index[0]}页位置{absorb_index[1]}已激活，"
                    "不能在激活的位置上吸收覆盖神碎"
                )

    def _inject_inventory_slots(self, config: dict, prov=None):
        """将 kk.inventory_slots 注入 hero.inventory_slots，供快捷键查找使用。

        kk.toml 中定义了默认的格子→快捷键映射，hero_cfg 通过 inventory_slots
        字段访问该映射。任务/变体可用 [hero] inventory_slots 覆盖默认值。
        """
        kk_cfg = config.get("kk", {})
        if not isinstance(kk_cfg, dict):
            return
        kk_slots = kk_cfg.get("inventory_slots")
        if kk_slots:
            hero = config.setdefault("hero", {})
            if "inventory_slots" not in hero:
                hero["inventory_slots"] = copy.deepcopy(kk_slots)
                self._prov_mark(prov, "hero.inventory_slots", "<派生:kk.inventory_slots>")

    def _resolve_inventory_item_names(self, config: dict, prov=None):
        """将 hero.inventory 中的 item（物品名）解析为 item_id（原地修改）。

        支持用物品名替代数字 ID，提升配置可读性。已有 item_id 的条目不受影响。
        物品名→ID 映射来自配置中的 items 列表（war3.jiubing2.items）。
        实际解析逻辑在 derive.resolve_item_names（exe 入口等非标准路径复用）。
        """
        hero = config.get("hero", {})
        j2_cfg = config.get("war3", {}).get("jiubing2", {})
        if not isinstance(j2_cfg, dict):
            return
        if resolve_item_names(hero.get("inventory", []), j2_cfg.get("items", [])):
            self._prov_mark(prov, "hero.inventory", "<派生:物品名→item_id>")
        if resolve_action_item_names(j2_cfg.get("tasks", {}), j2_cfg.get("items", [])):
            self._prov_mark(prov, "war3.jiubing2.tasks", "<派生:动作物品名→id>")

    def get_provenance(self, task_name: str) -> Dict[str, List[str]]:
        """返回 provenance 映射：dot_path -> [写入来源链]（按写入顺序，末位为生效来源）。

        来源为配置名（如 "war3.jiubing2.tasks.endless.endless_善木木"）、
        "user_configs.json" 或 "<派生:xxx>"（inventory_slots/物品名解析等派生步骤）。

        :param task_name: 任务/配置名，返回其依赖闭包的 provenance（须先 load_task）
        """
        entry = self._task_configs.get(task_name)
        return entry[1] if entry else {}

    def get_write_events(self, task_name: str) -> list:
        """返回写入事件日志：[(dot_path, 来源, 写入值快照), ...]（按写入顺序）。

        TOML 继承层在前、补丁层在后——供 UI 查询逐层来源链（含各层原始值）。

        :param task_name: 任务/配置名（须先 load_task）
        """
        entry = self._task_configs.get(task_name)
        return list(entry[2]) if entry else []

    @staticmethod
    def reset():
        """重置单例 — 仅用于测试，生产代码不应调用。"""
        Config._instance = None


config = Config()
