"""每日声望任务单元测试 — 覆盖配置加载、嵌套子表路径、次数反推、
父级 fallback、enable 开关路由等逻辑（mock 所有外部依赖）。

覆盖：
- 配置加载：daily_reputation 依赖链正确展开，嵌套子表 blackstone/forest 可访问
- task_config_path：BlackstoneReputationTask / ForestReputationTask 指向嵌套子表
- _effective_times：按 target_reputation / reputation_per_run 反推次数
- _parent_cfg fallback：子表未配置 clear_nearby_interval 时从父级读取
- DailyReputationTask.run：enable_blackstone / enable_forest 开关控制子任务执行
"""

import math
import unittest
from unittest.mock import MagicMock

import pytest

from GameBot.config import Config

pytestmark = [pytest.mark.unit]

# ── 测试用 YAML 文件内容 ──

BASE_YAML = """
extends: []
this:
  paths:
    log_path: logs
  dm:
    version: '3.1233'
"""

WAR3_YAML = """
extends:
- base
this:
  window_class: War3Class
  window_title: Warcraft III
  client_size:
  - 1902
  - 1033
  key_time: 0.05
  general_time: 0.3
  small_window_response_time: 0.5
"""

JIUBING2_YAML = """
extends:
- war3
this:
  game:
    load_war3_time: 33
  command:
    clear_nearby: -delh
  atomic_task:
    accept_text: 已领取
    complete_text: 前往任务发布者处完成任务
    monitor_interval: 0.2
  prompt_text:
    area_coords:
    - 100
    - 100
    - 800
    - 600
hero:
  inventory:
  - A
  - B
  - C
"""

PALADIN_YAML = """
extends:
- war3.jiubing2
hero:
  inventory:
  - id: 6
    hotkey: '4'
  - id: 9
    hotkey: '5'
  - id: 0
    hotkey: '6'
  attack: 120
"""

BLACKSTONE_CITY_YAML = """
extends:
- war3.jiubing2
this:
  name: 黑石城
  layer: ingame
  anchors:
    guard_captain:
      name: 守卫队长
      desc: 黑石城守卫队长
      mini_coords:
      - 254
      - 867
      coords:
      - 1018
      - 369
      walk_mode: 2
      time: 0.5
"""

KAMI_VILLAGE_YAML = """
extends:
- war3.jiubing2
this:
  name: 卡米村
  layer: ingame
  anchors:
    jephite:
      name: 杰菲特
      desc: 村民杰菲特
      mini_coords:
      - 332
      - 845
      coords:
      - 1146
      - 245
      walk_offset:
      - -100
      - 0
      walk_mode: 0
      time: 0.5
"""

FOREST_CITY_YAML = """
extends:
- war3.jiubing2
this:
  name: 森之城
  layer: ingame
  anchors:
    diana:
      name: 狄安娜
      desc: 月之女祭司狄安娜
      mini_coords:
      - 230
      - 986
      coords:
      - 936
      - 432
      walk_mode: 2
      time: 0.5
"""

MENETHIL_YAML = """
extends:
- war3.jiubing2
this:
  name: 米奈希尔
  layer: ingame
  anchors:
    forest_waygate:
      name: 远古森林入口传送圈
      mini_coords:
      - 100
      - 900
      coords:
      - 500
      - 400
  edges:
    teleport:
      forest_waygate:
        desc: 远古森林入口传送圈
        trigger: walk
        walk_mode: 2
        time: 3
"""

GATE_HARASSMENT_YAML = """
extends:
- war3.jiubing2.scenes.blackstone_city
this:
  name: 城门骚扰
  description: 测试原子任务
"""

SWIFT_BEAST_YAML = """
extends:
- war3.jiubing2.scenes.forest_city
- war3.jiubing2.heroes.hxd
this:
  name: 迅猛野兽
  description: 测试原子任务
"""

