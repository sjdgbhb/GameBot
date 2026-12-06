"""配置系统单元测试 — 覆盖 config.py 的核心逻辑：

- 依赖解析（DFS 后序展开、循环依赖检测）
- 可继承/命名空间节点拆分
- 合并构建（可继承覆盖、命名空间深度合并、英雄互斥）
- deep_merge
- load_task 缓存
- load_task 返回字典的访问方式（无全局 _config）
- 单例模式
- 配置文件不存在异常
- 用户层补丁覆盖（inventory / desired_items / patrol_rounds / chest / points）
"""

import unittest

import pytest

from GameBot.config import Config, ConfigurationError, has_full_kk_platform
from tests.common.config_helpers import ConfigTestBase as TestConfigBase
from tests.common.config_helpers import write_yaml as _write_yaml

pytestmark = [pytest.mark.unit, pytest.mark.config]


class TestDependencyResolution(TestConfigBase):
    """测试依赖解析（DFS 后序展开 + 循环依赖检测）。"""

    def test_simple_chain_order(self):
        """fishing → jiubing2 → war3 → base，加载顺序应为 base, war3, jiubing2, heroes.mk, fishing。"""
        order = []
        self.cfg._resolve_order("war3.jiubing2.tasks.others.fishing", order, [], set())
        # base 最先，war3 其次，jiubing2 再次，heroes.mk 在 fishing 之前
        self.assertEqual(order[0], "base")
        self.assertEqual(order[1], "war3")
        self.assertEqual(order[2], "war3.jiubing2")
        self.assertIn("war3.jiubing2.heroes.mk", order)
        self.assertEqual(order[-1], "war3.jiubing2.tasks.others.fishing")
        # heroes.mk 应在 fishing 之前
        self.assertLess(order.index("war3.jiubing2.heroes.mk"), order.index("war3.jiubing2.tasks.others.fishing"))

    def test_each_file_appears_once(self):
        """共享依赖（base 被 war3 和 jiubing2 都依赖）只出现一次。"""
        order = []
        self.cfg._resolve_order("war3.jiubing2.tasks.others.fishing", order, [], set())
        self.assertEqual(order.count("base"), 1)
        self.assertEqual(order.count("war3"), 1)

    def test_circular_dependency_raises(self):
        """循环依赖应抛出 ConfigurationError。"""
        order = []
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg._resolve_order("circular_a", order, [], set())
        self.assertIn("循环依赖", str(ctx.exception))


class TestSplitSections(TestConfigBase):
    """测试可继承/命名空间节点拆分。"""

    def test_inheritable_vs_namespaced(self):
        """jiubing2.yaml 中 [hero] 可继承，[this.*] 展开为 war3.jiubing2.* 命名空间。"""
        raw = self.cfg._load_file("war3.jiubing2")
        inheritable, namespaced = self.cfg._split_sections(raw)
        # hero 是唯一保留的可继承顶层键；[this.game]/[this.command] 归入 war3 命名空间
        self.assertIn("hero", inheritable)
        self.assertIn("war3", namespaced)
        self.assertIn("game", namespaced["war3"]["jiubing2"])
        self.assertIn("command", namespaced["war3"]["jiubing2"])
        # 不应包含 name/extends（控制键）
        self.assertNotIn("name", inheritable)
        self.assertNotIn("extends", inheritable)
        self.assertNotIn("name", namespaced)
        self.assertNotIn("extends", namespaced)

    def test_namespaced_stays_in_namespace(self):
        """tasks.others.fishing 的 [tasks.others.fishing] 应归入命名空间。"""
        raw = self.cfg._load_file("war3.jiubing2.tasks.others.fishing")
        inheritable, namespaced = self.cfg._split_sections(raw)
        self.assertIn("war3", namespaced)
        self.assertNotIn("war3", inheritable)


