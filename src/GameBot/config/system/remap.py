"""通用配置合并工具 — deep_merge 深合并（exe 入口等复用）。"""

import copy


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
