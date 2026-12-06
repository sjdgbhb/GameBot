"""YAML 配置文件读取。

config/data 的统一入口：只接受 YAML 1.2 安全类型，产出普通 dict/list，
避免把 ruamel 的 CommentedMap 泄漏进配置合并与业务层。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .base import ConfigurationError

_SAFE_YAML = YAML(typ="safe")
_SAFE_YAML.version = (1, 2)


def load_yaml(path: Path) -> dict[str, Any]:
    """读取 YAML 配置文件并保证顶层是表。"""
    try:
        with path.open("r", encoding="utf-8") as f:
            data = _SAFE_YAML.load(f)
    except OSError as e:
        raise ConfigurationError(f"配置文件读取失败: {path}: {e}") from e
    except YAMLError as e:
        raise ConfigurationError(f"YAML 配置解析失败: {path}: {e}") from e
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigurationError(f"YAML 配置顶层必须是表: {path}")
    return data
