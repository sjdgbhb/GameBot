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

pytestmark = [pytest.mark.unit, pytest.mark.config]

BASE_CHAIN = {
    "base.toml": 'extends = []\n[this.paths]\nlog_path = "logs"\n',
    "war3/war3.toml": 'extends = ["base"]\n[this]\nwindow_class = "War3Class"\n',
    "war3/jiubing2/jiubing2.toml": 'extends = ["war3"]\n[this.game]\nload_war3_time = 33\n',
}

ROUTE_A = '''extends = []
[this]
name = "路线A"
type = "execution"

[[this.points]]
desc = "点1"
mini_coords = [1, 2]
coords = [3, 4]
time = 5

[[this.points]]
desc = "点2"
mini_coords = [5, 6]
coords = [7, 8]
time = 3
'''

ROUTE_B = '''extends = []
[this]
name = "路线B"
type = "execution"

[[this.points]]
desc = "B点"
mini_coords = [9, 9]
coords = [9, 9]
time = 1
'''

TASK_TEMPLATE = '''extends = ["war3.jiubing2"]
[this]
name = "测试任务"
route = "{route}"
'''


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
        _write(self.tmp, "war3/jiubing2/routes/route_a.toml", ROUTE_A)
        _write(self.tmp, "war3/jiubing2/routes/route_b.toml", ROUTE_B)
        self.cfg = Config(str(self.tmp))

    def tearDown(self):
        Config.reset()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_task(self, rel: str, content: str):
        _write(self.tmp, f"war3/jiubing2/tasks/{rel}", content)

    def test_hit_injects_points(self):
        """命中：route 引用注入路线 points，desc 序列一致。"""
        self._write_task("others/t1.toml", TASK_TEMPLATE.format(route="route_a"))
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t1")
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t1"]
        pts = node.get("points")
        self.assertIsNotNone(pts)
        self.assertEqual([p["desc"] for p in pts], ["点1", "点2"])
        self.assertEqual(pts[0]["mini_coords"], [1, 2])

    def test_missing_route_raises_with_context(self):
        """缺失：引用不存在的路线报错，信息含任务路径与路线 id。"""
        self._write_task("others/t2.toml", TASK_TEMPLATE.format(route="no_such"))
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t2")
        msg = str(ctx.exception)
        self.assertIn("war3.jiubing2.tasks.others.t2", msg)
        self.assertIn("no_such", msg)

    def test_inline_points_conflict_raises(self):
        """冲突：route 引用与内联 points 并存报错。"""
        self._write_task(
            "others/t3.toml",
            TASK_TEMPLATE.format(route="route_a") + '\n[[this.points]]\ndesc = "x"\n',
        )
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t3")
        self.assertIn("内联 points 已废弃", str(ctx.exception))

    def test_non_execution_type_rejected(self):
        """类型：导航路线不能被任务引用。"""
        nav = ROUTE_A.replace('type = "execution"', 'type = "navigation"')
        _write(self.tmp, "war3/jiubing2/routes/nav_route.toml", nav)
        self._write_task("others/t4.toml", TASK_TEMPLATE.format(route="nav_route"))
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t4")
        self.assertIn("execution", str(ctx.exception))

    def test_route_file_extends_rejected(self):
        """纯度：路线文件非空 extends 报错。"""
        bad = ROUTE_A.replace("extends = []", 'extends = ["war3.jiubing2"]')
        _write(self.tmp, "war3/jiubing2/routes/bad_extends.toml", bad)
        self._write_task("others/t5.toml", TASK_TEMPLATE.format(route="bad_extends"))
        with self.assertRaises(ConfigurationError) as ctx:
            self.cfg.load_task("war3.jiubing2.tasks.others.t5")
        self.assertIn("extends", str(ctx.exception))

    def test_variant_override_route(self):
        """继承：基任务引用 route_a、变体覆盖为 route_b，各自节点注入各自路线。"""
        self._write_task("others/t6.toml", TASK_TEMPLATE.format(route="route_a"))
        self._write_task(
            "others/t6_玩家.toml",
            'extends = ["war3.jiubing2.tasks.others.t6"]\n[this]\nroute = "route_b"\n',
        )
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t6_玩家")
        base_node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t6"]
        variant_node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t6_玩家"]
        self.assertEqual([p["desc"] for p in base_node["points"]], ["点1", "点2"])
        self.assertEqual([p["desc"] for p in variant_node["points"]], ["B点"])

    def test_injected_points_are_copies(self):
        """注入为深拷贝：改注入结果不污染路线文件缓存。"""
        self._write_task("others/t7.toml", TASK_TEMPLATE.format(route="route_a"))
        cfg = self.cfg.load_task("war3.jiubing2.tasks.others.t7")
        node = cfg["war3"]["jiubing2"]["tasks"]["others"]["t7"]
        node["points"][0]["desc"] = "已篡改"
        raw = self.cfg._load_file("war3.jiubing2.routes.route_a")
        original = raw["war3"]["jiubing2"]["routes"]["route_a"]["points"]
        self.assertEqual(original[0]["desc"], "点1")

    def test_patch_override_route_injects_patched_route_points(self):
        """补丁覆盖 route 引用后，注入的是新引用路线的 points。"""
        self._write_task("others/t8.toml", TASK_TEMPLATE.format(route="route_a"))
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


if __name__ == "__main__":
    unittest.main()
