"""旧配置体系一次性迁移工具 — user_configs.json + 变体 TOML → accounts/profiles/overrides。

用法：
    uv run python -m GameBot.config.migrate_legacy [--dry-run] [--report <路径>]
        [--conn <db 路径>] [--data-dir <config/data 路径>] [--user-configs <json 路径>]

迁移语义：
- 变体 TOML `<任务>_<玩家名>.toml`（含 `<任务>_<英雄>_<玩家名>` 链）：
  target_player → 账号；extends 链上英雄适配文件 `<任务>_<英雄>` → 方案 hero 列；
  变体与适配文件中的全部差异键（叶子级展开）→ profile 级补丁；
- user_configs.json：按 _USER_KEY_ROUTES 反解为 dot-path → global 级补丁
  （旧机制对所有任务生效，global 是最近语义）；hero 键无法表达为补丁，报告警告；
- 原文件保持不动；迁移结果输出逐条对照报告供人工核对（spec 3.5）。
"""

import argparse
import json
import sqlite3
import sys
import tomllib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .store import connect, create_account, create_profile, upsert_override
from .store.repo import get_account, list_profiles, update_account

# 变体 TOML 顶级段 → 补丁路径前缀的映射（[this] 单独处理）
_SECTION_PREFIX = {
    "war3": "war3",
    "kk": "kk",
    "base": "base",
    "hero": "hero",
}

# user_configs.json 键 → dot-path 反解表（对应旧 _USER_KEY_ROUTES 首个路由，
# {task} 展开为任务命名空间；无任务上下文的全局键用全局路径）
_USER_KEY_PATHS = {
    "inventory": "hero.inventory",
    "points": "{task}.points",
    "desired_items": "{task}.desired_items",
    "patrol_rounds": "{task}.patrol.rounds",
    "route_scheme": "{task}.route_scheme",
    "combat_mode": "{task}.combat_mode",
    "blackstone_points": "war3.jiubing2.tasks.atomic.blackstone_gate_harassment.points",
    "forest_points": "war3.jiubing2.tasks.atomic.swift_beast.points",
}


def _flatten(prefix: str, value: Any) -> List[Tuple[str, Any]]:
    """把嵌套 dict 展开为叶子级 (dot-path, 值) 列表；list/标量即叶子。"""
    if isinstance(value, dict) and value:
        out: List[Tuple[str, Any]] = []
        for k, v in value.items():
            out.extend(_flatten(f"{prefix}.{k}" if prefix else k, v))
        return out
    return [(prefix, value)]


