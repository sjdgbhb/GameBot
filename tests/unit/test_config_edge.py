"""配置系统边界测试 — 补充 test_config.py 未覆盖的边界和异常场景。

覆盖范围：
- _deep_merge 边界：list 覆盖 dict、None 覆盖、空 dict 合并
- _split_sections 边界：空文件、仅含控制键、全部命名空间节点
- _file_path_for 回退路径：同名目录文件、base.yaml 回退
- _resolve_order 边界：自依赖、菱形依赖、空依赖
- load_task 缓存失效：配置修改后缓存失效
- _apply_user_overrides 边界：combat_mode 写入、route_scheme 写入、blackstone/forest_points
- resolve_path 方法：相对路径解析、绝对路径
"""

import shutil
import tempfile
import unittest
from pathlib import Path

import pytest

from GameBot.config import ConfigurationError
from tests.common.config_helpers import ConfigTestBase
from tests.common.config_helpers import write_yaml as _write_yaml

pytestmark = [pytest.mark.unit, pytest.mark.config]


def _make_edge_config_dir() -> Path:
    """创建边界测试用的临时 config 目录。"""
    tmp = Path(tempfile.mkdtemp(prefix="jiubing2_edge_"))

    _write_yaml(
        tmp,
        "base.yaml",
        """
extends: []
this:
  paths:
    log_path: logs
""",
    )

    _write_yaml(
        tmp,
        "war3/war3.yaml",
        """
extends:
- base
this:
  window_class: War3Class
""",
    )

    _write_yaml(
        tmp,
        "war3/jiubing2/jiubing2.yaml",
        """
extends:
- war3
this:
  game:
    load_war3_time: 33
hero:
  inventory:
  - A
  - B
  - C
""",
    )

    _write_yaml(
        tmp,
        "kk/hotkeys.yaml",
        """
extends: []
this:
  inventory_slots:
  - slot: 0
    hotkey: '1'
""",
    )

    _write_yaml(
        tmp,
        "war3/jiubing2/heroes/mk.yaml",
        """
extends: []
hero:
  inventory:
  - D
  - E
  - F
  attack: 100
""",
    )

    _write_yaml(
        tmp,
        "war3/jiubing2/heroes/lancer.yaml",
        """
extends: []
hero:
  inventory:
  - G
  - H
  - I
  attack: 80
  defense: 50
""",
    )

    _write_yaml(
        tmp,
        "war3/jiubing2/tasks/others/fishing.yaml",
        """
extends:
- war3.jiubing2
- war3.jiubing2.heroes.mk
this:
  name: 钓鱼
  description: 测试钓鱼
  loop:
    count: 5
""",
    )

    _write_yaml(
        tmp,
        "war3/jiubing2/tasks/others/patrol_loot.yaml",
        """
extends:
- war3.jiubing2
- war3.jiubing2.heroes.lancer
this:
  name: 巡逻拾取
  description: 测试巡逻
  loop:
    count: 3
""",
    )

    # 自依赖测试文件
    _write_yaml(
        tmp,
        "self_circular.yaml",
        """
extends:
- self_circular
x:
  val: 1
""",
    )

    # 菱形依赖：diamond_d → diamond_a, diamond_b → diamond_c → diamond_a, diamond_b
    _write_yaml(
        tmp,
        "diamond_a.yaml",
        """
extends: []
a:
  val: 1
""",
    )
    _write_yaml(
        tmp,
        "diamond_b.yaml",
        """
extends:
- diamond_a
b:
  val: 2
""",
    )
    _write_yaml(
        tmp,
        "diamond_c.yaml",
        """
extends:
- diamond_a
- diamond_b
c:
  val: 3
""",
    )
    _write_yaml(
        tmp,
        "diamond_d.yaml",
        """
extends:
- diamond_c
d:
  val: 4
""",
    )

    # 空依赖文件
    _write_yaml(
        tmp,
        "empty_deps.yaml",
        """
extends: []
e:
  val: 5
""",
    )

    # 仅含控制键的文件
    _write_yaml(
        tmp,
        "control_only.yaml",
        """
extends:
- base
""",
    )

    # 全部命名空间节点（无可继承节点）
    _write_yaml(
        tmp,
        "war3/jiubing2/tasks/atomic/test_atomic.yaml",
        """
extends:
- war3.jiubing2
this:
  name: 测试原子任务
""",
    )

    # 同名目录文件布局：dir_same/dir_same.yaml
    _write_yaml(
        tmp,
        "dir_same/dir_same.yaml",
        """
extends: []
same:
  val: 10
""",
    )

    # base.yaml 回退布局：dir_base/base.yaml
    _write_yaml(
        tmp,
        "dir_base/base.yaml",
        """
extends: []
base_fallback:
  val: 20
""",
    )

    return tmp


