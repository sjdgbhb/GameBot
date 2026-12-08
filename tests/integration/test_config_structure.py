"""真实配置文件结构验证集成测试。

验证 src/GameBot/config/data/ 下的所有 YAML 配置文件：
- YAML 语法合法（可被 YAML 解析器解析）
- 任务 YAML 的 _find_task_section() 能正确提取 name 字段
- extends 声明的继承路径都有对应文件存在
- 英雄 YAML 的 inventory 格式合法
- base.yaml 含 items 定义和 command 段
"""

from pathlib import Path

import pytest

from GameBot.config.system.yaml_io import load_yaml

pytestmark = [pytest.mark.integration]

# 项目根目录
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_CONFIG_DIR = _PROJECT_ROOT / "src" / "GameBot" / "config" / "data"
_JIUBING2_DIR = _CONFIG_DIR / "war3" / "jiubing2"
_TASKS_DIR = _JIUBING2_DIR / "tasks"
_HEROES_DIR = _JIUBING2_DIR / "heroes"
_SCENES_DIR = _JIUBING2_DIR / "scenes"


# ── 辅助函数（复制自 services.py，避免导入 web 模块触发 FastAPI 依赖） ──


def _find_task_section(data: dict) -> dict:
    """在 YAML 的 [this] 段中找到任务节点。"""
    return data.get("this", {}) if isinstance(data.get("this"), dict) else {}


def _resolve_dependency_path(dep: str) -> Path | None:
    """将依赖名（如 war3.jiubing2.heroes.mk）解析为配置文件路径。

    支持三种形式：
    - war3.jiubing2.heroes.mk → war3/jiubing2/heroes/mk.yaml
    - war3.jiubing2 → war3/jiubing2/jiubing2.yaml 或 war3/jiubing2/base.yaml
    - base → base.yaml
    """
    parts = dep.split(".")
    # 尝试 parts/path/to/file.yaml
    candidate = _CONFIG_DIR.joinpath(*parts).with_suffix(".yaml")
    if candidate.exists():
        return candidate
    # 尝试目录下的 base.yaml（如 war3.jiubing2 → war3/jiubing2/base.yaml）
    candidate = _CONFIG_DIR.joinpath(*parts, "base").with_suffix(".yaml")
    if candidate.exists():
        return candidate
    # 尝试目录下的 index.yaml
    candidate = _CONFIG_DIR.joinpath(*parts, "index").with_suffix(".yaml")
    if candidate.exists():
        return candidate
    # 尝试目录本身存在（无 YAML 但有子目录，如 war3 → war3/ 目录）
    candidate_dir = _CONFIG_DIR.joinpath(*parts)
    if candidate_dir.is_dir():
        return candidate_dir
    return None


# ── YAML 合法性 ──


class TestYamlValidity:
    """所有 YAML 配置文件应能被 YAML 解析器正确解析。"""

    @staticmethod
    def _all_yaml_files() -> list:
        """收集 config/data/ 下所有 .yaml 文件。"""
        return sorted(_CONFIG_DIR.rglob("*.yaml"))

    def test_all_yaml_files_parseable(self):
        """所有 YAML 文件应能被 YAML 解析器解析，无语法错误。"""
        files = self._all_yaml_files()
        assert len(files) > 0, "config/data/ 下应存在 YAML 配置文件"
        errors = []
        for yaml_path in files:
            try:
                load_yaml(yaml_path)
            except Exception as e:
                errors.append(f"{yaml_path.relative_to(_CONFIG_DIR)}: {e}")
        assert not errors, "以下 YAML 文件解析失败:\n" + "\n".join(errors)

    def test_base_yaml_exists(self):
        """jiubing2/jiubing2.yaml 应存在且可解析。"""
        base_path = _JIUBING2_DIR / "jiubing2.yaml"
        assert base_path.exists(), "war3/jiubing2/jiubing2.yaml 应存在"
        data = load_yaml(base_path)
        assert isinstance(data, dict)

    def test_root_base_yaml_exists(self):
        """根 base.yaml 应存在且含 [dm] 段。"""
        root_base = _CONFIG_DIR / "base.yaml"
        assert root_base.exists(), "config/data/base.yaml 应存在"
        data = load_yaml(root_base)
        assert "dm" in data.get("this", {}), "base.yaml 应含 [this.dm] 段"


