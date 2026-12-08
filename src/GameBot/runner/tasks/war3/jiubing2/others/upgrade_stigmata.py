"""
升级圣痕任务 — 每完成一次黑石城原子任务获得一次圣痕升级机会，机会不可叠加，
故采用"机会任务 → 走到圣痕NPC → 升级一次 → 返回该任务的发布NPC"交替循环，直至所有待升级词条达标。

复用 AtomicLoopTask 的公共对象装配与单次原子任务执行逻辑（_run_one_atomic）。
配置通过 config.load_task("war3.jiubing2.tasks.others.upgrade_stigmata") 加载，
其默认依赖 tasks.atomic.blackstone_gate_harassment；机会任务可通过 opportunity.atomic_task 配置替换。
"""

import copy
import re
import sys
import time

from GameBot.config import ConfigurationError, config, get_task_view, resolve_bind_cfg
from GameBot.inference import get_inference_client
from GameBot.runner.business.war3.jiubing2.entity_registry import scene_anchor_view
from GameBot.runner.driver.wgc_capture import WgcCapture
from GameBot.runner.tasks.war3.jiubing2.atomic.blackstone_gate_harassment import GateHarassmentTask
from GameBot.runner.tasks.war3.jiubing2.base import AtomicLoopTask
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import StopTaskError, logger, setup_log_file
from GameBot.utils.exception_handler import DmError, setup_global_exception_hook

# 原子任务运行期可重试异常（与 base.py 保持一致）
_ATOMIC_RETRYABLE_EXC = (DmError, RuntimeError, TimeoutError, OSError)

# 词条缩写和位置标签从 stigmata 配置读取（term_short / pos_labels）

# 圣痕面板词条 token：中文名 + 分隔符（+/：/; 等）+ 数字，或无分隔符直接跟数字；
# 分隔符在而数字缺失（行尾被 OCR 裁掉）时保留占位，维持词条索引与技能板列号对齐
_TERM_RE = re.compile(r"([一-龥]+?)\s*(?:[+：:；;，,]\s*(\d+\.?\d*)?|(\d+\.?\d*))")


