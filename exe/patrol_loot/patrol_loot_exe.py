"""
刷装备 EXE 入口 — 64 位 Python 3.12（进程内 OCR 推理 + dm_bridge 子进程调大漠 COM）

功能：已在游戏内即可运行，按路线点巡逻杀怪、检测宝箱并拾取目标物品。
大漠 COM 经同目录下的 dm_bridge/dm_bridge.exe（32 位）子进程调用。

启动后先弹出配置选择窗口，列出 exe 同目录的配置文件：
- 刷装备.toml（基础配置·单开）
- 刷装备_<玩家名>.toml（变体配置：先加载基础配置，再用该文件覆盖差异字段，
  [tasks.others.patrol_loot] target_player 写本账号玩家名，用于多开认领）

同一配置（按 target_player，未填则按文件名）只允许一个实例运行。
"""

import sys
from pathlib import Path

# ===== 1. 确定路径 =====
# PyInstaller --onedir 模式：
#   sys.executable = 包目录/刷装备.exe
#   sys._MEIPASS  = 包目录/_internal/
# 开发模式：
#   __file__ = exe/patrol_loot/patrol_loot_exe.py
if getattr(sys, "frozen", False):
    EXE_DIR = Path(sys.executable).parent
    BUNDLED_DIR = Path(sys._MEIPASS) / "config" / "data"
else:
    EXE_DIR = Path(__file__).resolve().parent
    BUNDLED_DIR = EXE_DIR.parent.parent / "src" / "GameBot" / "config" / "data"

# ===== 2. 初始化配置系统（必须在导入其他 GameBot 模块之前）=====
from GameBot.config import config

# 指向打包在 _internal 内的 TOML 配置文件
config.config_path = BUNDLED_DIR
# project_root 指向 exe 所在目录（dm/、resources/、刷装备_config.toml 都在这里）
if getattr(sys, "frozen", False):
    config._project_root_override = EXE_DIR

# ===== 3. 导入业务模块（此时 logger 会使用正确的 project_root）=====
from GameBot.config import get_task_view
from GameBot.inference import get_inference_client
from GameBot.runner.tasks.war3.jiubing2.others.patrol_loot import PatrolLootTask
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import logger, setup_log_file
from GameBot.utils.exception_handler import setup_global_exception_hook


TASK_NS = "war3.jiubing2.tasks.others"
TASK_GROUP = "others"  # 用户配置 [tasks.<组>.<任务>] 中的组名
BASE_TASK_LEAF = "patrol_loot"
TASK_NAME = f"{TASK_NS}.{BASE_TASK_LEAF}"
DISPLAY_PREFIX = "刷装备"


def main():
    setup_global_exception_hook()
    # 方案选择窗口（DB 方案驱动）→ 激活 → 加载合并配置 → exe 环境路径覆盖；取消直接返回
    from GameBot.runner.exe_entry import exe_entry_setup

    result = exe_entry_setup(f"{TASK_GROUP}.{BASE_TASK_LEAF}", TASK_NAME, DISPLAY_PREFIX)
    if result is None:
        return
    profile, cfg = result

    task_view = get_task_view(cfg, TASK_NAME)
    target_player = task_view.get("target_player", "")
    route_scheme = task_view.get("route_scheme", "")
    title = (
        f"{DISPLAY_PREFIX}-{target_player}"
        if target_player
        else (f"{DISPLAY_PREFIX}（{route_scheme}）" if route_scheme else DISPLAY_PREFIX)
    )

    setup_log_file(title)
    logger.info(f"############################# {title}（EXE 版） #############################")
    logger.info(f"EXE 目录: {EXE_DIR}")
    logger.info(f"打包资源目录: {BUNDLED_DIR}")
    if profile is not None:
        logger.info(f"使用方案: {profile['name']}（账号 {profile.get('account') or '未绑定'}）")

    # 检查大漠插件目录
    dm_dll = EXE_DIR / "dm" / "dm.dll"
    if not dm_dll.exists():
        logger.error(f"大漠插件 DLL 不存在: {dm_dll}")
        logger.error(f"请确保 dm/dm.dll 文件与 {DISPLAY_PREFIX}.exe 在同一目录下")
        sys.exit(1)

    # 检查 dm_bridge 子进程
    bridge_exe = EXE_DIR / "dm_bridge" / "dm_bridge.exe"
    if not bridge_exe.exists():
        logger.error(f"dm_bridge 子进程不存在: {bridge_exe}")
        logger.error(f"请确保 dm_bridge/dm_bridge.exe 与 {DISPLAY_PREFIX}.exe 在同一目录下")
        sys.exit(1)

    # 预加载推理（宝箱检测 + 战斗状态模型 + OCR）
    get_inference_client()

    def task_wrapper(stop_event, progress_callback=None, progress_lines_callback=None):
        PatrolLootTask(
            cfg,
            stop_event=stop_event,
            progress_lines_callback=progress_lines_callback,
            task_name=TASK_NAME,
        ).run()

    run_with_float_window(
        title,
        task_wrapper,
        countdown_seconds=5,
        float_cfg=cfg.get("base", {}).get("float_window", {}),
    )


if __name__ == "__main__":
    main()
