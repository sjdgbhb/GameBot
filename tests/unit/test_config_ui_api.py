"""§4 Web 后端（config_ui）API 测试。"""

import json
import sys
import time

import pytest
from fastapi.testclient import TestClient

from GameBot.config.store import connect
from GameBot.config_ui import server
from GameBot.config_ui.launcher import ProcessManager


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """每测试独立临时库——server.db 每请求新建连接。"""
    dbfile = tmp_path / "test.db"
    conn = connect(dbfile)  # 预建 schema
    conn.close()
    monkeypatch.setattr(server, "db", lambda: connect(dbfile))
    # 每测试独立进程表，避免跨用例串扰
    monkeypatch.setattr(server, "process_manager", ProcessManager())
    return TestClient(server.app)


@pytest.fixture()
def seeded(client):
    """建账号+方案，返回 (account, profile_id)。"""
    assert client.post("/api/accounts", json={"nickname": "测试号", "float_y": 100}).status_code == 200
    r = client.post("/api/profiles", json={
        "name": "测试方案", "task": "endless.endless", "account": "测试号", "hero": ""})
    assert r.status_code == 200
    return "测试号", r.json()["id"]


class TestSchema:
    def test_schema_includes_new_field_without_code_change(self, client):
        """4.1 验证：TOML 加字段后 API 自动包含（lru_cache 按进程缓存，重启进程即生效）。"""
        r = client.get("/api/schema/endless.endless")
        assert r.status_code == 200
        fields = r.json()["fields"]
        assert "games" in fields and fields["games"]["type"] == "int"
        assert fields["difficulty"]["comment"]  # 注释提取

    def test_schema_unknown_task_404(self, client):
        assert client.get("/api/schema/nonexistent.nope").status_code == 404


class TestMergedTree:
    def test_tree_provenance_and_layer_events(self, client, seeded):
        """4.2：合并树 + provenance + 每层写入事件齐全。"""
        _acc, pid = seeded
        r = client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid})
        assert r.status_code == 200
        body = r.json()
        assert body["tree"]["war3"]["bind_mode"]  # 合并值
        assert body["prov"]  # 来源标注
        sources = {e["source"] for e in body["events"]}
        assert any("endless" in s for s in sources)  # 继承层事件
        # 无方案时也可查（纯继承链）
        r2 = client.get("/api/tree", params={"task": "endless.endless"})
        assert r2.status_code == 200 and r2.json()["tree"]


class TestPatchEditing:
    def test_write_visible_in_tree_delete_restores(self, client, seeded):
        """4.3：写入→合并视图可见→删除后还原继承值。"""
        _acc, pid = seeded
        scope = f"profile:{pid}"
        path = "war3.jiubing2.tasks.endless.endless.games"
        # 写入
        r = client.put("/api/override", json={"scope": scope, "path": path, "value": 3})
        assert r.status_code == 200 and r.json()["ok"]
        # 合并视图可见
        tree = client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid}).json()
        assert tree["tree"]["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["games"] == 3
        assert tree["overrides"]  # 激活补丁列出
        # 删除还原继承值
        client.request("DELETE", "/api/override", json={"scope": scope, "path": path})
        tree2 = client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid}).json()
        assert tree2["tree"]["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["games"] != 3

    def test_dangerous_field_flagged(self, client, seeded):
        """危险字段写入响应带 dangerous 标记（前端据此确认拦截）。"""
        _acc, pid = seeded
        r = client.put("/api/override", json={
            "scope": f"profile:{pid}", "path": "war3.bind_mode", "value": "background"})
        assert r.json()["dangerous"] is True
        r2 = client.put("/api/override", json={
            "scope": f"profile:{pid}", "path": "war3.jiubing2.tasks.endless.endless.games", "value": 5})
        assert r2.json()["dangerous"] is False

    def test_meta_endpoint_lists_dangerous(self, client):
        body = client.get("/api/meta").json()
        assert "war3.bind_mode" in body["dangerous_fields"]


class TestProfileManagement:
    def test_crud_and_copy(self, client, seeded):
        """4.4：方案 CRUD + 复制。"""
        acc, pid = seeded
        profiles = client.get("/api/profiles").json()
        assert any(p["id"] == pid for p in profiles)
        # 复制带补丁
        client.put("/api/override", json={
            "scope": f"profile:{pid}", "path": "war3.bind_mode", "value": "background"})
        r = client.post(f"/api/profiles/{pid}/copy", json={"name": "副本"})
        assert r.status_code == 200
        new_id = r.json()["id"]
        assert new_id != pid
        # 副本补丁独立存在
        ov = client.get("/api/tree", params={"task": "endless.endless", "profile_id": new_id}).json()["overrides"]
        assert any(o["path"] == "war3.bind_mode" for o in ov)
        # 改英雄、删除
        assert client.put(f"/api/profiles/{new_id}", json={"hero": "shaman"}).status_code == 200
        assert client.delete(f"/api/profiles/{new_id}").status_code == 200
        assert client.delete(f"/api/accounts/{acc}").status_code == 200

    def test_orphan_listing(self, client, seeded):
        """失效补丁列表端点。"""
        _acc, pid = seeded
        client.put("/api/override", json={
            "scope": f"profile:{pid}", "path": "nonexistent.deep.path", "value": 1})
        # 触发一次树加载以写回校验状态
        client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid})
        orphans = client.get("/api/overrides/orphans").json()
        assert isinstance(orphans, list)

    def test_export_import_roundtrip(self, client, seeded):
        """4.4：导出导入端点。"""
        acc, pid = seeded
        data = client.get("/api/export").json()
        assert any(a["nickname"] == acc for a in data["accounts"])
        assert any(p["id"] == pid for p in data["profiles"])
        # 导入（keep 冲突策略）不报错且有统计
        r = client.post("/api/import", json={"data": data, "conflict": "keep"})
        assert r.status_code == 200 and r.json()["ok"]


class TestLaunchIntegration:
    FAKE_CMD = [sys.executable, "-c", "import time; time.sleep(30)"]

    def test_launch_status_stop(self, client, seeded, monkeypatch):
        """4.5：启动→状态可查→停止（假命令，非实机）。"""
        _acc, pid = seeded
        pm = server.process_manager
        orig = pm.launch

        def fake_launch(profile_id, name, task, cmd_override=None):
            return orig(profile_id, name, task, cmd_override=self.FAKE_CMD)
        monkeypatch.setattr(pm, "launch", fake_launch)
        r = client.post("/api/launch", json={"profile_id": pid})
        assert r.status_code == 200, r.text
        assert r.json()["running"] is True
        # 状态查询
        s = client.get(f"/api/processes/{pid}").json()
        assert s["running"] is True and s["pid"] > 0
        assert any(p["profile_id"] == pid for p in client.get("/api/processes").json())
        # 停止
        st = client.post(f"/api/stop/{pid}").json()
        assert st["running"] is False

    def test_launch_unknown_profile_404(self, client):
        assert client.post("/api/launch", json={"profile_id": 9999}).status_code == 404

    def test_duplicate_launch_rejected(self, client, seeded, monkeypatch):
        _acc, pid = seeded
        pm = server.process_manager
        orig = pm.launch

        def fake_launch(profile_id, name, task, cmd_override=None):
            return orig(profile_id, name, task, cmd_override=self.FAKE_CMD)
        monkeypatch.setattr(pm, "launch", fake_launch)
        client.post("/api/launch", json={"profile_id": pid})
        r2 = client.post("/api/launch", json={"profile_id": pid})
        assert r2.status_code == 400
        client.post(f"/api/stop/{pid}")
