"""exe 入口用户配置键映射 — 中文名 TOML 简写键 → 配置树命名空间路径。

各 `exe/<task>/<task>_exe.py` 入口共用本模块（此前为逐文件复制的重复代码）。
exe 用户配置采用简写顶层键（如 [tasks.x]、[dm]），加载时需重映射到完整
命名空间路径（war3.jiubing2.tasks.x / base.dm）。
"""

import copy

# 命名空间顶层键：与配置树命名空间根同名，直接归入对应路径
NS_TOP_KEYS = {"war3", "kk", "base", "web", "hero"}
# 归属 base 命名空间的用户简写键
BASE_USER_KEYS = {"dm", "paths", "inference", "float_window"}


def deep_merge(base: dict, override: dict) -> dict:
    """深度合并：override 覆盖 base，base 被原地修改。

    两边都是 dict → 递归合并；否则 override 直接覆盖（dict/list 深拷贝）。
    """
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            deep_merge(base[key], value)
        else:
            base[key] = copy.deepcopy(value) if isinstance(value, (dict, list)) else value
    return base


def remap_user_cfg(user_cfg: dict) -> dict:
    """把用户配置里的简写顶层键重映射到命名空间路径（如 [tasks.x] → war3.jiubing2.tasks.x）。"""
    remapped = {}
    for key, value in user_cfg.items():
        if key in NS_TOP_KEYS:
            if isinstance(value, dict):
                # NS 顶层键必须合并而非整表赋值（否则 [war3] 段会吞掉排在它前面的 [tasks.*] 段）
                deep_merge(remapped.setdefault(key, {}), value)
            else:
                remapped[key] = value
        elif key in BASE_USER_KEYS:
            remapped.setdefault("base", {})[key] = value
        else:
            remapped.setdefault("war3", {}).setdefault("jiubing2", {})[key] = value
    return remapped
