"""YAML 配置文件读取。

config/data 的统一入口：只接受 YAML 1.2 安全类型，产出普通 dict/list，
避免把 ruamel 的 CommentedMap 泄漏进配置合并与业务层。
"""

from __future__ import annotations

import copy
import threading
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .base import ConfigurationError

_SAFE_YAML = YAML(typ="safe")
_SAFE_YAML.version = (1, 2)

# 进程内 YAML 原文缓存：path -> (mtime_ns, size, parsed_copy)。
# 只缓存文件解析结果，不缓存用户补丁/方案上下文或合并后的配置闭包。
_YAML_CACHE: dict[Path, tuple[int, int, dict[str, Any]]] = {}
_YAML_CACHE_LOCK = threading.RLock()


def clear_yaml_cache() -> None:
    """清空 YAML 解析缓存（主要用于测试，生产路径通常依赖 mtime/size 自动失效）。"""
    with _YAML_CACHE_LOCK:
        _YAML_CACHE.clear()


def _load_yaml_uncached(path: Path) -> dict[str, Any]:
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


def load_yaml(path: Path) -> dict[str, Any]:
    """读取 YAML 配置文件并保证顶层是表。

    同一进程内按 `path + mtime_ns + size` 复用解析结果。缓存命中和首次写入
    都经过深拷贝隔离，调用方就地修改返回值不会污染后续读取。
    """
    path = Path(path)
    try:
        key = path.expanduser().resolve()
        stat = key.stat()
    except OSError as e:
        raise ConfigurationError(f"配置文件读取失败: {path}: {e}") from e

    fingerprint = (stat.st_mtime_ns, stat.st_size)
    with _YAML_CACHE_LOCK:
        hit = _YAML_CACHE.get(key)
        if hit is not None and hit[:2] == fingerprint:
            return copy.deepcopy(hit[2])

    data = _load_yaml_uncached(key)
    with _YAML_CACHE_LOCK:
        _YAML_CACHE[key] = (stat.st_mtime_ns, stat.st_size, copy.deepcopy(data))
    return data
