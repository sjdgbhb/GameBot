"""
九种兵器2 自动化工具 — 统一打包脚本

将 TASKS 中定义的全部任务打包到同一目录。
主 EXE 为 64 位 Python 3.12（进程内 OCR 推理），大漠 COM 经 32 位 dm_bridge 子进程调用。
全部主 EXE 共享 dm/、dm_bridge/、resources/ 和 _internal/。

示例变体配置：exe 用户变体仅在文件名为 <显示名>_玩家名.toml 时进入安装包；
真实玩家变体不进入安装包。所有打包 TOML 中的 hero.shard.is_absorb 都强制
改写为 false，避免分发配置误吸收覆盖神碎。

最小化原则：_internal/config/data 按各任务的 extends 闭包复制（含依赖的
英雄/场景/原子任务配置），未打包任务与真实玩家变体不进包。

版本溯源：组装/单任务更新时把 pyproject.toml version、git commit/branch/tag/dirty
和构建时间写入包根目录 build_info.json；同时从 CHANGELOG.md 提取当前版本小节
生成简洁的“版本更新说明.txt”，并在 exe/dist/ 生成 7z 高压缩产物与 SHA256SUMS.txt。
精确版本 tag 上的干净构建使用 GameBot-v<version>-windows-x64.7z；开发/诊断构建
保留 commit/dirty 后缀。二进制产物不进 Git，正式发布用 git tag + GitHub Release 管理。

用法（单步构建，自动分两步调用对应环境）：

    uv run python exe/build_all.py

    # 仅组装（主 EXE 和 dm_bridge 已打包好时）
    uv run python exe/build_all.py --assemble

    # 配置器（Electron 整机）打包
    uv run python exe/build_all.py --config-ui

    # 仅更新单个任务到已有包
    uv run python exe/build_all.py --update <任务名>
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import py7zr

# 无尽任务共用图片：属性面板折叠图标、卡牌检测、结算页检测、小地图信号（游戏内检测）
_ENDLESS_IMAGES = [
    "attribute_panel_fold_icon.bmp",
    "attribute_panel_unfold_icon.bmp",
    "card_show.bmp",
    "end_war3_statistics.bmp",
    "mini_map_signal_icon.bmp",
]

# ── 任务定义 ──────────────────────────────────────────────────────────
TASKS = [
    {
        "name": "多局无尽",
        "spec": "exe/endless/endless_exe.spec",
        "task_ns": "war3.jiubing2.tasks.endless.endless",
        "config_src": "exe/endless/config.toml",
        "config_dst": "多局无尽.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": True,
        "images": _ENDLESS_IMAGES,
        "external_task_toml": None,
    },
    {
        "name": "单局无尽",
        "spec": "exe/endless_single/endless_single_exe.spec",
        "task_ns": "war3.jiubing2.tasks.endless.endless_single",
        "config_src": "exe/endless_single/config.toml",
        "config_dst": "单局无尽.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": True,
        "images": _ENDLESS_IMAGES,
        "external_task_toml": None,
    },
    {
        "name": "钓鱼",
        "spec": "exe/fishing/fishing_exe.spec",
        "task_ns": "war3.jiubing2.tasks.others.fishing",
        "config_src": "exe/fishing/config.toml",
        "config_dst": "钓鱼.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": False,
        "images": [],
        "external_task_toml": None,
    },
    {
        "name": "刷局数",
        "spec": "exe/game_count/game_count_exe.spec",
        "task_ns": "war3.jiubing2.tasks.others.game_count",
        "config_src": "exe/game_count/config.toml",
        "config_dst": "刷局数.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": True,
        "images": [
            "mini_map_signal_icon.bmp",
            "end_war3_statistics.bmp",
        ],
        "external_task_toml": None,
    },
    {
        "name": "刷装备",
        "spec": "exe/patrol_loot/patrol_loot_exe.spec",
        "task_ns": "war3.jiubing2.tasks.others.patrol_loot",
        "config_src": "exe/patrol_loot/config.toml",
        "config_dst": "刷装备.toml",
        "needs_inference": True,
        "needs_models": True,
        "needs_images": False,
        "images": [],
        "external_task_toml": None,
    },
    {
        "name": "升级圣痕",
        "spec": "exe/upgrade_stigmata/upgrade_stigmata_exe.spec",
        "task_ns": "war3.jiubing2.tasks.others.upgrade_stigmata",
        "config_src": "exe/upgrade_stigmata/config.toml",
        "config_dst": "升级圣痕.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": False,
        "images": [],
        "external_task_toml": None,
    },
    {
        "name": "每日声望",
        "spec": "exe/daily_reputation/daily_reputation_exe.spec",
        "task_ns": "war3.jiubing2.tasks.reputation.daily_reputation",
        "config_src": "exe/daily_reputation/config.toml",
        "config_dst": "每日声望.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": False,
        "images": [],
        "external_task_toml": None,
    },
    {
        "name": "圣骑士风龙",
        "spec": "exe/paladin_wind_dragon/paladin_wind_dragon_exe.spec",
        "task_ns": "war3.jiubing2.tasks.wind_dragon.paladin_wind_dragon",
        "config_src": "exe/paladin_wind_dragon/config.toml",
        "config_dst": "圣骑士风龙.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": True,
        "images": [
            "rift.bmp",
            "paladin_skill_q_advent.bmp",
            "paladin_skill_w_hymn.bmp",
            "paladin_skill_t_vengeance.bmp",
        ],
        "external_task_toml": None,
    },
    {
        "name": "个人成就",
        "spec": "exe/personal/personal_exe.spec",
        "task_ns": "war3.jiubing2.tasks.achievements.personal",
        "config_src": "exe/personal/config.toml",
        "config_dst": "个人成就.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": False,
        "images": [],
        "external_task_toml": None,
    },
    {
        "name": "节日活动",
        "spec": "exe/ingame_special/ingame_special_exe.spec",
        "task_ns": "war3.jiubing2.tasks.festival.ingame_special",
        "config_src": "exe/ingame_special/config.toml",
        "config_dst": "节日活动.toml",
        "needs_inference": True,
        "needs_models": False,
        "needs_images": False,
        "images": [],
        "external_task_toml": None,
    },
]

# 示例变体占位玩家名：只有 <显示名>_玩家名.toml 进入安装包；
# 真实玩家变体保留在本机仓库，不随包分发
EXAMPLE_PLAYER = "玩家名"


def _variant_player_of(stem: str, display: str):
    """<显示名>_<玩家> 形式的 exe 用户变体返回玩家名，否则返回 None。"""
    prefix = f"{display}_"
    if stem.startswith(prefix):
        return stem[len(prefix) :]
    return None


def _config_file_for(config_dir: Path, name: str) -> Path:
    """配置名 → 文件路径（与 config loader 的三级回退一致）。"""
    parts = name.split(".")
    p = config_dir / Path(*parts[:-1]) / f"{parts[-1]}.toml"
    if p.exists():
        return p
    p = config_dir / Path(*parts) / f"{parts[-1]}.toml"
    if p.exists():
        return p
    return config_dir / Path(*parts) / "base.toml"


def _minimal_config_paths(config_dir: Path) -> set:
    """按 extends 闭包计算需要打包的配置文件（相对路径集合）。

    种子：TASKS 里各任务的配置名 + 运行时无条件加载的 base / war3.jiubing2
    （logger/resource_manager 加载 base，inference/local 加载 jiubing2）。
    未打包任务（timed_quit、通用风龙等）与所有真实玩家变体一律不进包。
    """
    import tomllib

    seeds = [t["task_ns"] for t in TASKS if t.get("task_ns")] + ["base", "war3.jiubing2"]
    keep: set = set()
    stack, seen = list(seeds), set()
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        path = _config_file_for(config_dir, name)
        if not path.exists():
            print(f"  警告: 配置 {name} 未找到文件 {path}")
            continue
        keep.add(path.resolve())
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"  警告: 配置 {path.name} 解析失败: {e}")
            continue
        stack.extend(data.get("extends", []))
    base_rel = config_dir.resolve()
    return {p.relative_to(base_rel) for p in keep}


_ABSORB_TRUE_RE = re.compile(rb"(?m)^([ \t]*is_absorb[ \t]*=[ \t]*)true\b")


def _copy_toml_for_package(src: Path, dst: Path):
    """复制打包用 TOML，并强制关闭神碎吸收覆盖（分发安全默认值）。"""
    data = src.read_bytes()
    fixed = _ABSORB_TRUE_RE.sub(rb"\1false", data)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(fixed)
    if fixed != data:
        print(f"  安全改写: {src.name} is_absorb=true -> false")


def _copy_minimal_config_data(src_dir: Path, dst_dir: Path):
    """最小化复制 config/data：仅 extends 闭包内文件，真实玩家变体不进包。"""
    keep = _minimal_config_paths(src_dir)
    copied = 0
    for src in src_dir.rglob("*.toml"):
        rel = src.relative_to(src_dir)
        if rel not in keep:
            print(f"  剔除无关配置: {rel}")
            continue
        _copy_toml_for_package(src, dst_dir / rel)
        copied += 1
    print(f"  覆盖: _internal/config/data/ (最小闭包 {copied} 个文件)")


PACKAGE_NAME = "九兵2脚本集合"
ARTIFACT_BASENAME = "GameBot"
ARTIFACT_PLATFORM = "windows-x64"

# 随包分发的说明文档（源文件在 exe/ 下，组装时复制到包根目录；
# a 前缀让必看文档在目录排序中排在最前面）
PACKAGE_DOCS = ["README.md", "a使用前必看.docx"]
PACKAGE_RELEASE_NOTES = "版本更新说明.txt"


def _generated_entries(project_root: Path) -> set:
    """组装产物在包根目录下的条目名集合（清理时只删这些，其余用户文件原样保留）。"""
    names = {"_internal", "dm", "dm_bridge", "resources", "build_info.json", PACKAGE_RELEASE_NOTES, *PACKAGE_DOCS}
    for task in TASKS:
        names.add(f"{task['name']}.exe")
        if not task.get("config_src"):
            continue
        names.add(task["config_dst"])
        ext = task.get("external_task_toml")
        if ext:
            names.add(ext[1])
        # 变体配置：源目录里的 <显示名>_<玩家>.toml（含真实玩家变体，旧包里可能残留）
        display = Path(task["config_dst"]).stem
        config_src = project_root / task["config_src"]
        for extra in config_src.parent.glob(f"{display}_*.toml"):
            names.add(extra.name)
    return names


def _git_output(project_root: Path, args):
    """执行只读 git 命令；失败返回 None。"""
    try:
        result = subprocess.run(
            ["git", "-C", str(project_root), *args],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _project_version(project_root: Path) -> str:
    """以 pyproject.toml 的 project.version 作为产物版本号。"""
    try:
        import tomllib

        data = tomllib.loads((project_root / "pyproject.toml").read_text(encoding="utf-8"))
        return str(data.get("project", {}).get("version") or "unknown")
    except Exception:
        return "unknown"


def _build_info(project_root: Path) -> dict:
    """收集写入安装包的版本溯源信息。"""
    commit = _git_output(project_root, ["rev-parse", "HEAD"])
    branch = _git_output(project_root, ["branch", "--show-current"])
    tag = _git_output(project_root, ["describe", "--exact-match", "--tags", "HEAD"])
    status = _git_output(project_root, ["status", "--porcelain"])
    return {
        "version": _project_version(project_root),
        "git_commit": commit or "unknown",
        "git_branch": branch or "unknown",
        "git_tag": tag or "",
        "git_dirty": True if status is None else bool(status),
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def _write_build_info(project_root: Path, pkg_dir: Path) -> dict:
    """把版本溯源信息写入包根目录 build_info.json。"""
    info = _build_info(project_root)
    text = json.dumps(info, ensure_ascii=False, indent=2) + "\n"
    (pkg_dir / "build_info.json").write_text(text, encoding="utf-8")
    print(
        f"  写入: build_info.json "
        f"(version={info['version']}, commit={info['git_commit'][:7]}, dirty={info['git_dirty']})"
    )
    return info


def _extract_version_notes(changelog_text: str, version: str) -> str:
    """从 CHANGELOG.md 提取指定版本小节的正文（不含其他版本）。"""
    lines = changelog_text.splitlines()
    capture = False
    notes = []
    for line in lines:
        if line.startswith("## "):
            if capture:
                break
            capture = line.startswith(f"## v{version}") or line.startswith(f"## {version}")
            continue
        if capture:
            notes.append(line)
    while notes and not notes[0].strip():
        notes.pop(0)
    while notes and not notes[-1].strip():
        notes.pop()
    return "\n".join(notes).strip()


def _write_release_notes(project_root: Path, pkg_dir: Path, info: dict):
    """生成面向用户的简洁版本更新说明（只含当前版本小节）。

    CHANGELOG.md 是维护者维护的完整记录；发布包里的 txt 只提取当前版本，
    避免把冗长历史/技术细节分发给用户。缺少当前版本小节时直接失败，
    防止发布无说明的版本。
    """
    version = str(info.get("version") or "")
    changelog_path = project_root / "CHANGELOG.md"
    if not changelog_path.exists():
        raise FileNotFoundError("缺少 CHANGELOG.md，无法生成版本更新说明")
    notes = _extract_version_notes(changelog_path.read_text(encoding="utf-8"), version)
    if not notes:
        raise ValueError(f"CHANGELOG.md 缺少 v{version} 版本小节，无法生成版本更新说明")
    text = f"版本更新说明\n\n当前版本：v{version}\n\n{notes}\n"
    (pkg_dir / PACKAGE_RELEASE_NOTES).write_text(text, encoding="utf-8")
    print(f"  写入: {PACKAGE_RELEASE_NOTES} (v{version})")


def _artifact_stem(info: dict) -> str:
    """产物文件名主体。

    精确打在版本 tag 上的干净构建使用正式 Release 文件名，不再附加 commit；
    其他开发/诊断构建保留 commit 与 dirty 标记，避免不同构建产物混淆。
    """
    version = re.sub(r"[^0-9A-Za-z.\-]+", "-", str(info.get("version") or "unknown"))
    git_tag = str(info.get("git_tag") or "")
    if not info.get("git_dirty") and git_tag in {version, f"v{version}"}:
        return f"{ARTIFACT_BASENAME}-v{version}-{ARTIFACT_PLATFORM}"

    commit = str(info.get("git_commit") or "unknown")
    short = commit[:7] if commit != "unknown" else "unknown"
    dirty = "-dirty" if info.get("git_dirty") else ""
    return f"{ARTIFACT_BASENAME}-v{version}-dev-{short}{dirty}-{ARTIFACT_PLATFORM}"


def _create_release_archive(project_root: Path, exe_dir: Path, pkg_dir: Path, info: dict):
    """把组装产物压缩为 7z 高压缩包，并维护 exe/dist/SHA256SUMS.txt。

    包目录允许保留用户运行产生的日志/自定义文件；发布 7z 只收组装产物条目。
    真实玩家变体即使在包目录中存在，也不进入发布 7z。
    """
    dist_dir = exe_dir / "dist"
    stem = _artifact_stem(info)
    archive_path = dist_dir / f"{stem}.7z"
    allowed_entries = _generated_entries(project_root)
    displays = [Path(t["config_dst"]).stem for t in TASKS if t.get("config_dst")]
    skipped = 0
    if archive_path.exists():
        archive_path.unlink()
    filters = [
        {"id": py7zr.FILTER_X86},
        {"id": py7zr.FILTER_LZMA2, "preset": 7 | py7zr.PRESET_EXTREME},
    ]
    with py7zr.SevenZipFile(archive_path, "w", filters=filters) as archive:
        for item in sorted(pkg_dir.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(pkg_dir)
            if rel.parts[0] not in allowed_entries:
                skipped += 1
                continue
            if item.parent == pkg_dir and item.suffix.lower() == ".toml":
                player = next(
                    (p for d in displays if (p := _variant_player_of(item.stem, d)) is not None),
                    None,
                )
                if player is not None and player != EXAMPLE_PLAYER:
                    skipped += 1
                    continue
            arcname = Path(pkg_dir.name) / rel
            archive.write(item, arcname.as_posix())

    digest = hashlib.sha256()
    with open(archive_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    checksums = dist_dir / "SHA256SUMS.txt"
    lines = []
    if checksums.exists():
        lines = [
            line
            for line in checksums.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.endswith(f"  {archive_path.name}")
        ]
    lines.append(f"{digest.hexdigest()}  {archive_path.name}")
    checksums.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if skipped:
        print(f"  压缩排除非产物/真实玩家文件: {skipped} 个")
    print(f"  打包产物: {archive_path}")
    print(f"  校验文件: {checksums}")


def _ensure_pyinstaller():
    try:
        import PyInstaller  # noqa: F401

        return
    except ImportError:
        pass
    print("未安装 PyInstaller，正在安装...")
    for cmd in (
        [sys.executable, "-m", "pip", "install", "pyinstaller"],
        ["uv", "pip", "install", "pyinstaller"],
    ):
        try:
            subprocess.check_call(cmd)
            return
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue
    print("错误：无法安装 PyInstaller，请手动安装：uv pip install pyinstaller")
    sys.exit(1)


def _run_pyinstaller(project_root: Path, spec_file: str, exe_dir: Path):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            spec_file,
            "--noconfirm",
            "--distpath",
            str(exe_dir / "dist"),
            "--workpath",
            str(exe_dir / "build"),
        ],
        cwd=str(project_root),
    )
    if result.returncode != 0:
        print(f"打包失败: {spec_file}")
        sys.exit(1)


# ── 步骤 1：打包主程序 EXE（64 位 3.12，进程内推理） ────────────────
def build_mains(project_root: Path, exe_dir: Path):
    print()
    print("=" * 60)
    print("步骤 1：打包主程序 EXE（64 位 Python 3.12，进程内推理）")
    print("=" * 60)
    _ensure_pyinstaller()
    for task in TASKS:
        print(f"\n--- 打包: {task['name']} ---")
        spec_file = str(project_root / task["spec"])
        _run_pyinstaller(project_root, spec_file, exe_dir)
        print(f"  {task['name']} 打包完成")


# ── 步骤 2：打包 dm_bridge 子进程（32 位 3.8，大漠 COM） ────────────
def build_dm_bridge(project_root: Path, exe_dir: Path):
    print()
    print("=" * 60)
    print("步骤 2：打包 dm_bridge 子进程 dm_bridge.exe（32 位 Python 3.8）")
    print("=" * 60)
    dm_python = project_root / ".venv-dm" / "Scripts" / "python.exe"
    if not dm_python.exists():
        print(f"错误：32 位大漠环境 Python 不存在: {dm_python}")
        print("请先创建 .venv-dm：uv venv .venv-dm --python 3.8（需 32 位 Python 3.8）")
        sys.exit(1)
    spec_file = str(exe_dir / "dm_bridge.spec")
    result = subprocess.run(
        [
            str(dm_python),
            "-m",
            "PyInstaller",
            spec_file,
            "--noconfirm",
            "--distpath",
            str(exe_dir / "dist"),
            "--workpath",
            str(exe_dir / "build"),
        ],
        cwd=str(project_root),
    )
    if result.returncode != 0:
        print(f"打包失败: {spec_file}")
        sys.exit(1)
    print("dm_bridge 子进程打包完成。")


# ── 步骤 3：组装到同一目录 ──────────────────────────────────────────
def assemble(project_root: Path, exe_dir: Path):
    print()
    print("=" * 60)
    print("步骤 3：组装统一目录")
    print("=" * 60)

    pkg_dir = exe_dir / "dist" / PACKAGE_NAME
    # 只清理组装产物、保留目录本身与用户自行放入的文件：
    # - 不整体 rmtree：资源管理器/IDE 停留在该目录时目录句柄被占用会报 WinError 32
    # - 不清空全部：避免误删用户放进包目录的文件（如自定义变体配置）
    if pkg_dir.exists():
        generated = _generated_entries(project_root)
        for child in pkg_dir.iterdir():
            if child.name not in generated:
                print(f"  保留非产物文件: {child.name}")
                continue
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    pkg_dir.mkdir(parents=True, exist_ok=True)

    # 3.1 复制各任务 EXE + 合并 _internal/
    # 以第一个任务的 _internal/ 作为基础，其余任务的 _internal/ 合并补充
    base_internal = None
    for task in TASKS:
        task_dist = exe_dir / "dist" / task["name"]
        if not task_dist.exists():
            print(f"  错误：{task['name']} 打包目录不存在: {task_dist}")
            sys.exit(1)

        # 复制 EXE
        exe_file = task_dist / f"{task['name']}.exe"
        if not exe_file.exists():
            print(f"  错误：{task['name']}.exe 不存在")
            sys.exit(1)
        shutil.copy2(exe_file, pkg_dir / f"{task['name']}.exe")
        print(f"  复制: {task['name']}.exe")

        # 合并 _internal/
        task_internal = task_dist / "_internal"
        if task_internal.exists():
            if base_internal is None:
                # 第一个任务：直接复制整个 _internal/
                shutil.copytree(task_internal, pkg_dir / "_internal")
                base_internal = pkg_dir / "_internal"
                print("  复制: _internal/ (基础)")
            else:
                # 后续任务：合并（只补充不存在的文件）
                _merge_internal(task_internal, base_internal)
                print(f"  合并: _internal/ ({task['name']})")

    # 3.1.1 按 extends 闭包复制最小 config/data + 白名单变体 + 敏感信息剔除
    # 各任务 spec 已打包完整 config/data（含变体 TOML），此处再以主仓库为准覆盖一次，
    # 保证多个任务合并后配置齐全且为最新
    full_config_data = project_root / "src" / "GameBot" / "config" / "data"
    pkg_config_data = pkg_dir / "_internal" / "config" / "data"
    if full_config_data.exists():
        if pkg_config_data.exists():
            shutil.rmtree(pkg_config_data)
        pkg_config_data.mkdir(parents=True, exist_ok=True)
        _copy_minimal_config_data(full_config_data, pkg_config_data)

    # 3.1.2 修正 VC 运行库版本（PyInstaller 打包的旧版会导致 onnxruntime 初始化失败）
    _fix_vc_runtime(pkg_dir / "_internal")

    # 3.2 复制 dm/ 目录
    dm_src = project_root / "external" / "dm"
    dm_dst = pkg_dir / "dm"
    if dm_src.exists():
        dm_dst.mkdir(parents=True, exist_ok=True)
        for f in dm_src.iterdir():
            if f.is_file():
                shutil.copy2(f, dm_dst / f.name)
        print(f"  复制: dm/ ({sum(1 for _ in dm_src.iterdir())} 个文件)")
    else:
        print(f"  警告：大漠插件目录不存在: {dm_src}")

    # 3.3 复制 dm_bridge 子进程目录（32 位大漠 COM 桥接，所有任务共享）
    bridge_dist = exe_dir / "dist" / "dm_bridge"
    if bridge_dist.exists():
        bridge_dst = pkg_dir / "dm_bridge"
        bridge_dst.mkdir(parents=True, exist_ok=True)
        bridge_exe = bridge_dist / "dm_bridge.exe"
        if bridge_exe.exists():
            shutil.copy2(bridge_exe, bridge_dst / "dm_bridge.exe")
        bridge_internal = bridge_dist / "_internal"
        if bridge_internal.exists():
            internal_dst = bridge_dst / "_internal"
            if internal_dst.exists():
                shutil.rmtree(internal_dst)
            shutil.copytree(bridge_internal, internal_dst)
        print("  复制: dm_bridge/ (32 位大漠 COM 桥接子进程)")
    else:
        print("  警告：dm_bridge 子进程未打包，请先运行完整构建")

    # 3.4 复制 resources/ 目录
    resources_dst = pkg_dir / "resources"
    resources_dst.mkdir(parents=True, exist_ok=True)

    # 模型文件（仅打包声明 needs_models 的任务才复制，如刷装备的宝箱检测模型）
    if any(t.get("needs_models") for t in TASKS):
        models_src = project_root / "src" / "GameBot" / "resources" / "models"
        models_dst = resources_dst / "models"
        if models_src.exists():
            models_dst.mkdir(parents=True, exist_ok=True)
            for model_file in ("chest_detector.onnx", "combat_status.onnx"):
                src = models_src / model_file
                if src.exists():
                    shutil.copy2(src, models_dst / model_file)
                    size_mb = src.stat().st_size / 1024 / 1024
                    print(f"  复制: resources/models/{model_file} ({size_mb:.0f} MB)")

    # 图片文件（按各任务 images 列表复制）
    images_src = project_root / "src" / "GameBot" / "resources" / "images"
    images_dst = resources_dst / "images"
    if images_src.exists():
        images_dst.mkdir(parents=True, exist_ok=True)
        for task in TASKS:
            for fname in task.get("images", []):
                src = images_src / fname
                if src.exists():
                    shutil.copy2(src, images_dst / fname)
                    print(f"  复制: resources/images/{fname}")

    # 3.5 复制各任务的配置文件（config.toml → <任务名>.toml；变体仅复制 <任务名>_玩家名.toml 示例，
    # 真实玩家变体不进入安装包）
    for task in TASKS:
        if not task.get("config_src"):
            continue
        config_src = project_root / task["config_src"]
        if config_src.exists():
            _copy_toml_for_package(config_src, pkg_dir / task["config_dst"])
            print(f"  复制: {task['config_dst']}")
            display = Path(task["config_dst"]).stem
            for extra in sorted(config_src.parent.glob("*.toml")):
                if extra.name == config_src.name:
                    continue
                player = _variant_player_of(extra.stem, display)
                if player != EXAMPLE_PLAYER:
                    if player is not None:
                        print(f"  剔除真实玩家变体: {extra.name}")
                    continue
                _copy_toml_for_package(extra, pkg_dir / extra.name)
                print(f"  复制: {extra.name}")

        # 外部任务配置（external_task_toml，如刷装备的 patrol_loot.toml）
        ext = task.get("external_task_toml")
        if ext:
            ext_src = project_root / ext[0]
            if ext_src.exists():
                _copy_toml_for_package(ext_src, pkg_dir / ext[1])
                print(f"  复制: {ext[1]}")

    # 3.6 复制说明文档（README.md、使用前必看.docx）
    for doc in PACKAGE_DOCS:
        doc_src = exe_dir / doc
        if doc_src.exists():
            shutil.copy2(doc_src, pkg_dir / doc)
            print(f"  复制: {doc}")
        else:
            print(f"  警告: 说明文档不存在 {doc_src}")

    # 3.7 写入版本溯源/更新说明并生成带版本号的 7z 产物 + SHA256 校验
    info = _write_build_info(project_root, pkg_dir)
    _write_release_notes(project_root, pkg_dir, info)
    _create_release_archive(project_root, exe_dir, pkg_dir, info)

    # 3.8 输出目录结构
    print()
    print("=" * 60)
    print("组装完成")
    print("=" * 60)
    print(f"输出目录: {pkg_dir}")
    print()
    print("目录结构:")
    _print_tree(pkg_dir, prefix="  ")
    print()
    print(f"将整个 {PACKAGE_NAME}/ 文件夹分发给用户即可。")
    print("用户做什么任务就运行对应的 .exe。")


def _merge_internal(src: Path, dst: Path):
    """合并 src 目录到 dst 目录（只补充 dst 中不存在的文件）。"""
    for item in src.rglob("*"):
        if item.is_file():
            rel = item.relative_to(src)
            target = dst / rel
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)


# PyInstaller 会从 Python 安装目录打包 VC 运行库，版本可能过旧（实测 14.28），
# 冻结进程优先加载 _internal/ 中的旧版，会导致 onnxruntime_pybind11_state 等
# 新编译扩展初始化失败（"DLL 初始化例程失败"）。组装时用 System32 的较新版本覆盖。
_VC_RUNTIME_DLLS = ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll")


def _file_version(path: Path) -> tuple:
    """读取文件版本号，失败返回 (0,0,0,0)。"""
    try:
        import win32api

        info = win32api.GetFileVersionInfo(str(path), "\\")
        return (
            win32api.HIWORD(info["FileVersionMS"]),
            win32api.LOWORD(info["FileVersionMS"]),
            win32api.HIWORD(info["FileVersionLS"]),
            win32api.LOWORD(info["FileVersionLS"]),
        )
    except Exception:
        return (0, 0, 0, 0)


def _fix_vc_runtime(internal_dir: Path):
    """用 System32 中较新版本的 VC 运行库覆盖 _internal/ 中的旧版。"""
    if not internal_dir.exists():
        return
    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    for name in _VC_RUNTIME_DLLS:
        src = sys32 / name
        dst = internal_dir / name
        if not src.exists() or not dst.exists():
            continue
        src_ver, dst_ver = _file_version(src), _file_version(dst)
        if src_ver > dst_ver:
            shutil.copy2(src, dst)
            print(f"  更新 VC 运行库: {name} ({'.'.join(map(str, dst_ver))} -> {'.'.join(map(str, src_ver))})")


def _print_tree(path: Path, prefix: str = "", max_depth: int = 2, depth: int = 0):
    """打印目录树（限制深度）。"""
    if depth >= max_depth:
        return
    items = sorted(path.iterdir(), key=lambda x: (not x.is_file(), x.name))
    for i, item in enumerate(items):
        is_last = i == len(items) - 1
        connector = "└── " if is_last else "├── "
        if item.is_file():
            size_kb = item.stat().st_size / 1024
            if size_kb > 1024:
                print(f"{prefix}{connector}{item.name}  ({size_kb / 1024:.1f} MB)")
            else:
                print(f"{prefix}{connector}{item.name}  ({size_kb:.0f} KB)")
        else:
            print(f"{prefix}{connector}{item.name}/")
            if depth + 1 < max_depth:
                extension = "    " if is_last else "│   "
                _print_tree(item, prefix + extension, max_depth, depth + 1)
            elif any(item.iterdir()):
                print(f"{prefix}{'    ' if is_last else '│   '}└── ...")


# ── 更新单个任务到已有包 ────────────────────────────────────────────
def update_task(project_root: Path, exe_dir: Path, task_name: str):
    """只打包指定任务的 EXE，然后更新到已有包目录（不重建整个包）。"""
    task = None
    for t in TASKS:
        if t["name"] == task_name:
            task = t
            break
    if task is None:
        print(f"错误：未知任务名 '{task_name}'，可选: {', '.join(t['name'] for t in TASKS)}")
        sys.exit(1)

    pkg_dir = exe_dir / "dist" / PACKAGE_NAME
    if not pkg_dir.exists():
        print(f"错误：包目录不存在: {pkg_dir}")
        print("请先运行完整构建：uv run python exe/build_all.py")
        sys.exit(1)

    print("=" * 60)
    print(f"更新任务: {task['name']}")
    print("=" * 60)
    _ensure_pyinstaller()

    # 1. 打包该任务的 EXE
    print(f"\n--- 打包: {task['name']} ---")
    spec_file = str(project_root / task["spec"])
    _run_pyinstaller(project_root, spec_file, exe_dir)

    task_dist = exe_dir / "dist" / task["name"]
    exe_file = task_dist / f"{task['name']}.exe"
    if not exe_file.exists():
        print(f"  错误：{task['name']}.exe 打包失败")
        sys.exit(1)

    # 2. 更新 EXE
    shutil.copy2(exe_file, pkg_dir / f"{task['name']}.exe")
    print(f"  更新: {task['name']}.exe")

    # 3. 更新 _internal/（合并新文件，覆盖已有文件）
    task_internal = task_dist / "_internal"
    if task_internal.exists():
        pkg_internal = pkg_dir / "_internal"
        _update_internal(task_internal, pkg_internal)
        _fix_vc_runtime(pkg_internal)
        print(f"  更新: _internal/ ({task['name']})")

    # 3.1 更新 _internal/config/data（最小闭包，真实玩家变体不进包）
    full_config_data = project_root / "src" / "GameBot" / "config" / "data"
    pkg_config_data = pkg_dir / "_internal" / "config" / "data"
    if full_config_data.exists():
        if pkg_config_data.exists():
            shutil.rmtree(pkg_config_data)
        pkg_config_data.mkdir(parents=True, exist_ok=True)
        _copy_minimal_config_data(full_config_data, pkg_config_data)

    # 4. 更新该任务的配置文件
    if task.get("config_src"):
        config_src = project_root / task["config_src"]
        if config_src.exists():
            _copy_toml_for_package(config_src, pkg_dir / task["config_dst"])
            print(f"  更新: {task['config_dst']}")
            # 同目录其余 toml 为变体配置（<任务名>_<玩家>.toml），仅复制 <任务名>_玩家名.toml 示例
            display = Path(task["config_dst"]).stem
            for extra in sorted(config_src.parent.glob("*.toml")):
                if extra.name == config_src.name:
                    continue
                player = _variant_player_of(extra.stem, display)
                if player != EXAMPLE_PLAYER:
                    if player is not None:
                        stale = pkg_dir / extra.name
                        if stale.exists():
                            stale.unlink()
                            print(f"  删除真实玩家变体: {extra.name}")
                    continue
                _copy_toml_for_package(extra, pkg_dir / extra.name)
                print(f"  更新: {extra.name}")
        # 清理旧命名遗留：<任务名>_config.toml 已改为 <任务名>.toml
        legacy = pkg_dir / f"{task['name']}_config.toml"
        if legacy.exists():
            legacy.unlink()
            print(f"  删除旧配置: {legacy.name}")

    # 5. 更新该任务需要的资源文件
    if task.get("needs_images"):
        images_src = project_root / "src" / "GameBot" / "resources" / "images"
        images_dst = pkg_dir / "resources" / "images"
        images_dst.mkdir(parents=True, exist_ok=True)
        for fname in task.get("images", []):
            src = images_src / fname
            if src.exists():
                shutil.copy2(src, images_dst / fname)
                print(f"  更新: resources/images/{fname}")

    if task.get("needs_models"):
        models_src = project_root / "src" / "GameBot" / "resources" / "models"
        models_dst = pkg_dir / "resources" / "models"
        models_dst.mkdir(parents=True, exist_ok=True)
        for model_file in ("chest_detector.onnx", "combat_status.onnx"):
            src = models_src / model_file
            if src.exists():
                shutil.copy2(src, models_dst / model_file)
                print(f"  更新: resources/models/{model_file}")

    # 6. 更新版本溯源/更新说明并重新生成带版本号的 7z 产物 + SHA256 校验
    info = _write_build_info(project_root, pkg_dir)
    _write_release_notes(project_root, pkg_dir, info)
    _create_release_archive(project_root, exe_dir, pkg_dir, info)

    print()
    print(f"更新完成。{task['name']}.exe 已更新到 {pkg_dir}")


def _update_internal(src: Path, dst: Path):
    """更新 dst 目录：src 中存在的新文件复制过去，已有文件覆盖更新。"""
    for item in src.rglob("*"):
        if item.is_file():
            rel = item.relative_to(src)
            target = dst / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


# ── 主入口 ──────────────────────────────────────────────────────────
def _which_cmd(name: str) -> str:
    """Windows 下 npm/npx 是 .cmd 包装，subprocess 需全名解析。"""
    import shutil as _sh
    for cand in (name + ".cmd", name + ".exe", name):
        hit = _sh.which(cand)
        if hit:
            return hit
    raise RuntimeError(f"未找到 {name}（node 工具链需在 PATH）")


def build_config_ui(project_root: Path):
    """配置器（config_ui）整机打包链：前端构建 → PyInstaller 后端 → electron-builder。

    产物：src/GameBot/config_ui/electron/dist/GameBot-ConfigUI-<version>.exe（便携版）
    溯源：产物旁 build_info.json + SHA256SUMS.txt（沿用任务包同款格式）
    """
    ui_dir = project_root / "src" / "GameBot" / "config_ui"
    fe_dir = ui_dir / "frontend"
    el_dir = ui_dir / "electron"

    # 1. 前端构建（vue-tsc 类型检查 + vite 产物）
    print("\n--- 配置器打包 [1/4]: 前端构建 ---")
    npm = _which_cmd("npm")
    subprocess.run([npm, "run", "build"], cwd=fe_dir, check=True)

    # 2. PyInstaller 后端（spec 内含 config/data + config_ui.toml + 前端 dist）
    print("\n--- 配置器打包 [2/4]: PyInstaller 后端 ---")
    spec = project_root / "exe" / "config_server" / "config_server_exe.spec"
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", str(spec),
            "--noconfirm",
            "--distpath", str(spec.parent / "dist"),
            "--workpath", str(spec.parent / "build"),
        ],
        cwd=project_root,
        check=True,
    )

    # 3. 后端 exe 复制为 electron 随包资源
    print("\n--- 配置器打包 [3/4]: 组装 electron 资源 ---")
    backend_dir = el_dir / "backend"
    backend_dir.mkdir(exist_ok=True)
    shutil.copy2(
        spec.parent / "dist" / "gamebot-config-server.exe",
        backend_dir / "gamebot-config-server.exe",
    )

    # 4. electron-builder 整机打包
    print("\n--- 配置器打包 [4/4]: electron-builder ---")
    for stale in (el_dir / "dist").glob("*.exe"):
        stale.unlink()
    npx = _which_cmd("npx")
    env = dict(os.environ)
    # 本机/会话可能存在的污染：会使 electron 退化为纯 node
    env.pop("ELECTRON_RUN_AS_NODE", None)
    subprocess.run([npx, "electron-builder", "--win", "portable"], cwd=el_dir, env=env, check=True)

    # 5. 溯源与校验和
    dist_dir = el_dir / "dist"
    info = _build_info(project_root)
    info["component"] = "config-ui"
    (dist_dir / "build_info.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = []
    for artifact in sorted(dist_dir.glob("*.exe")):
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        lines.append(f"{digest}  {artifact.name}")
    (dist_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n配置器打包完成：", dist_dir)
    for line in lines:
        print(" ", line)


def main():
    project_root = Path(__file__).resolve().parent.parent
    exe_dir = project_root / "exe"
    args = sys.argv[1:]

    if not args or "--all" in args:
        # 完整构建：主 EXE（64 位 3.12）+ dm_bridge（32 位 3.8）+ 组装
        build_mains(project_root, exe_dir)
        build_dm_bridge(project_root, exe_dir)
        assemble(project_root, exe_dir)
        return

    if "--config-ui" in args:
        build_config_ui(project_root)
    elif "--main" in args:
        build_mains(project_root, exe_dir)
    elif "--bridge" in args:
        build_dm_bridge(project_root, exe_dir)
    elif "--assemble" in args:
        assemble(project_root, exe_dir)
    elif "--update" in args:
        idx = args.index("--update")
        if idx + 1 >= len(args):
            print("用法: --update <任务名>")
            print(f"可选任务: {', '.join(t['name'] for t in TASKS)}")
            sys.exit(1)
        update_task(project_root, exe_dir, args[idx + 1])
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