DAILY_REPUTATION_YAML = """
extends:
- war3.jiubing2.tasks.atomic.blackstone_gate_harassment
- war3.jiubing2.tasks.atomic.swift_beast
- war3.jiubing2.scenes.menethil
- war3.jiubing2.heroes.paladin
this:
  name: 每日声望
  description: 测试每日声望编排
  clear_nearby_interval: 120
  orchestration:
    transfer_to_forest:
      enabled: true
      destination: forest_city.*
    blackstone:
      enabled: true
      name: 每日黑石城声望
      target_reputation: 150
      reputation_per_run: 5
      loop:
        interval: 1.5
    forest:
      enabled: true
      name: 每日森之城声望
      target_reputation: 150
      reputation_per_run: 10
      loop:
        interval: 60
"""

# heroes.hxd — swift_beast 依赖（被 paladin 互斥）
HXD_YAML = """
extends:
- war3.jiubing2
hero:
  inventory:
  - id: 0
    hotkey: '6'
  attack: 90
"""


def _write_yaml(directory, relative_path, content):
    """在 directory 下按 relative_path 写入 YAML 文件。"""
    from pathlib import Path

    filepath = Path(directory) / relative_path
    filepath.parent.mkdir(parents=True, exist_ok=True)
    filepath.write_text(content, encoding="utf-8")


def _make_test_config_dir():
    """创建一个独立的临时 config 目录，包含每日声望任务所需的所有 YAML 文件。"""
    import tempfile
    from pathlib import Path

    tmp = Path(tempfile.mkdtemp(prefix="jiubing2_test_rep_"))

    _write_yaml(tmp, "base.yaml", BASE_YAML)
    _write_yaml(tmp, "war3/war3.yaml", WAR3_YAML)
    _write_yaml(
        tmp,
        "kk/hotkeys.yaml",
        """
extends: []
this:
  inventory_slots:
  - slot: 1
    hotkey: '1'
""",
    )
    _write_yaml(tmp, "war3/jiubing2/base.yaml", JIUBING2_YAML)
    _write_yaml(tmp, "war3/jiubing2/heroes/paladin.yaml", PALADIN_YAML)
    _write_yaml(tmp, "war3/jiubing2/heroes/hxd.yaml", HXD_YAML)
    _write_yaml(tmp, "war3/jiubing2/scenes/blackstone_city.yaml", BLACKSTONE_CITY_YAML)
    _write_yaml(tmp, "war3/jiubing2/scenes/kami_village.yaml", KAMI_VILLAGE_YAML)
    _write_yaml(tmp, "war3/jiubing2/scenes/forest_city.yaml", FOREST_CITY_YAML)
    _write_yaml(tmp, "war3/jiubing2/scenes/menethil.yaml", MENETHIL_YAML)
    _write_yaml(tmp, "war3/jiubing2/tasks/atomic/blackstone_gate_harassment.yaml", GATE_HARASSMENT_YAML)
    _write_yaml(tmp, "war3/jiubing2/tasks/atomic/swift_beast.yaml", SWIFT_BEAST_YAML)
    _write_yaml(tmp, "war3/jiubing2/tasks/reputation/daily_reputation.yaml", DAILY_REPUTATION_YAML)

    return tmp


class TestDailyReputationBase(unittest.TestCase):
    """测试基类 — 每个测试方法创建独立的 Config 实例和临时目录。"""

    def setUp(self):
        Config.reset()
        self.config_dir = _make_test_config_dir()
        self.cfg = Config(str(self.config_dir))
        self._cleanup_dirs = [self.config_dir]

    def tearDown(self):
        import shutil

        Config.reset()
        for d in self._cleanup_dirs:
            shutil.rmtree(d, ignore_errors=True)