# ── 任务 YAML 结构验证 ──


class TestTaskYamlStructure:
    """所有任务 YAML 应含 name 字段且 extends 路径存在。"""

    @staticmethod
    def _all_task_yamls() -> list:
        """收集 tasks/ 下所有 .yaml 文件。"""
        return sorted(_TASKS_DIR.rglob("*.yaml"))

    def test_all_task_yamls_have_name(self):
        """每个任务 YAML 的 _find_task_section 应返回含 name 的字典。

        变体配置（无顶层 name，文件名即配置名）的 [this] 只写差异字段，不要求 name。
        """
        files = self._all_task_yamls()
        assert len(files) >= 10, f"tasks/ 下应至少有 10 个 YAML 文件，实际 {len(files)}"
        missing = []
        for yaml_path in files:
            data = load_yaml(yaml_path)
            section = _find_task_section(data)
            if isinstance(section, dict) and "name" in section:
                continue
            # 变体配置（<基础任务>_<后缀>.yaml，extends 同目录基础任务）：[this] 只写差异字段，不要求 name
            stem_base = yaml_path.stem.rsplit("_", 1)[0]
            if (yaml_path.parent / f"{stem_base}.yaml").exists():
                continue
            rel = yaml_path.relative_to(_TASKS_DIR)
            missing.append(str(rel))
        assert not missing, f"以下任务 YAML 缺少 name 字段: {missing}"

    def test_all_task_yamls_have_extends(self):
        """每个任务 YAML 应声明 extends。"""
        files = self._all_task_yamls()
        missing = []
        for yaml_path in files:
            data = load_yaml(yaml_path)
            deps = data.get("extends")
            if not isinstance(deps, list) or len(deps) == 0:
                rel = yaml_path.relative_to(_TASKS_DIR)
                missing.append(str(rel))
        assert not missing, f"以下任务 YAML 缺少 extends: {missing}"

    def test_task_extends_resolve_to_files(self):
        """每个任务声明的 extends 路径都应存在对应文件。"""
        files = self._all_task_yamls()
        missing = []
        for yaml_path in files:
            data = load_yaml(yaml_path)
            deps = data.get("extends", [])
            for dep in deps:
                if not isinstance(dep, str):
                    continue
                resolved = _resolve_dependency_path(dep)
                if resolved is None:
                    rel = yaml_path.relative_to(_TASKS_DIR)
                    missing.append(f"{rel} -> {dep} (未找到对应文件)")
        assert not missing, "以下依赖路径未找到对应文件:\n" + "\n".join(missing)

    def test_no_top_level_name(self):
        """任何配置 YAML 不应声明顶层 name（配置名由文件路径自动推导，顶层 name 已废弃）。"""
        bad = []
        for yaml_path in sorted(_CONFIG_DIR.rglob("*.yaml")):
            data = load_yaml(yaml_path)
            if "name" in data:
                bad.append(str(yaml_path.relative_to(_CONFIG_DIR)))
        assert not bad, f"以下 YAML 声明了已废弃的顶层 name: {bad}"


# ── 英雄 YAML 结构验证 ──


