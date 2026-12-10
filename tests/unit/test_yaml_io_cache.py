"""YAML 进程内解析缓存单元测试。"""

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from GameBot.config.system import yaml_io
from GameBot.config.system.yaml_io import clear_yaml_cache, load_yaml


@pytest.fixture(autouse=True)
def isolated_yaml_cache():
    clear_yaml_cache()
    yield
    clear_yaml_cache()


def _write(path: Path, value: str) -> None:
    path.write_text(f"root:\n  key: {value}\n", encoding="utf-8")


def test_unchanged_file_parses_once(tmp_path):
    path = tmp_path / "sample.yaml"
    _write(path, "a")
    original = yaml_io._load_yaml_uncached
    calls = []

    def counting_loader(path_arg):
        calls.append(Path(path_arg))
        return original(Path(path_arg))

    with patch.object(yaml_io, "_load_yaml_uncached", side_effect=counting_loader):
        first = load_yaml(path)
        second = load_yaml(path)

    assert len(calls) == 1
    assert first == second == {"root": {"key": "a"}}
    assert first is not second


def test_caller_mutation_does_not_pollute_cache(tmp_path):
    path = tmp_path / "sample.yaml"
    _write(path, "a")

    first = load_yaml(path)
    first.clear()
    first["polluted"] = True

    second = load_yaml(path)
    third = load_yaml(path)
    assert second == {"root": {"key": "a"}}
    assert third == {"root": {"key": "a"}}

    second["root"]["key"] = "mutated"
    assert load_yaml(path) == {"root": {"key": "a"}}


def test_modified_file_reparses_even_with_same_size(tmp_path):
    path = tmp_path / "sample.yaml"
    _write(path, "a")
    assert load_yaml(path)["root"]["key"] == "a"

    _write(path, "b")
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10_000_000))

    assert load_yaml(path)["root"]["key"] == "b"


def test_clear_yaml_cache_forces_reparse(tmp_path):
    path = tmp_path / "sample.yaml"
    _write(path, "a")
    original = yaml_io._load_yaml_uncached
    calls = []

    def counting_loader(path_arg):
        calls.append(Path(path_arg))
        return original(Path(path_arg))

    with patch.object(yaml_io, "_load_yaml_uncached", side_effect=counting_loader):
        load_yaml(path)
        load_yaml(path)
        clear_yaml_cache()
        load_yaml(path)

    assert len(calls) == 2


def test_raw_yaml_cache_does_not_leak_profile_or_account_context(tmp_path):
    """raw YAML 缓存只保存出厂文件内容；调用方上下文不得串入后续读取。"""
    path = tmp_path / "shared.yaml"
    path.write_text("common:\n  value: 1\n", encoding="utf-8")

    first_context = load_yaml(path)
    first_context["profile"] = {"account": "账号A", "patch": {"x": 1}}
    second_context = load_yaml(path)
    second_context["account"] = "账号B"

    assert load_yaml(path) == {"common": {"value": 1}}
    assert "profile" not in second_context or second_context.get("profile") != first_context["profile"]
