"""测试共用工具 — TOML 构造器、Config 测试基类、临时目录管理。

供 tests/unit/ 下所有配置相关测试复用，减少重复代码。
"""

import shutil
import tempfile
import unittest
from pathlib import Path

from GameBot.config import Config


def write_toml(directory: Path, relative_path: str, content: str):
    """在 directory 下按 relative_path 写入 TOML 文件。

    :param directory: 根目录
    :param relative_path: 相对路径（如 "war3/jiubing2/heroes/mk.toml"）
    :param content: TOML 文本内容
    """
    filepath = directory / relative_path
    filepath.parent.mkdir(parents=True, exist_ok=True)
    filepath.write_text(content, encoding="utf-8")


def make_test_config_dir() -> Path:
    """创建标准测试用临时 config 目录。

    包含：base.toml、war3/war3.toml、war3/jiubing2/jiubing2.toml、
    两个英雄配置、两个任务配置、循环依赖文件。
    """
    tmp = Path(tempfile.mkdtemp(prefix="jiubing2_test_cfg_"))

    # base.toml — 基础配置，无依赖
    write_toml(
        tmp,
        "base.toml",
        """
extends = []
[this.paths]
log_path = "logs"

[this.dm]
version = "3.1233"
""",
    )

    # war3/war3.toml — 依赖 base
    write_toml(
        tmp,
        "war3/war3.toml",
        """
extends = ["base"]

[this]
window_class = "War3Class"
window_title = "Warcraft III"
client_size = [1902, 1033]
key_time = 0.05
general_time = 0.3
""",
    )

    # war3/jiubing2/jiubing2.toml — 依赖 war3
    write_toml(
        tmp,
        "war3/jiubing2/jiubing2.toml",
        """
extends = ["war3"]

[this.game]
load_war3_time = 33

[this.command]
clear_nearby = "-delh"

[hero]
inventory = ["A", "B", "C"]
""",
    )

    # kk/hotkeys.toml — 物品栏快捷键共享实体（纯数据，不带完整 KK 平台配置）
    write_toml(
        tmp,
        "kk/hotkeys.toml",
        """
extends = []
[this]
inventory_slots = [
  {slot = 0, hotkey = "1"},
  {slot = 1, hotkey = "2"},
]
""",
    )

    # war3/jiubing2/heroes/mk.toml — 英雄配置
    write_toml(
        tmp,
        "war3/jiubing2/heroes/mk.toml",
        """
extends = []
[hero]
inventory = ["D", "E", "F"]
attack = 100
""",
    )

    # war3/jiubing2/heroes/lancer.toml — 另一个英雄
    write_toml(
        tmp,
        "war3/jiubing2/heroes/lancer.toml",
        """
extends = []
[hero]
inventory = ["G", "H", "I"]
attack = 80
defense = 50
""",
    )

    # war3/jiubing2/tasks/others/fishing.toml
    write_toml(
        tmp,
        "war3/jiubing2/tasks/others/fishing.toml",
        """
extends = ["war3.jiubing2", "war3.jiubing2.heroes.mk"]

[this]
name = "钓鱼"
description = "测试钓鱼任务"

[this.loop]
count = 5
interval = 2.0
""",
    )

    # war3/jiubing2/tasks/others/patrol_loot.toml
    write_toml(
        tmp,
        "war3/jiubing2/tasks/others/patrol_loot.toml",
        """
extends = ["war3.jiubing2", "war3.jiubing2.heroes.lancer"]

[this]
name = "巡逻拾取"
description = "测试巡逻拾取任务"

[this.loop]
count = 10
""",
    )

    # war3/jiubing2/tasks/endless/endless_single.toml
    write_toml(
        tmp,
        "war3/jiubing2/tasks/endless/endless_single.toml",
        """
extends = ["war3.jiubing2", "war3.jiubing2.heroes.mk"]

[this]
name = "单局无尽"
description = "测试单局无尽任务"

[this.loop]
count = 1
""",
    )

    # 循环依赖测试文件
    write_toml(
        tmp,
        "circular_a.toml",
        """
extends = ["circular_b"]
[x]
val = 1
""",
    )
    write_toml(
        tmp,
        "circular_b.toml",
        """
extends = ["circular_a"]
[y]
val = 2
""",
    )

    return tmp


class ConfigTestBase(unittest.TestCase):
    """Config 测试基类 — 每个测试方法创建独立的 Config 实例和临时目录。

    子类可直接使用 self.cfg 和 self.config_dir。
    如需自定义 config 目录，覆盖 make_config_dir() 方法。
    """

    def make_config_dir(self) -> Path:
        """创建测试用 config 目录，子类可覆盖。"""
        return make_test_config_dir()

    def setUp(self):
        Config.reset()
        self.config_dir = self.make_config_dir()
        self.cfg = Config(str(self.config_dir))

    def tearDown(self):
        Config.reset()
        shutil.rmtree(self.config_dir, ignore_errors=True)