class TestHeroYamlStructure:
    """所有英雄 YAML 应含 [hero] 段且 inventory 格式合法。"""

    @staticmethod
    def _all_hero_yamls() -> list:
        return sorted(_HEROES_DIR.glob("*.yaml"))

    def test_all_hero_yamls_have_hero_section(self):
        """每个英雄 YAML 应含 [hero] 段。"""
        files = self._all_hero_yamls()
        assert len(files) >= 10, f"heroes/ 下应至少有 10 个英雄，实际 {len(files)}"
        missing = []
        for yaml_path in files:
            data = load_yaml(yaml_path)
            if "hero" not in data or not isinstance(data["hero"], dict):
                missing.append(yaml_path.name)
        assert not missing, f"以下英雄 YAML 缺少 [hero] 段: {missing}"

    def test_all_heroes_have_name(self):
        """每个英雄应含 name 字段。"""
        files = self._all_hero_yamls()
        missing = []
        for yaml_path in files:
            data = load_yaml(yaml_path)
            hero = data.get("hero", {})
            if not hero.get("name"):
                missing.append(yaml_path.name)
        assert not missing, f"以下英雄 YAML 缺少 hero.name: {missing}"

    def test_all_heroes_have_floor_key(self):
        """每个英雄应含 floor_key 字段。"""
        files = self._all_hero_yamls()
        missing = []
        for yaml_path in files:
            data = load_yaml(yaml_path)
            hero = data.get("hero", {})
            if not hero.get("floor_key"):
                missing.append(yaml_path.name)
        assert not missing, f"以下英雄 YAML 缺少 hero.floor_key: {missing}"

    def test_hero_inventory_format_valid(self):
        """英雄 inventory 中每项应含 slot 和 item_id / item（配置层会解析 item 为 item_id）。"""
        files = self._all_hero_yamls()
        invalid = []
        for yaml_path in files:
            data = load_yaml(yaml_path)
            inventory = data.get("hero", {}).get("inventory", [])
            if not inventory:
                continue
            for item in inventory:
                if not isinstance(item, dict):
                    invalid.append(f"{yaml_path.name}: inventory 项非 dict")
                elif "slot" not in item or ("item_id" not in item and "item" not in item):
                    invalid.append(f"{yaml_path.name}: inventory 项缺少 slot 或 item_id/item")
        assert not invalid, "以下英雄 inventory 格式不合法:\n" + "\n".join(invalid)

    def test_hero_extends_include_jiubing2(self):
        """每个英雄应声明 extends 含 war3.jiubing2。"""
        files = self._all_hero_yamls()
        missing = []
        for yaml_path in files:
            data = load_yaml(yaml_path)
            deps = data.get("extends", [])
            if "war3.jiubing2" not in deps:
                missing.append(yaml_path.name)
        assert not missing, f"以下英雄缺少 war3.jiubing2 extends: {missing}"


# ── jiubing2.yaml 结构验证 ──


class TestBaseYamlStructure:
    """jiubing2/jiubing2.yaml 应含必需的配置段。"""

    def test_base_has_command_section(self):
        """jiubing2.yaml 应含 [this.command] 段。"""
        data = load_yaml(_JIUBING2_DIR / "jiubing2.yaml")
        this = data.get("this", {})
        assert "command" in this, "jiubing2.yaml 应含 [this.command] 段"
        cmd = this["command"]
        assert isinstance(cmd, dict)
        assert "clear_nearby" in cmd, "command 应含 clear_nearby"

    def test_base_has_items_section(self):
        """jiubing2.yaml 应含 items 物品定义表（[this] 下）。"""
        data = load_yaml(_JIUBING2_DIR / "jiubing2.yaml")
        this = data.get("this", {})
        assert "items" in this, "jiubing2.yaml 的 [this] 应含 items 段"
        items = this["items"]
        assert isinstance(items, list) and len(items) > 0, "items 应为非空列表"
        for item in items:
            assert "id" in item and "name" in item, f"物品定义缺少 id/name: {item}"

    def test_base_has_game_section(self):
        """jiubing2.yaml 应含 [this.game] 段。"""
        data = load_yaml(_JIUBING2_DIR / "jiubing2.yaml")
        this = data.get("this", {})
        assert "game" in this, "jiubing2.yaml 应含 [this.game] 段"
        game = this["game"]
        assert isinstance(game, dict)
        assert "load_war3_time" in game, "game 应含 load_war3_time"


# ── 场景 YAML 结构验证 ──


