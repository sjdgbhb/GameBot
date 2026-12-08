"""配置系统核心 — Config 单例类，组合所有 mixin，提供配置加载和访问接口。

继承规则：
1. 依赖继承：配置文件的命名空间由路径推导、extends 列表声明继承，
   按深度优先后序展开为线性加载顺序（每个文件只加载一次，类似 Python import），
   同名可继承节点深度合并（未覆盖的字段从父配置继承，已覆盖的字段递归覆盖）。
   文件内使用 this 简写代替完整命名空间前缀。
2. 命名空间约定：config 目录下的一级文件夹名和顶层 .yaml 文件名构成命名空间根
   （如 war3、base、kk、web）。YAML 顶层键命中命名空间根的（如 war3）
   保留在路径下；hero 是唯一保留在顶层的键（局内唯一英雄，任务层横向覆盖英雄层）。
   其余裸键不再提升到顶层（旧"共享区"已废弃）——请用 this.xxx 归入自身命名空间。
   不递归扫描子目录——新建子目录不会改变现有 YAML 的合并语义。
3. 英雄互斥：一场游戏只能玩一个英雄。heroes.* 配置互斥生效——加载顺序中最后一个
   英雄配置整体替换之前英雄贡献的顶层节点。
4. hero 浅合并：hero 是顶层键但做浅合并处理——合并顶层子键（skills/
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
- core.py     — Config 类 + 单例 + load_task + 访问方法（本文件）
"""

import copy
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .base import CONTROL_KEYS, EXCLUSIVE_NAMESPACES, ConfigurationError
from .builder import ConfigBuilderMixin
from .derive import resolve_action_item_names, resolve_item_names
from .loader import ConfigLoaderMixin
from .planning_schema import validate_planning_config
from .resolver import ConfigResolverMixin
from .task_schema import is_task_config_name, validate_task_closure