class TestBuild(TestConfigBase):
    """测试合并构建逻辑。"""

    def test_inheritable_override(self):
        """后加载的可继承节点完全覆盖先加载的。"""
        order = []
        self.cfg._resolve_order("war3.jiubing2.tasks.others.fishing", order, [], set())
        result = self.cfg._build(order)
        # jiubing2 的 [hero] inventory=["A","B","C"] 被 heroes.mk 的 ["D","E","F"] 覆盖
        self.assertEqual(result["hero"]["inventory"], ["D", "E", "F"])
        self.assertEqual(result["hero"]["attack"], 100)

    def test_namespaced_deep_merge(self):
        """多次 load_task 各自返回独立闭包，互不污染。"""
        fishing_result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        patrol_result = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        # 各自的命名空间路径只含本任务依赖闭包内的节点
        fishing_tasks = fishing_result["war3"]["jiubing2"]["tasks"]["others"]
        patrol_tasks = patrol_result["war3"]["jiubing2"]["tasks"]["others"]
        self.assertIn("fishing", fishing_tasks)
        self.assertIn("patrol_loot", patrol_tasks)
        self.assertNotIn("patrol_loot", fishing_tasks)

    def test_hero_exclusivity(self):
        """英雄互斥：各任务闭包内只生效自己声明的英雄。"""
        # fishing 依赖 heroes.mk，patrol_loot 依赖 heroes.lancer
        fishing_result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        patrol_result = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        # fishing 的 hero 为 mk（attack=100），patrol_loot 的为 lancer（attack=80）
        self.assertEqual(fishing_result["hero"]["attack"], 100)
        self.assertEqual(patrol_result["hero"]["inventory"], ["G", "H", "I"])
        self.assertEqual(patrol_result["hero"]["attack"], 80)
        self.assertEqual(patrol_result["hero"]["defense"], 50)

    def test_hero_exclusivity_cleans_previous(self):
        """换英雄时前一英雄独有的可继承节点应被清除。"""
        # mk 有 attack=100，lancer 没有 attack 字段但有 defense=50
        # 先加载 mk（通过 fishing）
        fishing_result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertIn("attack", fishing_result.get("hero", {}))
        # 再加载 lancer（通过 patrol_loot）
        patrol_result = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        # lancer 的 hero 应有 defense 但不应有 mk 独有的字段
        # 注意：lancer 也有 attack=80，所以 attack 仍存在但值不同
        self.assertEqual(patrol_result["hero"]["attack"], 80)
        self.assertEqual(patrol_result["hero"]["defense"], 50)


class TestDeepMerge(TestConfigBase):
    """测试 _deep_merge。"""

    def test_simple_merge(self):
        base = {"a": 1, "b": 2}
        override = {"b": 3, "c": 4}
        self.cfg._deep_merge(base, override)
        self.assertEqual(base, {"a": 1, "b": 3, "c": 4})

    def test_nested_dict_merge(self):
        base = {"x": {"y": 1, "z": 2}}
        override = {"x": {"z": 3, "w": 4}}
        self.cfg._deep_merge(base, override)
        self.assertEqual(base, {"x": {"y": 1, "z": 3, "w": 4}})

    def test_override_dict_with_non_dict(self):
        """非 dict 值直接覆盖 dict。"""
        base = {"x": {"y": 1}}
        override = {"x": "string"}
        self.cfg._deep_merge(base, override)
        self.assertEqual(base, {"x": "string"})


