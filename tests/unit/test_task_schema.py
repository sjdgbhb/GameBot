"""任务共享配置 schema 校验单元测试。"""

import pytest

from GameBot.config import Config, ConfigurationError
from GameBot.config.system.task_schema import validate_task_view
from tests.common.config_helpers import ConfigTestBase, write_yaml

pytestmark = [pytest.mark.unit, pytest.mark.config]


class TestValidateTaskView:
    def test_canonical_view_passes(self):
        view = {
            "name": "钓鱼",
            "description": "测试任务",
            "loop": {"count": 3, "interval": 0.5},
            "approach": {"walk_mode": 2, "walk_time": 1},
            "orchestration": {"atomic_tasks": [], "route_segments": []},
        }
        assert validate_task_view(view, "war3.jiubing2.tasks.others.fishing") == []

    @pytest.mark.parametrize(
        "key",
        [
            "task_times",
            "max_times",
            "games",
            "loop_interval_time",
            "fishing_interval_time",
            "npc_walk_mode",
            "npc_walk_time",
            "combat_mode",
            "hero_skills",
            "atomic_tasks",
            "route_segments",
            "enable_blackstone",
            "enable_forest",
            "enable_reputation",
            "enable_fishing",
            "blackstone",
            "forest",
        ],
    )
    def test_legacy_keys_are_rejected(self, key):
        view = {"name": "任务", "description": "说明", key: {} if key in {"hero_skills", "blackstone", "forest"} else 1}
        errors = validate_task_view(view, "war3.jiubing2.tasks.x.y")
        assert any(key in err and "旧字段已删除" in err for err in errors)

    def test_patrol_rounds_is_rejected(self):
        view = {"name": "任务", "description": "说明", "patrol": {"rounds": 0}}
        errors = validate_task_view(view, "war3.jiubing2.tasks.x.y")
        assert any("patrol.rounds" in err for err in errors)

    @pytest.mark.parametrize(
        "loop,fragment",
        [
            ({"count": -1}, "loop.count"),
            ({"count": 1.5}, "loop.count"),
            ({"interval": -0.1}, "loop.interval"),
            ({"interval": "1"}, "loop.interval"),
        ],
    )
    def test_loop_type_validation(self, loop, fragment):
        view = {"name": "任务", "description": "说明", "loop": loop}
        errors = validate_task_view(view, "war3.jiubing2.tasks.x.y")
        assert any(fragment in err for err in errors)

    @pytest.mark.parametrize(
        "approach,fragment",
        [
            ({"walk_mode": 3}, "approach.walk_mode"),
            ({"walk_mode": 1.5}, "approach.walk_mode"),
            ({"walk_time": -1}, "approach.walk_time"),
            ({"walk_time": "1"}, "approach.walk_time"),
        ],
    )
    def test_approach_type_validation(self, approach, fragment):
        view = {"name": "任务", "description": "说明", "approach": approach}
        errors = validate_task_view(view, "war3.jiubing2.tasks.x.y")
        assert any(fragment in err for err in errors)

    def test_metadata_is_required(self):
        errors = validate_task_view({"name": " ", "description": ""}, "war3.jiubing2.tasks.x.y")
        assert any(".name" in err for err in errors)
        assert any(".description" in err for err in errors)


class TestLoadTaskSchemaIntegration(ConfigTestBase):
    def test_fixture_canonical_tasks_load(self):
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.fishing")
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["fishing"]
        assert node["loop"] == {"count": 5, "interval": 2.0}

    def test_legacy_key_rejects_load(self):
        write_yaml(
            self.config_dir,
            'war3/jiubing2/tasks/others/bad_task.yaml',
            """
extends:
- war3.jiubing2
- war3.jiubing2.heroes.mk
this:
  name: 坏任务
  description: 使用旧字段的任务
  task_times: 1
""",
        )
        Config.reset()
        self.cfg = Config(str(self.config_dir))
        with pytest.raises(ConfigurationError, match="task_times"):
            self.cfg.load_task("war3.jiubing2.tasks.others.bad_task")

    def test_kk_override_requires_full_kk_platform(self):
        write_yaml(
            self.config_dir,
            'war3/jiubing2/tasks/others/bad_kk_task.yaml',
            """
extends:
- war3.jiubing2
- war3.jiubing2.heroes.mk
this:
  name: 坏 KK 任务
  description: 未继承完整 kk 却覆盖 kk
kk:
  bind_mode: background
""",
        )
        Config.reset()
        self.cfg = Config(str(self.config_dir))
        with pytest.raises(ConfigurationError, match="完整 kk"):
            self.cfg.load_task("war3.jiubing2.tasks.others.bad_kk_task")


class TestFactoryTaskSnapshot:
    def test_all_factory_tasks_load_with_canonical_metadata(self):
        """出厂任务快照验收：全部可加载，基础元数据与编排边界符合 canonical schema。"""
        from pathlib import Path

        root = Path("src/GameBot/config/data/war3/jiubing2/tasks")
        names = [
            "war3.jiubing2.tasks." + ".".join(p.relative_to(root).with_suffix("").parts)
            for p in sorted(root.rglob("*.yaml"))
        ]
        assert names
        Config.reset()
        cfg = Config()
        for name in names:
            merged = cfg.load_task(name)
            node = merged
            for seg in name.split("."):
                node = node[seg]
            assert node.get("name"), name
            assert node.get("description"), name

        personal_name = "war3.jiubing2.tasks.achievements.personal"
        personal = cfg.load_task(personal_name)["war3"]["jiubing2"]["tasks"]["achievements"]["personal"]
        assert "route" not in personal and "points" not in personal
        assert personal["orchestration"]["atomic_tasks"]
        assert personal["orchestration"]["route_segments"]

    def test_reputation_atomic_rewards_snapshot(self):
        """声望原子任务出厂收益快照：防止组合方案收益配置回退。"""
        Config.reset()
        cfg = Config()
        merged = cfg.load_task("war3.jiubing2.tasks.reputation.daily_reputation")
        atomic = merged["war3"]["jiubing2"]["tasks"]["atomic"]
        assert atomic["blackstone_gate_harassment"]["reputation_per_run"] == 5
        assert atomic["crystal_mining"]["reputation_per_run"] == 10
        assert atomic["quick_demolition"]["reputation_per_run"] == 10
        assert atomic["swift_beast"]["reputation_per_run"] == 10
        assert atomic["black_magic"]["reputation_per_run"] == 5
        Config.reset()
