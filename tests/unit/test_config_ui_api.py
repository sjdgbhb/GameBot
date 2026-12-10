"""§4 Web 后端（config_ui）API 测试。"""

import sys

import pytest
from fastapi.testclient import TestClient

from GameBot.config.store import connect, create_profile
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
    r = client.post(
        "/api/profiles", json={"name": "测试方案", "task": "endless.endless", "account": "测试号", "hero": ""}
    )
    assert r.status_code == 200
    return "测试号", r.json()["id"]


class TestSchema:
    def test_schema_includes_new_field_without_code_change(self, client):
        """4.1 验证：YAML 加字段后 API 自动包含（lru_cache 按进程缓存，重启进程即生效）。"""
        r = client.get("/api/schema/endless.endless")
        assert r.status_code == 200
        fields = r.json()["fields"]
        assert "loop.count" in fields and fields["loop.count"]["type"] == "int"
        assert fields["difficulty"]["comment"]  # 注释提取

    def test_schema_unknown_task_404(self, client):
        assert client.get("/api/schema/nonexistent.nope").status_code == 404


class TestSnapshot:
    def test_atomic_tasks_expose_chinese_names(self, client):
        """原子任务编排只存 key，但配置器快照必须补中文显示名。"""
        r = client.get("/api/snapshot")
        assert r.status_code == 200
        atomic = r.json()["tasks"]["personal"]["view"]["orchestration"]["atomic_tasks"]
        names = {a["key"]: a.get("name") for a in atomic}
        assert names["venomous_snake"] == "毒蛇"
        assert names["snake_egg"] == "蛇蛋"
        assert names["little_flame_snake"] == "小炎蛇（LV4）"
        # 独立风龙任务也必须进快照；否则前端分组会退化成 wind_dragon 英文 key
        assert r.json()["tasks"]["wind_dragon"]["view"]["name"] == "风龙挂机"
        # 节日活动模板用户可读名：分类是“节日活动”，模板自身叫“声望钓鱼”
        assert r.json()["tasks"]["ingame_special"]["view"]["name"] == "声望钓鱼"
        assert r.json()["tasks"]["fishing_planning"]["view"]["name"] == "钓鱼规划"
        # 原子任务目录暴露场景与默认路线，供声望/圣痕编排按城市过滤替换任务
        catalog = {a["key"]: a for a in r.json()["atomic_tasks"]}
        assert catalog["blackstone_gate_harassment"]["scene_key"] == "blackstone_city"
        assert catalog["blackstone_gate_harassment"]["route"] == "blackstone_gate_harassment"
        assert catalog["swift_beast"]["scene_key"] == "forest_city"
        # 声望编排按城市声明可选任务方案；没有这些键就无法在 UI 切换组合
        rep_view = r.json()["tasks"]["daily_reputation"]["view"]["orchestration"]
        blackstone_variants = {v["key"]: v for v in rep_view["blackstone"]["variants"]}
        assert rep_view["blackstone"]["selected"] == "gate_harassment"
        assert [a["key"] for a in blackstone_variants["gate_harassment"]["atomic_tasks"]] == [
            "blackstone_gate_harassment"
        ]
        assert [a["key"] for a in blackstone_variants["mining_demolition"]["atomic_tasks"]] == [
            "crystal_mining",
            "quick_demolition",
        ]
        forest_variants = {v["key"]: v for v in rep_view["forest"]["variants"]}
        assert rep_view["forest"]["selected"] == "swift_beast"
        assert [a["key"] for a in forest_variants["swift_beast"]["atomic_tasks"]] == ["swift_beast"]
        stig_view = r.json()["tasks"]["upgrade_stigmata"]["view"]
        assert stig_view["opportunity"]["atomic_task"] == "blackstone_gate_harassment"
        assert stig_view["opportunity"]["route"] == "blackstone_gate_harassment"