class UpgradeStigmataTask(AtomicLoopTask):
    """升级圣痕 — 交替执行机会原子任务与圣痕升级，直到所有词条达标。"""

    atomic_task_cls = GateHarassmentTask
    atomic_name = "城门骚扰"
    task_config_path = ("war3", "jiubing2", "tasks", "others", "upgrade_stigmata")
    atomic_config_path = ("war3", "jiubing2", "tasks", "atomic", "blackstone_gate_harassment")

    def __init__(self, cfg: dict, task_name: str = ""):
        super().__init__(cfg, task_name=task_name)
        self.upgrade_cfg = self.cfg  # 别名，与既有代码保持一致

    @property
    def task_name(self) -> str:
        return self.upgrade_cfg.get("name", "升级圣痕")

    @property
    def _npc(self) -> dict:
        """圣痕升级 NPC 锚点配置（来自依赖闭包的 blackstone_city 场景）。"""
        return scene_anchor_view(
            self.full_cfg.get("war3", {}).get("jiubing2", {}).get("scenes", {}).get("blackstone_city", {}),
            "stigmata",
        )

    @property
    def _skills(self) -> dict:
        """圣痕技能板配置（统一 skills 结构：词条位 page/row + flip 固定格）。"""
        return self._npc.get("skills", {})

    @property
    def _flip_grid(self) -> list:
        return (self._skills.get("flip") or {}).get("grid", [3, 4])

    @property
    def _ocr_cfg(self) -> dict:
        # 复用游戏底层的提示检测区域（升级成功/失败提示同区域、出现很快）
        return self.full_cfg.get("war3", {}).get("jiubing2", {}).get("prompt_text")

    def _interruptible_wait(self, seconds: float):
        """可被停止信号中断的等待，检测到停止时抛出 StopTaskError。"""
        if self._stop_event is not None:
            if self._stop_event.wait(seconds):
                raise StopTaskError("用户请求停止任务")
        else:
            time.sleep(seconds)

    def _walk_to_point(self, pt: dict):
        """按路线点配置行走（F1 重置视角 → 小地图点击移动）。"""
        desc = pt.get("desc", "未知路线点")
        wait_time = pt.get("time", 5)
        logger.info(f"走到：{desc}，预计 {wait_time} 秒）")
        gt = self.war3_cfg["general_time"]
        self.dm.key_press_char("F1")
        self._interruptible_wait(gt)
        self.war3.move_to_minimap_point(
            pt["mini_coords"],
            pt["coords"],
            mode=pt.get("walk_mode", 1),
            wait_time=wait_time,
            stop_event=self._stop_event,
        )

    def _build_atomic_cfg(self) -> dict:
        """构建机会来源原子任务的有效配置（使用编排层选择的机会路线）。"""
        return copy.deepcopy(self.atomic_cfg)

    def _run_one_atomic(self, walk_time=None, monitor=None) -> bool:
        """执行一次机会来源原子任务，返回是否成功。"""
        task = self.atomic_task_cls(
            self.dm,
            self.war3,
            self.ui,
            self.combat,
            self._build_atomic_cfg(),
            walk_time=walk_time,
            monitor=monitor,
            nearby_cleaner=self.nearby_cleaner,
            state=self._atomic_state,
            navigator=self.navigator,
        )
        try:
            return task.run(stop_event=self._stop_event)
        except StopTaskError:
            raise
        except _ATOMIC_RETRYABLE_EXC as e:
            logger.error(f"{self.atomic_name}任务异常：{e}")
            return False

    # ── 主流程 ──────────────────────────────────────────

    def run(self, stop_event=None, progress_lines_callback=None):
        self._stop_event = stop_event
        self._progress_lines = progress_lines_callback
        success_text = self.upgrade_cfg.get("success_text", "成功")
        fail_text = self.upgrade_cfg.get("fail_text", "失败")
        loop_interval = self.upgrade_cfg.get("loop", {}).get("interval", 1.0)
        points = self.cfg.get("points", [])
        if len(points) != 2:
            raise ConfigurationError(
                "升级圣痕往返路线必须且只能包含 2 个点：第 1 点走到圣痕NPC，第 2 点返回机会任务的发布NPC"
            )
        walk_to_stigmata = points[0]
        walk_to_guard = points[1]

        stigmata_cfg = self.full_cfg.get("war3", {}).get("jiubing2", {}).get("stigmata", {})
        term_limit = stigmata_cfg.get("term_limit", {})
        if not term_limit:
            logger.error("未配置 stigmata.term_limit，无法判断升级目标")
            return

        logger.info(f"{self.task_name}开始：词条上限配置 {term_limit}")

        hwnd = self.war3.prepare_game_window()
        if not hwnd:
            logger.error("未找到 war3 窗口")
            return

        with self.dm.bind_window(hwnd, bind_cfg=resolve_bind_cfg(self.war3_cfg)):
            get_inference_client(load_chest=False, load_combat=False)  # 预热 OCR 子进程（仅需 OCR，不加载 AI 模型）
            # 启动持续文字监测线程（整段脚本运行期间常驻，机会任务完成与升级结果共用）
            monitor = self._make_monitor(hwnd)
            try:
                attempts = 0
                stats = {}  # 升级失败时词条数值未变，复用上次面板数据，跳过 F2+OCR
                while True:
                    # 1) 读取圣痕面板，找到未达上限的词条
                    if not stats:
                        stats = self.read_stigmata_stats(hwnd)
                        if not stats:
                            logger.warning("读取圣痕面板失败，重试")
                            self._interruptible_sleep(loop_interval)
                            continue

                    target = self._pick_upgrade_target(stats, term_limit)
                    self._update_float_lines(stats, term_limit, target)
                    if target is None:
                        logger.info("所有词条已达上限，任务完成")
                        break

                    pos, idx, term_name, current_val, limit_val = target
                    attempts += 1
                    logger.info(
                        f"===== 第 {attempts} 次升级循环：{pos} {term_name} 当前 {current_val}/{limit_val} ====="
                    )

                    # 2) 完成一次机会原子任务以获得升级机会（机会不可叠加，故每次必先做任务）
                    #    每次先走到机会任务的发布NPC附近，再开始接任务；未刷新时先等原子任务执行间隔
                    interval_wait = self._atomic_interval_remaining()
                    if interval_wait > 0:
                        logger.info(f"等待{self.atomic_name}任务执行间隔 {interval_wait:.0f}s")
                        self._interruptible_sleep(interval_wait)
                    if not self._run_one_atomic(walk_time=None, monitor=monitor):
                        logger.warning(f"{self.atomic_name}未完成，未获得升级机会，重试")
                        self._interruptible_sleep(loop_interval)
                        continue

                    # 3) 走到圣痕NPC
                    self._walk_to_point(walk_to_stigmata)

                    # 4) 选中圣痕NPC并升级选中的词条
                    matched = self._upgrade_once(pos, idx, success_text, fail_text, monitor)
                    if matched == success_text:
                        logger.info(f"升级成功：{pos} {term_name}")
                        stats = {}  # 数值已变，下一轮重新读面板
                    elif matched == fail_text:
                        logger.warning(f"升级失败：{pos} {term_name}（机会已消耗，数值未变跳过读面板）")
                    else:
                        logger.info(f"未检测到成功/失败提示：{pos} {term_name}")
                        stats = {}  # 状态不确定（可能已升满或提示漏检），重读面板确认

                    # 5) 返回机会任务的发布NPC旁，为下一轮机会任务做准备
                    self._walk_to_point(walk_to_guard)

                    self._interruptible_sleep(loop_interval)
            except StopTaskError:
                if monitor is not None and monitor.error is not None:
                    raise monitor.error
                logger.info("用户请求停止，终止圣痕升级")
            finally:
                if monitor is not None:
                    monitor.stop()

        logger.info(f"{self.task_name}结束：共尝试 {attempts} 次")

    # ── 圣痕升级 ──────────────────────────────────────────

    def _upgrade_once(self, pos: str, idx: int, success_text: str, fail_text: str, monitor=None) -> bool:
        """选中圣痕NPC → (下位需翻页) → 点击对应技能格 → 检测成功/失败。

        行走步骤由调用方通过 _walk_to_point(walk_to_stigmata) 完成，本方法仅处理 NPC 交互。
        """
        gt = self.combat.war3_cfg["general_time"]
        swt = self.combat.war3_cfg["small_window_response_time"]
        npc = self._npc
        coords = npc["coords"]

        # 点击圣痕NPC选中（选中后技能板翻页重置为第1页）
        self.dm.move_to(*coords)
        self._interruptible_wait(gt)
        self.dm.left_click()
        self._interruptible_wait(swt)

        # 下位在第2页，需先点翻页按钮
        pos_entry = self._skills.get(pos) or {}
        page, row = pos_entry.get("page", 1), pos_entry.get("row", 1)
        if page == 2:
            fx, fy = self.ui.get_skill_coords(*self._flip_grid)
            self.dm.move_to(fx, fy)
            self._interruptible_wait(gt)
            self.dm.left_click()
            self._interruptible_wait(swt)

        # 点击对应词条的技能格（列 = idx + 1）
        col = idx + 1
        sx, sy = self.ui.get_skill_coords(row, col)
        self.dm.move_to(sx, sy)
        self._interruptible_wait(gt)
        self.dm.left_click()

        # 检测成功/失败提示（与接任务文本提示同区域、同方式）；
        # 优先用持续 monitor（实时性更好），无则回退到 war3 阻塞轮询。
        # 返回命中文字（success_text / fail_text）；超时均未命中则返回 None，
        # 调用方据此判定该词条已升满（满词条点击后不弹成功/失败提示）。
        result_timeout = self.upgrade_cfg.get("result_timeout", 8)
        if monitor is not None:
            matched = monitor.wait_for_any(
                [success_text, fail_text],
                timeout=result_timeout,
            )
        else:
            matched = self.war3.wait_for_any_text(
                self._ocr_cfg,
                [success_text, fail_text],
                timeout=result_timeout,
                interval=self.upgrade_cfg.get("result_check_interval", 0.5),
            )
        return matched

    def _update_float_lines(self, stats: dict, term_limit: dict, target=None):
        """格式化圣痕词条数值为多行文本，推送到浮窗显示。"""
        if self._progress_lines is None:
            return
        term_short = self.upgrade_cfg.get("term_short", {})
        pos_labels = self.upgrade_cfg.get("pos_labels", {})
        lines = []
        for pos in ("upper", "core", "middle", "lower"):
            terms = stats.get(pos, [])
            if not terms:
                continue
            label = pos_labels.get(pos, pos)
            parts = []
            for name, val in terms:
                if name not in term_limit:
                    continue  # 未配置上限的词条仅占位对齐列号，不显示
                short = term_short.get(name, name)
                limit = term_limit.get(name, "?")
                parts.append(f"{short}{int(val) if val is not None else '?'}/{limit}")
            if parts:
                lines.append(f"{label}: {' '.join(parts)}")
        self._progress_lines(lines)

    # ── 圣痕面板 OCR 读取 ──────────────────────────────────

    @staticmethod
    def _parse_stigmata_text(full_text: str, term_limit: dict) -> dict:
        """解析圣痕面板 OCR 全文，提取各位置词条数值。

        每个位置的词条列表保留全部词条（含未配置上限的），顺序即面板显示顺序、
        与圣痕 NPC 技能板列号一致（idx 0 = 第 1 列）。

        :param full_text: OCR 识别的完整文本（多行合并）
        :param term_limit: 词条上限配置 {term_name: limit, ...}
        :return: {"upper": [(term_name, value|None), ...], "core": [...], ...}
        """
        pos_keywords = {"上位": "upper", "核心": "core", "中位": "middle", "下位": "lower"}
        result = {}

        segments = re.split(r"(上位|核心|中位|下位)", full_text)
        current_pos = None
        for seg in segments:
            seg = seg.strip()
            if not seg:
                continue
            if seg in pos_keywords:
                current_pos = pos_keywords[seg]
                result[current_pos] = []
                continue
            if current_pos is None:
                continue
            # 段内按显示顺序解析全部词条（含未配置上限的，如"物理攻击"）：
            # 列表索引即技能板列号-1，未跟踪词条仅占位、不参与升级选择；
            # "上位圣痕"的位置前缀可能并入首个词条名（"圣痕物理攻击"），
            # 归一化按 term_limit 键的子串匹配（"力量属性"→"力量"），未命中保留原名占位
            for m in _TERM_RE.finditer(seg):
                raw_name = m.group(1)
                raw_val = m.group(2) or m.group(3)
                if raw_name in term_limit:
                    name = raw_name
                else:
                    cands = [k for k in term_limit if k in raw_name]
                    name = max(cands, key=len) if cands else raw_name
                result[current_pos].append((name, float(raw_val) if raw_val is not None else None))

        return result

    def read_stigmata_stats(self, hwnd) -> dict:
        """按 F2 打开圣痕面板，OCR 读取各位置词条当前数值。

        :param hwnd: war3 窗口句柄
        :return: {"upper": [(term_name, value), ...], "core": [...], ...}
                 term_name 对应 term_limit 的 key，value 为当前数值；
                 列表顺序与技能格列号一致（idx 0=第1列）。
        """
        stigmata_cfg = self.full_cfg.get("war3", {}).get("jiubing2", {}).get("stigmata", {})
        num_coords = stigmata_cfg.get("num_coords")
        hotkey = stigmata_cfg.get("switch_hotkey", "F2")
        if not num_coords:
            logger.warning("未配置 stigmata.num_coords，无法 OCR 圣痕面板")
            return {}

        # 按 F2 打开圣痕面板
        self.dm.key_press_char(hotkey)
        self._interruptible_wait(self.war3_cfg.get("small_window_response_time", 0.5))

        # OCR 读取圣痕词条区域（WGC 截图，num_coords 即客户区坐标）
        wgc_min_interval = self.war3_cfg.get("wgc_min_interval_ms", 100)
        cap = WgcCapture.for_hwnd(hwnd, min_interval_ms=wgc_min_interval)
        client = get_inference_client()
        x1, y1, x2, y2 = num_coords
        lines = client.ocr_lines_from_array(cap.grab_client_rgb((x1, y1, x2, y2)))
        logger.debug(f"圣痕面板 OCR 原始行(首次): {lines}")

        # 行数不足 4 时，对下半部分单独二次 OCR（RapidOCR 可能漏检底部行）
        if len(lines) < 4:
            mid_y = y1 + (y2 - y1) // 2
            lower_lines = client.ocr_lines_from_array(cap.grab_client_rgb((x1, mid_y, x2, y2)))
            # 二次 OCR 的 y 坐标是相对于子区域的，需加上偏移
            for line in lower_lines:
                line["y_center"] = line.get("y_center", 0) + (mid_y - y1)
            logger.debug(f"圣痕面板 OCR 原始行(下半区): {lower_lines}")
            # 合并去重：按 y 坐标排序，跳过与已有行 y 坐标接近的
            all_lines = list(lines)
            for ll in lower_lines:
                if not any(abs(ll.get("y_center", 0) - el.get("y_center", 0)) < 20 for el in all_lines):
                    all_lines.append(ll)
            all_lines.sort(key=lambda l: l.get("y_center", 0))
            lines = all_lines
            logger.debug(f"圣痕面板 OCR 合并后行数: {len(lines)}")

        # 关闭圣痕面板
        self.dm.key_press_char(hotkey)
        self._interruptible_wait(self.war3_cfg.get("general_time", 0.3))

        # 合并所有 OCR 文本
        full_text = "\n".join(line.get("text", "") for line in lines)
        logger.info(f"圣痕面板 OCR 全文: {full_text}")

        # 解析 OCR 文本
        term_limit = stigmata_cfg.get("term_limit", {})
        result = self._parse_stigmata_text(full_text, term_limit)

        logger.info(f"圣痕面板解析结果: {result}")
        return result

    # ── 辅助 ──────────────────────────────────────────────

    @staticmethod
    def _pick_upgrade_target(stats: dict, term_limit: dict):
        """选择差距最大的未达上限词条。

        :return: (pos, idx, term_name, current_val, limit_val) 或 None（全部达上限）。
            idx 是面板全部词条中的索引（含未跟踪占位词条），即技能板列号-1。
        """
        best = None
        best_gap = 0.0
        for pos in ("upper", "core", "middle", "lower"):
            terms = stats.get(pos, [])
            for idx, (term_name, current_val) in enumerate(terms):
                limit_val = term_limit.get(term_name)
                if limit_val is not None and current_val is not None and current_val < limit_val:
                    gap = limit_val - current_val
                    if gap > best_gap:
                        best_gap = gap
                        best = (pos, idx, term_name, current_val, limit_val)
        return best