class TestEdgeBase(ConfigTestBase):
    """边界测试基类。"""

    def make_config_dir(self) -> Path:
        return _make_edge_config_dir()


class TestDeepMergeEdge(TestEdgeBase):
    """_deep_merge 边界测试。"""

    def test_list_overrides_dict(self):
        """list 值应完全覆盖 dict 值。"""
        base = {"x": {"y": 1}}
        override = {"x": [1, 2, 3]}
        self.cfg._deep_merge(base, override)
        self.assertEqual(base["x"], [1, 2, 3])

    def test_dict_overrides_list(self):
        """dict 值应完全覆盖 list 值。"""
        base = {"x": [1, 2, 3]}
        override = {"x": {"y": 1}}
        self.cfg._deep_merge(base, override)
        self.assertEqual(base["x"], {"y": 1})

    def test_none_overrides_value(self):
        """None 应覆盖已有值。"""
        base = {"x": 1}
        override = {"x": None}
        self.cfg._deep_merge(base, override)
        self.assertIsNone(base["x"])

    def test_empty_override_dict(self):
        """空 override 不改变 base。"""
        base = {"x": 1, "y": 2}
        self.cfg._deep_merge(base, {})
        self.assertEqual(base, {"x": 1, "y": 2})

    def test_empty_base_dict(self):
        """空 base 接受 override 全部内容。"""
        base = {}
        override = {"x": 1, "y": {"z": 2}}
        self.cfg._deep_merge(base, override)
        self.assertEqual(base, {"x": 1, "y": {"z": 2}})

    def test_deeply_nested_merge(self):
        """三层嵌套 dict 应递归合并。"""
        base = {"a": {"b": {"c": 1, "d": 2}}}
        override = {"a": {"b": {"c": 3, "e": 4}}}
        self.cfg._deep_merge(base, override)
        self.assertEqual(base, {"a": {"b": {"c": 3, "d": 2, "e": 4}}})

    def test_scalar_overrides_dict(self):
        """标量值应覆盖 dict。"""
        base = {"x": {"y": 1}}
        override = {"x": "string"}
        self.cfg._deep_merge(base, override)
        self.assertEqual(base["x"], "string")


class TestSplitSectionsEdge(TestEdgeBase):
    """_split_sections 边界测试。"""

    def test_empty_file(self):
        """空文件应返回两个空字典。"""
        _write_yaml(
            self.config_dir,
            "empty.yaml",
            """
{}
""",
        )
        raw = self.cfg._load_file("empty")
        inheritable, namespaced = self.cfg._split_sections(raw)
        self.assertEqual(inheritable, {})
        self.assertEqual(namespaced, {})

    def test_control_only_file(self):
        """仅含 name/extends 控制键的文件应返回两个空字典。"""
        raw = self.cfg._load_file("control_only")
        inheritable, namespaced = self.cfg._split_sections(raw)
        self.assertEqual(inheritable, {})
        self.assertEqual(namespaced, {})

    def test_all_namespaced(self):
        """全部为命名空间节点时应全部归入 namespaced。"""
        raw = self.cfg._load_file("war3.jiubing2.tasks.atomic.test_atomic")
        inheritable, namespaced = self.cfg._split_sections(raw)
        self.assertEqual(inheritable, {})
        self.assertIn("war3", namespaced)

    def test_mixed_sections(self):
        """混合节点应正确拆分。"""
        raw = self.cfg._load_file("war3.jiubing2")
        inheritable, namespaced = self.cfg._split_sections(raw)
        # hero 是可继承顶层键；[this.game] 归入 war3 命名空间
        self.assertIn("hero", inheritable)
        self.assertIn("game", namespaced["war3"]["jiubing2"])
        # war3 是命名空间
        self.assertNotIn("war3", inheritable)


