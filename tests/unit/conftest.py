"""单元测试公共固件（大漠 mock）。"""

import sys
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def dm_env_mocks():
    """模拟 Windows COM 依赖，使主环境 3.12 可导入 runner 模块。

    适用于需要临时导入 runner/tasks 下模块的测试。
    """
    to_mock = (
        "win32com",
        "win32com.client",
        "pythoncom",
        "pywintypes",
        "winreg",
        "win32gui",
        "win32con",
        "win32api",
    )
    originals = {name: sys.modules.get(name) for name in to_mock}
    for name in to_mock:
        sys.modules[name] = MagicMock()
    yield
    for name, mod in originals.items():
        if mod is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = mod