class TestSystemSettings:
    def test_clear_claim_cache_endpoint(self, client, monkeypatch):
        """系统设置清理窗口认领缓存 API：只调用缓存清理，不触碰用户库。"""
        calls = []

        def fake_clear(paths):
            calls.append(paths)
            return ["C:/tmp/GameBot/cache/claim_registry.json"]

        monkeypatch.setattr(server, "clear_claim_cache_files", fake_clear)
        r = client.post("/api/system/clear-claim-cache")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ok"] is True and body["count"] == 1
        assert body["deleted"] == ["C:/tmp/GameBot/cache/claim_registry.json"]
        assert calls == [[]]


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
        path = "war3.jiubing2.tasks.endless.endless.loop.count"
        # 写入
        r = client.put("/api/override", json={"scope": scope, "path": path, "value": 3})
        assert r.status_code == 200 and r.json()["ok"]
        # 合并视图可见
        tree = client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid}).json()
        assert tree["tree"]["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["loop"]["count"] == 3
        assert tree["overrides"]  # 激活补丁列出
        # 删除还原继承值
        client.request("DELETE", "/api/override", json={"scope": scope, "path": path})
        tree2 = client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid}).json()
        assert tree2["tree"]["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["loop"]["count"] != 3

    def test_dangerous_field_flagged(self, client, seeded):
        """危险字段写入响应带 dangerous 标记（前端据此确认拦截）。"""
        _acc, pid = seeded
        r = client.put(
            "/api/override", json={"scope": f"profile:{pid}", "path": "war3.bind_mode", "value": "background"}
        )
        assert r.json()["dangerous"] is True
        r2 = client.put(
            "/api/override",
            json={"scope": f"profile:{pid}", "path": "war3.jiubing2.tasks.endless.endless.loop.count", "value": 5},
        )
        assert r2.json()["dangerous"] is False

    def test_planview_save_writes_canonical_loop_patch(self, client, seeded):
        """配置 UI 保存链路：编辑嵌套 loop.count 后补丁路径保持 canonical。"""
        _acc, pid = seeded
        pv = client.get("/api/planview", params={"profile_id": pid}).json()
        view = dict(pv["view"])
        view["loop"] = {**view.get("loop", {}), "count": 9}
        r = client.post(
            "/api/planview/save",
            json={"profile_id": pid, "view": view, "hero": pv["hero"], "globals": pv["globals"]},
        )
        assert r.status_code == 200, r.text
        overrides = client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid}).json()["overrides"]
        assert any(o["path"] == "war3.jiubing2.tasks.endless.endless.loop.count" for o in overrides)

    def test_meta_endpoint_lists_dangerous(self, client):
        body = client.get("/api/meta").json()
        assert "war3.bind_mode" in body["dangerous_fields"]

    def test_reputation_variant_selection_roundtrip(self, client):
        """每日声望城市方案选择作为标量补丁落库，重载后仍选中组合方案。"""
        client.post("/api/accounts", json={"nickname": "声望方案号", "float_y": 100})
        created = client.post(
            "/api/profiles",
            json={
                "name": "声望方案",
                "task": "reputation.daily_reputation",
                "account": "声望方案号",
                "hero": "paladin",
            },
        )
        assert created.status_code == 200, created.text
        pid = created.json()["id"]
        pv = client.get("/api/planview", params={"profile_id": pid}).json()

        view = dict(pv["view"])
        view["orchestration"] = dict(view.get("orchestration", {}))
        view["orchestration"]["blackstone"] = dict(view["orchestration"]["blackstone"])
        view["orchestration"]["blackstone"]["selected"] = "mining_demolition"
        saved = client.post(
            "/api/planview/save",
            json={"profile_id": pid, "view": view, "hero": pv["hero"], "globals": pv["globals"]},
        )
        assert saved.status_code == 200, saved.text
        assert any(p.endswith(".orchestration.blackstone.selected") for p in saved.json()["written"])

        reloaded = client.get("/api/planview", params={"profile_id": pid})
        assert reloaded.status_code == 200, reloaded.text
        assert reloaded.json()["view"]["orchestration"]["blackstone"]["selected"] == "mining_demolition"

    def test_upgrade_stigmata_crystal_mining_leader_roundtrip_uses_movement_facts(self, client):
        """机会任务换水晶矿区负责人后，圣痕往返点由移动事实按任务NPC动态派生。"""
        client.post("/api/accounts", json={"nickname": "圣痕方案号", "float_y": 100})
        created = client.post(
            "/api/profiles",
            json={"name": "圣痕方案", "task": "others.upgrade_stigmata", "account": "圣痕方案号", "hero": "paladin"},
        )
        assert created.status_code == 200, created.text
        pid = created.json()["id"]
        pv = client.get("/api/planview", params={"profile_id": pid}).json()

        view = dict(pv["view"])
        view["opportunity"] = dict(view.get("opportunity", {}))
        view["opportunity"]["atomic_task"] = "crystal_mining"
        view["opportunity"]["route"] = "crystal_mining"
        saved = client.post(
            "/api/planview/save",
            json={"profile_id": pid, "view": view, "hero": pv["hero"], "globals": pv["globals"]},
        )
        assert saved.status_code == 200, saved.text

        reloaded = client.get("/api/planview", params={"profile_id": pid})
        assert reloaded.status_code == 200, reloaded.text
        view2 = reloaded.json()["view"]
        assert view2["opportunity"]["atomic_task"] == "crystal_mining"
        assert view2["opportunity"]["route"] == "crystal_mining"
        assert "route" not in view2
        assert view2["points"][0]["coords"] == [1196, 339]
        assert view2["points"][1]["coords"] == [972, 404]

    def test_ingame_special_selected_hero_has_valid_skill_patch_target(self, client):
        """声望钓鱼无原生英雄但可选择英雄；技能池补丁必须落在有效继承链路径。"""
        client.post("/api/accounts", json={"nickname": "声望测试号", "float_y": 100})
        created = client.post(
            "/api/profiles",
            json={
                "name": "声望钓鱼测试",
                "task": "festival.ingame_special",
                "account": "声望测试号",
                "hero": "paladin",
            },
        )
        assert created.status_code == 200, created.text
        pid = created.json()["id"]
        pv = client.get("/api/planview", params={"profile_id": pid}).json()
        assert pv["hero"]["name"] == "圣骑士"
        assert pv["hero"]["skills"]  # 注入英雄池后路线技能才能解析
        assert "skills" in pv["base_view"]

        view = dict(pv["view"])
        view["skills"] = [{"skill": "降临"}]
        saved = client.post(
            "/api/planview/save",
            json={"profile_id": pid, "view": view, "hero": pv["hero"], "globals": pv["globals"]},
        )
        assert saved.status_code == 200, saved.text
        tree = client.get("/api/tree", params={"task": "festival.ingame_special", "profile_id": pid}).json()
        assert any(o["path"].endswith(".skills") for o in tree["overrides"])
        assert not [o for o in tree["orphans"] if o["scope"] == f"profile:{pid}"]


