# src/GameBot/utils/logger.py
import sys

from loguru import logger

from GameBot.config import config

# 移除默认的 handler
logger.remove()

# 日志格式：时间 | 级别 | 模块名:行号 | 消息
log_format = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
    "<level>{message}</level>"
)

# 控制台输出（带颜色，方便调试）
# PyInstaller console=False 模式下 sys.stdout 为 None，需跳过
if sys.stdout is not None:
    logger.add(
        sys.stdout,
        format=log_format,
        level="DEBUG",
        colorize=None,
    )

# 日志目录（显式加载 base 闭包读取 paths.log_path）
_base_cfg = config.load_task("base").get("base", {})
log_dir = config.resolve_path(_base_cfg.get("paths", {}).get("log_path") or "logs")
log_dir.mkdir(parents=True, exist_ok=True)

# 默认日志文件 sink 的 ID，setup_log_file 调用时会移除；
# delay=True 避免模块导入阶段就创建空的全局日志文件。
_default_file_sinks = []

# 默认文件输出：自动按天轮转，保留30天
_default_file_sinks.append(
    logger.add(
        log_dir / "{time:YYYY-MM-DD}.log",
        format=log_format,
        level="INFO",
        rotation="1 day",
        retention="30 days",
        encoding="utf-8",
        enqueue=True,
        delay=True,
    )
)

# 默认错误日志文件（只记录 ERROR 及以上）
_default_file_sinks.append(
    logger.add(
        log_dir / "error_{time:YYYY-MM-DD}.log",
        format=log_format,
        level="ERROR",
        rotation="1 day",
        retention="30 days",
        encoding="utf-8",
        enqueue=True,
        delay=True,
    )
)

# 当前脚本日志 sink；setup_log_file 可重复调用，同名时直接复用
_script_file_sinks = []
_current_script_name = None


def _migrate_script_log_files(old_name: str, new_name: str):
    """脚本名变化时迁移当天旧日志文件，避免启动期日志残留在额外文件中。"""
    import datetime as _dt

    today = _dt.date.today().strftime("%Y-%m-%d")
    for suffix in ("", "_error"):
        src = log_dir / f"{today}_{old_name}{suffix}.log"
        dst = log_dir / f"{today}_{new_name}{suffix}.log"
        if not src.exists() or src == dst:
            continue
        try:
            if not dst.exists():
                src.rename(dst)
                continue
            # 同名任务当天已有日志时追加合并，保证最终只保留目标任务日志
            with open(src, "rb") as rf, open(dst, "ab") as wf:
                wf.write(rf.read())
            src.unlink()
        except OSError:
            pass


def setup_log_file(script_name: str):
    """按脚本名设置日志文件，替换默认的全局日志文件 sink。

    函数幂等：EXE 在选择配置后会先按玩家名初始化一次，任务入口随后用相同
    名称再次调用时不会重复添加 sink；名称变化时才替换旧脚本 sink。

    :param script_name: 脚本名称（如 "无尽刷怪"、"钓鱼"），用于日志文件名前缀
    """
    global _current_script_name, _default_file_sinks, _script_file_sinks
    if _current_script_name == script_name and _script_file_sinks:
        return

    # 移除默认文件 sink 与上一轮脚本文件 sink；已移除的 sink 忽略
    for sink_id in [*_default_file_sinks, *_script_file_sinks]:
        try:
            logger.remove(sink_id)
        except ValueError:
            pass
    _default_file_sinks = []
    _script_file_sinks = []

    # EXE 启动时会先按显示名/玩家名初始化日志；少数任务加载配置后会补充
    # 方案名等动态标题。标题变化时迁移启动期日志，避免留下额外文件。
    old_script_name = _current_script_name
    if old_script_name and old_script_name != script_name:
        _migrate_script_log_files(old_script_name, script_name)

    # 清理可能已创建的空全局日志文件
    import datetime as _dt

    _today = _dt.date.today().strftime("%Y-%m-%d")
    for _name in (f"{_today}.log", f"error_{_today}.log"):
        _f = log_dir / _name
        if _f.exists() and _f.stat().st_size == 0:
            try:
                _f.unlink()
            except OSError:
                pass

    # 按脚本名命名日志文件；任务确认后立即创建主日志/错误日志，保持用户预期的两个文件
    _script_file_sinks.append(
        logger.add(
            log_dir / f"{{time:YYYY-MM-DD}}_{script_name}.log",
            format=log_format,
            level="INFO",
            rotation="1 day",
            retention="30 days",
            encoding="utf-8",
            enqueue=True,
        )
    )
    _script_file_sinks.append(
        logger.add(
            log_dir / f"{{time:YYYY-MM-DD}}_{script_name}_error.log",
            format=log_format,
            level="ERROR",
            rotation="1 day",
            retention="30 days",
            encoding="utf-8",
            enqueue=True,
        )
    )
    _current_script_name = script_name


# 提供便捷函数，获取带模块名的 logger（也可以直接使用全局 logger）
def get_logger(name: str = None):
    """
    获取一个绑定了模块名的 logger，便于区分日志来源。
    如果不传 name，返回全局 logger。
    """
    if name is None:
        return logger
    return logger.bind(name=name)


# 直接导出 logger 实例，其他模块可 from utils.logger import logger
__all__ = ["logger", "get_logger", "setup_log_file"]
