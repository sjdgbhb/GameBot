import hashlib
import importlib.util
import sys
from pathlib import Path

import py7zr
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_build_all():
    spec = importlib.util.spec_from_file_location("gamebot_build_all_test", PROJECT_ROOT / "exe" / "build_all.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_minimal_config_paths_include_hotkeys_and_scope_full_kk():
    """打包种子含 kk.hotkeys；完整 kk/kk.yaml 只随多局任务闭包出现。"""
    build_all = _load_build_all()
    config_dir = PROJECT_ROOT / "src" / "GameBot" / "config" / "data"

    keep = build_all._minimal_config_paths(config_dir)
    assert Path("kk/hotkeys.yaml") in keep
    assert Path("kk/kk.yaml") in keep  # TASKS 汇总闭包含 endless/game_count

    fishing_closure = build_all._extends_closure_paths(config_dir, ["war3.jiubing2.tasks.others.fishing"])
    endless_closure = build_all._extends_closure_paths(config_dir, ["war3.jiubing2.tasks.endless.endless"])
    assert Path("kk/kk.yaml") not in fishing_closure
    assert Path("kk/kk.yaml") in endless_closure


def test_release_archive_uses_7z_and_filters_non_release_files(tmp_path):
    build_all = _load_build_all()
    exe_dir = tmp_path / "exe"
    pkg_dir = exe_dir / "dist" / build_all.PACKAGE_NAME
    pkg_dir.mkdir(parents=True)

    (pkg_dir / "多局无尽.exe").write_bytes(b"exe")
    (pkg_dir / "多局无尽.yaml").write_text("base = true\n", encoding="utf-8")
    (pkg_dir / "多局无尽_玩家名.yaml").write_text('target_player = "玩家名"\n', encoding="utf-8")
    (pkg_dir / "多局无尽_善木木.yaml").write_text('target_player = "善木木"\n', encoding="utf-8")
    (pkg_dir / "版本更新说明.txt").write_text("版本更新说明\n", encoding="utf-8")
    (pkg_dir / "logs").mkdir()
    (pkg_dir / "logs" / "run.log").write_text("log\n", encoding="utf-8")
    (pkg_dir / "_internal").mkdir()
    (pkg_dir / "_internal" / "test.dll").write_bytes(b"dll")

    build_all._create_release_archive(
        PROJECT_ROOT,
        exe_dir,
        pkg_dir,
        {"version": "0.1.1", "git_commit": "abcdef123456", "git_dirty": False},
    )

    archive_path = exe_dir / "dist" / "GameBot-v0.1.1-dev-abcdef1-windows-x64.7z"
    assert archive_path.exists()
    assert not (exe_dir / "dist" / "GameBot-v0.1.1-dev-abcdef1-windows-x64.zip").exists()

    with py7zr.SevenZipFile(archive_path, "r") as archive:
        names = set(archive.getnames())

    assert f"{build_all.PACKAGE_NAME}/多局无尽.exe" in names
    assert f"{build_all.PACKAGE_NAME}/_internal/test.dll" in names
    assert f"{build_all.PACKAGE_NAME}/版本更新说明.txt" in names
    # 用户层 YAML 机制已废：基础/示例变体/真实玩家变体一律不进包（配置统一在用户配置库）
    assert f"{build_all.PACKAGE_NAME}/多局无尽.yaml" not in names
    assert f"{build_all.PACKAGE_NAME}/多局无尽_玩家名.yaml" not in names
    assert f"{build_all.PACKAGE_NAME}/多局无尽_善木木.yaml" not in names
    assert f"{build_all.PACKAGE_NAME}/logs/run.log" not in names

    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    checksums = (exe_dir / "dist" / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert f"{digest}  {archive_path.name}" in checksums


def test_artifact_stem_uses_clean_name_only_for_exact_version_tag():
    build_all = _load_build_all()
    base = {"version": "0.1.2", "git_commit": "37b3acc531d", "git_dirty": False}

    release = {**base, "git_tag": "v0.1.2"}
    assert build_all._artifact_stem(release) == "GameBot-v0.1.2-windows-x64"

    untagged = {**base, "git_tag": ""}
    assert build_all._artifact_stem(untagged) == "GameBot-v0.1.2-dev-37b3acc-windows-x64"

    mismatched_tag = {**base, "git_tag": "v0.1.1"}
    assert build_all._artifact_stem(mismatched_tag) == "GameBot-v0.1.2-dev-37b3acc-windows-x64"

    dirty_tagged = {**base, "git_tag": "v0.1.2", "git_dirty": True}
    assert build_all._artifact_stem(dirty_tagged) == "GameBot-v0.1.2-dev-37b3acc-dirty-windows-x64"


def test_extract_version_notes_only_current_version():
    build_all = _load_build_all()
    changelog = """# 版本更新说明

## v0.1.2 - 2026-11-26

- 修复甲
- 修复乙

## v0.1.1

- 旧版本内容
"""
    notes = build_all._extract_version_notes(changelog, "0.1.2")
    assert "- 修复甲" in notes
    assert "- 修复乙" in notes
    assert "旧版本内容" not in notes


def test_write_release_notes_generates_concise_txt(tmp_path):
    build_all = _load_build_all()
    project_root = tmp_path / "repo"
    pkg_dir = tmp_path / "pkg"
    project_root.mkdir()
    pkg_dir.mkdir()
    (project_root / "CHANGELOG.md").write_text(
        "# 版本更新说明\n\n## v0.1.2\n\n- 修复甲\n\n## v0.1.1\n\n- 旧版本内容\n",
        encoding="utf-8",
    )

    build_all._write_release_notes(project_root, pkg_dir, {"version": "0.1.2"})

    text = (pkg_dir / build_all.PACKAGE_RELEASE_NOTES).read_text(encoding="utf-8")
    assert "当前版本：v0.1.2" in text
    assert "- 修复甲" in text
    assert "旧版本内容" not in text


def test_write_release_notes_requires_current_version_section(tmp_path):
    build_all = _load_build_all()
    project_root = tmp_path / "repo"
    pkg_dir = tmp_path / "pkg"
    project_root.mkdir()
    pkg_dir.mkdir()
    (project_root / "CHANGELOG.md").write_text("# 版本更新说明\n\n## v0.1.1\n\n- 旧版本内容\n", encoding="utf-8")

    with pytest.raises(ValueError, match="缺少 v0.1.2"):
        build_all._write_release_notes(project_root, pkg_dir, {"version": "0.1.2"})


def test_patrol_loot_spec_does_not_exclude_inference_worker():
    spec_text = (PROJECT_ROOT / "exe" / "patrol_loot" / "patrol_loot_exe.spec").read_text(encoding="utf-8")

    assert "collect_submodules('GameBot')" in spec_text
    excludes_block = spec_text.split("excludes = [", 1)[1].split("]", 1)[0]
    assert "'GameBot.inference.worker'" not in excludes_block