class Config(ConfigLoaderMixin, ConfigResolverMixin, ConfigBuilderMixin):
    """全局配置单例 — 通过多继承组合各 mixin 的能力。

    职责划分（mixin 模块）：
    - ConfigLoaderMixin   — YAML 文件加载缓存、命名空间拆分
    - ConfigResolverMixin — DFS 后序依赖解析、循环依赖检测
    - ConfigBuilderMixin  — 合并构建、深度合并、英雄互斥

    本类自身保留：单例控制、load_task 编排、路径解析（project_root/resolve_path）。

    设计约束：load_task 返回的合并字典是唯一真相，本类不保留"当前配置"全局状态；
    消费方持有返回的 dict（业务层注入各命名空间子树，工具/子进程自行 load_task）。
    """

    _EXCLUSIVE_NAMESPACES = EXCLUSIVE_NAMESPACES
    _CONTROL_KEYS = CONTROL_KEYS

    _instance: Optional["Config"] = None
    _instance_lock = threading.Lock()  # 单例创建锁，保证多线程下只创建一个实例
    _loaded_files: Dict[str, dict]  # 配置名 -> 原始 YAML 解析结果（缓存）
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
        routes: Optional[list] = None,
        facts: Optional[list] = None,
        account_float_y: Optional[int] = None,
        account_float_x: Optional[int] = None,
    ) -> None:
        """设置进程级用户层上下文——任务进程启动时调用一次，随后所有
        load_task 自动合并四级作用域补丁与用户路线快照。

        快照语义（spec config-resolution）：补丁与用户路线在设置上下文时一次性收集固化，
        任务运行期间不回读用户配置库；校验失效标记不写回（任务进程对库只读，
        写回是配置器路径 load_task_with_profile 的职责）。

        :param patches: 测试/工具可直接注入补丁列表；缺省从 conn 收集
        :param routes: 测试/工具可直接注入用户路线列表；缺省从 conn 收集
        """
        if conn is not None:
            from ..store.repo import list_routes, list_world_facts  # 延迟导入避免循环依赖

            if patches is None:
                from ..patches import collect_patches  # 延迟导入避免循环依赖

                patches = collect_patches(conn, task=task, account=account, profile_id=profile_id)
            if routes is None:
                routes = list_routes(conn)
            if facts is None:
                facts = list_world_facts(conn)
        self._user_ctx = {
            "task": task,
            "account": account,
            "profile_id": profile_id,
            "hero": hero or "",
            "patches": list(patches or []),
            "routes": copy.deepcopy(list(routes or [])),
            "facts": copy.deepcopy(list(facts or [])),
            "account_float_y": account_float_y,
            "account_float_x": account_float_x,
        }
        self._task_configs.clear()  # 上下文变更，缓存全部失效

    def clear_user_context(self) -> None:
        """清除用户层上下文（恢复纯 YAML 继承链加载）。"""
        self._user_ctx = None
        self._task_configs.clear()

    def load_task(self, task_name: str) -> dict:
        """按需加载配置及其依赖，返回该配置依赖闭包的合并结果（缓存）。

        入参是任意配置名（任务、命名空间均可，如 "kk"、"base"）；返回的字典
        是唯一真相——调用方自行持有并分发命名空间子树，无全局"当前配置"。

        用户层补丁：进程经 set_user_context 设置上下文后，合并链末尾自动
        应用四级作用域补丁快照（global→task→account→profile）并注入
        target_player/英雄替换；无上下文时返回纯 YAML 继承链结果。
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
            account_float_x=ctx.get("account_float_x"),
            conn=None,  # 任务进程对库只读——失效校验执行但不写回 orphaned
            user_routes=ctx.get("routes") or [],
            user_facts=ctx.get("facts") or [],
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
        account_float_x: Optional[int] = None,
        conn=None,
        user_routes: Optional[list] = None,
        user_facts: Optional[list] = None,
    ) -> Tuple[dict, Dict[str, List[str]], list]:
        """合并管线（load_task 与配置器 load_task_with_profile 共用的唯一真相）：

        DFS 依赖解析 → 英雄替换 → YAML 合并（provenance+事件）→ 用户层补丁
        （含失效校验）→ route 引用注入 → target_player 派生 → 派生步骤。

        :param conn: 提供时补丁校验结果（orphaned/复活）写回库——仅配置器路径；
            任务进程传 None 保持只读
        :param user_routes: 任务进程启动时固化的用户路线快照；配置器路径通常传 conn 实时查询
        :return: (合并配置, provenance, 写入事件日志)
        """
        # 第一步：DFS 解析依赖，得到线性加载顺序。
        # 方案指定英雄时不能只把英雄放到最前：公共父级/任务自身的 [hero] 段
        # 仍必须按继承顺序覆盖英雄默认值。因此先解析任务原始闭包，再按两种情况
        # 放置方案英雄：
        # - 闭包已有 heroes.*：在原英雄位置替换，保持替换前后的相对顺序不变；
        # - 闭包无 heroes.*：把英雄依赖链插入首个任务配置前，让任务 [hero]
        #   物品栏等任务级覆盖仍可覆盖英雄默认物品栏。
        order: List[str] = []
        visited = set()
        hero_config_name = f"war3.jiubing2.heroes.{hero}" if hero else ""
        hero_path = self._file_path_for(hero_config_name) if hero else None
        hero_injected = bool(hero and hero_path and hero_path.exists())
        self._resolve_order(task_name, order, [], visited)

        if hero_injected:
            base_order_len = len(order)
            self._resolve_order(hero_config_name, order, [], visited)
            hero_chain = order[base_order_len:]
            del order[base_order_len:]
            if hero_chain and hero_chain[-1] == hero_config_name:
                hero_deps = hero_chain[:-1]
            else:
                # 英雄已在任务闭包中时不会产生新增链；防御性处理异常顺序。
                hero_deps = [name for name in hero_chain if name != hero_config_name]

            hero_insert_block = hero_deps + [hero_config_name]
            if any(name.startswith("war3.jiubing2.heroes.") for name in order):
                # 原位替换原生英雄；多个英雄依赖只保留第一个位置，方案英雄是唯一英雄。
                normalized_order: List[str] = []
                inserted = False
                for name in order:
                    if name.startswith("war3.jiubing2.heroes."):
                        if not inserted:
                            normalized_order.extend(hero_insert_block)
                            inserted = True
                        continue
                    normalized_order.append(name)
                order = normalized_order
            else:
                # 无默认英雄任务：插入到首个任务配置前，确保英雄技能池可见，
                # 同时保留任务级 [hero] 浅合并覆盖。
                insert_at = len(order)
                for idx, name in enumerate(order):
                    if is_task_config_name(name):
                        insert_at = idx
                        break
                order = order[:insert_at] + hero_insert_block + order[insert_at:]

        # 第三步：按加载顺序合并配置（同时记录 provenance 与写入事件日志）
        prov: Dict[str, List[str]] = {}
        events: list = []
        result = self._build(order, prov, events)

        # 第三步半：合并快捷键引用实体。它不是 extends 依赖：不进 _extends/任务视图，
        # 只把共享数据放到 kk.hotkeys.*，并必须在用户补丁前完成，保证补丁可校验/覆盖。
        self._merge_hotkeys_reference_entity(result, prov, events)

        # 第四步：应用用户层补丁（global→task→account→profile）
        if patches:
            from ..patches import apply_patches  # 延迟导入避免循环依赖

            apply_patches(result, patches, prov=prov, conn=conn, events=events)

        # 第四步半子：用户层世界事实并入场景闭包。锚点/移动事实是一等实体，
        # 不是 dot-path 补丁；必须在 route 引用解析与 EntityRegistry 构建前完成。
        self._merge_user_world_facts(result, prov, conn=conn, user_facts=user_facts)

        # 第四步半：任务共享字段 schema 校验。旧字段与类型错误在路线注入前直接拒绝加载，
        # 避免 runner/UI 在运行中才遇到歧义配置。
        schema_errors = self._validate_task_schema(result, order)
        if schema_errors:
            detail = "\n".join(f"- {err}" for err in schema_errors)
            raise ConfigurationError(f"任务配置 schema 校验失败：\n{detail}")

        # 第四步半甲：用户导航路线并入场景闭包。导航路线是场景拓扑数据，
        # EntityRegistry 仍以配置闭包为唯一输入；这里只注入当前闭包已声明的场景，
        # 闭包外场景的用户路线保持不可见（与系统场景闭包语义一致）。
        self._merge_user_navigation_routes(result, prov, conn=conn, user_routes=user_routes)

        # 第四步半乙：解析任务节点的 route 路线引用，注入路线 points。
        # 必须在补丁之后——方案/账号级补丁可改 route 引用目标，注入内容须跟随最终引用。
        self._resolve_route_references(result, prov, conn=conn, user_routes=user_routes)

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

        # 第五步半：账号浮窗 XY 派生注入——多开位置属账号级属性（accounts.float_x/float_y），
        # 运行时只读 base.float_window.x/y，此处与 target_player 同机制派生
        if account_float_x is not None or account_float_y is not None:
            base_node = result.setdefault("base", {})
            if isinstance(base_node, dict):
                fw = base_node.setdefault("float_window", {})
                if isinstance(fw, dict):
                    if account_float_x is not None:
                        fw["x"] = account_float_x
                        prov.setdefault("base.float_window.x", []).append("<派生:account.float_x>")
                    if account_float_y is not None:
                        fw["y"] = account_float_y
                        prov.setdefault("base.float_window.y", []).append("<派生:account.float_y>")

        # 将 kk.hotkeys.inventory_slots 派生到 hero_cfg，供 get_inventory_hotkey(s) 查找快捷键
        self._inject_inventory_slots(result, prov)
        # 将 inventory 中的 item 物品名解析为 item_id、路径点 actions 中 item 名解析为 id
        self._resolve_inventory_item_names(result, prov)
        # 神碎互斥规则校验：激活与吸收覆盖同位置非法（非法配置直接拒绝加载）
        self._validate_shard_rules(result)

        return result, prov, events

    def _validate_task_schema(self, config: dict, order: list) -> list:
        """校验依赖闭包内九兵任务的共享配置 schema。

        普通共享字段按合并后的任务视图校验；`[kk]` 跨命名空间覆盖必须逐文件判定，
        因为只有写了完整 KK 平台依赖（extends 链中含 kk）的任务才允许覆盖 [kk]。
        """
        task_names = [name for name in order if is_task_config_name(name)]
        errors = validate_task_closure(config, task_names)
        errors.extend(validate_planning_config(config))
        has_full_kk = "kk" in order
        for name in task_names:
            raw = self._load_file(name)
            if isinstance(raw.get("kk"), dict) and not has_full_kk:
                errors.append(f"{name}: [kk] 覆盖仅允许用于继承完整 kk 平台配置的任务")
        return errors

    @staticmethod
    def _user_fact_rows(conn=None, user_facts: Optional[list] = None) -> list:
        """取用户层世界事实列表：任务进程用启动快照；配置器路径用连接实时读取。"""
        if user_facts is not None:
            return list(user_facts)
        if conn is not None:
            from ..store.repo import list_world_facts  # 延迟导入避免循环依赖

            return list_world_facts(conn)
        return []

    def _merge_user_world_facts(self, config: dict, prov=None, *, conn=None, user_facts: Optional[list] = None):
        """把用户层锚点/移动事实并入当前配置闭包中的场景定义。

        只注入闭包已声明的场景；闭包外场景保持不可见，与系统场景闭包语义一致。
        事实 id 采用 `<场景>.<事实>`，合并到场景内时使用点分后半段作为本地键。
        """
        j2 = config.get("war3", {}).get("jiubing2")
        scenes = j2.get("scenes") if isinstance(j2, dict) else None
        if not isinstance(scenes, dict):
            return
        for row in self._user_fact_rows(conn=conn, user_facts=user_facts):
            fact_id = row.get("id")
            if not isinstance(fact_id, str) or "." not in fact_id:
                continue
            scene_id, local_id = fact_id.split(".", 1)
            scene_cfg = scenes.get(scene_id)
            if not isinstance(scene_cfg, dict):
                continue
            payload = copy.deepcopy(row.get("payload") or {})
            if not isinstance(payload, dict):
                continue
            payload.pop("scene", None)
            if row.get("kind") == "anchor":
                scene_cfg.setdefault("anchors", {})[local_id] = payload
                self._prov_mark(prov, f"war3.jiubing2.scenes.{scene_id}.anchors.{local_id}", "<用户层锚点>")
            elif row.get("kind") == "movement_fact":
                scene_cfg.setdefault("edges", {}).setdefault("routes", {})[local_id] = payload
                self._prov_mark(prov, f"war3.jiubing2.scenes.{scene_id}.edges.routes.{local_id}", "<用户层移动事实>")

    @staticmethod
    def _user_route_rows(conn=None, user_routes: Optional[list] = None) -> list:
        """取用户路线列表：任务进程用启动快照；配置器路径用连接实时读取。"""
        if user_routes is not None:
            return list(user_routes)
        if conn is not None:
            from ..store.repo import list_routes  # 延迟导入避免循环依赖

            return list_routes(conn)
        return []

    def _merge_user_navigation_routes(self, config: dict, prov=None, *, conn=None, user_routes: Optional[list] = None):
        """把用户层 navigation 路线作为闭包元数据传给 EntityRegistry。

        这里不直接改写场景拓扑：EntityRegistry 才是场景/路线实体的唯一组装点。
        `_user_navigation_routes` 以下划线开头，配置器展示树会按控制键剔除；
        EntityRegistry 构建时再把它们合并进对应场景的 edges.routes。
        """
        j2 = config.get("war3", {}).get("jiubing2")
        if not isinstance(j2, dict):
            return
        nav_rows = []
        for row in self._user_route_rows(conn=conn, user_routes=user_routes):
            if row.get("type") == "navigation":
                nav_rows.append({"id": row.get("id"), "content": copy.deepcopy(row.get("content"))})
        if nav_rows:
            j2["_user_navigation_routes"] = nav_rows
            self._prov_mark(prov, "war3.jiubing2._user_navigation_routes", "<派生:用户导航路线>")

    def _resolve_route_references(self, config: dict, prov=None, *, conn=None, user_routes: Optional[list] = None):
        """将任务节点的 route 路线引用解析为路线 points 注入（原地修改）。

        路线是一等实体：系统路线定义在 war3/jiubing2/routes/<id>.yaml（纯数据文件，
        不参与 extends 合并闭包，按引用按需加载）；用户路线存 SQLite。任务以
        route = "<id>" 引用，禁止再内联 points。变体覆盖 route 键时各自节点注入
        各自路线的 points，get_task_view 沿链合并后末位节点生效——与现有标量覆盖语义一致。
        """
        tasks = config.get("war3", {}).get("jiubing2", {}).get("tasks")
        if not isinstance(tasks, dict):
            return
        registry = None

        def validate_route_segments(node: dict, path: str) -> None:
            """校验多原子编排的路线片段映射。

            个人成就把编排直接放在 orchestration 下；声望城市段把可选方案放在
            variants[] 下。两者结构不同，但持有 route_segments 的节点都必须满足
            “tasks 覆盖 atomic_tasks”的同一不变量。
            """
            container = node if "route_segments" in node else node.get("orchestration")
            if not isinstance(container, dict):
                return
            segments = container.get("route_segments")
            if segments is None:
                return
            seg_root = f"{path}.route_segments" if container is node else f"{path}.orchestration.route_segments"
            if not isinstance(segments, list) or not segments:
                raise ConfigurationError(f"{seg_root} 必须是非空数组")
            atomic_tasks = container.get("atomic_tasks") or []
            atomic_keys = {spec.get("key") for spec in atomic_tasks if isinstance(spec, dict) and spec.get("key")}
            covered: set[str] = set()
            seen_routes: set[str] = set()
            for index, segment in enumerate(segments):
                seg_path = f"{seg_root}[{index}]"
                if not isinstance(segment, dict):
                    raise ConfigurationError(f"{seg_path} 必须是配置对象")
                route_id = segment.get("route")
                if not isinstance(route_id, str) or not route_id:
                    raise ConfigurationError(f"{seg_path} 缺少 route 引用")
                if route_id in seen_routes:
                    raise ConfigurationError(f"{seg_root} 中路线 '{route_id}' 重复")
                seen_routes.add(route_id)
                tasks = segment.get("tasks")
                if not isinstance(tasks, list) or not tasks or not all(isinstance(key, str) and key for key in tasks):
                    raise ConfigurationError(f"{seg_path}.tasks 必须是非空任务 key 列表")
                unknown = [key for key in tasks if key not in atomic_keys]
                if unknown:
                    raise ConfigurationError(f"{seg_path}.tasks 引用未知原子任务: {unknown}")
                covered.update(tasks)
            missing = sorted(atomic_keys - covered)
            if missing:
                raise ConfigurationError(f"{seg_root} 未覆盖 atomic_tasks: {missing}")

        def walk(node, path: str):
            nonlocal registry
            if not isinstance(node, dict):
                return
            validate_route_segments(node, path)
            transfer = node.get("movement_transfer")
            if transfer is not None:
                if not isinstance(transfer, dict):
                    raise ConfigurationError(f"{path}.movement_transfer 必须是配置对象")
                if node.get("route") is not None:
                    raise ConfigurationError(f"{path}: movement_transfer 与 route 不能同时存在")
                if "points" in node:
                    raise ConfigurationError(f"{path}: movement_transfer 与内联 points 不能同时存在")
                opportunity = node.get("opportunity") or {}
                atomic_key = opportunity.get("atomic_task")
                atomic_cfg = (
                    config.get("war3", {})
                    .get("jiubing2", {})
                    .get("tasks", {})
                    .get("atomic", {})
                    .get(atomic_key, {})
                )
                return_anchor = atomic_cfg.get("npc_anchor")
                scene = transfer.get("scene")
                target_anchor = transfer.get("target_anchor")
                if not all(isinstance(v, str) and v for v in (return_anchor, scene, target_anchor)):
                    raise ConfigurationError(
                        f"{path}.movement_transfer: 需要 opportunity.atomic_task 的 npc_anchor、scene、target_anchor"
                    )
                if registry is None:
                    from GameBot.runner.business.war3.jiubing2.entity_registry import EntityRegistry

                    registry = EntityRegistry.from_cfg(config, user_routes=user_routes)
                outbound_ref = f"{scene}.{return_anchor}_to_{target_anchor}"
                return_ref = f"{scene}.{target_anchor}_to_{return_anchor}"
                try:
                    outbound = registry.movement_fact(outbound_ref)
                    returning = registry.movement_fact(return_ref)
                except Exception as e:
                    raise ConfigurationError(
                        f"{path}.movement_transfer: 缺少移动事实 {outbound_ref!r}/{return_ref!r}：{e}"
                    ) from None
                if len(outbound.points) != 1 or len(returning.points) != 1:
                    raise ConfigurationError(f"{path}.movement_transfer: 移动事实 {outbound_ref}/{return_ref} 必须可解析为单走点")
                node["points"] = [copy.deepcopy(outbound.points[0].data), copy.deepcopy(returning.points[0].data)]
                self._prov_mark(prov, f"{path}.points", "<派生:movement_transfer移动事实>")

            route_id = node.get("route")
            if route_id is not None:
                if not isinstance(route_id, str) or not route_id or "." in route_id:
                    raise ConfigurationError(f"{path}: route 引用须为单段路线 id，实际: {route_id!r}")
                if "points" in node:
                    raise ConfigurationError(
                        f"{path}: 同时存在 route 引用与内联 points——内联 points 已废弃，"
                        "路线内容请编辑 routes/ 下的路线文件"
                    )
                route_content = self._load_execution_route_content(route_id, path, conn=conn, user_routes=user_routes)
                raw_points = route_content["points"]
                uses_anchor = any(isinstance(pt, dict) and "anchor" in pt for pt in raw_points)
                uses_inline = any(
                    isinstance(pt, dict) and ("coords" in pt or "mini_coords" in pt) for pt in raw_points
                )
                if uses_anchor:
                    # 新作业轨迹格式：存储层只写 anchor/offset；注入运行节点时才由锚点派生坐标。
                    if uses_inline:
                        raise ConfigurationError(
                            f"{path}: 路线 '{route_id}' 同时存在 anchor 点位与内联 coords/mini_coords；"
                            "坐标只能定义在锚点上"
                        )
                    if registry is None:
                        from GameBot.runner.business.war3.jiubing2.entity_registry import EntityRegistry

                        registry = EntityRegistry.from_cfg(config, user_routes=user_routes)
                    try:
                        points = registry.resolve_work_track_points(route_id, route_content)
                    except Exception as e:
                        raise ConfigurationError(f"{path}: 路线 '{route_id}' 的锚点引用无法解析：{e}") from None
                elif uses_inline:
                    raise ConfigurationError(
                        f"{path}: 路线 '{route_id}' 仍使用内联 coords/mini_coords；"
                        "作业轨迹点位必须改为 anchor + offset，坐标只能定义在场景锚点上"
                    )
                else:
                    raise ConfigurationError(f"{path}: 路线 '{route_id}' 的 points 缺少 anchor 引用")
                is_atomic_route = (
                    path.startswith("war3.jiubing2.tasks.atomic.")
                    or ".route_segments[" in path
                    or isinstance(node.get("atomic_task"), str)
                )
                if is_atomic_route:
                    markers = [pt for pt in points if isinstance(pt, dict) and pt.get("first_kill")]
                    if len(markers) != 1:
                        raise ConfigurationError(
                            f"原子任务路线 {path} 引用的路线 '{route_id}' 必须且只能有一个 first_kill = true 点，"
                            f"实际 {len(markers)} 个；任务间隔需要从第一个杀怪点开始计时"
                        )
                node["points"] = points
                self._prov_mark(prov, f"{path}.points", "<派生:route引用>")
                self._validate_opportunity_route_links(
                    config, node, path, route_content, conn=conn, user_routes=user_routes
                )
            for key, value in node.items():
                if key == "points":
                    continue
                if isinstance(value, dict):
                    walk(value, f"{path}.{key}")
                elif isinstance(value, list):
                    for index, item in enumerate(value):
                        if isinstance(item, dict):
                            walk(item, f"{path}.{key}[{index}]")

        walk(tasks, "war3.jiubing2.tasks")

    @staticmethod
    def _find_user_route(route_id: str, conn=None, user_routes: Optional[list] = None) -> Optional[dict]:
        """按 id 查用户路线：优先使用任务启动快照，其次用配置器连接实时查询。"""
        if user_routes is not None:
            return next((r for r in user_routes if r.get("id") == route_id), None)
        if conn is not None:
            from ..store.repo import get_route  # 延迟导入避免循环依赖

            return get_route(conn, route_id)
        return None

    def _validate_opportunity_route_links(
        self,
        config: dict,
        node: dict,
        path: str,
        transfer_content: dict,
        *,
        conn=None,
        user_routes: Optional[list] = None,
    ):
        """校验“机会原子任务 ↔ 圣痕往返路线”的 NPC 一致性。

        升级圣痕的第二段路不是固定回守卫队长，而是回到当前机会任务的发布 NPC。
        原子任务用 npc_anchor 声明任务NPC；往返路线用 return_anchor 声明第二段返回的NPC。
        两者不一致时，脚本会走回错误NPC，必须在配置加载期拒绝。
        """
        opportunity = node.get("opportunity")
        if not isinstance(opportunity, dict) or not opportunity.get("atomic_task"):
            return
        if transfer_content.get("scene") != "blackstone_city" or transfer_content.get("purpose") != "stigmata_transfer":
            raise ConfigurationError(
                f"{path}: 升级圣痕往返路线必须是 blackstone_city / stigmata_transfer 路线，"
                f"实际 scene={transfer_content.get('scene')!r}, purpose={transfer_content.get('purpose')!r}"
            )
        atomic_key = opportunity.get("atomic_task")
        atomic_cfg = config.get("war3", {}).get("jiubing2", {}).get("tasks", {}).get("atomic", {}).get(atomic_key, {})
        expected_npc = atomic_cfg.get("npc_anchor")
        actual_npc = transfer_content.get("return_anchor")
        if expected_npc:
            if not actual_npc:
                raise ConfigurationError(
                    f"{path}: 圣痕往返路线缺少 return_anchor；无法确认第二段是否返回任务NPC '{expected_npc}'"
                )
            if actual_npc != expected_npc:
                raise ConfigurationError(
                    f"{path}: 机会任务 '{atomic_key}' 的任务NPC为 '{expected_npc}'，"
                    f"但圣痕往返路线第二段返回 '{actual_npc}'；请更换与该NPC匹配的往返路线"
                )
        opportunity_route = opportunity.get("route")
        if opportunity_route:
            opportunity_content = self._load_execution_route_content(
                opportunity_route, f"{path}.opportunity", conn=conn, user_routes=user_routes
            )
            if opportunity_content.get("scene") != "blackstone_city" or opportunity_content.get("purpose") != "atomic":
                raise ConfigurationError(
                    f"{path}.opportunity: 获取圣痕升级机会必须使用 blackstone_city / atomic 路线，"
                    f"实际 scene={opportunity_content.get('scene')!r}, purpose={opportunity_content.get('purpose')!r}"
                )

    def _load_execution_route_content(
        self,
        route_id: str,
        task_path: str,
        *,
        conn=None,
        user_routes: Optional[list] = None,
    ) -> dict:
        """按 系统层→用户层 顺序加载执行路线完整内容（points + scene/purpose/return_anchor 等元数据）。"""
        cfg_name = f"war3.jiubing2.routes.{route_id}"
        route_path = self._file_path_for(cfg_name)
        if route_path.exists():
            raw = self._load_file(cfg_name)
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
            return copy.deepcopy(node)

        row = self._find_user_route(route_id, conn=conn, user_routes=user_routes)
        if row is None:
            raise ConfigurationError(
                f"任务 {task_path} 引用的路线 '{route_id}' 不存在"
                f"（系统层预期文件：{route_path}；用户层路线中亦无该 id）"
            )
        rtype = row.get("type")
        if rtype != "execution":
            raise ConfigurationError(
                f"任务 {task_path} 引用的用户路线 '{route_id}' 类型为 {rtype}，任务只能引用执行路线（execution）"
            )
        content = row.get("content")
        if not isinstance(content, dict) or "points" not in content:
            raise ConfigurationError(f"用户路线 '{route_id}' 缺少 points 定义（content 须包含 points 数组）")
        if not isinstance(content["points"], list):
            raise ConfigurationError(
                f"用户路线 '{route_id}' 的 points 须为数组，实际: {type(content['points']).__name__}"
            )
        return copy.deepcopy(content)

    def _load_execution_route(
        self,
        route_id: str,
        task_path: str,
        *,
        conn=None,
        user_routes: Optional[list] = None,
    ) -> list:
        """按 系统层→用户层 顺序加载执行路线，返回 points 深拷贝。"""
        content = self._load_execution_route_content(route_id, task_path, conn=conn, user_routes=user_routes)
        return copy.deepcopy(content["points"])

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
            if (
                isinstance(pair, (list, tuple))
                and len(pair) == 2
                and len(absorb_index) == 2
                and pair[0] == absorb_index[0]
                and pair[1] == absorb_index[1]
            ):
                raise ValueError(
                    f"神碎配置非法：第{absorb_index[0]}页位置{absorb_index[1]}已激活，不能在激活的位置上吸收覆盖神碎"
                )

    def _merge_hotkeys_reference_entity(self, config: dict, prov=None, events=None):
        """把 `kk.hotkeys` 作为快捷键引用实体并入含 hero 的配置闭包。

        这是引用实体合并，不是继承：不进入 `_extends`/任务视图，也不触发完整
        KK 平台配置。只在结果含 `hero` 时触发，避免 base/纯平台闭包携带无关数据。
        """
        if not isinstance(config.get("hero"), dict):
            return
        hotkeys_name = "kk.hotkeys"
        hotkeys_path = self._file_path_for(hotkeys_name)
        if not hotkeys_path.exists():
            raise ConfigurationError(f"快捷键引用实体缺失: {hotkeys_name} -> {hotkeys_path}")
        raw = self._load_file(hotkeys_name)
        if raw.get("extends"):
            raise ConfigurationError(f"{hotkeys_name} 是纯共享数据实体，禁止非空 extends")
        inheritable, namespaced = self._split_sections(raw)
        if inheritable:
            raise ConfigurationError(f"{hotkeys_name} 只能写 [this] 命名空间数据，不能写可继承顶层键")
        self._deep_merge(config, namespaced, _prov=prov, _source=hotkeys_name, _events=events)

    def _inject_inventory_slots(self, config: dict, prov=None):
        """将补丁后的 kk.hotkeys.inventory_slots 派生为 hero.inventory_slots。

        kk/hotkeys.yaml 定义默认的格子→快捷键映射；英雄/任务/用户补丁显式提供
        hero.inventory_slots 时优先，运行时消费方仍只读 hero.inventory_slots。
        """
        kk_cfg = config.get("kk", {})
        if not isinstance(kk_cfg, dict):
            return
        hotkeys_cfg = kk_cfg.get("hotkeys", {})
        if not isinstance(hotkeys_cfg, dict):
            return
        kk_slots = hotkeys_cfg.get("inventory_slots")
        if kk_slots:
            hero = config.setdefault("hero", {})
            if "inventory_slots" not in hero:
                hero["inventory_slots"] = copy.deepcopy(kk_slots)
                self._prov_mark(prov, "hero.inventory_slots", "<派生:kk.hotkeys.inventory_slots>")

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
        "<派生:xxx>"（inventory_slots/物品名解析/target_player 等派生步骤）。

        :param task_name: 任务/配置名，返回其依赖闭包的 provenance（须先 load_task）
        """
        entry = self._task_configs.get(task_name)
        return entry[1] if entry else {}

    def get_write_events(self, task_name: str) -> list:
        """返回写入事件日志：[(dot_path, 来源, 写入值快照), ...]（按写入顺序）。

        YAML 继承层在前、补丁层在后——供 UI 查询逐层来源链（含各层原始值）。

        :param task_name: 任务/配置名（须先 load_task）
        """
        entry = self._task_configs.get(task_name)
        return list(entry[2]) if entry else []

    @staticmethod
    def reset():
        """重置单例 — 仅用于测试，生产代码不应调用。"""
        Config._instance = None


config = Config()
