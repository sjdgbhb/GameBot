"""补丁应用引擎 — 在 TOML 继承链合并结果上按作用域优先级应用用户补丁。

合并顺序（越具体越优先）：
    TOML 继承链 → global → task:<task> → account:<nick> → profile:<id>

覆盖语义：
- 叶子值直接替换；结构化子树（dict/list）整树替换，不做逐元素合并——
  与编辑粒度一致（用户编辑的就是整条路线/整个物品栏）；
- 每个被覆盖的路径在 provenance 追加 "<补丁:{scope}>" 来源；
- 校验失败（路径不存在于配置树 / 类型与默认值不兼容）的补丁跳过并标记
  orphaned，不中断加载；orphaned 补丁每次加载重新校验——若配置树恢复
  该路径（如版本回退）则自动复活为 active，绝不静默删除补丁记录。
"""

import copy
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from .store.repo import list_overrides_for, mark_orphaned

# 作用域优先级：数值越大越具体（后应用，覆盖前者）
_SCOPE_RANK = {"global": 0, "task": 1, "account": 2, "profile": 3}


def scope_rank(scope: str) -> int:
    """'task:endless.endless' → 1；未知维度按 global 处理。"""
    dim = scope.split(":", 1)[0]
    return _SCOPE_RANK.get(dim, 0)


def sort_patches(patches: List[dict]) -> List[dict]:
    """按作用域优先级排序（同级按 id 稳定序），后应用的赢。"""
    return sorted(patches, key=lambda p: (scope_rank(p["scope"]), p.get("id", 0)))


def _get_path(tree: dict, path: str) -> Tuple[bool, Any]:
    """按 dot-path 读配置树。返回 (是否存在, 值)。"""
    node = tree
    for seg in path.split("."):
        if not isinstance(node, dict) or seg not in node:
            return False, None
        node = node[seg]
    return True, node


def _set_path(tree: dict, path: str, value: Any) -> None:
    """按 dot-path 写入配置树，中间节点缺失时补 dict。"""
    segs = path.split(".")
    node = tree
    for seg in segs[:-1]:
        nxt = node.get(seg)
        if not isinstance(nxt, dict):
            nxt = {}
            node[seg] = nxt
        node = nxt
    node[segs[-1]] = copy.deepcopy(value) if isinstance(value, (dict, list)) else value


def _type_compatible(default: Any, patch: Any) -> bool:
    """补丁值与默认值类型兼容判定。

    bool 是 int 的子类须先判；数字之间 int/float 互通；
    其余按类型一致要求。默认值为 None（新增路径）时放行。
    """
    if default is None:
        return True
    if isinstance(default, bool):
        return isinstance(patch, bool)
    if isinstance(default, (int, float)):
        return isinstance(patch, (int, float)) and not isinstance(patch, bool)
    return isinstance(patch, type(default))


def apply_patches(
    result: dict,
    patches: List[dict],
    prov: Optional[Dict[str, List[str]]] = None,
    conn: Optional[sqlite3.Connection] = None,
    events: Optional[list] = None,
) -> Tuple[List[dict], List[dict]]:
    """把补丁应用到合并结果（原地修改），返回 (生效补丁, 失效补丁)。

    校验规则（spec config-resolution）：
    - 路径必须存在于配置树——不存在即失效（版本升级删字段的典型场景）；
    - 补丁值类型须与同路径默认值兼容。
    失效补丁跳过并（有 conn 时）标记 orphaned 写回库，不中断加载；
    orphaned 补丁每次加载重新校验，重新有效则复活回 active（记录永不静默删除）。

    :param result: TOML 继承链合并后的配置树
    :param patches: list_overrides_for 返回的补丁行（含 scope/path/value/status/id）
    :param prov: provenance 字典，生效补丁追加 "<补丁:{scope}>" 来源
    :param conn: 提供时把失效/复活状态写回库
    :param events: 可选写入事件日志（builder 同款），生效补丁追加
        (path, "<补丁:{scope}>", value) 供逐层来源链查询
    """
    applied: List[dict] = []
    invalid: List[dict] = []
    for p in sort_patches(patches):
        path, value = p["path"], p["value"]
        exists, default = _get_path(result, path)
        if not exists or not _type_compatible(default, value):
            invalid.append(p)
            if conn is not None and p.get("status") != "orphaned":
                mark_orphaned(conn, p["id"], True)
            continue
        _set_path(result, path, value)
        if conn is not None and p.get("status") == "orphaned":
            mark_orphaned(conn, p["id"], False)  # 重新有效，复活
        if prov is not None:
            prov.setdefault(path, []).append(f"<补丁:{p['scope']}>")
        if events is not None:
            events.append((path, f"<补丁:{p['scope']}>", copy.deepcopy(value)))
        applied.append(p)
    return applied, invalid


def build_layer_chain(events: List[tuple], path: str) -> List[dict]:
    """从写入事件日志提取某路径的逐层来源链（含各层原始值）。

    返回按写入顺序的 [{"source": 来源, "value": 该层写入值}, ...]——
    末位为生效层；TOML 继承层在前，补丁层在后。
    """
    return [
        {"source": source, "value": copy.deepcopy(value)}
        for p, source, value in (events or [])
        if p == path
    ]


def collect_patches(
    conn: sqlite3.Connection,
    task: Optional[str] = None,
    account: Optional[str] = None,
    profile_id: Optional[int] = None,
) -> List[dict]:
    """收集上下文相关的全部补丁（语义同 list_overrides_for，便于业务层调用）。"""
    return list_overrides_for(conn, task=task, account=account, profile_id=profile_id)