class TestProfileManagement:
    def test_crud_and_copy(self, client, seeded):
        """4.4：方案 CRUD + 复制。"""
        acc, pid = seeded
        profiles = client.get("/api/profiles").json()
        assert any(p["id"] == pid for p in profiles)
        # 复制带补丁
        client.put("/api/override", json={"scope": f"profile:{pid}", "path": "war3.bind_mode", "value": "background"})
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

    def test_protected_accounts_are_readonly(self, client):
        """真实用户账号冻结：配置/方案/补丁/启动写操作全部由后端拒绝。"""
        assert client.post("/api/accounts", json={"nickname": "善木木", "float_y": 100}).status_code == 200
        conn = server.db()
        pid = create_profile(conn, "多局无尽", "endless.endless", "善木木", "")
        conn.close()

        create = client.post(
            "/api/profiles", json={"name": "新任务", "task": "endless.endless", "account": "善木木", "hero": ""}
        )
        assert create.status_code == 403
        assert client.put("/api/accounts/善木木", json={"float_y": 120, "note": ""}).status_code == 403
        assert client.delete("/api/accounts/善木木").status_code == 403
        assert client.post(f"/api/profiles/{pid}/copy", json={"name": "副本"}).status_code == 403
        assert client.put(f"/api/profiles/{pid}", json={"name": "改名"}).status_code == 403
        assert client.delete(f"/api/profiles/{pid}").status_code == 403
        assert client.post("/api/launch", json={"profile_id": pid}).status_code == 403
        assert (
            client.put(
                "/api/override", json={"scope": f"profile:{pid}", "path": "war3.bind_mode", "value": "background"}
            ).status_code
            == 403
        )

        pv = client.get("/api/planview", params={"profile_id": pid}).json()
        save = client.post(
            "/api/planview/save",
            json={"profile_id": pid, "view": pv["view"], "hero": pv["hero"], "globals": pv["globals"]},
        )
        assert save.status_code == 403

    def test_profile_display_name_normalizes_legacy_generated_name(self, client):
        """旧变体迁移名只在存储层保留，接口展示名归一为任务中文名。"""
        client.post("/api/accounts", json={"nickname": "测试甲", "float_y": 100})
        r = client.post(
            "/api/profiles",
            json={"name": "endless_测试甲", "task": "endless.endless", "account": "测试甲", "hero": ""},
        )
        assert r.status_code == 200, r.text
        rows = client.get("/api/profiles").json()
        row = next(p for p in rows if p["id"] == r.json()["id"])
        assert row["name"] == "endless_测试甲"
        assert row["display_name"] == "多局无尽"

    def test_duplicate_visible_profile_name_rejected(self, client):
        """同账号同任务下禁止创建/重命名出页面显示完全相同的方案。"""
        client.post("/api/accounts", json={"nickname": "测试乙", "float_y": 100})
        payload = {"name": "刷装备", "task": "others.patrol_loot", "account": "测试乙", "hero": ""}
        r1 = client.post("/api/profiles", json=payload)
        assert r1.status_code == 200, r1.text
        r2 = client.post("/api/profiles", json=payload)
        assert r2.status_code == 409
        assert "已存在同名任务" in r2.json()["detail"]

        # 同一玩家跨任务也不允许同名：任务名是玩家下的唯一标记
        cross = client.post(
            "/api/profiles",
            json={"name": "刷装备", "task": "others.fishing", "account": "测试乙", "hero": ""},
        )
        assert cross.status_code == 409

        # 旧英文自动名的显示名也参与防重：不能借存储名差异制造两行一样的“多局无尽”
        client.post("/api/accounts", json={"nickname": "测试丙", "float_y": 100})
        legacy = client.post(
            "/api/profiles",
            json={"name": "endless_测试丙", "task": "endless.endless", "account": "测试丙", "hero": ""},
        )
        assert legacy.status_code == 200, legacy.text
        dup = client.post(
            "/api/profiles",
            json={"name": "多局无尽", "task": "endless.endless", "account": "测试丙", "hero": ""},
        )
        assert dup.status_code == 409

    def test_rename_profile_and_reject_duplicate_name(self, client, seeded):
        acc, pid = seeded
        r = client.put(f"/api/profiles/{pid}", json={"name": "善木木主任务"})
        assert r.status_code == 200, r.text
        row = next(p for p in client.get("/api/profiles").json() if p["id"] == pid)
        assert row["name"] == "善木木主任务"

        other = client.post(
            "/api/profiles",
            json={"name": "另一个方案", "task": "endless.endless", "account": acc, "hero": ""},
        )
        assert other.status_code == 200, other.text
        dup = client.put(f"/api/profiles/{other.json()['id']}", json={"name": "善木木主任务"})
        assert dup.status_code == 409

    def test_copy_profile_allocates_unique_copy_names(self, client, seeded):
        _acc, pid = seeded
        r1 = client.post(f"/api/profiles/{pid}/copy", json={"name": "测试方案 副本"})
        r2 = client.post(f"/api/profiles/{pid}/copy", json={"name": "测试方案 副本"})
        assert r1.status_code == 200 and r2.status_code == 200
        assert r1.json()["name"] == "测试方案 副本"
        assert r2.json()["name"] == "测试方案 副本2"

    def test_orphan_listing(self, client, seeded):
        """失效补丁列表端点。"""
        _acc, pid = seeded
        client.put("/api/override", json={"scope": f"profile:{pid}", "path": "nonexistent.deep.path", "value": 1})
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


