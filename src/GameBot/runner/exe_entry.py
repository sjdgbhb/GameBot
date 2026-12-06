"""EXE 任务入口共享前置 — 方案选择 → 激活 → 加载 → exe 环境路径覆盖。

10 个 exe 入口（exe/<任务>/<任务>_exe.py）的公共流程收敛于此：
旧机制的变体 TOML 扫描/合并/缓存补丁随 config_select 改造一并废弃，
方案（profile）成为唯一用户层配置入口。

exe 环境路径覆盖说明：frozen 布局下 dm_bridge 子进程与 resources 在 exe 同级目录，
与开发环境不同；该覆盖是环境适配而非用户配置，不进用户配置库。
"""

import sys
from pathlib import Path
from typing import Optional, Tuple

from GameBot.config import config, has_full_kk_platform
from GameBot.config.system.remap import deep_merge

# exe 环境路径覆盖：dm/paths/inference 归属 base 命名空间；
# dm_bridge 子进程与 resources 均在 exe 同级目录（frozen 布局约定）
EXE_ENV_OVERRIDES = {
    "base": {
        "dm": {"dll_path": "dm", "python_path": "dm_bridge/dm_bridge.exe"},
        "paths": {"resources_path": "resources"},
        "inference": {"models_dir": "resources/models"},
    },
}


def apply_exe_env_overrides(cfg: dict) -> None:
    """把 frozen 环境路径写入任务闭包及常用加载闭包的缓存。

    load_task 按配置名缓存闭包 dict（同一对象引用）；dm_bridge 启动参数、
    推理参数、日志目录等由各自模块另行 load_task("base"/"war3.jiubing2")
    获取，此处对这些常用闭包同步打补丁，使其读到 exe 环境路径。
    完整 KK 缓存只在当前任务闭包确实含 KK 平台能力时处理；局内任务仅有
    kk.hotkeys 快捷键实体，不应为它创建完整 kk 闭包缓存。
    """
    deep_merge(cfg, EXE_ENV_OVERRIDES)
    names = ["base", "war3.jiubing2"]
    if has_full_kk_platform(cfg):
        names.append("kk")
    for name in names:
        other = config.load_task(name)
        deep_merge(other, {k: v for k, v in EXE_ENV_OVERRIDES.items() if k in other})


def exe_entry_setup(task_key: str, task_name: str, display_prefix: str) -> Optional[Tuple[Optional[dict], dict]]:
    """EXE 入口一站式前置：方案选择窗口 → 方案激活 → 加载合并配置 → exe 环境路径覆盖。

    :param task_key: 任务标识（组.任务，如 "endless.endless"），方案过滤与激活用
    :param task_name: 完整任务配置名（war3.jiubing2.tasks.<组>.<任务>）
    :param display_prefix: 窗口标题/日志用显示名（如 "多局无尽"）
    :return: (方案行 或 None, 合并配置)；用户取消选择返回 None。
        方案行为 None 表示用户选择了默认配置（纯出厂继承链，无账号/补丁）。
    """
    # 延迟导入：GUI 仅在 exe 入口实际需要时加载（tkinter/win32 依赖隔离）
    from GameBot.runner.ui import select_profile

    profile, _label = select_profile(task_key, display_prefix)
    if profile is None and _label == "":
        return None  # 用户取消
    if profile is not None:
        from GameBot.config.profiles import activate_profile
        from GameBot.config.store import connect

        conn = connect(migrate_paths=False)  # 任务进程只读快照：补丁路径迁移由配置器执行
        try:
            activate_profile(config, conn, profile)
        finally:
            conn.close()
    cfg = config.load_task(task_name)
    apply_exe_env_overrides(cfg)
    return profile, cfg


def exe_dir() -> Path:
    """exe 同级目录（frozen）或项目根（开发态直接跑入口脚本）。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path.cwd()
