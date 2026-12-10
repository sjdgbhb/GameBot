# -*- coding: utf-8 -*-
"""路线引用解析单元测试 — Config._resolve_route_references：

- 命中：任务 route 引用注入路线 points
- 缺失：引用不存在的路线报错（含任务名与路线 id）
- 冲突：route 引用与内联 points 并存报错
- 类型：非 execution 路线拒绝注入
- 纯度：路线文件非空 extends 报错
- 继承：变体覆盖 route 键时各自节点注入各自路线
"""

import shutil
import tempfile
import unittest
from pathlib import Path

import pytest

from GameBot.config import Config, ConfigurationError
from GameBot.config.profiles import load_task_with_profile
from GameBot.config.store import connect, create_route, update_route

pytestmark = [pytest.mark.unit, pytest.mark.config]

BASE_CHAIN = {
    "base.yaml": "extends: []\nthis:\n  paths:\n    log_path: logs\n",
    "war3/war3.yaml": "extends:\n- base\nthis:\n  window_class: War3Class\n",
    "war3/jiubing2/jiubing2.yaml": "extends:\n- war3\nthis:\n  game:\n    load_war3_time: 33\n  items:\n  - id: 0\n    key: pickup\n    name: 拾取\n    cd: 0\n  layers:\n    ingame:\n      name: 局内\n  scenes:\n    test_scene:\n      name: 测试场景\n      layer: ingame\n      anchors:\n        p1:\n          name: 点一\n          mini_coords: [1, 2]\n          coords: [3, 4]\n        p2:\n          name: 点二\n          mini_coords: [5, 6]\n          coords: [7, 8]\n        p3:\n          name: 点三\n          mini_coords: [9, 9]\n          coords: [9, 9]\n",
}

ROUTE_A = """extends: []
this:
  name: 路线A
  type: execution
  scene: test_scene
  purpose: test
  points:
  - desc: 点1
    anchor: test_scene.p1
    offset: [0, 0]
    time: 5
  - desc: 点2
    anchor: test_scene.p2
    offset: [0, 0]
    time: 3
"""

ROUTE_B = """extends: []
this:
  name: 路线B
  type: execution
  scene: test_scene
  purpose: test
  points:
  - desc: B点
    anchor: test_scene.p3
    offset: [0, 0]
    time: 1
"""

TASK_TEMPLATE = """extends:
- war3.jiubing2
this:
  name: 测试任务
  description: 路线引用测试任务
  route: "{route}"
"""


def _write(root: Path, rel: str, content: str):
    fp = root / rel
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(content, encoding="utf-8")