class TestLoadTask(TestConfigBase):
    """测试 load_task。"""

    def test_load_fishing_task(self):
        """加载钓鱼任务配置，应包含依赖闭包中的所有配置段。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        # 任务自身命名空间
        self.assertEqual(result["war3"]["jiubing2"]["tasks"]["others"]["fishing"]["name"], "钓鱼")
        # 依赖的命名空间节点（[this.*] 归入 war3.jiubing2.*）与可继承 hero
        self.assertIn("game", result["war3"]["jiubing2"])
        self.assertIn("command", result["war3"]["jiubing2"])
        self.assertIn("hero", result)
        # 英雄应为 mk
        self.assertEqual(result["hero"]["inventory"], ["D", "E", "F"])

    def test_load_task_caching(self):
        """第二次调用 load_task 返回缓存结果（同一对象）。"""
        result1 = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        result2 = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertIs(result1, result2)

    def test_load_task_no_global_config(self):
        """load_task 只返回合并字典，不产生全局 _config 状态。"""
        self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertFalse(hasattr(self.cfg, "_config"))

    def test_load_task_with_different_heroes(self):
        """不同任务依赖不同英雄，各自结果应使用自己的英雄。"""
        fishing = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(fishing["hero"]["inventory"], ["D", "E", "F"])
        # 重置后加载 patrol_loot
        Config.reset()
        self.cfg = Config(str(self.config_dir))
        patrol = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        self.assertEqual(patrol["hero"]["inventory"], ["G", "H", "I"])


class TestAccessMethods(TestConfigBase):
    """测试 load_task 返回字典的访问方式（配置即普通 dict，无单例读接口）。"""

    def test_returned_dict_access(self):
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(cfg["hero"]["inventory"], ["D", "E", "F"])
        self.assertEqual(cfg["hero"]["attack"], 100)
        self.assertEqual(cfg["war3"]["jiubing2"]["tasks"]["others"]["fishing"]["name"], "钓鱼")

    def test_returned_dict_section(self):
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        game = cfg["war3"]["jiubing2"]["game"]
        self.assertIsInstance(game, dict)
        self.assertEqual(game["load_war3_time"], 33)

    def test_missing_key_raises(self):
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertNotIn("nonexistent", cfg)
        with self.assertRaises(KeyError):
            cfg["nonexistent"]


class TestSingleton(TestConfigBase):
    """测试单例模式。"""

    def test_same_instance(self):
        cfg2 = Config(str(self.config_dir))
        self.assertIs(self.cfg, cfg2)

    def test_reset_creates_new_instance(self):
        Config.reset()
        cfg2 = Config(str(self.config_dir))
        self.assertIsNot(self.cfg, cfg2)

    def test_thread_safe_singleton(self):
        """多线程并发创建 Config，应返回同一实例。"""
        import threading

        Config.reset()
        results = []
        barrier = threading.Barrier(8)  # 8 个线程同时等待，最大化竞争窗口

        def create_config():
            barrier.wait()  # 所有线程同时通过屏障，最大化并发竞争
            results.append(Config(str(self.config_dir)))

        threads = [threading.Thread(target=create_config) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        # 所有线程应得到同一个实例
        self.assertEqual(len(results), 8)
        for cfg in results:
            self.assertIs(results[0], cfg)


class TestMissingFile(TestConfigBase):
    """测试配置文件不存在异常。"""

    def test_missing_file_raises(self):
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg._load_file("nonexistent.config")
        self.assertIn("配置文件不存在", str(ctx.exception))


class TestUserContextPatches(TestConfigBase):
    """用户层补丁上下文（set_user_context）覆盖测试——替代旧 user_configs.json 机制。

    新机制语义：补丁按配置树 dot-path 寻址，路径必须存在于继承链合并结果；
    hero 替换与 target_player 注入来自方案上下文。
    """

    def tearDown(self):
        self.cfg.clear_user_context()
        super().tearDown()

    def test_context_hero_override(self):
        """方案 hero 替换继承链英雄依赖（fishing 原依赖 mk，替换为 lancer）。"""
        self.cfg.set_user_context(hero="lancer")
        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(result["hero"]["inventory"], ["G", "H", "I"])

    def test_context_hero_injected_after_shared_parent_for_task_without_native_hero(self):
        """无原生英雄任务注入方案英雄时，公共父级 hero 默认值不得反向覆盖所选英雄。"""
        _write_yaml(
            self.config_dir,
            "war3/jiubing2/tasks/others/no_native_hero.yaml",
            """
extends:
- war3.jiubing2
this:
  name: 无原生英雄
  description: 测试无原生英雄任务
""",
        )
        self.cfg.set_user_context(hero="lancer")
        result = self.cfg.load_task("war3.jiubing2.tasks.others.no_native_hero")
        self.assertEqual(result["hero"]["inventory"], ["G", "H", "I"])
        self.assertEqual(result["hero"]["attack"], 80)

    def test_patch_inventory_override(self):
        """hero.inventory 补丁整树替换英雄背包。"""
        patch = {"id": 1, "scope": "profile:1", "path": "hero.inventory", "value": ["X", "Y", "Z"], "status": "active"}
        self.cfg.set_user_context(patches=[patch])
        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(result["hero"]["inventory"], ["X", "Y", "Z"])

    def test_patch_task_param_override(self):
        """任务参数叶子补丁生效（loop.count 3 → 20）。"""
        patch = {
            "id": 1,
            "scope": "profile:1",
            "path": "war3.jiubing2.tasks.others.patrol_loot.loop.count",
            "value": 20,
            "status": "active",
        }
        self.cfg.set_user_context(patches=[patch])
        result = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        self.assertEqual(result["war3"]["jiubing2"]["tasks"]["others"]["patrol_loot"]["loop"]["count"], 20)

    def test_patch_nonexistent_path_skipped(self):
        """不存在于配置树的补丁路径被跳过（失效语义），加载不中断。"""
        patch = {
            "id": 1,
            "scope": "profile:1",
            "path": "war3.jiubing2.nonexistent.deep",
            "value": 1,
            "status": "active",
        }
        self.cfg.set_user_context(patches=[patch])
        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertNotIn("nonexistent", result["war3"]["jiubing2"])

    def test_target_player_injected_from_account(self):
        """方案账号派生注入 target_player。"""
        self.cfg.set_user_context(account="测试玩家")
        result = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        self.assertEqual(
            result["war3"]["jiubing2"]["tasks"]["others"]["patrol_loot"]["target_player"],
            "测试玩家",
        )

    def test_no_context_pure_toml_chain(self):
        """无用户层上下文时返回纯 YAML 继承链结果。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(result["hero"]["inventory"], ["D", "E", "F"])  # mk 原始背包
        task_node = result["war3"]["jiubing2"]["tasks"]["others"]["fishing"]
        self.assertNotIn("target_player", task_node)

    def test_snapshot_frozen_within_process(self):
        """快照语义：上下文设定后补丁固化，运行期间不改上下文则结果不变。"""
        patch = {
            "id": 1,
            "scope": "profile:1",
            "path": "war3.jiubing2.tasks.others.patrol_loot.loop.count",
            "value": 20,
            "status": "active",
        }
        self.cfg.set_user_context(patches=[patch])
        r1 = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        r2 = self.cfg.load_task("war3.jiubing2.tasks.others.patrol_loot")
        self.assertIs(r1, r2)  # 缓存同一快照对象


