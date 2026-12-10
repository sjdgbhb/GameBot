"""钓鱼规划模式入口。

旧入口：`python -m GameBot.runner.tasks.war3.jiubing2.others.fishing`
新入口：`python -m GameBot.runner.tasks.war3.jiubing2.others.fishing_planning --profile <方案名或id>`
"""

import sys

from GameBot.config import config, get_task_view
from GameBot.runner.planning.executor import FishingPlanningTask
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import logger, setup_global_exception_hook, setup_log_file

TASK_NAME = "war3.jiubing2.tasks.others.fishing_planning"


def split_launch_position_args(argv):
    """分离启动位置担保参数；其余参数继续交给方案/变体入口解析。

    `--position` 是精确锚点注入；`--at-tag` 是语义化位置类型担保
    （如 fishing_spot），不要求用户知道具体锚点 id。二者互斥。
    """

    position = None
    position_tag = None
    rest = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--position":
            if index + 1 >= len(argv):
                raise ValueError("--position 缺少位置值")
            position = argv[index + 1]
            index += 2
            continue
        if arg.startswith("--position="):
            position = arg.split("=", 1)[1]
            index += 1
            continue
        if arg == "--at-tag":
            if index + 1 >= len(argv):
                raise ValueError("--at-tag 缺少位置标签")
            position_tag = argv[index + 1]
            index += 2
            continue
        if arg.startswith("--at-tag="):
            position_tag = arg.split("=", 1)[1]
            index += 1
            continue
        rest.append(arg)
        index += 1
    if position and position_tag:
        raise ValueError("--position 与 --at-tag 只能二选一")
    if position_tag is not None and not position_tag.strip():
        raise ValueError("--at-tag 缺少位置标签")
    return position, position_tag, rest


def split_position_arg(argv):
    """兼容旧测试/调用：只返回精确锚点与剩余参数。"""

    position, _position_tag, rest = split_launch_position_args(argv)
    return position, rest


def main():
    setup_global_exception_hook()
    if "-h" in sys.argv[1:] or "--help" in sys.argv[1:]:
        print("用法: python -m GameBot.runner.tasks.war3.jiubing2.others.fishing_planning --profile <方案名或id> [--position <位置状态> | --at-tag <位置标签>]")
        print("示例: 已在鱼点启动时可加 --at-tag fishing_spot；若知道具体锚点，也可加 --position forest_city.fishing_spot")
        sys.exit(0)
    try:
        initial_position, initial_position_tag, entry_argv = split_launch_position_args(sys.argv[1:])
    except ValueError as exc:
        print(f"错误：{exc}")
        sys.exit(2)
    from GameBot.config.profiles import entry_profile_setup

    profile, _positional = entry_profile_setup(config, entry_argv, "others.fishing_planning")
    cfg = config.load_task(TASK_NAME)
    if getattr(sys, "frozen", False):
        from GameBot.runner.exe_entry import apply_exe_env_overrides

        apply_exe_env_overrides(cfg)
    if profile:
        logger.info(f"按方案启动: {profile['name']}（账号 {profile['account']}）")

    target_player = get_task_view(cfg, TASK_NAME).get("target_player", "")
    title = f"钓鱼规划-{target_player}" if target_player else "钓鱼规划"
    setup_log_file(title)
    logger.info(f"############################# {title} #############################")
    instance_key = str(profile.get("id") or profile.get("name")) if profile else TASK_NAME

    def task_wrapper(stop_event, progress_callback):
        from GameBot.inference.local import LocalInferenceClient

        report = FishingPlanningTask(
            cfg,
            task_name=TASK_NAME,
            stop_event=stop_event,
            progress_callback=progress_callback,
            ocr_client=LocalInferenceClient(),
            instance_key=instance_key,
            initial_position=initial_position or "",
            initial_position_tag=initial_position_tag or "",
        ).run()
        progress_callback(f"规划执行结束：{report.status}，{report.reason}")

    run_with_float_window(
        title, task_wrapper, countdown_seconds=5, float_cfg=(cfg.get("base", {}).get("float_window", {}))
    )


if __name__ == "__main__":
    main()