class TestPlanviewKkBindBoundary:
    def create_profile(self, client, name: str, task: str) -> int:
        nickname = "边界号_" + task.replace(".", "_")
        assert client.post("/api/accounts", json={"nickname": nickname, "float_y": 100}).status_code == 200
        r = client.post("/api/profiles", json={"name": name, "task": task, "account": nickname, "hero": ""})
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def test_planview_exposes_kk_bind_only_for_full_kk_task(self, client):
        """endless 含完整 KK 返回 kk_bind_mode；fishing 仅 hotkeys 不返回。"""
        endless_pid = self.create_profile(client, "多局方案", "endless.endless")
        fishing_pid = self.create_profile(client, "钓鱼方案", "others.fishing")

        endless_pv = client.get("/api/planview", params={"profile_id": endless_pid}).json()
        fishing_pv = client.get("/api/planview", params={"profile_id": fishing_pid}).json()
        assert "kk_bind_mode" in endless_pv["globals"]
        assert "kk_bind_mode" in endless_pv["base_globals"]
        assert "kk_bind_mode" not in fishing_pv["globals"]
        assert "kk_bind_mode" not in fishing_pv["base_globals"]

    def test_save_ignores_manual_kk_bind_for_ingame_task(self, client):
        """无完整 KK 闭包任务即使手工携带 kk_bind_mode 也不写补丁。"""
        pid = self.create_profile(client, "钓鱼方案", "others.fishing")
        pv = client.get("/api/planview", params={"profile_id": pid}).json()
        globals_payload = dict(pv["globals"])
        globals_payload["kk_bind_mode"] = "background"
        r = client.post(
            "/api/planview/save",
            json={"profile_id": pid, "view": pv["view"], "hero": pv["hero"], "globals": globals_payload},
        )
        assert r.status_code == 200, r.text
        assert "kk.bind_mode" not in r.json()["written"]
        ovs = client.get("/api/tree", params={"task": "others.fishing", "profile_id": pid}).json()["overrides"]
        assert not any(o["path"] == "kk.bind_mode" for o in ovs)


