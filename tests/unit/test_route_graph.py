"""路线图渲染测试：真实配置烟测 + CLI 输出分支。"""

from GameBot.runner.business.war3.jiubing2.entity_registry import EntityRegistry
from GameBot.runner.business.war3.jiubing2.route_graph import main, render_mermaid


def test_render_mermaid_full_config():
    """由真实实体注册表渲染完整图，覆盖场景/传送/物品/会话/图例分支。"""
    text = render_mermaid(EntityRegistry.load_all())

    assert text.startswith("flowchart LR\n")
    assert 'L_kk_room["KK房间 kk_room"]' in text
    assert 'W_ingame(["局内任意 ingame.*"])' in text
    assert 'subgraph SG_menethil["米奈希尔 menethil"]' in text
    assert "传送圈" in text
    assert "右键传送" in text
    assert "枢纽" in text
    assert "米奈希尔传送卷轴" in text
    assert "subgraph LG[图例]" in text
    assert text.endswith("\n")


def test_main_stdout(capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    assert out.startswith("flowchart LR\n")
    assert "subgraph LG[图例]" in out


def test_main_write_file(tmp_path, capsys):
    out_path = tmp_path / "routes.mmd"
    assert main(["-o", str(out_path)]) == 0
    assert out_path.read_text(encoding="utf-8").startswith("flowchart LR\n")
    assert f"已写出 {out_path}" in capsys.readouterr().out


def test_main_usage_error(capsys):
    assert main(["unexpected"]) == 2
    assert "用法" in capsys.readouterr().err

    assert main(["-o"]) == 2
    assert "用法" in capsys.readouterr().err