def main():
    setup_global_exception_hook()
    # 命令行参数可指定变体配置名（如 upgrade_stigmata_善木木 认领指定玩家窗口）
    # 用法：python -m GameBot.runner.tasks.war3.jiubing2.others.upgrade_stigmata upgrade_stigmata_善木木
    base_task_name = "war3.jiubing2.tasks.others.upgrade_stigmata"
    task_name = base_task_name
    if "-h" in sys.argv[1:] or "--help" in sys.argv[1:]:
        print("用法: python -m GameBot.runner.tasks.war3.jiubing2.others.upgrade_stigmata --profile <方案名或id>")
        sys.exit(0)
    from GameBot.config.profiles import entry_profile_setup

    profile, _positional = entry_profile_setup(config, sys.argv[1:], "others.upgrade_stigmata")
    task_cfg = config.load_task(task_name)
    if profile:
        logger.info(f"按方案启动: {profile['name']}（账号 {profile['account']}）")

    # 显示名动态计算：变体配置带 target_player 时拼上玩家名
    target_player = get_task_view(task_cfg, task_name).get("target_player", "")
    title = f"升级圣痕-{target_player}" if target_player else "升级圣痕"

    setup_log_file(title)
    logger.info(f"############################# {title} #############################")
    if task_name != base_task_name:
        logger.info(f"使用指定配置: {task_name}")

    def task_wrapper(stop_event, progress_callback=None, progress_lines_callback=None):
        task = UpgradeStigmataTask(task_cfg, task_name=task_name)
        task.run(stop_event=stop_event, progress_lines_callback=progress_lines_callback)

    run_with_float_window(
        title,
        task_wrapper,
        countdown_seconds=5,
        float_cfg=task_cfg.get("base", {}).get("float_window", {}),
    )


if __name__ == "__main__":
    main()