class TestLaunchIntegration:
    FAKE_CMD = [sys.executable, "-c", "import time; time.sleep(30)"]

    def test_launch_status_stop(self, client, seeded, monkeypatch):
        """4.5：启动→状态可查→停止（假命令，非实机）。"""
        _acc, pid = seeded
        pm = server.process_manager
        orig = pm.launch

        def fake_launch(profile_id, name, task, cmd_override=None, extra_args=None):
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

    def test_launch_command_extra_args_only_when_requested(self):
        """launcher 支持 argv 附加参数；未提供时命令保持原样。"""
        pm = ProcessManager()
        baseline = pm.command_for("测试方案", "others.fishing_planning")
        with_extra = pm.command_for("测试方案", "others.fishing_planning", extra_args=["--at-tag", "fishing_spot"])
        legacy_fishing = pm.command_for("旧钓鱼方案", "others.fishing")

        assert legacy_fishing[-2:] == ["--profile", "旧钓鱼方案"]
        assert baseline[-2:] == ["--profile", "测试方案"]
        assert with_extra[-4:] == ["--profile", "测试方案", "--at-tag", "fishing_spot"]

    def test_launch_api_forwards_extra_args(self, client, seeded, monkeypatch):
        _acc, pid = seeded
        pm = server.process_manager
        orig = pm.launch
        captured = {}

        def fake_launch(profile_id, name, task, cmd_override=None, extra_args=None):
            captured["extra_args"] = extra_args
            return orig(profile_id, name, task, cmd_override=self.FAKE_CMD, extra_args=extra_args)

        monkeypatch.setattr(pm, "launch", fake_launch)
        r = client.post("/api/launch", json={"profile_id": pid, "extra_args": ["--at-tag", "fishing_spot"]})
        assert r.status_code == 200, r.text
        assert captured["extra_args"] == ["--at-tag", "fishing_spot"]
        client.post(f"/api/stop/{pid}")

    def test_launch_unknown_profile_404(self, client):
        assert client.post("/api/launch", json={"profile_id": 9999}).status_code == 404

    def test_duplicate_launch_rejected(self, client, seeded, monkeypatch):
        _acc, pid = seeded
        pm = server.process_manager
        orig = pm.launch

        def fake_launch(profile_id, name, task, cmd_override=None, extra_args=None):
            return orig(profile_id, name, task, cmd_override=self.FAKE_CMD)

        monkeypatch.setattr(pm, "launch", fake_launch)
        client.post("/api/launch", json={"profile_id": pid})
        r2 = client.post("/api/launch", json={"profile_id": pid})
        assert r2.status_code == 400
        client.post(f"/api/stop/{pid}")

    def test_running_profile_and_account_delete_rejected(self, client, seeded, monkeypatch):
        """运行中任务禁止删除；账号级联删除也必须先停止，避免留下失控进程。"""
        acc, pid = seeded
        pm = server.process_manager
        orig = pm.launch

        def fake_launch(profile_id, name, task, cmd_override=None, extra_args=None):
            return orig(profile_id, name, task, cmd_override=self.FAKE_CMD)

        monkeypatch.setattr(pm, "launch", fake_launch)
        assert client.post("/api/launch", json={"profile_id": pid}).status_code == 200
        r = client.delete(f"/api/profiles/{pid}")
        assert r.status_code == 409
        assert "请先停止" in r.json()["detail"]
        r_acc = client.delete(f"/api/accounts/{acc}")
        assert r_acc.status_code == 409
        client.post(f"/api/stop/{pid}")
        assert client.delete(f"/api/profiles/{pid}").status_code == 200