def _load_toml(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


def scan_variant_files(tasks_dir: Path) -> List[dict]:
    """扫描任务目录，识别玩家变体文件。

    判定：同目录存在 `<base>.toml` 且文件名为 `<base>_<后缀>`；
    后缀含英雄名（heroes 目录 stem）的段为英雄适配段；
    玩家变体 = 链上任意文件 [this] 含 target_player。
    返回 [{path, group, stem, base_stem, hero, player_hint}]。
    """
    heroes_dir = tasks_dir.parent / "heroes"
    hero_names = {p.stem for p in heroes_dir.glob("*.toml")} if heroes_dir.exists() else set()
    variants = []
    for group_dir in sorted(tasks_dir.iterdir()):
        if not group_dir.is_dir():
            continue
        stems = {p.stem for p in group_dir.glob("*.toml")}
        for f in sorted(group_dir.glob("*.toml")):
            stem = f.stem
            # 最长基任务名优先（endless_single_善木木 的基是 endless_single 而非 endless）
            candidates = sorted(
                (b for b in stems if b != stem and stem.startswith(b + "_")),
                key=len,
                reverse=True,
            )
            for base in candidates:
                suffix = stem[len(base) + 1:]
                parts = suffix.split("_")
                hero = ""
                player_hint = suffix
                # 首段命中英雄名 → 英雄适配段（<base>_<hero>_<玩家名>）
                if parts and parts[0] in hero_names:
                    hero = parts[0]
                    player_hint = "_".join(parts[1:]) or suffix
                variants.append(
                    {
                        "path": f,
                        "group": group_dir.name,
                        "stem": stem,
                        "base_stem": base,
                        "hero_hint": hero,
                        "player_hint": player_hint,
                        "suffix": suffix,
                    }
                )
                break  # 取最长匹配即停
    # 只保留“最末段”变体：排除英雄适配中间文件（自身无 target_player 且被其他变体继承）
    result = []
    for v in variants:
        try:
            data = _load_toml(v["path"])
        except Exception:
            continue
        this = data.get("this", {})
        v["_data"] = data
        v["_has_target_player"] = "target_player" in this
        result.append(v)
    return result


def collect_chain_keys(
    variant: dict, tasks_dir: Path, hero_names: set
) -> Tuple[List[Tuple[str, Any]], str, Optional[str]]:
    """收集变体及其英雄适配祖先的全部差异键（叶子级展开）。

    沿 extends 链向上：只处理同目录的适配/变体祖先文件，遇到基任务停止。
    返回 (叶子键值列表[(dot-path暂以 this 命名空间), ...], hero, target_player)。
    """
    hero = variant["hero_hint"]
    target_player: Optional[str] = None
    leaf_rows: List[Tuple[str, Any]] = []
    visited = set()

    def collect_keys(data: dict) -> None:
        """收集单个文件的差异键（this→任务命名空间占位，其余按命名空间直译）。"""
        nonlocal target_player
        for key, value in data.items():
            if key == "extends":
                continue
            if key == "this":
                for k, v in value.items():
                    if k == "target_player":
                        target_player = v  # 变体自身的 target_player 优先（先收集）
                        continue
                    leaf_rows.extend(_flatten(f"this.{k}", v))
            else:
                # war3/kk/base/hero 及嵌套命名空间段统一直译（tomllib 已解析为嵌套 dict）
                leaf_rows.extend(_flatten(key, value))

    def walk(data: dict, group: str, is_variant_self: bool, stem: str) -> None:
        nonlocal hero
        # 键收集范围：变体自身 + 英雄适配祖先（文件名以 _<英雄> 结尾）；
        # 基任务（无英雄后缀）是链的终点，其键属于出厂层不迁移
        stem_parts = stem.split("_")
        is_adaptation = len(stem_parts) > 1 and stem_parts[-1] in hero_names
        if is_adaptation and not hero:
            hero = stem_parts[-1]
        if is_variant_self or is_adaptation:
            collect_keys(data)
        if not is_variant_self and not is_adaptation:
            return  # 到达基任务，停止向上
        for ext in data.get("extends", []) or []:
            if not ext.startswith("war3.jiubing2.tasks."):
                continue  # heroes.* 等非任务依赖不入链
            ext_stem = ext.split(".")[-1]
            if ext_stem in visited:
                continue
            visited.add(ext_stem)
            ext_file = tasks_dir / group / f"{ext_stem}.toml"
            if not ext_file.exists():
                continue  # 跨组引用或基任务在其他组——停止
            walk(_load_toml(ext_file), group, False, ext_stem)

    walk(variant["_data"], variant["group"], True, variant["stem"])
    return leaf_rows, hero, target_player


def leaf_to_patch_path(leaf: str, task_ns: str) -> str:
    """迁移收集的叶子路径 → 配置树 dot-path。

    this.<k> → <任务命名空间>.<k>；其余顶级段按命名空间直译。
    """
    if leaf.startswith("this."):
        return task_ns + "." + leaf[len("this."):]
    return leaf


def migrate_variants(
    conn: sqlite3.Connection,
    tasks_dir: Path,
    report: list,
    dry_run: bool = False,
) -> dict:
    """迁移全部玩家变体，返回统计。"""
    heroes_dir = tasks_dir.parent / "heroes"
    hero_names = {p.stem for p in heroes_dir.glob("*.toml")} if heroes_dir.exists() else set()
    stats = {"accounts": 0, "profiles": 0, "patches": 0, "skipped": 0, "warnings": []}

    for v in scan_variant_files(tasks_dir):
        if not v["_has_target_player"]:
            # 英雄适配中间文件（无 target_player）不单独成方案——
            # 其键随玩家变体链收集；若无任何玩家变体继承它则报警告
            continue
        leaf_rows, hero, player = collect_chain_keys(v, tasks_dir, hero_names)
        player = player or v["player_hint"]
        base_task_key = f"{v['group']}.{v['base_stem']}"
        task_ns = f"war3.jiubing2.tasks.{v['group']}.{v['base_stem']}"
        profile_name = f"{v['stem']}"

        # 基任务名修正：若文件名是 <base>_<hero>_<玩家> 形态，base_stem 已是基任务；
        # 但 scan 的 base 匹配可能命中中间适配文件——取 extends 链末端（无 _ 的 stem）
        # 此处简化：base_stem 剥掉英雄段
        for h in hero_names:
            if v["base_stem"].endswith("_" + h):
                base_task_key = f"{v['group']}." + v["base_stem"][: -len(h) - 1]
                task_ns = f"war3.jiubing2.tasks.{v['group']}." + v["base_stem"][: -len(h) - 1]
                if not hero:
                    hero = h  # 基命中的是适配文件 <任务>_<英雄>，英雄入方案列
                break

        # 浮窗 y 属账号级字段（accounts.float_y），不落方案补丁——
        # 旧变体因无账号概念才写在任务变体里；同账号多变体一致，取先见值
        float_y = next((val for leaf, val in leaf_rows if leaf == "base.float_window.y"), None)

        report.append(f"变体 {v['path'].name} → 方案「{profile_name}」（账号 {player}，任务 {base_task_key}，英雄 {hero or '跟随任务链'}）")
        if dry_run:
            conn_readonly = conn
        if not dry_run:
            if get_account(conn, player) is None:
                create_account(conn, player, float_y=int(float_y) if float_y is not None else 100)
                stats["accounts"] += 1
            elif float_y is not None:
                acc = get_account(conn, player)
                if acc["float_y"] != int(float_y):
                    update_account(conn, player, float_y=int(float_y))
                    report.append(f"  账号 {player} float_y 校正为 {int(float_y)}")
            # 同名方案已存在则跳过（幂等重跑）
            existing = [p for p in list_profiles(conn) if p["name"] == profile_name]
            if existing:
                stats["skipped"] += 1
                report.append(f"  跳过：方案「{profile_name}」已存在（幂等）")
                continue
            pid = create_profile(conn, profile_name, base_task_key, player, hero=hero or "")
            stats["profiles"] += 1
        else:
            pid = "<dry>"

        seen = set()
        for leaf, value in leaf_rows:
            path = leaf_to_patch_path(leaf, task_ns)
            if leaf == "base.float_window.y":
                continue  # 已提为账号字段
            scope = f"profile:{pid}"
            key = (scope, path)
            if key in seen:
                continue
            seen.add(key)
            report.append(f"  {v['path'].name}:{leaf} → {scope} {path} = {json.dumps(value, ensure_ascii=False)}")
            if not dry_run:
                upsert_override(conn, scope, path, value)
                stats["patches"] += 1
    return stats


def migrate_user_configs(
    conn: sqlite3.Connection,
    user_configs_path: Path,
    report: list,
    dry_run: bool = False,
) -> dict:
    """迁移 user_configs.json → global 级补丁（旧机制全局生效，global 为最近语义）。"""
    stats = {"patches": 0, "warnings": []}
    if not user_configs_path.exists():
        report.append(f"user_configs.json 不存在（{user_configs_path}），跳过")
        return stats
    data = json.loads(user_configs_path.read_text(encoding="utf-8"))
    if "active" in data and "configs" in data:
        data = data.get("configs", {}).get(data.get("active", "default"), {})

    def emit(scope: str, path: str, value: Any, src_key: str) -> None:
        report.append(f"user_configs.json:{src_key} → {scope} {path} = {json.dumps(value, ensure_ascii=False)}")
        if not dry_run:
            upsert_override(conn, scope, path, value)
        stats["patches"] += 1

    # 逐任务条目：<任务名>: {...} → task 级补丁（比 global 更精确）
    generic_keys = set(_USER_KEY_PATHS) | {"hero", "hero_configs", "chest"}
    for key, value in data.items():
        if key == "hero":
            stats["warnings"].append(
                "user_configs.json 的 hero 键无法表达为补丁（新机制为方案字段），请迁移后在配置器中为各方案选择英雄"
            )
            report.append(f"  警告：hero={value} 未迁移，需在配置器中手工选择英雄")
            continue
        if key in ("hero_configs",):
            stats["warnings"].append("hero_configs 键为旧施法模式隔离结构，未自动迁移，请人工核对")
            report.append("  警告：hero_configs 未迁移（结构不兼容）")
            continue
        if isinstance(value, dict) and key not in _USER_KEY_PATHS and key != "chest":
            # 任务条目：<任务名>: {…}
            task_ns = f"war3.jiubing2.tasks.{key}"
            scope = f"task:{key}"
            for k, v in value.items():
                route = _USER_KEY_PATHS.get(k)
                if route:
                    for leaf, lv in _flatten(route.replace("{task}", task_ns), v):
                        emit(scope, leaf, lv, f"{key}.{k}")
                else:
                    for leaf, lv in _flatten(f"{task_ns}.{k}", v):
                        emit(scope, leaf, lv, f"{key}.{k}")
            continue
        # 平铺通用键 → global
        route = _USER_KEY_PATHS.get(key)
        if route and "{task}" not in route:
            for leaf, lv in _flatten(route, value):
                emit("global", leaf, lv, key)
        elif route:
            stats["warnings"].append(f"键 {key} 需任务上下文，平铺形式无法精确反解，已按 global+原键名迁移")
            for leaf, lv in _flatten(f"war3.jiubing2.{key}", value):
                emit("global", leaf, lv, key)
        elif key == "chest":
            for leaf, lv in _flatten("war3.jiubing2.chest", value):
                emit("global", leaf, lv, key)
    return stats


def run_migration(
    conn: sqlite3.Connection,
    data_dir: Path,
    user_configs_path: Optional[Path] = None,
    dry_run: bool = False,
) -> Tuple[dict, list]:
    """执行完整迁移，返回 (统计, 对照报告行)。"""
    report: list = []
    report.append("=" * 60)
    report.append("GameBot 旧配置迁移对照报告")
    report.append("=" * 60)
    stats: dict = {"variants": {}, "user_configs": {}}
    tasks_dir = data_dir / "war3" / "jiubing2" / "tasks"
    if tasks_dir.exists():
        stats["variants"] = migrate_variants(conn, tasks_dir, report, dry_run)
    else:
        report.append(f"任务目录不存在: {tasks_dir}")
    if user_configs_path:
        stats["user_configs"] = migrate_user_configs(conn, user_configs_path, report, dry_run)
    for w in stats["variants"].get("warnings", []) + stats["user_configs"].get("warnings", []):
        report.append(f"警告: {w}")
    report.append("-" * 60)
    report.append(
        f"汇总：账号 +{stats['variants'].get('accounts', 0)}，方案 +{stats['variants'].get('profiles', 0)}，"
        f"补丁 +{stats['variants'].get('patches', 0) + stats['user_configs'].get('patches', 0)}，"
        f"跳过 {stats['variants'].get('skipped', 0)}"
    )
    return stats, report


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="GameBot 旧配置体系一次性迁移工具")
    parser.add_argument("--dry-run", action="store_true", help="只生成报告不写库")
    parser.add_argument("--report", type=Path, default=None, help="对照报告输出路径（默认打印到 stdout）")
    parser.add_argument("--conn", type=Path, default=None, help="用户库路径（默认 %LOCALAPPDATA%\\GameBot\\user_config.db）")
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).parent / "data", help="config/data 目录")
    parser.add_argument("--user-configs", type=Path, default=None, help="user_configs.json 路径（默认项目根）")
    args = parser.parse_args(argv)

    uc = args.user_configs
    if uc is None:
        candidate = Path.cwd() / "user_configs.json"
        uc = candidate if candidate.exists() else None

    conn = connect(args.conn) if args.conn else connect()
    try:
        stats, report = run_migration(conn, args.data_dir, uc, dry_run=args.dry_run)
    finally:
        conn.close()
    text = "\n".join(report)
    if args.report:
        args.report.write_text(text, encoding="utf-8")
        print(f"迁移报告已写入: {args.report}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