class TestKkHotkeysReferenceEntity(TestConfigBase):
    """kk.hotkeys 引用实体合并与完整 KK 平台配置判定。"""

    def test_full_kk_platform_detection_shapes(self):
        """仅 hotkeys 不算完整 KK；平台能力键存在才算。"""
        self.assertFalse(has_full_kk_platform({}))
        self.assertFalse(has_full_kk_platform({"kk": {"hotkeys": {"inventory_slots": []}}}))
        self.assertTrue(has_full_kk_platform({"kk": {"window_title": "KK官方对战平台"}}))
        self.assertTrue(has_full_kk_platform({"kk": {"main": {"window_size": [1, 1]}}}))

    def test_base_closure_does_not_inject_hotkeys_without_hero(self):
        """无 hero 的 base 闭包不合并 kk.hotkeys。"""
        result = self.cfg.load_task("base")
        self.assertNotIn("kk", result)

    def test_hero_task_merges_hotkeys_reference_entity(self):
        """含 hero 的任务闭包合并 kk.hotkeys，但该实体不进 extends/任务视图。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        slots = result["kk"]["hotkeys"]["inventory_slots"]
        self.assertEqual(slots[0], {"slot": 0, "hotkey": "1"})
        self.assertNotIn("kk.hotkeys", result.get("_extends", {}))
        self.assertFalse(has_full_kk_platform(result))
        prov = self.cfg.get_provenance("war3.jiubing2.tasks.others.fishing")
        self.assertIn("kk.hotkeys", prov.get("kk.hotkeys.inventory_slots", []))

    def test_hero_inventory_slots_derived_from_hotkeys(self):
        """hero.inventory_slots 默认从 kk.hotkeys.inventory_slots 派生。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(result["hero"]["inventory_slots"], result["kk"]["hotkeys"]["inventory_slots"])
        prov = self.cfg.get_provenance("war3.jiubing2.tasks.others.fishing")
        self.assertIn("<派生:kk.hotkeys.inventory_slots>", prov.get("hero.inventory_slots", []))

    def test_explicit_hero_inventory_slots_wins(self):
        """任务/英雄显式 hero.inventory_slots 优先，不被默认快捷键覆盖。"""
        _write_yaml(
            self.config_dir,
            "war3/jiubing2/tasks/others/explicit_slots.yaml",
            """
extends:
- war3.jiubing2
- war3.jiubing2.heroes.mk
hero:
  inventory_slots:
  - slot: 0
    hotkey: Q
this:
  name: 显式快捷键
  description: 测试显式快捷键
""",
        )
        result = self.cfg.load_task("war3.jiubing2.tasks.others.explicit_slots")
        self.assertEqual(result["hero"]["inventory_slots"], [{"slot": 0, "hotkey": "Q"}])

    def test_user_patch_hotkeys_then_derives(self):
        """用户补丁先改写 kk.hotkeys.inventory_slots，再派生 hero.inventory_slots。"""
        patched = [{"slot": 0, "hotkey": "Z"}, {"slot": 1, "hotkey": "X"}]
        patch = {
            "id": 1,
            "scope": "profile:1",
            "path": "kk.hotkeys.inventory_slots",
            "value": patched,
            "status": "active",
        }
        self.cfg.set_user_context(patches=[patch])
        result = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(result["kk"]["hotkeys"]["inventory_slots"], patched)
        self.assertEqual(result["hero"]["inventory_slots"], patched)
        self.cfg.clear_user_context()