class TestRouteManagementApi:
    EXEC_CONTENT = {
        "scene": "endless",
        "purpose": "test",
        "points": [
            {
                "desc": "点1",
                "anchor": "endless.endless_main_p01",
                "offset": [0, 0],
                "time": 1,
                "walk_mode": 0,
                "actions": [],
            }
        ],
    }

    def create_user_route(self, client, route_id="user_exec", name="用户执行路线"):
        r = client.post(
            "/api/routes",
            json={"id": route_id, "name": name, "type": "execution", "content": self.EXEC_CONTENT},
        )
        assert r.status_code == 201, r.text
        return route_id

    def test_zero_reference_route_can_delete(self, client):
        """4.1/4.2：零引用路线引用计数为 0，可直接删除。"""
        rid = self.create_user_route(client)
        refs = client.get(f"/api/routes/{rid}/references").json()
        assert refs["count"] == 0 and refs["references"] == []
        assert client.delete(f"/api/routes/{rid}").status_code == 200
        assert client.get(f"/api/routes/{rid}").status_code == 404

    def test_multiple_references_reverse_lookup_and_delete_guard(self, client):
        """4.1/4.2：方案级/任务级多引用均可反查，删除保护列出引用方。"""
        assert client.post("/api/accounts", json={"nickname": "A", "float_y": 100}).status_code == 200
        ids = []
        for name in ("方案一", "方案二"):
            r = client.post("/api/profiles", json={"name": name, "task": "endless.endless", "account": "A", "hero": ""})
            ids.append(r.json()["id"])
        rid = self.create_user_route(client)
        path = "war3.jiubing2.tasks.endless.endless.route"
        for pid in ids:
            assert (
                client.put("/api/override", json={"scope": f"profile:{pid}", "path": path, "value": rid}).status_code
                == 200
            )
        assert (
            client.put("/api/override", json={"scope": "task:endless.endless", "path": path, "value": rid}).status_code
            == 200
        )

        refs = client.get(f"/api/routes/{rid}/references").json()
        assert refs["count"] == 3
        labels = [x["label"] for x in refs["references"]]
        assert any("方案一" in x for x in labels) and any("方案二" in x for x in labels)
        assert any("任务级补丁" in x for x in labels)

        r = client.delete(f"/api/routes/{rid}")
        assert r.status_code == 409
        detail = r.json()["detail"]
        assert detail["count"] == 3 and len(detail["references"]) == 3

    def test_system_route_reference_and_readonly(self, client):
        """系统路线可反查继承后的任务引用，但禁止编辑/删除。"""
        refs = client.get("/api/routes/endless_main/references").json()
        assert refs["count"] >= 1
        assert any(x["kind"] == "system_task" and x["task"] == "endless.endless" for x in refs["references"])
        assert client.put("/api/routes/endless_main", json={"name": "改名"}).status_code == 403
        assert client.delete("/api/routes/endless_main").status_code == 403

    def test_fork_copies_template_and_switches_profile_reference(self, client, seeded):
        """4.4：fork 复制模板内容，并自动把调用方案 route 补丁切到新用户路线。"""
        _acc, pid = seeded
        r = client.post(
            "/api/routes/fork",
            json={"source_id": "endless_main", "id": "my_endless", "name": "我的无尽路线", "profile_id": pid},
        )
        assert r.status_code == 201, r.text
        assert r.json()["patch"] == {
            "scope": f"profile:{pid}",
            # endless.endless 自身没有 route 键，原生持有者是继承链上的 endless_single；
            # 必须落到该节点，否则补丁会因路径不存在而 orphaned、引用实际不生效。
            "path": "war3.jiubing2.tasks.endless.endless_single.route",
            "value": "my_endless",
        }
        row = client.get("/api/routes/my_endless").json()
        assert row["type"] == "execution" and row["content"]["points"]
        refs = client.get("/api/routes/my_endless/references").json()
        assert refs["count"] == 1 and refs["references"][0]["profile"] == "测试方案"
        pv = client.get("/api/planview", params={"profile_id": pid}).json()
        assert pv["route"]["id"] == "my_endless"

    def test_set_profile_route_uses_native_chain_node(self, client, seeded):
        """空白创建后的引用切换同样落到原生 route 持有节点，且立即生效。"""
        _acc, pid = seeded
        rid = self.create_user_route(client, route_id="blank_exec", name="空白路线")
        r = client.put(f"/api/profiles/{pid}/route", json={"route_id": rid})
        assert r.status_code == 200, r.text
        assert r.json()["patch"]["path"] == "war3.jiubing2.tasks.endless.endless_single.route"
        pv = client.get("/api/planview", params={"profile_id": pid}).json()
        assert pv["route"]["id"] == rid
        assert pv["route"]["content"]["points"][0]["desc"] == "点1"

    def test_create_conflict_and_content_validation(self, client):
        """命名唯一性与类型化内容结构在 API 层返回明确错误。"""
        r = client.post(
            "/api/routes",
            json={"id": "endless_main", "name": "撞名", "type": "execution", "content": self.EXEC_CONTENT},
        )
        assert r.status_code == 409
        r2 = client.post(
            "/api/routes",
            json={"id": "bad_nav", "name": "坏导航", "type": "navigation", "content": {"points": []}},
        )
        assert r2.status_code == 422


    def test_route_list_contains_only_work_tracks(self, client):
        """5.1：路线管理列表只暴露作业轨迹；场景移动事实不混入。"""
        data = client.get("/api/routes").json()
        rows = data["system"] + data["user"]
        assert rows and all(r["type"] == "execution" for r in rows)
        assert any(r["id"] == "endless_main" for r in rows)
        assert not any("." in r["id"] for r in rows)

    def test_execution_route_rejects_inline_absolute_coords(self, client):
        """5.2：作业轨迹编辑保存禁止回流绝对坐标。"""
        content = {
            "scene": "endless",
            "points": [{"desc": "坏点", "anchor": "endless.endless_main_p01", "coords": [1, 2]}],
        }
        r = client.post(
            "/api/routes",
            json={"id": "bad_exec", "name": "坏执行", "type": "execution", "content": content},
        )
        assert r.status_code == 422
        assert "禁止编辑绝对坐标" in r.json()["detail"]

    def test_personal_has_no_single_route_and_shared_snake_refs(self, client):
        """个人成就是组合编排：不暴露单一路线；毒蛇路线引用方只有毒蛇/蛇蛋原子任务。"""
        assert client.post("/api/accounts", json={"nickname": "成就号", "float_y": 100}).status_code == 200
        r = client.post(
            "/api/profiles",
            json={"name": "成就方案", "task": "achievements.personal", "account": "成就号", "hero": ""},
        )
        assert r.status_code == 200, r.text
        pv = client.get("/api/planview", params={"profile_id": r.json()["id"]}).json()
        assert pv["route"] is None
        assert "route" not in pv["view"]
        assert "points" not in pv["view"]
        assert [a["key"] for a in pv["view"]["orchestration"]["atomic_tasks"]] == [
            "venomous_snake",
            "snake_egg",
            "little_flame_snake",
        ]

        refs = client.get("/api/routes/venomous_snake/references").json()
        system_tasks = {x["task"] for x in refs["references"] if x["kind"] == "system_task"}
        assert system_tasks == {"atomic.venomous_snake", "atomic.snake_egg"}

    def test_planview_exposes_route_entity_and_save_never_writes_points_patch(self, client, seeded):
        """5.2：planview 提供路线实体/候选；保存时 points 注入产物绝不落任务补丁。"""
        _acc, pid = seeded
        pv = client.get("/api/planview", params={"profile_id": pid}).json()
        assert pv["route"]["id"] == "endless_main"
        assert any(r["id"] == "endless_main" for r in pv["route_options"])
        view = dict(pv["view"])
        view["points"] = []  # 模拟旧前端/手工请求试图回写点阵
        r = client.post(
            "/api/planview/save", json={"profile_id": pid, "view": view, "hero": pv["hero"], "globals": pv["globals"]}
        )
        assert r.status_code == 200, r.text
        ovs = client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid}).json()["overrides"]
        assert not any(o["path"].endswith(".points") for o in ovs)

    def test_route_reference_saved_as_reference_patch(self, client, seeded):
        """5.2：切换路线选择只写 .route 引用补丁。"""
        _acc, pid = seeded
        content = {
            "scene": "endless",
            "purpose": "test",
            "points": [{"desc": "用户点", "anchor": "endless.endless_main_p01", "offset": [0, 0], "time": 1}],
        }
        assert (
            client.post(
                "/api/routes", json={"id": "ui_route", "name": "UI路线", "type": "execution", "content": content}
            ).status_code
            == 201
        )
        pv = client.get("/api/planview", params={"profile_id": pid}).json()
        view = dict(pv["view"])
        view["route"] = "ui_route"
        r = client.post(
            "/api/planview/save", json={"profile_id": pid, "view": view, "hero": pv["hero"], "globals": pv["globals"]}
        )
        assert r.status_code == 200, r.text
        ovs = client.get("/api/tree", params={"task": "endless.endless", "profile_id": pid}).json()["overrides"]
        hit = [o for o in ovs if o["path"].endswith(".route")]
        assert hit and hit[0]["value"] == "ui_route"
        pv2 = client.get("/api/planview", params={"profile_id": pid}).json()
        assert pv2["route"]["id"] == "ui_route" and pv2["route"]["content"] == content
