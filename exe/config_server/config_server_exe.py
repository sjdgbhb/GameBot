"""GameBot 配置服务器 EXE 入口（随 Electron 分发的后端子进程）。

构建：
    uv run python -m PyInstaller exe/config_server/config_server_exe.spec --noconfirm
"""

from GameBot.config_ui.server import main

if __name__ == "__main__":
    main()