class TestSceneYamlStructure:
    """场景 YAML 应可解析且含基本结构。"""

    def test_all_scene_yamls_parseable(self):
        """所有场景 YAML 应可解析。"""
        files = sorted(_SCENES_DIR.glob("*.yaml"))
        assert len(files) >= 3, f"scenes/ 下应至少有 3 个场景，实际 {len(files)}"
        for yaml_path in files:
            data = load_yaml(yaml_path)
            assert isinstance(data, dict), f"{yaml_path.name} 解析结果应为 dict"


# ── 无尽任务优化配置加载验证 ──


class TestEndlessOptimizationConfig:
    """无尽任务优化新增配置段加载验证。"""

    # I-01: kk.create_room 配置可加载
    def test_kk_create_room_config_loads(self):
        """kk/kk.yaml 中 [kk.create_room] 配置段应可加载且含必需字段。"""
        kk_path = _CONFIG_DIR / "kk" / "kk.yaml"
        assert kk_path.exists(), "kk/kk.yaml 应存在"
        data = load_yaml(kk_path)
        kk = data.get("this", {})
        create_room = kk.get("create_room", {})
        assert "dialog_window_size" in create_room, "kk.create_room 应含 dialog_window_size"
        assert "password_input_coords" in create_room, "kk.create_room 应含 password_input_coords"
        assert "confirm_create_coords" in create_room, "kk.create_room 应含 confirm_create_coords"
        assert "password" in create_room, "kk.create_room 应含 password"

    # I-04: kk.main 配置可加载
    def test_kk_main_config_loads(self):
        """kk/kk.yaml 中 [kk.main] 配置段应可加载。"""
        kk_path = _CONFIG_DIR / "kk" / "kk.yaml"
        data = load_yaml(kk_path)
        kk = data.get("this", {})
        main = kk.get("main", {})
        assert "window_size" in main, "kk.main 应含 window_size"
        assert "search_input_coords" in main, "kk.main 应含 search_input_coords"
        assert "map_result_ocr_area_coords" in main, "kk.main 应含 map_result_ocr_area_coords"
        assert "profile_icon_coords" in main, "kk.main 应含 profile_icon_coords"
        assert "username_area_coords" in main, "kk.main 应含 username_area_coords"

    # I-01b: kk.room 配置可加载
    def test_kk_room_config_loads(self):
        """kk/kk.yaml 中 [kk.room] 配置段应可加载（房间不再 OCR 玩家名）。"""
        kk_path = _CONFIG_DIR / "kk" / "kk.yaml"
        data = load_yaml(kk_path)
        kk = data.get("this", {})
        room = kk.get("room", {})
        assert "window_size" in room, "kk.room 应含 window_size"
        assert "room_id_ocr_area_coords" in room, "kk.room 应含 room_id_ocr_area_coords"

    # I-02: war3.multi_instance 配置可加载（聊天 token 自举参数；loading_page 已随
    # 注册表+PPID 认领协议移除，加载页只读认领约束不复存在）
    def test_war3_multi_instance_config_loads(self):
        """war3.yaml 中 [war3.multi_instance] 配置段应可加载。"""
        war3_path = _CONFIG_DIR / "war3" / "war3.yaml"
        assert war3_path.exists(), "war3/war3.yaml 应存在"
        data = load_yaml(war3_path)
        war3 = data.get("this", {})
        multi = war3.get("multi_instance", {})
        assert "chat_area_coords" in multi, "war3.multi_instance 应含 chat_area_coords（token 自举用）"
        assert "loading_page" not in multi, "war3.multi_instance.loading_page 已移除"

    # I-02b: base.claim_registry 配置可加载
    def test_base_claim_registry_config_loads(self):
        """base.yaml 中 [this.claim_registry] 配置段应可加载。"""
        base_path = _CONFIG_DIR / "base.yaml"
        data = load_yaml(base_path)
        cr = data.get("this", {}).get("claim_registry", {})
        assert "lock_timeout_ms" in cr, "base.claim_registry 应含 lock_timeout_ms"


# ── 任务配置闭包完整性（load_task 真实加载） ──


