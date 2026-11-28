"""方案化配置加载 — 在 TOML 继承链之上应用方案上下文，产出运行时配置快照。

流程（与 Config.load_task 同构，差异在覆盖层）：
1. DFS 解析 extends 依赖 → 线性加载顺序
2. 方案 hero 字段替换加载顺序中的 heroes.* 依赖（沿用 user_configs hero 替换语义）
3. _build 深度合并 + provenance
4. 应用四级作用域补丁（global→task→account→profile），失效补丁标记 orphaned
5. target_player 派生注入（取方案账号 = KK 平台昵称）
6. 派生步骤：inventory_slots 注入、物品名→item_id 解析

返回的 dict 是只读快照：任务运行期间不回读数据库。
"""

from typing import Dict, List, Optional, Tuple

from .patches import apply_patches, collect_patches
from .system.core import Config


def load_task_with_profile(
    task_name: str,
    profile: Optional[dict],
    conn=None,
    cfg: Optional[Config] = None,
) -> Tuple[dict, Dict[str, List[str]]]:
    """按方案加载任务配置，返回 (合并配置快照, provenance)。

    :param task_name: 完整配置名，如 "war3.jiubing2.tasks.endless.endless"
    :param profile: 方案行（含 id/name/task/account/hero）；None 表示无方案纯继承链
    :param conn: 用户配置库连接；None 或 profile 为 None 时不应用任何补丁
    :param cfg: Config 实例（默认取全局单例）
    """
    if cfg is None:
        from .system.core import config as cfg  # 全局单例

    profile_id = profile["id"] if profile else None
    account = profile.get("account", "") if profile else ""
    hero = profile.get("hero", "") if profile else ""
    # 任务标识取末两段（组.任务，如 endless.endless），与 overrides 的 task scope 编码一致
    task_key = ".".join(task_name.split(".")[-2:])

    # 第一步：DFS 解析依赖
    order: List[str] = []
    cfg._resolve_order(task_name, order, [], set())

    # 第二步：方案英雄替换继承链中的 heroes.* 依赖
    if hero:
        hero_config_name = f"war3.jiubing2.heroes.{hero}"
        if cfg._file_path_for(hero_config_name).exists():
            order = [
                hero_config_name if name.startswith("war3.jiubing2.heroes.") else name
                for name in order
            ]
            if hero_config_name not in cfg._loaded_files:
                cfg._load_file(hero_config_name)

    # 第三步：TOML 继承链合并 + provenance
    prov: Dict[str, List[str]] = {}
    result = cfg._build(order, prov)

    # 第四步：应用用户层补丁（仅当有方案上下文且有库连接）
    invalid = []
    if conn is not None:
        patches = collect_patches(
            conn,
            task=task_key,
            account=account or None,
            profile_id=profile_id,
        )
        _applied, invalid = apply_patches(result, patches, prov=prov, conn=conn)

    # 第五步：target_player 派生注入（方案账号即 KK 平台昵称）
    if account:
        node = result
        for seg in task_name.split("."):
            node = node.setdefault(seg, {}) if isinstance(node, dict) else {}
        if isinstance(node, dict):
            node["target_player"] = account
            prov.setdefault(f"{task_name}.target_player", []).append("<派生:profile.account>")

    # 第六步：派生步骤（与 load_task 一致）
    cfg._inject_inventory_slots(result, prov)
    cfg._resolve_inventory_item_names(result, prov)

    # 失效补丁列表挂在返回值外——调用方（API 层）需要时另行查询，
    # 这里通过 conn 参数已写回 orphaned 标记
    return result, prov


def task_key_of(task_name: str) -> str:
    """完整配置名 → 任务标识（组.任务），与 task scope 编码一致。"""
    return ".".join(task_name.split(".")[-2:])
