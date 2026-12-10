"""
圣骑士风龙挂机 — 在风龙挂机（WindDragonTask）基础上扩展。

整体是"多轮同一子流程"：每轮 = 走位归位 → 开 boss → 施法阶段；
施法阶段不再复检裂隙，改为 OCR 检测 boss 存续提示文本（默认"风神的幻影"），
连续超时未命中即判 boss 已死、结束本轮，回外层重新走位开 boss。
首开与重开不区分——重开就是普通的一轮。施法/图标检测/喂宠物等公共逻辑
全部继承自 WindDragonTask，本类只覆写模板方法与圣骑特有的走位/裂隙交互。

技能格坐标由 skill_panel 配置（first_coords + gap）计算，依赖统一窗口尺寸。
配置见 tasks/wind_dragon/paladin_wind_dragon.yaml。
"""

from __future__ import annotations

import random
import time

from GameBot.runner.business.war3.jiubing2.entity_registry import scene_anchor_view
from GameBot.runner.tasks.war3.jiubing2.wind_dragon.wind_dragon import (
    WindDragonTask,
    run_task_entry,
)
from GameBot.utils import logger
from GameBot.utils.exception_handler import CaptureError


def derive_rift_region(coords, search_half):
    """由裂隙锚点坐标推导找图区域 [x1, y1, x2, y2]（客户区坐标）。"""
    x, y = coords
    hw, hh = search_half
    return [x - hw, y - hh, x + hw, y + hh]