class TestTaskConfigClosure:
    """经 load_task 加载的任务配置闭包完整性验证。

    防止「YAML 语法/文件都存在，但合并后缺运行时依赖节点」类问题
    （如 ForestReputationTask 需要 scenes.menethil.teleport.forest_waygate，
    依赖未声明时运行到转场才抛 KeyError）。
    """

    # 已知运行时依赖的必备节点（合并后的点分路径）
    _REQUIRED_NODES = {
        "war3.jiubing2.tasks.reputation.daily_reputation": [
            "war3.jiubing2.scenes.blackstone_city.anchors.guard_captain",
            "war3.jiubing2.scenes.forest_city.anchors.diana",
            "war3.jiubing2.scenes.menethil.edges.teleport.forest_waygate",
        ],
        "war3.jiubing2.tasks.festival.ingame_special": [
            "war3.jiubing2.scenes.menethil.edges.teleport.forest_waygate",
            "war3.jiubing2.tasks.reputation.daily_reputation",
            "war3.jiubing2.tasks.others.fishing",
        ],
    }

    @staticmethod
    def _task_name(yaml_path: Path) -> str:
        """YAML 路径 → 配置名（tasks/atomic/foo.yaml → war3.jiubing2.tasks.atomic.foo）。"""
        rel = yaml_path.relative_to(_JIUBING2_DIR).with_suffix("")
        return "war3.jiubing2." + ".".join(rel.parts)

    @staticmethod
    def _dig(cfg: dict, dotted: str):
        """按点分路径取值，缺失返回 None。"""
        node = cfg
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return None
            node = node[part]
        return node

    def test_all_tasks_load_without_error(self):
        """每个任务 YAML 应能通过 load_task 完整加载，且合并后含任务节点和 name。"""
        from GameBot.config import config, get_task_view

        errors = []
        for yaml_path in sorted(_TASKS_DIR.rglob("*.yaml")):
            name = self._task_name(yaml_path)
            try:
                cfg = config.load_task(name)
            except Exception as e:
                errors.append(f"{name}: {e}")
                continue
            # 沿 extends 链合并任务视图：独立任务取自身节点，玩家变体与英雄适配
            # 中间层从基任务继承 name；extends 链断裂或独立任务缺 name 仍报错
            view = get_task_view(cfg, name)
            if not isinstance(view, dict) or not view.get("name"):
                errors.append(f"{name}: 合并后缺少任务节点或 name")
        assert not errors, "以下任务加载失败或缺少任务节点:\n" + "\n".join(errors)

    def test_hero_inventory_slots_injected(self):
        """含英雄物品栏的任务闭包应派生 hero.inventory_slots，且不依赖完整 KK。"""
        from GameBot.config import config

        missing = []
        for yaml_path in sorted(_TASKS_DIR.rglob("*.yaml")):
            name = self._task_name(yaml_path)
            cfg = config.load_task(name)
            hero = cfg.get("hero", {})
            if hero.get("inventory") and not hero.get("inventory_slots"):
                missing.append(name)
        assert not missing, "以下含英雄物品栏的任务闭包缺少 hero.inventory_slots:\n" + "\n".join(missing)

    def test_full_kk_closure_matrix(self):
        """只有 endless/game_count 闭包含完整 KK 平台配置，其余局内任务不含。"""
        from GameBot.config import config, has_full_kk_platform

        expected_full_kk = {
            "war3.jiubing2.tasks.endless.endless",
            "war3.jiubing2.tasks.others.game_count",
        }
        errors = []
        for yaml_path in sorted(_TASKS_DIR.rglob("*.yaml")):
            name = self._task_name(yaml_path)
            cfg = config.load_task(name)
            actual = has_full_kk_platform(cfg)
            expected = name in expected_full_kk
            if actual != expected:
                direction = "不应含完整KK" if actual else "缺少完整KK"
                errors.append(f"{name}: {direction}")
        assert not errors, "完整 KK 闭包矩阵不一致:\n" + "\n".join(errors)

    def test_required_runtime_nodes(self):
        """关键任务闭包应含运行时必备节点（防 menethil.teleport 缺失类 bug）。"""
        from GameBot.config import config

        errors = []
        for task_name, nodes in self._REQUIRED_NODES.items():
            cfg = config.load_task(task_name)
            for node_path in nodes:
                if self._dig(cfg, node_path) is None:
                    errors.append(f"{task_name} 缺少 {node_path}")
        assert not errors, "以下任务闭包缺少必备节点:\n" + "\n".join(errors)