class TestFilePathForEdge(TestEdgeBase):
    """_file_path_for 回退路径测试。"""

    def test_standard_path(self):
        """标准路径：config_dir / a / b / c.yaml。"""
        path = self.cfg._file_path_for("war3.jiubing2.tasks.others.fishing")
        self.assertTrue(path.exists())
        self.assertEqual(path.name, "fishing.yaml")

    def test_same_name_dir_fallback(self):
        """回退1：config_dir / dir_same / dir_same.yaml。"""
        path = self.cfg._file_path_for("dir_same")
        self.assertTrue(path.exists())
        self.assertEqual(path.name, "dir_same.yaml")

    def test_base_toml_fallback(self):
        """回退2：config_dir / dir_base / base.yaml。"""
        path = self.cfg._file_path_for("dir_base")
        self.assertTrue(path.exists())
        self.assertEqual(path.name, "base.yaml")

    def test_nonexistent_returns_standard_path(self):
        """不存在的配置名应返回标准路径（让调用方报错）。"""
        path = self.cfg._file_path_for("nonexistent.config.name")
        self.assertFalse(path.exists())
        self.assertEqual(path.name, "name.yaml")


class TestResolveOrderEdge(TestEdgeBase):
    """_resolve_order 边界测试。"""

    def test_self_circular_dependency(self):
        """自依赖应抛出 ConfigurationError。"""
        order = []
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg._resolve_order("self_circular", order, [], set())
        self.assertIn("循环依赖", str(ctx.exception))

    def test_diamond_dependency(self):
        """菱形依赖：diamond_d → c → a, b → a，a 只出现一次。"""
        order = []
        self.cfg._resolve_order("diamond_d", order, [], set())
        # a 应在 b 和 c 之前
        self.assertLess(order.index("diamond_a"), order.index("diamond_b"))
        self.assertLess(order.index("diamond_a"), order.index("diamond_c"))
        self.assertLess(order.index("diamond_b"), order.index("diamond_c"))
        self.assertLess(order.index("diamond_c"), order.index("diamond_d"))
        # a 只出现一次
        self.assertEqual(order.count("diamond_a"), 1)

    def test_empty_extends(self):
        """空 extends 列表应正常加载，只包含自身。"""
        order = []
        self.cfg._resolve_order("empty_deps", order, [], set())
        self.assertEqual(order, ["empty_deps"])

    def test_already_visited_skips(self):
        """已 visited 的配置不应重复解析。"""
        order = []
        visited = set()
        self.cfg._resolve_order("diamond_d", order, [], visited)
        order_len_after_first = len(order)
        # 用同一个 visited 集合再次解析
        self.cfg._resolve_order("diamond_d", order, [], visited)
        self.assertEqual(len(order), order_len_after_first)


class TestLoadTaskCacheEdge(TestEdgeBase):
    """load_task 缓存失效测试。"""

    def test_cache_invalidated_on_context_change(self):
        """用户层上下文变更后缓存应失效（set_user_context/clear 清空缓存）。"""
        result1 = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(result1["hero"]["inventory"], ["D", "E", "F"])

        patch = {"id": 1, "scope": "profile:1", "path": "hero.inventory", "value": ["X", "Y", "Z"], "status": "active"}
        self.cfg.set_user_context(patches=[patch])
        result2 = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(result2["hero"]["inventory"], ["X", "Y", "Z"])

        self.cfg.clear_user_context()
        result3 = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(result3["hero"]["inventory"], ["D", "E", "F"])

    def test_cache_valid_when_config_unchanged(self):
        """配置未修改时缓存应有效（同一对象）。"""
        fake_root = Path(tempfile.mkdtemp(prefix="jiubing2_cache2_"))
        try:
            fake_config_dir = fake_root / "a" / "b" / "c" / "config"
            fake_config_dir.mkdir(parents=True)
            shutil.copytree(self.config_dir, fake_config_dir, dirs_exist_ok=True)
            self.cfg.config_path = fake_config_dir

            result1 = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
            result2 = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
            self.assertIs(result1, result2)
        finally:
            shutil.rmtree(fake_root, ignore_errors=True)


