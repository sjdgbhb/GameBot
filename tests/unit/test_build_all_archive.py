import hashlib
import importlib.util
import sys
from pathlib import Path

import py7zr

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_build_all():
    spec = importlib.util.spec_from_file_location("gamebot_build_all_test", PROJECT_ROOT / "exe" / "build_all.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_release_archive_uses_7z_and_filters_non_release_files(tmp_path):
    build_all = _load_build_all()
    exe_dir = tmp_path / "exe"
    pkg_dir = exe_dir / "dist" / build_all.PACKAGE_NAME
    pkg_dir.mkdir(parents=True)

    (pkg_dir / "多局无尽.exe").write_bytes(b"exe")
    (pkg_dir / "多局无尽.toml").write_text("base = true\n", encoding="utf-8")
    (pkg_dir / "多局无尽_玩家名.toml").write_text('target_player = "玩家名"\n', encoding="utf-8")
    (pkg_dir / "多局无尽_善木木.toml").write_text('target_player = "善木木"\n', encoding="utf-8")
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

    archive_path = exe_dir / "dist" / f"{build_all.PACKAGE_NAME}-v0.1.1-abcdef1.7z"
    assert archive_path.exists()
    assert not (exe_dir / "dist" / f"{build_all.PACKAGE_NAME}-v0.1.1-abcdef1.zip").exists()

    with py7zr.SevenZipFile(archive_path, "r") as archive:
        names = set(archive.getnames())

    assert f"{build_all.PACKAGE_NAME}/多局无尽.exe" in names
    assert f"{build_all.PACKAGE_NAME}/多局无尽.toml" in names
    assert f"{build_all.PACKAGE_NAME}/多局无尽_玩家名.toml" in names
    assert f"{build_all.PACKAGE_NAME}/_internal/test.dll" in names
    assert f"{build_all.PACKAGE_NAME}/多局无尽_善木木.toml" not in names
    assert f"{build_all.PACKAGE_NAME}/logs/run.log" not in names

    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    checksums = (exe_dir / "dist" / "SHA256SUMS.txt").read_text(encoding="utf-8")
    assert f"{digest}  {archive_path.name}" in checksums
