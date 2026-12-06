"""方案化配置加载 — 配置器路径：按方案上下文产出新鲜合并配置（不走缓存）。

与任务进程路径的分工：
- 任务进程：`config.set_user_context(...)` 一次设定 → `load_task` 缓存快照，
  运行期间不回读数据库（只读快照语义）；
- 配置器（本模块）：每次调用重新收集补丁、重新合并，校验结果（orphaned/复活）
  写回库——配置器是用户库的唯一写入口。

两条路径共用 `Config._load_merged` 管线（依赖解析/英雄替换/合并/补丁/派生），
无逻辑分叉。
"""

from typing import Dict, List, Optional, Tuple

from .patches import collect_patches
from .system.core import Config


def load_task_with_profile(
    task_name: str,
    profile: Optional[dict],
    conn=None,
    cfg: Optional[Config] = None,
) -> Tuple[dict, Dict[str, List[str]], list]:
    """按方案加载任务配置，返回 (合并配置, provenance, 写入事件日志)。

    :param task_name: 完整配置名，如 "war3.jiubing2.tasks.endless.endless"
    :param profile: 方案行（含 id/name/task/account/hero）；None 表示无方案纯继承链
    :param conn: 用户配置库连接；提供时收集补丁应用并写回校验结果，
        None 则不应用任何补丁
    :param cfg: Config 实例（默认取全局单例）
    """
    if cfg is None:
        from .system.core import config as cfg  # 全局单例

    profile_id = profile["id"] if profile else None
    account = profile.get("account", "") if profile else ""
    hero = profile.get("hero", "") if profile else ""
    # 任务标识取末两段（组.任务，如 endless.endless），与 overrides 的 task scope 编码一致
    task_key = ".".join(task_name.split(".")[-2:])

    patches = []
    if conn is not None:
        patches = collect_patches(
            conn,
            task=task_key,
            account=account or None,
            profile_id=profile_id,
        )

    return cfg._load_merged(
        task_name,
        hero=hero,
        patches=patches,
        account=account or None,
        conn=conn,
    )


def task_key_of(task_name: str) -> str:
    """完整配置名 → 任务标识（组.任务），与 task scope 编码一致。"""
    return ".".join(task_name.split(".")[-2:])


# ------------------------------ 任务入口集成（--profile） ------------------------------

import sys


def split_entry_args(argv: list) -> Tuple[Optional[str], list]:
    """解析任务入口命令行参数，分离 --profile 与位置参数。

    用法：
    （--profile 与变体位置参数互斥——方案已内含全部用户层配置）。

    :return: (profile_ref 或 None, 剩余位置参数列表)
    """
    profile_ref = None
    positional: list = []
    skip = False
    for i, arg in enumerate(argv):
        if skip:
            skip = False
            continue
        if arg == "--profile" and i + 1 < len(argv):
            profile_ref = argv[i + 1]
            skip = True
        elif arg.startswith("--profile="):
            profile_ref = arg.split("=", 1)[1]
        elif arg in ("-h", "--help"):
            positional.append(arg)  # 留给调用方打印用法
        else:
            positional.append(arg)
    return profile_ref, positional


def find_profile(conn, ref: str) -> Optional[dict]:
    """按 id（纯数字）或名称查找方案。名称多个匹配时取 id 最小者。"""
    from .store.repo import get_profile, list_profiles

    if str(ref).isdigit():
        return get_profile(conn, int(ref))
    matches = [p for p in list_profiles(conn) if p["name"] == ref]
    return matches[0] if matches else None


def activate_profile(cfg, conn, profile: dict) -> None:
    """把方案上下文安装到 Config——任务进程启动时调用一次。

    安装后所有 load_task 自动合并该方案的四级作用域补丁快照、
    英雄替换与 target_player 注入（快照固化，运行期间不回读库）。
    """
    # 账号浮窗坐标随快照固化（运行期间不回读库）
    float_x = None
    float_y = None
    if profile.get("account"):
        from .store import get_account

        acc = get_account(conn, profile["account"])
        if acc is not None:
            float_x = acc.get("float_x")
            float_y = acc.get("float_y")
    cfg.set_user_context(
        conn=conn,
        task=profile.get("task"),
        account=profile.get("account"),
        profile_id=profile.get("id"),
        hero=profile.get("hero", ""),
        account_float_y=float_y,
        account_float_x=float_x,
    )


def entry_profile_setup(cfg, argv: list, task_key: str, conn=None) -> Tuple[Optional[dict], list]:
    """任务入口一站式 --profile 处理：解析参数 → 查库 → 安装上下文。

    :param cfg: Config 实例
    :param argv: sys.argv[1:]
    :param task_key: 任务标识（组.任务），用于错误提示
    :param conn: 可选注入库连接（测试用）；缺省自行打开默认库
    :return: (方案行 或 None, 剩余位置参数)
    :raises SystemExit: --profile 指定但方案不存在/库不可用时退出并提示
    """
    profile_ref, positional = split_entry_args(argv)
    if profile_ref is None:
        return None, positional
    from .store import connect

    own_conn = conn is None
    if own_conn:
        conn = connect(migrate_paths=False)  # 任务进程只读快照：补丁路径迁移由配置器执行
    try:
        profile = find_profile(conn, profile_ref)
        if profile is None:
            print(f"错误：方案「{profile_ref}」不存在于用户配置库——请先在配置器中创建方案", file=sys.stderr)
            raise SystemExit(2)
        if profile.get("task") != task_key:
            print(
                f"警告：方案「{profile['name']}」绑定任务为 {profile.get('task')}，"
                f"与当前入口任务 {task_key} 不一致——仍按当前入口任务加载",
                file=sys.stderr,
            )
        activate_profile(cfg, conn, profile)  # 快照固化进上下文后即可断开（只读语义）
    finally:
        if own_conn:
            conn.close()
    return profile, positional
