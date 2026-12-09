"""候选计划离线审阅与 dry-run 测试。"""

import json
import subprocess
import sys

import pytest

from GameBot.runner.planning.review import generate_plan_review

pytestmark = [pytest.mark.unit]


def test_real_config_closure_generates_fishing_candidate_plan():
    review = generate_plan_review(
        "war3.jiubing2.tasks.others.fishing",
        "fishing_cast_count",
        "forest_city.diana",
    )
    assert review["ok"]
    assert review["risk"] == "normal"
    ability_steps = [step for step in review["steps"] if step["kind"] == "ability"]
    assert len(ability_steps) == 50
    assert review["steps"][0]["params"]["edge_kind"] == "route"


def test_review_cli_exit_zero_without_game_window_or_dm_bridge():
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "GameBot.runner.planning",
            "review",
            "--position",
            "forest_city.diana",
            "--json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(pytestconfig_root()),
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(proc.stdout)
    assert payload["goal"] == "fishing_cast_count"
    assert payload["steps"]
    assert "dm_bridge" not in proc.stderr


def pytestconfig_root():
    from GameBot.config import config

    return config.project_root