class TestFilePathMapping(TestConfigBase):
    """测试配置名到文件路径映射。"""

    def test_simple_name(self):
        """war3 → config/war3/war3.yaml"""
        path = self.cfg._file_path_for("war3")
        self.assertEqual(path.name, "war3.yaml")

    def test_nested_name(self):
        """war3.jiubing2.tasks.others.fishing → config/war3/jiubing2/tasks/others/fishing.yaml"""
        path = self.cfg._file_path_for("war3.jiubing2.tasks.others.fishing")
        self.assertEqual(path.name, "fishing.yaml")
        self.assertTrue(path.parent.name, "others")

    def test_same_name_directory_layout_loads_kk(self):
        """kk → config/kk/kk.yaml 目录内同名文件布局应可完整加载。"""
        _write_yaml(
            self.config_dir,
            "kk/kk.yaml",
            """
extends: []
this:
  window_title: KK官方对战平台
  main:
    window_size:
    - 1332
    - 945
""",
        )
        result = self.cfg.load_task("kk")
        self.assertEqual(result["kk"]["window_title"], "KK官方对战平台")
        self.assertEqual(result["kk"]["main"]["window_size"], [1332, 945])
        self.assertEqual(self.cfg._file_path_for("kk"), self.config_dir / "kk" / "kk.yaml")

    def test_lint_config_names_use_canonical_directory_layout_names(self):
        """lint 枚举应把 kk/kk.yaml、war3/war3.yaml 归一为 kk、war3。"""
        from GameBot.config.__main__ import _config_names

        names = _config_names(self.config_dir)
        self.assertIn("war3", names)
        self.assertNotIn("war3.war3", names)
        _write_yaml(
            self.config_dir,
            "kk/kk.yaml",
            """
extends: []
""",
        )
        _write_yaml(
            self.config_dir,
            "kk/hotkeys.yaml",
            """
extends: []
""",
        )
        names = _config_names(self.config_dir)
        self.assertIn("kk", names)
        self.assertIn("kk.hotkeys", names)
        self.assertNotIn("kk.kk", names)

    def test_hero_name(self):
        """war3.jiubing2.heroes.mk → config/war3/jiubing2/heroes/mk.yaml"""
        path = self.cfg._file_path_for("war3.jiubing2.heroes.mk")
        self.assertEqual(path.name, "mk.yaml")
        self.assertEqual(path.parent.name, "heroes")


