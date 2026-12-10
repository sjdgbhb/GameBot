"""派生值解析 — 从源配置推导运行时字段的公共逻辑。

被 Config.load_task 与非标准加载路径（exe 入口用户覆盖后补解析等）共用，
避免同一段推导逻辑在多处手写复制。

bind 参数表不预写入配置字典，由调用点用 resolve_bind_cfg 按 bind_mode
实时选择；其余派生结果（hero.inventory 的 item_id 等）仍写入配置字典，
provenance 中以 "<派生:xxx>" 标记来源。
"""

import copy
import logging
from typing import NamedTuple, Optional

logger = logging.getLogger(__name__)


class TodoEntry(NamedTuple):
    """占位条目：path 为点路径（列表元素用 [key]/[id]/[下标]），fields 为 None 表示整条占位。"""

    path: str
    fields: Optional[tuple]


def collect_todos(node, prefix: str = "") -> list:
    """递归收集配置树中的 todo 占位标记。

    约定：`todo = true` 表示整条数据是占位；`todo = ["字段", ...]` 表示列出的字段是占位；
    其他取值（如 false）视为无占位。列表元素路径优先用元素的 key、其次 id、最后下标，
    避免表调整顺序后路径漂移。

    :param node: 任意配置节点（dict / list / 标量）
    :param prefix: 当前节点的点路径前缀
    :return: TodoEntry 列表（深度优先，父节点在前）
    """
    result = []
    if isinstance(node, dict):
        todo = node.get("todo")
        if todo is True:
            result.append(TodoEntry(prefix, None))
        elif isinstance(todo, list) and todo:
            result.append(TodoEntry(prefix, tuple(str(f) for f in todo)))
        for k, v in node.items():
            if k == "todo":
                continue
            result.extend(collect_todos(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            tag = i
            if isinstance(v, dict):
                if v.get("key") is not None:
                    tag = v["key"]
                elif v.get("id") is not None:
                    tag = v["id"]
            result.extend(collect_todos(v, f"{prefix}[{tag}]"))
    return result


def get_task_view(cfg: dict, task_name: str) -> dict:
    """沿 extends 链深合并任务视图（base first, leaf last）。

    变体不写的参数自动从基任务继承；要覆盖则写全路径打到基任务节点。
    只合并 war3.jiubing2.tasks.* 下的任务节点，非任务依赖（war3.jiubing2、kk、
    heroes 等）不参与——它们的配置已在各自命名空间节点中。

    :param cfg: load_task 返回的配置字典（含 _extends 映射）
    :param task_name: 任务全名（如 war3.jiubing2.tasks.endless.endless_善木木）
    :return: 深合并后的任务视图字典；无 extends 信息时返回空字典
    """
    extends_map = cfg.get("_extends", {})
    if not extends_map:
        return {}
    chain = []
    _collect_extends_chain(task_name, extends_map, chain, set())
    # 只合并任务节点（war3.jiubing2.tasks.* 下）
    task_chain = [n for n in chain if n.startswith("war3.jiubing2.tasks.")]
    view: dict = {}
    for name in task_chain:
        node = _get_nested(cfg, name.split("."))
        if isinstance(node, dict):
            _deep_merge(view, node)

    # 多原子编排不是任何一个原子任务的路线变体。编排叶节点未声明自己的 route 时，
    # 不能把 extends 链里某个原子任务的 route/points 误合并成编排任务的单一路线；
    # 其执行路线由 [this.orchestration] route_segments 组合。
    leaf_node = _get_nested(cfg, task_name.split("."))
    orchestration = view.get("orchestration")
    if (
        isinstance(leaf_node, dict)
        and isinstance(orchestration, dict)
        and orchestration.get("atomic_tasks")
        and "route" not in leaf_node
    ):
        view.pop("route", None)
        view.pop("points", None)
    if isinstance(leaf_node, dict) and leaf_node.get("movement_transfer") is not None:
        view.pop("route", None)
    return view


def _collect_extends_chain(name: str, extends_map: dict, chain: list, visited: set):
    """DFS 后序收集 extends 链（依赖在前、自身在后）。"""
    if name in visited:
        return
    visited.add(name)
    for dep in extends_map.get(name, []):
        _collect_extends_chain(dep, extends_map, chain, visited)
    chain.append(name)


def _get_nested(cfg: dict, parts: list):
    """按点路径段列表读取嵌套节点。"""
    node = cfg
    for p in parts:
        node = node.get(p) if isinstance(node, dict) else None
        if node is None:
            return None
    return node


def _deep_merge(base: dict, override: dict):
    """深度合并 override 到 base（原地修改 base）。"""
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = copy.deepcopy(value) if isinstance(value, (dict, list)) else value


def resolve_item_names(inventory: list, items: list) -> int:
    """将条目中的 item（物品名）解析为 item_id（原地修改）。

    支持用物品名替代数字 ID，提升配置可读性。已有 item_id 的条目不受影响。
    item 可写显示名 name、别名 aliases 或稳定 key；重复名先到先得
    （冲突检查由 ItemTable 构建时负责，这里不引入新的失败点）。

    :param inventory: 条目列表（原地修改）
    :param items: 物品定义表（含 id/name/key/aliases 字段，如 jiubing2.yaml 的 items）
    :return: 成功解析的条目数
    """
    if not inventory or not items:
        return 0
    name_to_id = {}
    for it in items:
        for ref in (it.get("name"), *(it.get("aliases") or []), it.get("key")):
            if ref and ref not in name_to_id:
                name_to_id[ref] = it.get("id")
    resolved = 0
    for entry in inventory:
        if "item_id" not in entry and "item" in entry:
            name = entry["item"]
            item_id = name_to_id.get(name)
            if item_id is not None:
                entry["item_id"] = item_id
                del entry["item"]
                resolved += 1
            else:
                logger.warning(f"物品名 '{name}' 未在物品定义表中找到，请检查 items 配置")
    return resolved


def resolve_action_item_names(tasks_cfg: dict, items: list) -> int:
    """将任务路径点 actions 中 type="item" 条目的 item（物品名）解析为 item_id（原地修改）。

    递归扫描 tasks 配置树中所有含 "actions" 列表的节点；
    只有 type="item" 的条目参与解析（type="skill" 的 skill 是技能名，不受影响）。

    :param tasks_cfg: war3.jiubing2.tasks 命名空间配置 dict
    :param items: 物品定义表（含 id/name 字段）
    :return: 成功解析的条目数
    """
    resolved = 0

    def _walk(node):
        nonlocal resolved
        if isinstance(node, dict):
            actions = node.get("actions")
            if isinstance(actions, list):
                item_acts = [a for a in actions if isinstance(a, dict) and a.get("type") == "item"]
                resolved += resolve_item_names(item_acts, items)
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for v in node:
                _walk(v)

    if isinstance(tasks_cfg, dict):
        _walk(tasks_cfg)
    return resolved


def has_full_kk_platform(config: dict) -> bool:
    """判断合并配置是否含完整 KK 平台操作配置。

    `kk.hotkeys` 是快捷键共享实体，单独存在不代表任务能操作 KK 大厅/房间；
    完整 KK 平台配置以平台能力键（window_title/main/room 等）为准。
    UI、EXE 入口与一致性测试必须共用本判定，避免把快捷键实体误判为完整 KK。
    """
    kk_cfg = config.get("kk") if isinstance(config, dict) else None
    if not isinstance(kk_cfg, dict):
        return False
    return any(key in kk_cfg for key in ("window_title", "main", "room"))


def derive_bind_mode(ns_cfg: dict) -> str:
    """返回命名空间级 bind_mode（war3.bind_mode / kk.bind_mode），默认 "foreground"。

    任务/变体要切换绑定模式，用绝对寻址段直接覆盖命名空间默认
    （文件里写 [war3] / [kk] 下的 bind_mode），任务 [this] 不设 bind_mode。
    """
    return ns_cfg.get("bind_mode", "foreground")


def resolve_bind_cfg(ns_cfg: dict) -> dict:
    """按命名空间级 bind_mode 选择前台/后台绑定参数表（调用时解析）。

    结果附带 bind_mode 供业务层判断（如后台时跳过活动窗口检测）；
    bind_window 只读 display/mouse/keypad/mode/public/bind_delay，忽略该键。

    :param ns_cfg: war3/kk 命名空间配置字典
    :return: 绑定参数表副本；无对应源表时只含 bind_mode
    """
    mode = derive_bind_mode(ns_cfg)
    src_key = "bind_background" if mode == "background" else "bind_foreground"
    bind_cfg = copy.deepcopy(ns_cfg.get(src_key) or {})
    bind_cfg["bind_mode"] = mode
    return bind_cfg


def force_bind_mode(config: dict, mode: str):
    """强制 war3/kk 命名空间的绑定模式（原地写 ns.bind_mode）。

    :param config: 合并后的配置字典（含 war3/kk 命名空间节点）
    :param mode: 强制模式（"foreground"/"background"），
        手动测试脚本等需要强制绑定模式的场景使用
    """
    for ns in ("war3", "kk"):
        ns_cfg = config.get(ns)
        if isinstance(ns_cfg, dict):
            ns_cfg["bind_mode"] = mode
