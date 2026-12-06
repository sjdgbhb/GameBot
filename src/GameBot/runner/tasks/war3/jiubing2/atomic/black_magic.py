"""
黑魔原子任务（森之城）。
流程：走到德鲁伊大祭司 → 点技能格接任务 → 沿路线清怪 → 回 NPC 交任务。
"""

from GameBot.runner.business.war3.jiubing2.entity_registry import scene_anchor_view
from GameBot.runner.tasks.war3.jiubing2.atomic.base import AtomicTaskBase


class BlackMagicTask(AtomicTaskBase):
    """黑魔原子任务。"""

    _task_label = "黑魔"
    _walk_offset = [0, 100]
    _task_grid_key = "black_magic_grid"
    _npc_key = "forest_city.druid_high_priest"

    @property
    def _npc(self) -> dict:
        """任务 NPC（德鲁伊大祭司，森之城场景）。"""
        scenes = self.combat.cfg.get("war3", {}).get("jiubing2", {}).get("scenes", {})
        return scene_anchor_view(scenes.get("forest_city", {}), "druid_high_priest")