class TestDailyReputationConfig(TestDailyReputationBase):
    """测试每日声望配置加载和嵌套子表结构。"""

    def test_load_daily_reputation(self):
        """加载 daily_reputation 任务，应包含依赖闭包中的所有配置段。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        # 任务自身命名空间
        self.assertEqual(result["war3"]["jiubing2"]["tasks"]["reputation"]["daily_reputation"]["name"], "每日声望")
        # 嵌套子表
        blackstone = result["war3"]["jiubing2"]["tasks"]["reputation"]["daily_reputation"]["orchestration"][
            "blackstone"
        ]
        self.assertEqual(blackstone["name"], "每日黑石城声望")
        self.assertEqual(blackstone["target_reputation"], 150)
        self.assertEqual(blackstone["reputation_per_run"], 5)

        forest = result["war3"]["jiubing2"]["tasks"]["reputation"]["daily_reputation"]["orchestration"]["forest"]
        self.assertEqual(forest["name"], "每日森之城声望")
        self.assertEqual(forest["target_reputation"], 150)
        self.assertEqual(forest["reputation_per_run"], 10)

    def test_dependencies_resolved(self):
        """daily_reputation 的依赖链应包含原子任务和场景配置。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        # 原子任务配置
        self.assertIn("blackstone_gate_harassment", result["war3"]["jiubing2"]["tasks"].get("atomic", {}))
        self.assertIn("swift_beast", result["war3"]["jiubing2"]["tasks"].get("atomic", {}))
        # 场景配置
        self.assertIn("blackstone_city", result["war3"]["jiubing2"].get("scenes", {}))
        self.assertIn("forest_city", result["war3"]["jiubing2"].get("scenes", {}))
        self.assertIn("menethil", result["war3"]["jiubing2"].get("scenes", {}))

    def test_hero_exclusivity_paladin(self):
        """heroes.paladin 置于最后加载，应覆盖 heroes.hxd。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        # paladin 的 attack=120 应生效，hxd 的 attack=90 不应残留
        self.assertEqual(result["hero"]["attack"], 120)

    def test_atomic_task_monitor_interval(self):
        """atomic_task 段的 monitor_interval 应在加载结果中可用。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        self.assertEqual(result["war3"]["jiubing2"].get("atomic_task", {}).get("monitor_interval"), 0.2)

    def test_clear_nearby_interval_in_parent(self):
        """clear_nearby_interval 应在父级 daily_reputation 段中。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        daily = result["war3"]["jiubing2"]["tasks"]["reputation"]["daily_reputation"]
        self.assertEqual(daily.get("clear_nearby_interval"), 120)
        # 子表不应有 clear_nearby_interval
        self.assertNotIn("clear_nearby_interval", daily.get("orchestration", {}).get("blackstone", {}))
        self.assertNotIn("clear_nearby_interval", daily.get("orchestration", {}).get("forest", {}))


class TestReputationTaskConfigPath(TestDailyReputationBase):
    """测试 BlackstoneReputationTask / ForestReputationTask 的 task_config_path
    指向嵌套子表。"""

    def test_blackstone_config_path(self):
        """BlackstoneReputationTask.task_config_path 应指向 daily_reputation.blackstone。"""
        from GameBot.runner.tasks.war3.jiubing2.reputation.blackstone_reputation import BlackstoneReputationTask

        self.assertEqual(
            BlackstoneReputationTask.task_config_path,
            ("war3", "jiubing2", "tasks", "reputation", "daily_reputation", "orchestration", "blackstone"),
        )

    def test_forest_config_path(self):
        """ForestReputationTask.task_config_path 应指向 daily_reputation.forest。"""
        from GameBot.runner.tasks.war3.jiubing2.reputation.forest_reputation import ForestReputationTask

        self.assertEqual(
            ForestReputationTask.task_config_path,
            ("war3", "jiubing2", "tasks", "reputation", "daily_reputation", "orchestration", "forest"),
        )

    def test_blackstone_cfg_extracted(self):
        """通过 task_config_path 从合并配置中提取黑石城子表。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        path = ("war3", "jiubing2", "tasks", "reputation", "daily_reputation", "orchestration", "blackstone")
        cfg = result
        for key in path:
            cfg = cfg.get(key, {})
        self.assertEqual(cfg["name"], "每日黑石城声望")
        self.assertEqual(cfg["target_reputation"], 150)
        self.assertEqual(cfg["reputation_per_run"], 5)

    def test_forest_cfg_extracted(self):
        """通过 task_config_path 从合并配置中提取森之城子表。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        path = ("war3", "jiubing2", "tasks", "reputation", "daily_reputation", "orchestration", "forest")
        cfg = result
        for key in path:
            cfg = cfg.get(key, {})
        self.assertEqual(cfg["name"], "每日森之城声望")
        self.assertEqual(cfg["target_reputation"], 150)
        self.assertEqual(cfg["reputation_per_run"], 10)

    def test_parent_cfg_extracted(self):
        """_parent_cfg 应为 daily_reputation 段（子表的父级）。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        parent_path = ("war3", "jiubing2", "tasks", "reputation", "daily_reputation")
        parent = result
        for key in parent_path:
            parent = parent.get(key, {})
        self.assertEqual(parent.get("clear_nearby_interval"), 120)
        self.assertEqual(parent.get("name"), "每日声望")