class TestNamespaceRoots(TestConfigBase):
    """测试命名空间根集合（显式注册表 NAMESPACE_ROOTS，不随目录扫描变化）。"""

    def test_roots_include_top_level_dirs_and_toml_files(self):
        """namespace_roots 为注册表内容；war3 内部子目录名（heroes/tasks/scenes）不参与。"""
        roots = self.cfg.namespace_roots
        self.assertIn("war3", roots)  # 一级领域
        self.assertIn("base", roots)  # 一级领域（顶层 .yaml）
        # 子目录名不应出现在 roots 中
        self.assertNotIn("heroes", roots)
        self.assertNotIn("tasks", roots)
        self.assertNotIn("scenes", roots)

    def test_unregistered_top_level_entry_warns(self):
        """config 目录下未登记的一级条目应告警（不静默改变合并语义）。"""
        _write_yaml(
            self.config_dir,
            "unreg/unreg.yaml",
            """
extends: []
""",
        )
        with self.assertLogs("GameBot.config.system.loader", level="WARNING") as cm:
            self.cfg._ns_roots = None  # 清缓存触发重扫
            self.cfg.namespace_roots
        self.assertTrue(any("unreg" in m for m in cm.output))
        # 未登记条目不在 roots 中
        self.assertNotIn("unreg", self.cfg.namespace_roots)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestLintOwnerGuard(TestConfigBase):
    """lint 绝对寻址段属主守卫：属主配置必须在任务 extends 闭包内。"""

    def make_config_dir(self):
        import tempfile
        from pathlib import Path

        tmp = Path(tempfile.mkdtemp(prefix="lint_owner_cfg_"))
        _write_yaml(
            tmp,
            "base.yaml",
            """
extends: []
this:
  float_window:
    y: 100
""",
        )
        _write_yaml(
            tmp,
            "war3/war3.yaml",
            """
extends:
- base
this:
  bind_mode: foreground
""",
        )
        _write_yaml(
            tmp,
            "war3/jiubing2/jiubing2.yaml",
            """
extends:
- war3
this:
  command:
    clear_nearby: -delh
""",
        )
        _write_yaml(
            tmp,
            "kk/kk.yaml",
            """
extends: []
this:
  bind_mode: foreground
""",
        )
        _write_yaml(
            tmp,
            "kk/hotkeys.yaml",
            """
extends: []
this:
  inventory_slots: []
""",
        )
        _write_yaml(
            tmp,
            "war3/jiubing2/tasks/others/fishing.yaml",
            """
extends:
- war3.jiubing2
this:
  name: 钓鱼
  description: 测试钓鱼
""",
        )
        return tmp

    def _lint(self):
        import io
        from contextlib import redirect_stdout

        from GameBot.config.__main__ import _cmd_lint

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = _cmd_lint(self.cfg)
        return rc, buf.getvalue()

    def test_kk_section_without_kk_in_closure_is_error(self):
        """任务写 [kk] 但 extends 闭包不含 kk 时 lint 报错。"""
        fishing = self.config_dir / "war3/jiubing2/tasks/others/fishing.yaml"
        fishing.write_text(
            "extends:\n- war3.jiubing2\nthis:\n  name: 钓鱼\n  description: 测试钓鱼\nkk:\n  bind_mode: background\n",
            encoding="utf-8",
        )
        rc, out = self._lint()
        self.assertEqual(rc, 1)
        self.assertIn("[错误] fishing.yaml", out)
        self.assertIn("属主配置 kk 不在 extends 闭包", out)

    def test_legal_absolute_sections_do_not_false_positive(self):
        """合法 [war3]、[base.float_window]、子任务绝对寻址不误报。"""
        fishing = self.config_dir / "war3/jiubing2/tasks/others/fishing.yaml"
        fishing.write_text(
            "extends:\n- war3.jiubing2\n"
            "this:\n  name: 钓鱼\n  description: 测试钓鱼\n"
            "war3:\n  bind_mode: background\n"
            "base:\n  float_window:\n    y: 300\n",
            encoding="utf-8",
        )
        _write_yaml(
            self.config_dir,
            "war3/jiubing2/tasks/festival/ingame_special.yaml",
            """
extends:
- war3.jiubing2.tasks.others.fishing
this:
  name: 特殊
  description: 测试特殊任务
war3:
  jiubing2:
    tasks:
      others:
        fishing:
          loop:
            count: 20
""",
        )
        rc, out = self._lint()
        self.assertEqual(rc, 0, out)
        self.assertIn("lint 通过", out)


class TestConfigNewTemplate(TestLintOwnerGuard):
    """config new 模板不默认拉入完整 KK。"""

    def test_plain_task_template_does_not_extend_or_patch_kk(self):
        from GameBot.config.__main__ import _cmd_new

        rc = _cmd_new("war3.jiubing2.tasks.others.new_task", self.cfg)
        self.assertEqual(rc, 0)
        text = (self.config_dir / "war3/jiubing2/tasks/others/new_task.yaml").read_text(encoding="utf-8")
        self.assertIn("- war3.jiubing2", text)
        self.assertNotIn("- kk", text)
        self.assertNotIn("kk:", text)
        self.assertIn("确实使用 KK 平台业务", text)
        self.assertIn('name: ""', text)
        self.assertIn('description: ""', text)
        self.assertIn("#   loop:", text)
        self.assertIn("#     count: 1", text)
        self.assertIn("#   approach:", text)
        for legacy in (
            "task_times",
            "max_times",
            "games",
            "loop_interval_time",
            "npc_walk_",
            "combat_mode",
            "hero_skills",
        ):
            self.assertNotIn(legacy, text)

    def test_variant_template_does_not_prompt_kk_bind_mode(self):
        from GameBot.config.__main__ import _cmd_new

        rc = _cmd_new("war3.jiubing2.tasks.others.fishing_玩家", self.cfg)
        self.assertEqual(rc, 0)
        text = (self.config_dir / "war3/jiubing2/tasks/others/fishing_玩家.yaml").read_text(encoding="utf-8")
        self.assertIn("- war3.jiubing2.tasks.others.fishing", text)
        self.assertNotIn("kk:", text)
        self.assertNotIn("kk:\n  bind_mode", text)