# ── 任务模块与 KK 平台闭包一致性守卫 ──

_RUNNER_JIUBING2_DIR = _PROJECT_ROOT / "src" / "GameBot" / "runner" / "tasks" / "war3" / "jiubing2"
_TASK_CONFIG_PREFIX = "war3.jiubing2.tasks."


def _runner_module_for_task(task_name: str) -> Path | None:
    """任务配置名 → 一一对应的 runner 模块路径；无对应模块返回 None。"""
    if not task_name.startswith(_TASK_CONFIG_PREFIX):
        return None
    parts = task_name[len(_TASK_CONFIG_PREFIX) :].split(".")
    path = _RUNNER_JIUBING2_DIR.joinpath(*parts).with_suffix(".py")
    return path if path.exists() else None


def _module_imports_kk_business(path: Path) -> bool:
    """静态扫描模块是否导入 KK 平台业务模块（不执行模块代码）。"""
    import ast

    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    kk_module = "GameBot.runner.business.kk"
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module and (node.module == kk_module or node.module.startswith(kk_module + ".")):
                return True
            if node.module == "GameBot.runner.business" and any(alias.name == "kk" for alias in node.names):
                return True
        elif isinstance(node, ast.Import):
            if any(alias.name == kk_module or alias.name.startswith(kk_module + ".") for alias in node.names):
                return True
    return False


def _kk_consistency_errors(rows: list[dict]) -> list[str]:
    """根据闭包/模块扫描结果生成不一致错误消息。"""
    errors = []
    for row in rows:
        closure_full = row["closure_full_kk"]
        module_uses = row["module_uses_kk"]
        if closure_full == module_uses:
            continue
        if closure_full:
            direction = "闭包含完整KK但模块未导入KK业务"
        else:
            direction = "模块导入KK业务但闭包不含完整KK"
        errors.append(f"{row['task']} ({row['module']}): {direction}")
    return errors


class TestTaskModuleKkConsistency:
    """任务模块是否使用 KK 平台业务，必须与配置闭包是否含完整 KK 保持一致。"""

    def test_current_matrix_matches_runner_module_imports(self):
        from GameBot.config import config, has_full_kk_platform

        rows = []
        for yaml_path in sorted(_TASKS_DIR.rglob("*.yaml")):
            task_name = TestTaskConfigClosure._task_name(yaml_path)
            module = _runner_module_for_task(task_name)
            if module is None:
                continue  # 无一一对应模块的配置不参与该守卫
            rows.append(
                {
                    "task": task_name,
                    "module": str(module.relative_to(_PROJECT_ROOT)),
                    "closure_full_kk": has_full_kk_platform(config.load_task(task_name)),
                    "module_uses_kk": _module_imports_kk_business(module),
                }
            )
        assert rows, "应至少扫描到一个任务模块"
        errors = _kk_consistency_errors(rows)
        assert not errors, "任务模块 KK 使用与闭包矩阵不一致:\n" + "\n".join(errors)

    def test_flipped_case_error_message_contains_task_and_direction(self):
        """故意翻转一个用例时，失败消息应含任务名与不一致方向。"""
        row = {
            "task": "war3.jiubing2.tasks.others.fishing",
            "module": "src/GameBot/runner/tasks/war3/jiubing2/others/fishing.py",
            "closure_full_kk": False,
            "module_uses_kk": True,
        }
        errors = _kk_consistency_errors([row])
        assert len(errors) == 1
        assert "war3.jiubing2.tasks.others.fishing" in errors[0]
        assert "模块导入KK业务但闭包不含完整KK" in errors[0]