class TestRouteReferences(unittest.TestCase):
    def setUp(self):
        Config.reset()
        self.tmp = Path(tempfile.mkdtemp(prefix="route_ref_test_"))
        for rel, content in BASE_CHAIN.items():
            _write(self.tmp, rel, content)
        _write(self.tmp, "war3/jiubing2/routes/route_a.yaml", ROUTE_A)
        _write(self.tmp, "war3/jiubing2/routes/route_b.yaml", ROUTE_B)
        self.cfg = Config(str(self.tmp))

    def tearDown(self):
        Config.reset()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_task(self, rel: str, content: str):
        _write(self.tmp, f"war3/jiubing2/tasks/{rel}", content)

    def test_hit_injects_points(self):
        """命中：route 引用注入路线 points，desc 序列一致。"""
        self._write_task("others/t1.yaml", TASK_TEMPLATE.format(route="route_a"))
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t1")
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t1"]
        pts = node.get("points")
        self.assertIsNotNone(pts)
        self.assertEqual([p["desc"] for p in pts], ["点1", "点2"])
        self.assertEqual(pts[0]["mini_coords"], [1, 2])

    def test_legacy_inline_route_rejected(self):
        """作业轨迹存储层禁止直接写绝对坐标，必须迁移为 anchor + offset。"""
        legacy = ROUTE_A.replace(
            "anchor: test_scene.p1\n    offset: [0, 0]",
            "mini_coords: [1, 2]\n    coords: [3, 4]",
            1,
        ).replace(
            "anchor: test_scene.p2\n    offset: [0, 0]",
            "mini_coords: [5, 6]\n    coords: [7, 8]",
            1,
        )
        _write(self.tmp, "war3/jiubing2/routes/legacy_inline.yaml", legacy)
        self._write_task("others/t_inline.yaml", TASK_TEMPLATE.format(route="legacy_inline"))
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t_inline")
        self.assertIn("anchor + offset", str(ctx.exception))

    def test_missing_route_raises_with_context(self):
        """缺失：引用不存在的路线报错，信息含任务路径与路线 id。"""
        self._write_task("others/t2.yaml", TASK_TEMPLATE.format(route="no_such"))
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t2")
        msg = str(ctx.exception)
        self.assertIn("war3.jiubing2.tasks.others.t2", msg)
        self.assertIn("no_such", msg)

    def test_inline_points_conflict_raises(self):
        """冲突：route 引用与内联 points 并存报错。"""
        self._write_task(
            "others/t3.yaml",
            TASK_TEMPLATE.format(route="route_a") + "\n  points:\n  - desc: x\n",
        )
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t3")
        self.assertIn("内联 points 已废弃", str(ctx.exception))

    def test_non_execution_type_rejected(self):
        """类型：导航路线不能被任务引用。"""
        nav = ROUTE_A.replace("type: execution", "type: navigation")
        _write(self.tmp, "war3/jiubing2/routes/nav_route.yaml", nav)
        self._write_task("others/t4.yaml", TASK_TEMPLATE.format(route="nav_route"))
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t4")
        self.assertIn("execution", str(ctx.exception))

    def test_route_file_extends_rejected(self):
        """纯度：路线文件非空 extends 报错。"""
        bad = ROUTE_A.replace("extends: []", "extends:\n- war3.jiubing2")
        _write(self.tmp, "war3/jiubing2/routes/bad_extends.yaml", bad)
        self._write_task("others/t5.yaml", TASK_TEMPLATE.format(route="bad_extends"))
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t5")
        self.assertIn("extends", str(ctx.exception))

    def test_variant_override_route(self):
        """继承：基任务引用 route_a、变体覆盖为 route_b，各自节点注入各自路线。"""
        self._write_task("others/t6.yaml", TASK_TEMPLATE.format(route="route_a"))
        self._write_task(
            "others/t6_玩家.yaml",
            "extends:\n- war3.jiubing2.tasks.others.t6\nthis:\n  route: route_b\n",
        )
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t6_玩家")
        base_node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t6"]
        variant_node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t6_玩家"]
        self.assertEqual([p["desc"] for p in base_node["points"]], ["点1", "点2"])
        self.assertEqual([p["desc"] for p in variant_node["points"]], ["B点"])

    def test_injected_points_are_copies(self):
        """注入为深拷贝：改注入结果不污染路线文件缓存。"""
        self._write_task("others/t7.yaml", TASK_TEMPLATE.format(route="route_a"))
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t7")
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t7"]
        node["points"][0]["desc"] = "已篡改"
        raw = self.cfg._load_file("war3.jiubing2.routes.route_a")
        original = raw["war3"]["jiubing2"]["routes"]["route_a"]["points"]
        self.assertEqual(original[0]["desc"], "点1")

    def test_patch_override_route_injects_patched_route_points(self):
        """补丁覆盖 route 引用后，注入的是新引用路线的 points。"""
        self._write_task("others/t8.yaml", TASK_TEMPLATE.format(route="route_a"))
        self.cfg.set_user_context(
            patches=[
                {
                    "id": 1,
                    "scope": "profile:1",
                    "path": "war3.jiubing2.tasks.others.t8.route",
                    "value": "route_b",
                    "status": "active",
                }
            ]
        )
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t8")
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t8"]
        self.assertEqual(node["route"], "route_b")
        self.assertEqual([p["desc"] for p in node["points"]], ["B点"])

    def test_user_route_injected_with_configurator_connection(self):
        """配置器路径：系统层未命中时接通 SQLite 用户层并注入 points。"""
        self._write_task("others/t9.yaml", TASK_TEMPLATE.format(route="user_route"))
        conn = connect(self.tmp / "user_routes.db")
        try:
            create_route(
                conn,
                "user_route",
                "用户路线",
                "execution",
                {
                    "scene": "test_scene",
                    "purpose": "test",
                    "points": [{"desc": "用户点", "anchor": "test_scene.p1", "offset": [-1, -2], "time": 1}],
                },
            )
            cfg, _prov, _events = load_task_with_profile(
                "war3.jiubing2.tasks.others.t9",
                None,
                conn=conn,
                cfg=self.cfg,
            )
        finally:
            conn.close()
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t9"]
        self.assertEqual([p["desc"] for p in node["points"]], ["用户点"])
        self.assertEqual(node["points"][0]["coords"], [2, 2])

    def test_user_route_snapshot_for_task_process(self):
        """任务进程路径：set_user_context 固化用户路线快照，运行期间不回读库。"""
        self._write_task("others/t10.yaml", TASK_TEMPLATE.format(route="snapshot_route"))
        conn = connect(self.tmp / "snapshot_routes.db")
        create_route(
            conn,
            "snapshot_route",
            "快照路线",
            "execution",
            {
                "scene": "test_scene",
                "purpose": "test",
                "points": [{"desc": "启动时点位", "anchor": "test_scene.p1", "offset": [-1, -2]}],
            },
        )
        self.cfg.set_user_context(conn=conn, patches=[])
        update_route(
            conn,
            "snapshot_route",
            content={
                "scene": "test_scene",
                "purpose": "test",
                "points": [{"desc": "运行后改动", "anchor": "test_scene.p3", "offset": [0, 0]}],
            },
        )
        conn.close()

        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t10")
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t10"]
        self.assertEqual([p["desc"] for p in node["points"]], ["启动时点位"])

    def test_patch_can_switch_reference_to_user_route(self):
        """补丁把 route 改指用户路线时，注入用户路线 points。"""
        self._write_task("others/t11.yaml", TASK_TEMPLATE.format(route="route_a"))
        conn = connect(self.tmp / "patched_user_routes.db")
        create_route(
            conn,
            "patched_user_route",
            "补丁用户路线",
            "execution",
            {
                "scene": "test_scene",
                "purpose": "test",
                "points": [{"desc": "补丁用户点", "anchor": "test_scene.p1", "offset": [2, 3]}],
            },
        )
        self.cfg.set_user_context(
            conn=conn,
            patches=[
                {
                    "id": 1,
                    "scope": "profile:1",
                    "path": "war3.jiubing2.tasks.others.t11.route",
                    "value": "patched_user_route",
                    "status": "active",
                }
            ],
        )
        conn.close()

        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t11")
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t11"]
        self.assertEqual(node["route"], "patched_user_route")
        self.assertEqual([p["desc"] for p in node["points"]], ["补丁用户点"])

    def test_user_navigation_route_rejected_for_task_points(self):
        """用户导航路线不能被任务当作执行路线引用。"""
        self._write_task("others/t12.yaml", TASK_TEMPLATE.format(route="user_nav"))
        self.cfg.set_user_context(
            routes=[{"id": "user_nav", "name": "用户导航", "type": "navigation", "content": {"points": []}}]
        )
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t12")
        self.assertIn("execution", str(ctx.exception))

    def test_atomic_route_requires_exactly_one_first_kill_marker(self):
        """原子任务路线必须显式标记唯一第一个杀怪点，否则执行间隔无法可靠计时。"""
        self._write_task("atomic/t13.yaml", TASK_TEMPLATE.format(route="route_a"))
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.atomic.t13")
        self.assertIn("first_kill", str(ctx.exception))

    def test_atomic_route_with_first_kill_marker_loads(self):
        """原子任务路线包含唯一 first_kill 标记时正常注入。"""
        marked = ROUTE_A.replace("time: 5\n", "time: 5\n    first_kill: true\n", 1)
        _write(self.tmp, "war3/jiubing2/routes/atomic_route.yaml", marked)
        self._write_task("atomic/t15.yaml", TASK_TEMPLATE.format(route="atomic_route"))
        cfg = self.cfg.load_task("war3.jiubing2.tasks.atomic.t15")
        node = cfg["war3"]["jiubing2"]["tasks"]["atomic"]["t15"]
        self.assertTrue(node["points"][0]["first_kill"])

    def test_route_segment_reference_injects_points(self):
        """编排任务 route_segments 中的 route 引用也注入 points，路线组合由配置显式表达。"""
        marked = ROUTE_A.replace("time: 5\n", "time: 5\n    first_kill: true\n", 1)
        _write(self.tmp, "war3/jiubing2/routes/atomic_route.yaml", marked)
        self._write_task(
            "achievements/composed.yaml",
            """extends:
- war3.jiubing2
this:
  name: 编排
  description: 编排测试
  orchestration:
    atomic_tasks:
    - key: a
    route_segments:
    - route: atomic_route
      tasks: [a]
""",
        )
        cfg = self.cfg.load_task("war3.jiubing2.tasks.achievements.composed")
        node = cfg["war3"]["jiubing2"]["tasks"]["achievements"]["composed"]
        segment = node["orchestration"]["route_segments"][0]
        self.assertEqual(segment["route"], "atomic_route")
        self.assertEqual([p["desc"] for p in segment["points"]], ["点1", "点2"])

    def test_route_segment_requires_exactly_one_first_kill_marker(self):
        """编排路线片段也是原子杀怪路线，必须标记唯一 first_kill。"""
        self._write_task(
            "achievements/composed_bad.yaml",
            """extends:
- war3.jiubing2
this:
  name: 编排
  description: 编排测试
  orchestration:
    atomic_tasks:
    - key: a
    route_segments:
    - route: route_a
      tasks: [a]
""",
        )
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.achievements.composed_bad")
        self.assertIn("first_kill", str(ctx.exception))

    def test_route_segment_tasks_must_cover_atomic_tasks(self):
        """route_segments 的任务映射不能漏掉 atomic_tasks，也不能引用未知任务。"""
        marked = ROUTE_A.replace("time: 5\n", "time: 5\n    first_kill: true\n", 1)
        _write(self.tmp, "war3/jiubing2/routes/atomic_route.yaml", marked)
        self._write_task(
            "achievements/composed_unknown.yaml",
            """extends:
- war3.jiubing2
this:
  name: 编排
  description: 编排测试
  orchestration:
    atomic_tasks:
    - key: a
    - key: b
    route_segments:
    - route: atomic_route
      tasks: [a, unknown]
""",
        )
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.achievements.composed_unknown")
        self.assertIn("未知原子任务", str(ctx.exception))

    def test_user_navigation_routes_passed_as_registry_metadata(self):
        """4.3：任务进程用户路线快照中的 navigation 路线进入闭包元数据，供 EntityRegistry 合并。"""
        self._write_task("others/t14.yaml", TASK_TEMPLATE.format(route="route_a"))
        nav = {
            "id": "forest_city.custom",
            "type": "navigation",
            "content": {"from": "forest_city.a", "to": "forest_city.b", "time": 1, "walk_mode": 2},
        }
        self.cfg.set_user_context(routes=[nav])
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t14")
        rows = cfg["war3"]["jiubing2"]["_user_navigation_routes"]
        self.assertEqual(rows, [{"id": nav["id"], "content": nav["content"]}])


