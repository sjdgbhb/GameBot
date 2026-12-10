"""规划工具 CLI。

用法：
    uv run python -m GameBot.runner.planning review --position forest_city.diana
"""

import argparse
import sys

from .review import generate_plan_review, render_review


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="python -m GameBot.runner.planning", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    review_parser = sub.add_parser("review", help="离线生成并审阅候选计划（不启动 dm_bridge）")
    review_parser.add_argument("--config", default="war3.jiubing2.tasks.others.fishing_planning", help="任务配置名")
    review_parser.add_argument(
        "--goal", default=None, help="planning.goals 中的目标 key；默认读取 planning.execution.goal"
    )
    review_parser.add_argument("--position", required=True, help="当前位置状态，如 forest_city.diana")
    review_parser.add_argument("--items", default="", help="额外持有物品 key，逗号分隔")
    review_parser.add_argument("--player", default="offline", help="离线审阅玩家命名空间")
    review_parser.add_argument("--instance", default="review", help="离线审阅实例命名空间")
    review_parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()

    if args.cmd == "review":
        extra_items = [item.strip() for item in args.items.split(",") if item.strip()]
        try:
            review = generate_plan_review(
                args.config,
                args.goal,
                args.position,
                extra_items=extra_items,
                player=args.player,
                instance=args.instance,
            )
        except Exception as exc:
            print(f"候选计划审阅失败: {exc}")
            return 1
        print(render_review(review, as_json=args.json))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