class TestPatchApplicationEdge(TestEdgeBase):
    """用户层补丁边界测试——替代旧 _apply_user_overrides 白名单机制测试。

    新机制下用户直接对配置树 dot-path 打补丁，不再有键映射白名单；
    路径必须存在且类型兼容，结构化子树整树替换。
    """

    def tearDown(self):
        self.cfg.clear_user_context()
        super().tearDown() if hasattr(super(), "tearDown") else None

    def _load_with_patch(self, path, value, task="war3.jiubing2.tasks.others.patrol_loot"):
        patch = {"id": 1, "scope": "profile:1", "path": path, "value": value, "status": "active"}
        self.cfg.set_user_context(patches=[patch])
        return self.cfg.load_task(task)

    def test_type_mismatch_patch_skipped(self):
        """类型不兼容补丁跳过，字段保持继承值。"""
        result = self._load_with_patch("war3.jiubing2.tasks.others.patrol_loot.loop.count", "not_a_number")
        self.assertEqual(result["war3"]["jiubing2"]["tasks"]["others"]["patrol_loot"]["loop"]["count"], 3)

    def test_subtree_wholesale_replacement(self):
        """结构化子树补丁整树替换，不做逐元素合并。"""
        result = self._load_with_patch("hero.inventory", ["ONLY"])
        self.assertEqual(result["hero"]["inventory"], ["ONLY"])

    def test_new_key_not_created(self):
        """配置树中不存在的路径不会凭空创建（失效跳过）。"""
        result = self._load_with_patch("war3.jiubing2.tasks.others.patrol_loot.custom_field", 42)
        task_cfg = result["war3"]["jiubing2"]["tasks"]["others"]["patrol_loot"]
        self.assertNotIn("custom_field", task_cfg)

    def test_multi_scope_priority(self):
        """同级/多级补丁按作用域优先级覆盖（profile 最具体）。"""
        patches = [
            {
                "id": 1,
                "scope": "global",
                "path": "war3.jiubing2.tasks.others.patrol_loot.loop.count",
                "value": 99,
                "status": "active",
            },
            {
                "id": 2,
                "scope": "profile:1",
                "path": "war3.jiubing2.tasks.others.patrol_loot.loop.count",
                "value": 20,
                "status": "active",
            },
        ]
        self.cfg.set_user_context(patches=patches)
        result = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        self.assertEqual(result["war3"]["jiubing2"]["tasks"]["others"]["patrol_loot"]["loop"]["count"], 20)


class TestResolvePath(TestEdgeBase):
    """resolve_path 方法测试。"""

    def test_resolve_path_relative(self):
        """相对路径应以 project_root 为基准解析。"""
        path = self.cfg.resolve_path("logs")
        self.assertTrue(path.is_absolute())
        self.assertEqual(path, self.cfg.project_root / "logs")

    def test_resolve_path_absolute(self):
        """绝对路径应直接返回。"""
        abs_path = "C:/some/absolute/path"
        path = self.cfg.resolve_path(abs_path)
        self.assertEqual(str(path).replace("\\", "/"), abs_path)


class TestHeroShallowMerge(TestEdgeBase):
    """[hero] 浅合并测试。"""

    def test_hero_shallow_merge_preserves_other_keys(self):
        """任务配置只写 inventory 时不应丢失英雄的 skills 等属性。"""
        # 在 fishing 任务中添加 hero.inventory 覆盖
        _write_yaml(
            self.config_dir,
            "war3/jiubing2/tasks/others/fishing.yaml",
            """
extends:
- war3.jiubing2
- war3.jiubing2.heroes.mk
this:
  name: 钓鱼
  description: 测试钓鱼
  loop:
    count: 5
hero:
  inventory:
  - CUSTOM
  - ITEM
""",
        )

        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        # inventory 应被覆盖
        self.assertEqual(result["hero"]["inventory"], ["CUSTOM", "ITEM"])
        # attack 应保留（来自 mk.yaml）
        self.assertEqual(result["hero"]["attack"], 100)


if __name__ == "__main__":
    unittest.main()