class PaladinWindDragonTask(WindDragonTask):
    """圣骑士风龙挂机 — 风龙挂机 + 走位开 boss、boss 存续文本检测、定时清地面。"""

    DEFAULT_TASK_NAME = "war3.jiubing2.tasks.wind_dragon.paladin_wind_dragon"
    DISPLAY_NAME = "圣骑士风龙挂机"

    # ── 参数与状态 ─────────────────────────────────────────

    def _load_params(self):
        super()._load_params()
        # 找图检测前的鼠标避让位置（防光标/tooltip 遮挡）
        self.mouse_avoid_pos = self.cfg.get("mouse_avoid_pos", [200, 200])
        self.mouse_avoid_wait = self.cfg.get("mouse_avoid_wait", 0.15)
        self.rift_click_wait = self.cfg.get("rift_click_wait", 1.0)
        # 等待裂隙首次出现的上限（秒）：超时未找到则跳过开 boss 直接进入施法
        self.boss_open_timeout = self.cfg.get("boss_open_timeout", 10)
        # 开 boss 流程总超时（秒）：循环右击确认裂隙消失的上限；
        # 超时仍见裂隙则放弃本轮，施法阶段的存续检测会驱动下一轮重试
        self.boss_reopen_timeout = self.cfg.get("boss_reopen_timeout", 10)
        # 是否执行开 boss 流程：False 跳过 _open_boss 与 boss 存续检测
        # （单机测试限制开 boss 时用——存续文本常驻会导致无限重开、永不施法）
        self.open_boss = self.cfg.get("open_boss", True)
        # boss 存续判定：施法阶段 OCR 屏幕提示文本，命中说明正在打 boss；
        # 连续 boss_alive_timeout 秒未命中判 boss 已死，结束本轮重新走位开 boss
        self.boss_alive_text = self.cfg.get("boss_alive_text", "")
        self.boss_alive_norm = self.war3._normalize_ocr(self.boss_alive_text)
        self.boss_alive_timeout = self.cfg.get("boss_alive_timeout", 5)
        self.boss_alive_interval = self.cfg.get("boss_alive_interval", 1.0)
        # OCR 检测区域（客户区坐标）：缺省沿用 jiubing2 prompt_text 提示区
        self.boss_alive_area = self.cfg.get("boss_alive_area") or (
            self._jiubing2.get("prompt_text", {}).get("area_coords")
        )
        if self.open_boss and self.boss_alive_text and not self.boss_alive_area:
            logger.warning("未配置 boss_alive_area 且无 prompt_text.area_coords，boss 存续检测关闭")
            self.boss_alive_text = ""

    def _init_state(self):
        super()._init_state()
        self._next_alive_check = 0.0  # 下次 boss 存续检测时刻（monotonic）
        self._boss_alive_seen = 0.0  # 最近一次检测到 boss_alive_text 的时刻（monotonic）

    # ── 场景配置 ───────────────────────────────────────────

    @property
    def _jiubing2(self) -> dict:
        """jiubing2 通用配置节点（war3.jiubing2）。"""
        return self.full_cfg.get("war3", {}).get("jiubing2", {})

    @property
    def _wind_god_temple(self) -> dict:
        """远古圣地★风神殿场景配置。"""
        return self._jiubing2.get("scenes", {}).get("wind_god_temple", {})

    @property
    def _rift(self) -> dict:
        """风神的幻影裂隙锚点（scenes/wind_god_temple.yaml [this.anchors.wind_phantom_rift]）。"""
        return scene_anchor_view(self._wind_god_temple, "wind_phantom_rift")

    @property
    def _rift_nearby(self) -> dict:
        """风神的幻影裂隙附近走位锚点。"""
        return scene_anchor_view(self._wind_god_temple, "wind_phantom_rift_nearby")

    @property
    def _rift_region(self):
        """由裂隙锚点坐标按 boss_rift.search_half 推导的找图区域。"""
        coords = self._rift.get("coords")
        if not coords:
            return None
        half = self._jiubing2["boss_rift"]["search_half"]
        return derive_rift_region(coords, half)

    # ── 挂机循环钩子 ──────────────────────────────────────

    def _prepare(self):
        """每轮准备：走位归位（顺带重置视角）→ 清地面 → 开 boss（确认裂隙消失）。

        首轮即开局流程；boss 已死结束的轮次回到这里即完成"重开"——
        首开与重开是同一子流程，无需单独的重开方法。
        """
        self._walk_to_start()
        # 开 boss 前先清地面：boss 掉落物会遮挡裂隙检测区域导致漏检
        self._clear_ground()
        if self.open_boss:
            self._open_boss()
        else:
            logger.info("open_boss=false，跳过开 boss 与存续检测（测试模式）")
        # 本轮施法的存续计时从这里起算：boss 开启到提示文本出现有延迟，
        # 以"刚命中过"初始化给 boss_alive_timeout 的宽限期，避免误判已死
        now = time.monotonic()
        self._boss_alive_seen = now
        self._next_alive_check = now

    def _boss_alive(self) -> bool:
        """OCR 屏幕提示区一次，命中 boss_alive_text = boss 还在打（识别失败按未命中）。"""
        try:
            text = self.war3._ocr_region_text({"area_coords": self.boss_alive_area})
        except CaptureError:
            raise
        except Exception as e:
            logger.debug(f"boss 存续文本识别异常: {e}")
            return False
        if self.boss_alive_norm in self.war3._normalize_ocr(text):
            return True
        logger.debug(f"未命中 boss 存续文本，最近OCR识别: [{text}]")
        return False

    def _round_over(self) -> bool:
        """周期性 OCR 检测 boss 存续文本：命中说明正在打 boss，继续施法；
        连续 boss_alive_timeout 秒未命中 → boss 已死，结束本轮施法，
        外层重新走位、复检裂隙开 boss。"""
        if not self.open_boss or not self.boss_alive_text:
            return False
        now = time.monotonic()
        if now < self._next_alive_check:
            return False
        self._next_alive_check = now + self.boss_alive_interval
        if self._boss_alive():
            self._boss_alive_seen = now
            return False
        if now - self._boss_alive_seen <= self.boss_alive_timeout:
            return False
        logger.info(
            f"{self.boss_alive_timeout}s 未检测到“{self.boss_alive_text}”（boss 已死），本轮结束，重新走位开 boss"
        )
        return True

    # ── 清地面 ────────────────────────────────────────────

    def _clear_ground(self):
        """发清理指令（command.clear_nearby，如 -delh）清除英雄附近地面物品，
        防掉落物遮挡裂隙检测区域。每轮开 boss 前调用一次。"""
        cmd = self._jiubing2.get("command", {}).get("clear_nearby")
        if not cmd:
            return
        self.war3.send_msg(cmd, stop_event=self._stop_event)
        logger.info("已清理英雄附近地面物品")

    # ── 走位与开 boss ────────────────────────────────────

    def _walk_to_start(self):
        """回到起始位置：小地图切视角 → 走到裂隙附近锚点。"""
        nearby = self._rift_nearby
        if not nearby:
            logger.warning(
                "未找到风神殿裂隙附近锚点（scenes.wind_god_temple.anchors.wind_phantom_rift_nearby），跳过走位"
            )
            return
        self._reselect_hero()
        approach = self.cfg.get("approach", {})
        self.war3.move_to_minimap_point(
            nearby.get("mini_coords"),
            nearby["coords"],
            mode=approach.get("walk_mode", 1),
            wait_time=approach.get("walk_time", 5),
            stop_event=self._stop_event,
        )
        logger.info("已走到风龙裂隙附近")

    def _find_rift(self):
        """在裂隙区域找裂隙图一次，命中返回右击坐标 (x, y)，未命中返回 None。"""
        region = self._rift_region
        if not region:
            return None
        # 裂隙图为通用机制（jiubing2.yaml [boss_rift]），检测区域由裂隙锚点坐标推导
        rift_cfg = self._jiubing2.get("boss_rift", {})
        image = rift_cfg.get("image", "rift.bmp")
        offset = rift_cfg.get("click_offset", [0, 0])
        sim = rift_cfg.get("sim", 0.9)
        delta_color = rift_cfg.get("delta_color", "000000")
        # 找图前把鼠标挪开，避免光标/tooltip 遮挡裂隙图
        self.dm.move_to(*self.mouse_avoid_pos)
        self._interruptible_wait(self.mouse_avoid_wait)
        index, x, y = self.dm.find_pic(*region, image, sim=sim, delta_color=delta_color)
        if index == -1:
            return None
        return x + offset[0], y + offset[1]

    def _click_rift(self, cx, cy, attempt: int):
        """右击裂隙坐标开启 boss。

        首次右击用找图命中点；重试时在检测范围内随机偏移——裂隙可能被其他
        玩家部分遮挡，固定点右击会落在玩家身上（右键只是移动指令，不触发开怪）。
        """
        if attempt > 1:
            region = self._rift_region
            if region:
                cx = random.randint(region[0], region[2])
                cy = random.randint(region[1], region[3])
        self.dm.move_to(cx, cy)
        self._interruptible_wait(self.war3_cfg.get("general_time", 0.3))
        self.dm.right_click()
        logger.info(f"已右击裂隙 ({cx},{cy}) 开启 boss（第 {attempt} 次）")

    def _open_boss(self):
        """开 boss：循环"找裂隙 → 右击 → 等待"，确认裂隙消失（连续两次未命中）才返回。

        必须循环右击而非点一次：战斗后英雄可能已离开裂隙，右键只下达"走过去
        交互"的移动指令，单次点击后没有任何开启确认；且找图偶发漏检，连续
        两次未命中才算裂隙消失。施法在本流程期间天然暂停，给交互留时间。

        - boss_open_timeout：等待裂隙首次出现的上限，超时未找到直接返回进入挂机
        - boss_reopen_timeout：整个流程的总超时，超时仍见裂隙则放弃本轮
          （施法阶段复检会驱动下一轮重试）
        """
        if not self._rift_region:
            logger.warning("风神殿场景未配置风神的幻影裂隙坐标，跳过开 boss")
            return
        find_deadline = time.monotonic() + self.boss_open_timeout
        deadline = time.monotonic() + self.boss_reopen_timeout
        clicked = False
        miss_streak = 0
        attempt = 0
        next_battle_check = 0.0
        while time.monotonic() < deadline:
            # 其他玩家可能已经开了 boss。此时裂隙必然不存在，继续找满 boss_open_timeout
            # 只会白等；屏幕一旦出现 boss 战提示文本，应立即放弃开怪并进入自动施法。
            now = time.monotonic()
            if self.boss_alive_text and now >= next_battle_check:
                next_battle_check = now + max(float(self.boss_alive_interval), float(self.poll_interval))
                if self._boss_alive():
                    logger.info(f"检测到“{self.boss_alive_text}”（boss战已开始），立即进入自动施法流程")
                    return
            pos = self._find_rift()
            if pos:
                miss_streak = 0
                attempt += 1
                self._click_rift(*pos, attempt)
                clicked = True
                # 右击后等 1s：给"走到裂隙+触发开怪"留时间，勿马上重找重按
                self._interruptible_wait(self.rift_click_wait)
            elif not clicked:
                if time.monotonic() >= find_deadline:
                    logger.warning("超时未在裂隙区域找到裂隙图，跳过开 boss 直接进入挂机")
                    return
                # 走位后尚未点成就找不到：偶发漏检或位置异常，继续轮询到超时
                self._interruptible_wait(self.poll_interval)
            else:
                miss_streak += 1
                if miss_streak >= 2:
                    logger.info("裂隙已消失，boss 开启完成")
                    return
                self._interruptible_wait(self.poll_interval)
        if clicked:
            logger.warning(f"{self.boss_reopen_timeout}s 内裂隙仍在，本轮开 boss 未确认，恢复挂机")
        else:
            # 裂隙始终找不到：可能走位已触发开怪，也可能检测漏检，均恢复挂机
            logger.info("裂隙不可见，恢复挂机")


def main():
    run_task_entry(PaladinWindDragonTask)


if __name__ == "__main__":
    main()
