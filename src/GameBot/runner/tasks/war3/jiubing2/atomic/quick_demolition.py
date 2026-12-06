"""
快速爆破原子任务（黑石城）。
流程：走到水晶矿区负责人 → 点技能格接任务 → 沿路线清怪 → 回 NPC 交任务。
"""

from GameBot.runner.business.war3.jiubing2.entity_registry import scene_anchor_view
from GameBot.runner.tasks.war3.jiubing2.atomic.base import AtomicTaskBase


class QuickDemolitionTask(AtomicTaskBase):
    """快速爆破原子任务。"""

    _task_label = "快速爆破"
    _walk_offset = [-100, 0]
    _task_grid_key = "quick_demolition_grid"
    _npc_key = "blackstone_city.crystal_mining_leader"

    @property
    def _npc(self) -> dict:
        """任务 NPC（水晶矿区负责人，黑石城场景）。"""
        scenes = self.combat.cfg.get("war3", {}).get("jiubing2", {}).get("scenes", {})
        return scene_anchor_view(scenes.get("blackstone_city", {}), "crystal_mining_leader")
