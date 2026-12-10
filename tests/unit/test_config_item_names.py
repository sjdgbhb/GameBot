"""物品名解析单元测试 — derive.resolve_item_names 识别 name / aliases / key。"""

import logging

import pytest

from GameBot.config import resolve_item_names

pytestmark = [pytest.mark.unit, pytest.mark.config]

ITEMS = [
    {"id": 4, "key": "menethil_scroll", "name": "米奈希尔传送卷轴", "aliases": ["米奈希尔传送券"]},
    {"id": 7, "key": "fishing_rod", "name": "鱼竿"},
]


class TestResolveItemNames:
    def test_resolve_item_by_name(self):
        inv = [{"slot": 1, "item": "鱼竿"}]
        assert resolve_item_names(inv, ITEMS) == 1
        assert inv == [{"slot": 1, "item_id": 7}]

    def test_resolve_item_by_alias(self):
        inv = [{"slot": 2, "item": "米奈希尔传送券"}]
        resolve_item_names(inv, ITEMS)
        assert inv[0]["item_id"] == 4 and "item" not in inv[0]

    def test_resolve_item_by_key(self):
        inv = [{"slot": 3, "item": "fishing_rod"}]
        resolve_item_names(inv, ITEMS)
        assert inv[0]["item_id"] == 7

    def test_resolve_item_unknown_warns_and_keeps(self, caplog):
        inv = [{"slot": 4, "item": "不存在的物品"}]
        with caplog.at_level(logging.WARNING):
            assert resolve_item_names(inv, ITEMS) == 0
        assert inv == [{"slot": 4, "item": "不存在的物品"}]
        assert "不存在的物品" in caplog.text

    def test_resolve_item_existing_id_untouched(self):
        inv = [{"slot": 1, "item_id": 4, "item": "鱼竿"}]
        assert resolve_item_names(inv, ITEMS) == 0
        assert inv == [{"slot": 1, "item_id": 4, "item": "鱼竿"}]

    def test_resolve_item_duplicate_first_wins(self):
        items = [{"id": 1, "name": "甲"}, {"id": 2, "name": "乙", "aliases": ["甲"]}]
        inv = [{"item": "甲"}]
        resolve_item_names(inv, items)
        assert inv[0]["item_id"] == 1