if __name__ == "__main__":
    unittest.main()


def test_stigmata_movement_transfer_follows_opportunity_npc():
    """升级圣痕不再引用往返作业路线；移动事实按机会任务NPC动态派生。"""
    Config.reset()
    cfg = Config()
    cfg.set_user_context(
        patches=[
            {
                "id": 1,
                "scope": "profile:1",
                "path": "war3.jiubing2.tasks.others.upgrade_stigmata.opportunity.atomic_task",
                "value": "crystal_mining",
                "status": "active",
            },
            {
                "id": 2,
                "scope": "profile:1",
                "path": "war3.jiubing2.tasks.others.upgrade_stigmata.opportunity.route",
                "value": "crystal_mining",
                "status": "active",
            },
        ]
    )
    try:
        merged = cfg.load_task("war3.jiubing2.tasks.others.upgrade_stigmata")
        node = merged["war3"]["jiubing2"]["tasks"]["others"]["upgrade_stigmata"]
        assert node["opportunity"]["atomic_task"] == "crystal_mining"
        assert node["opportunity"]["route"] == "crystal_mining"
        assert len(node["points"]) == 2
        assert node["points"][0]["coords"] == [1196, 339]
        assert node["points"][1]["coords"] == [972, 404]
    finally:
        Config.reset()