class TestEffectiveTimes(TestDailyReputationBase):
    """测试 ReputationTask._effective_times 次数反推逻辑。"""

    def _make_reputation_task(self, sub_cfg):
        """构造一个最小可用的 ReputationTask 实例（不触发 DmClient 初始化）。"""
        from GameBot.runner.tasks.war3.jiubing2.base import ReputationTask

        task = ReputationTask.__new__(ReputationTask)
        task.cfg = sub_cfg
        task.atomic_name = "测试"
        return task

    def test_blackstone_times(self):
        """黑石城：150 / 5 = 30 次。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        sub = result["war3"]["jiubing2"]["tasks"]["reputation"]["daily_reputation"]["orchestration"]["blackstone"]
        task = self._make_reputation_task(sub)
        self.assertEqual(task._effective_times(), 30)

    def test_forest_times(self):
        """森之城：150 / 10 = 15 次。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        sub = result["war3"]["jiubing2"]["tasks"]["reputation"]["daily_reputation"]["orchestration"]["forest"]
        task = self._make_reputation_task(sub)
        self.assertEqual(task._effective_times(), 15)

    def test_uneven_division(self):
        """不整除时向上取整：150 / 7 = ceil(21.43) = 22。"""
        sub = {"target_reputation": 150, "reputation_per_run": 7}
        task = self._make_reputation_task(sub)
        self.assertEqual(task._effective_times(), math.ceil(150 / 7))

    def test_default_values(self):
        """未配置时使用默认值 150 / 5 = 30。"""
        task = self._make_reputation_task({})
        self.assertEqual(task._effective_times(), 30)


class TestParentCfgFallback(TestDailyReputationBase):
    """测试子表未配置 clear_nearby_interval 时从父级 fallback。"""

    def test_clear_nearby_fallback_to_parent(self):
        """子表无 clear_nearby_interval 时，_parent_cfg 应提供该值。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")

        # 模拟 __init__ 中的 _parent_cfg 计算
        path = ("war3", "jiubing2", "tasks", "reputation", "daily_reputation", "orchestration", "blackstone")
        sub_cfg = result
        for key in path:
            sub_cfg = sub_cfg.get(key, {})
        parent_cfg = result
        for key in ("war3", "jiubing2", "tasks", "reputation", "daily_reputation"):
            parent_cfg = parent_cfg.get(key, {})

        # 子表无 clear_nearby_interval
        self.assertNotIn("clear_nearby_interval", sub_cfg)
        # 父级有
        self.assertEqual(parent_cfg.get("clear_nearby_interval"), 120)
        # fallback 逻辑：子表无则用父级
        val = sub_cfg.get("clear_nearby_interval", parent_cfg.get("clear_nearby_interval", 0))
        self.assertEqual(val, 120)

    def test_no_parent_clear_nearby_defaults_zero(self):
        """父级也无 clear_nearby_interval 时默认 0（禁用）。"""
        # 构造无 clear_nearby_interval 的父级
        parent_cfg = {}
        sub_cfg = {}
        val = sub_cfg.get("clear_nearby_interval", parent_cfg.get("clear_nearby_interval", 0))
        self.assertEqual(val, 0)


class TestDailyReputationRun(TestDailyReputationBase):
    """测试 DailyReputationTask.run 的 enable 开关路由逻辑。"""

    def _make_daily_task(self, cfg_override=None):
        """构造一个 mock 版 DailyReputationTask（不触发 DmClient 初始化）。"""
        result = self.cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        daily_cfg = result["war3"]["jiubing2"]["tasks"]["reputation"]["daily_reputation"]
        if cfg_override:
            orch = daily_cfg.setdefault("orchestration", {})
            for key, value in cfg_override.items():
                if key == "enable_blackstone":
                    orch.setdefault("blackstone", {})["enabled"] = value
                elif key == "enable_forest":
                    orch.setdefault("forest", {})["enabled"] = value
                else:
                    daily_cfg[key] = value

        # 用 __new__ 跳过 __init__ 中的 BlackstoneReputationTask / ForestReputationTask 创建
        from GameBot.runner.tasks.war3.jiubing2.reputation.daily_reputation import DailyReputationTask

        task = DailyReputationTask.__new__(DailyReputationTask)
        task.cfg = daily_cfg
        task.blackstone = MagicMock()
        task.forest = MagicMock()
        return task

    def test_run_both_enabled(self):
        """enable_blackstone=true, enable_forest=true → 两个子任务都执行。"""
        task = self._make_daily_task({"enable_blackstone": True, "enable_forest": True})
        task.run()
        task.blackstone.run.assert_called_once()
        task.forest.run.assert_called_once()

    def test_run_only_blackstone(self):
        """enable_blackstone=true, enable_forest=false → 只执行黑石城。"""
        task = self._make_daily_task({"enable_blackstone": True, "enable_forest": False})
        task.run()
        task.blackstone.run.assert_called_once()
        task.forest.run.assert_not_called()

    def test_run_only_forest(self):
        """enable_blackstone=false, enable_forest=true → 只执行森之城。"""
        task = self._make_daily_task({"enable_blackstone": False, "enable_forest": True})
        task.run()
        task.blackstone.run.assert_not_called()
        task.forest.run.assert_called_once()

    def test_run_neither_enabled(self):
        """两个都 false → 都不执行。"""
        task = self._make_daily_task({"enable_blackstone": False, "enable_forest": False})
        task.run()
        task.blackstone.run.assert_not_called()
        task.forest.run.assert_not_called()

    def test_run_passes_stop_event(self):
        """run 应将 stop_event 传递给子任务。"""
        task = self._make_daily_task()
        stop_event = MagicMock()
        stop_event.is_set.return_value = False
        task.run(stop_event=stop_event)
        task.blackstone.run.assert_called_once_with(stop_event=stop_event, progress_lines_callback=None)
        task.forest.run.assert_called_once_with(stop_event=stop_event, progress_lines_callback=None, skip_travel=True)

    def test_task_name(self):
        """task_name 应从配置中读取。"""
        task = self._make_daily_task()
        self.assertEqual(task.task_name, "每日声望")

    def test_task_name_default(self):
        """未配置 name 时 task_name 应返回默认值。"""
        task = self._make_daily_task()
        task.cfg = {}
        self.assertEqual(task.task_name, "每日声望")


class TestForestReputationTravel(TestDailyReputationBase):
    """测试森之城独立运行时的自动导航委托。"""

    def test_travel_delegates_destination_to_navigator(self):
        """任务层只传目的地/起点；窗口准备与绑定由 SceneNavigator.travel_to 统一负责。"""
        from GameBot.runner.tasks.war3.jiubing2.reputation.forest_reputation import ForestReputationTask

        task = ForestReputationTask.__new__(ForestReputationTask)
        task.nav = MagicMock()
        task._stop_event = MagicMock()
        task._parent_cfg = {"orchestration": {"transfer_to_forest": {"destination": "forest_city.*"}}}

        task._travel_to_forest_city()

        task.nav.travel_to.assert_called_once_with(
            "forest_city.*",
            start="ingame.*",
            stop_event=task._stop_event,
            label="进入森之城",
        )

    def test_travel_requires_destination(self):
        from GameBot.runner.tasks.war3.jiubing2.reputation.forest_reputation import ForestReputationTask

        task = ForestReputationTask.__new__(ForestReputationTask)
        task.nav = MagicMock()
        task._stop_event = None
        task._parent_cfg = {"orchestration": {"transfer_to_forest": {}}}

        with self.assertRaisesRegex(RuntimeError, "destination"):
            task._travel_to_forest_city()
        task.nav.travel_to.assert_not_called()


if __name__ == "__main__":
    unittest.main()
