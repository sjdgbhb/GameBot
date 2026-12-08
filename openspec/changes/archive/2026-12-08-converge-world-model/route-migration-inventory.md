# 路线/移动事实迁移盘点清单

> 生成日期：2026-12-07。
>
> 用户已确认：两条 upgrade_stigmata 路线迁移为移动事实并删除路线实体；作业轨迹点位全部锚点化；补建无尽/奇异之地/破碎荒漠场景事实；black_magic 末点 NPC 改为德鲁伊大祭司。

## 1. 路线文件分类

| 路线文件 | 名称 | scene | purpose | 点数 | 内联坐标点 | 分类 | 说明 |
|---|---|---|---|---:|---:|---|---|
| `black_magic.yaml` | 黑魔 | `forest_city` | `atomic` | 2 | 2 | 保留为作业轨迹 | 黑魔杀怪点需新增锚点；NPC 附近点改用现有 NPC 锚点+偏移。用户已确认末点应改为德鲁伊大祭司（black_magic_grid 所在锚点） |
| `blackstone_gate_harassment.yaml` | 城门骚扰 | `blackstone_city` | `atomic` | 10 | 10 | 保留为作业轨迹 | 10 个路径/杀怪点均需锚点化；守卫队长末点用现有锚点+偏移 |
| `crystal_mining.yaml` | 水晶矿区 | `blackstone_city` | `atomic` | 2 | 2 | 保留为作业轨迹 | 矿区杀怪点需新增锚点；负责人末点用现有锚点+偏移 |
| `endless_main.yaml` | 无尽主线 | `缺失` | `endless` | 21 | 21 | 保留为作业轨迹 | 无尽刷怪循环是作业轨迹；但路线缺 scene，且当前无无尽地图场景文件/锚点体系，需先补场景事实 |
| `little_flame_snake.yaml` | 小炎蛇（LV4） | `kami_village` | `atomic` | 3 | 3 | 保留为作业轨迹 | 入口/小炎蛇点需新增锚点；杰菲特末点用现有锚点+偏移 |
| `patrol_shattered_desert.yaml` | 刷装备·破碎荒漠 | `缺失` | `patrol` | 5 | 5 | 保留为作业轨迹 | 破碎荒漠巡逻轨迹；缺 scene，需补破碎荒漠/对应副本地图场景事实与锚点 |
| `patrol_strange_land_left.yaml` | 刷装备·奇异之地（左） | `缺失` | `patrol` | 4 | 4 | 保留为作业轨迹 | 奇异之地左侧巡逻轨迹；缺 scene，需补奇异之地场景事实与锚点 |
| `patrol_strange_land_right.yaml` | 刷装备·奇异之地（右） | `缺失` | `patrol` | 9 | 9 | 保留为作业轨迹 | 奇异之地右侧巡逻轨迹；缺 scene，需补奇异之地场景事实与锚点 |
| `swift_beast.yaml` | 迅猛野兽 | `forest_city` | `atomic` | 2 | 2 | 保留为作业轨迹 | 迅猛野兽点需新增锚点；狄安娜末点用现有锚点+偏移 |
| `swift_beast_black_magic.yaml` | 迅猛野兽+黑魔 | `forest_city` | `atomic` | 3 | 3 | 保留为作业轨迹 | 组合杀怪轨迹；迅猛野兽/黑魔区域需新增锚点；狄安娜末点用现有锚点+偏移 |
| `upgrade_stigmata.yaml` | 升级圣痕 | `blackstone_city` | `stigmata_transfer` | 2 | 2 | 迁移为移动事实后删除路线实体 | 内容是从守卫队长到圣痕 NPC 再返回，属于纯导航/交接转移，不是作业轨迹；应迁移为 blackstone_city 内 guard_captain ↔ stigmata 移动事实 |
| `upgrade_stigmata_crystal_mining_leader.yaml` | 升级圣痕（水晶矿区负责人） | `blackstone_city` | `stigmata_transfer` | 2 | 2 | 迁移为移动事实后删除路线实体 | 内容是从水晶矿区负责人到圣痕 NPC 再返回，属于纯导航/交接转移；应迁移为 blackstone_city 内 crystal_mining_leader ↔ stigmata 移动事实 |
| `venomous_snake.yaml` | 毒蛇 | `kami_village` | `atomic` | 10 | 10 | 保留为作业轨迹 | 农场区域与多个毒蛇点需锚点化；杰菲特末点用现有锚点+偏移 |

## 2. scenes/*.yaml 现有移动事实

| 场景文件 | 边 id | from | to | time | walk_mode | 结论 |
|---|---|---|---|---:|---:|---|
| `blackstone_city.yaml` | （无） | - | - | - | - | 暂无场景内步行连接事实 |
| `forest_city.yaml` | `menethil_waygate_to_diana` | `forest_city.menethil_waygate` | `forest_city.diana` | 5 | 2 | 已是移动事实，保留 |
| `forest_city.yaml` | `menethil_waygate_to_fishing_spot` | `forest_city.menethil_waygate` | `forest_city.fishing_spot` | 15 | 2 | 已是移动事实，保留 |
| `kami_village.yaml` | `kami_landing_to_fishing_spot` | `kami_village.kami_landing` | `kami_village.fishing_spot` | 8 | 2 | 已是移动事实，保留 |
| `menethil.yaml` | `any_to_resurrection_stone` | `menethil.*` | `menethil.resurrection_stone` | 2 | 2 | 已是移动事实，保留 |
| `menethil.yaml` | `resurrection_stone_to_palace_waygate` | `menethil.resurrection_stone` | `menethil.palace_waygate` | 7 | 2 | 已是移动事实，保留 |
| `menethil.yaml` | `forest_entrance_to_forest_waygate` | `menethil.forest_entrance` | `menethil.forest_waygate` | 2 | 2 | 已是移动事实，保留 |
| `menethil.yaml` | `resurrection_stone_to_fishing_spot` | `menethil.resurrection_stone` | `menethil.fishing_spot` | 8 | 2 | 已是移动事实，保留 |
| `palace.yaml` | `any_to_endless_npc` | `palace.*` | `palace.endless_npc` | 5 | 2 | 已是移动事实，保留 |
| `tavern.yaml` | （无） | - | - | - | - | 暂无场景内步行连接事实 |
| `wind_dragon.yaml` | （无） | - | - | - | - | 暂无场景内步行连接事实 |

## 3. 内联坐标点与锚点替代建议

说明：NPC “附近”点通常不等于 NPC 坐标，应使用 `anchor + offset`；杀怪点、巡逻点、路径中间点当前大多没有既有锚点，需要新增语义锚点。坐标待实测的点必须同步标 todo。

### `black_magic.yaml` — 黑魔

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 黑魔所在位置（TODO 未实测） | `[252, 818]` | `[948, 387]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 月之女祭司狄安娜附近（交/接任务） | `[230, 986]` | `[936, 532]` | False | forest_city.druid_high_priest + offset（用户确认修正 NPC） |

### `blackstone_gate_harassment.yaml` — 城门骚扰

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 小道入口附近 | `[173, 828]` | `[1158, 314]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 石拱门 | `[173, 828]` | `[767, 140]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 3 | 石拱门（避免怪物睡着无法自动攻击） | `[173, 828]` | `[600, 249]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 4 | 小道出口内 | `[105, 813]` | `[1010, 341]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 5 | 小道出口内（避免怪物睡着无法自动攻击） | `[105, 813]` | `[1081, 503]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 6 | 小道出口外 | `[105, 813]` | `[690, 383]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 7 | 裂隙传送口左方 | `[105, 813]` | `[191, 234]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 8 | 裂隙传送口下方 | `[105, 813]` | `[476, 519]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 9 | 裂隙上方叉口 | `[137, 807]` | `[910, 336]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 10 | 黑石城守卫队长附近（交/接任务） | `[252, 866]` | `[969, 406]` | False | blackstone_city.guard_captain + offset |

### `crystal_mining.yaml` — 水晶矿区

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 水晶矿区杀怪区域（TODO 未实测） | `[173, 828]` | `[1158, 314]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 水晶矿区负责人附近（交/接任务） | `[123, 920]` | `[972, 404]` | False | blackstone_city.crystal_mining_leader + offset |

### `endless_main.yaml` — 无尽主线

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 3点（地图入口或初始位置到无尽刷怪循环起点） | `[302, 897]` | `[1482, 439]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 4点位置 | `[272, 962]` | `[1802, 291]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 3 | 5点 | `[272, 962]` | `[1401, 684]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 4 | 5点坡道附近 | `[239, 920]` | `[1357, 641]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 5 | 5点坡道下方靠地图中间墙边 | `[239, 920]` | `[827, 534]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 6 | 5点坡道下方靠地图中间高台 | `[239, 920]` | `[833, 243]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 7 | 5点坡道下方靠地图下方 | `[272, 962]` | `[435, 422]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 8 | 6点 | `[103, 941]` | `[1700, 716]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 9 | 6点（向上移动到地图中间坡道下） | `[103, 941]` | `[1244, 336]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 10 | 6点半（坡道下） | `[103, 941]` | `[1340, 763]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 11 | 8点 | `[103, 941]` | `[20, 582]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 12 | 10点（石笋下坡处）的中途，大概还在高台上 | `[93, 874]` | `[696, 196]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 13 | 10点（石笋下坡处） | `[93, 874]` | `[696, 196]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 14 | 中间上方台阶处（去往12点位置方向） | `[93, 874]` | `[1450, 450]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 15 | 12点石笋 | `[281, 845]` | `[718, 459]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 16 | 12点门 | `[281, 845]` | `[479, 111]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 17 | 1点 | `[281, 845]` | `[1548, 202]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 18 | 1点下方桥上 | `[281, 845]` | `[1210, 534]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 19 | boss右侧第一台阶平台附近 | `[150, 897]` | `[1656, 370]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 20 | 技能施放位置（下台阶，boss右侧） | `[150, 897]` | `[1340, 370]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 21 | 3点（无尽刷怪循环起点） | `[302, 897]` | `[1482, 439]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |

### `little_flame_snake.yaml` — 小炎蛇（LV4）

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 农场下部入口小道 | `[332, 845]` | `[875, 658]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 小炎蛇 | `[332, 845]` | `[537, 630]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 3 | 村民杰菲特附近 | `[332, 845]` | `[1046, 245]` | False | kami_village.jephite + offset |

### `patrol_shattered_desert.yaml` — 刷装备·破碎荒漠

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 6点入口 | `[197, 946]` | `[910, 557]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 7点（第1处怪聚集点） | `[138, 935]` | `[891, 499]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 3 | 9点 | `[68, 865]` | `[873, 582]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 4 | 10点 | `[92, 824]` | `[1007, 398]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 5 | boss区域下方（准备使用跳刀回到起点） | `[194, 936]` | `[1101, 445]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |

### `patrol_strange_land_left.yaml` — 刷装备·奇异之地（左）

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 走廊左侧出口树人 | `[78, 933]` | `[1500, 482]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 左侧小鹿 | `[78, 933]` | `[938, 514]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 3 | 上方鱼人 | `[78, 923]` | `[1550, 520]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 4 | 遗忘龙入口小鹿（起点） | `[83, 942]` | `[1516, 427]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |

### `patrol_strange_land_right.yaml` — 刷装备·奇异之地（右）

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 裂隙上方第一个鱼人 | `[121, 928]` | `[1459, 396]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 鱼人沙滩右侧房子 | `[136, 920]` | `[693, 606]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 3 | 鱼人沙滩下方房子右侧 | `[114, 925]` | `[1274, 495]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 4 | 鱼人沙滩下方房子左侧 | `[114, 922]` | `[993, 617]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 5 | 鱼人沙滩中间房子 | `[114, 922]` | `[999, 301]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 6 | 鱼人沙滩左边房子 | `[114, 922]` | `[677, 441]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 7 | 中间走廊上方树人 | `[114, 933]` | `[580, 455]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 8 | 回到走廊（避免引怪） | `[114, 933]` | `[1112, 629]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 9 | 裂隙旁石笋 | `[114, 933]` | `[1733, 458]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |

### `swift_beast.yaml` — 迅猛野兽

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 迅猛野兽所在位置（远古森林外围，即森之城所在区域） | `[252, 818]` | `[948, 387]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 月之女祭司狄安娜附近（交/接任务） | `[230, 986]` | `[936, 532]` | False | forest_city.diana + offset |

### `swift_beast_black_magic.yaml` — 迅猛野兽+黑魔

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 迅猛野兽区域（组合路线，TODO 未实测） | `[252, 818]` | `[948, 387]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 黑魔区域（组合路线，TODO 未实测） | `[252, 818]` | `[900, 420]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 3 | 月之女祭司狄安娜附近（交/接任务） | `[230, 986]` | `[936, 532]` | False | forest_city.diana + offset |

### `upgrade_stigmata.yaml` — 升级圣痕

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 走到圣痕NPC | `[209, 887]` | `[1196, 339]` | False | blackstone_city.stigmata + offset |
| 2 | 返回守卫队长（本路线的任务NPC） | `[254, 867]` | `[920, 369]` | False | blackstone_city.guard_captain + offset |

### `upgrade_stigmata_crystal_mining_leader.yaml` — 升级圣痕（水晶矿区负责人）

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 走到圣痕NPC | `[209, 887]` | `[1196, 339]` | False | blackstone_city.stigmata + offset |
| 2 | 返回水晶矿区负责人 | `[123, 920]` | `[972, 404]` | False | blackstone_city.crystal_mining_leader + offset |

### `venomous_snake.yaml` — 毒蛇

| # | 描述 | mini_coords | coords | first_kill | 建议替代 |
|---:|---|---|---|---|---|
| 1 | 农场上部 | `[332, 845]` | `[1302, 244]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 2 | 毒蛇1 | `[332, 845]` | `[1400, 210]` | True | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 3 | 毒蛇2 | `[332, 845]` | `[1261, 337]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 4 | 毒蛇3 | `[332, 845]` | `[1443, 373]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 5 | 农场下部 | `[332, 845]` | `[1299, 502]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 6 | 毒蛇4 | `[332, 845]` | `[1156, 483]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 7 | 毒蛇5 | `[332, 845]` | `[1400, 560]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 8 | 毒蛇6 | `[332, 845]` | `[1394, 704]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 9 | 农场下部入口小道 | `[332, 845]` | `[875, 658]` | False | 新增锚点（建议按语义命名；临时可用 <scene>.<route>_pNN 系统化命名） |
| 10 | 村民杰菲特附近 | `[332, 845]` | `[1046, 245]` | False | kami_village.jephite + offset |

## 4. 需要用户确认的开放点

1. `upgrade_stigmata*.yaml` 两条按“纯导航/转移”迁移为 blackstone_city 移动事实并删除路线实体，是否确认。
2. 作业轨迹中大量路径中间点需要锚点化：接受“语义锚点优先、无语义点系统化命名”的策略，还是希望调整规格允许轨迹内部路径点保留坐标。
3. `endless_main.yaml` 与两条巡逻路线缺少 `scene`：是否补建无尽、奇异之地、破碎荒漠场景事实；这些场景是否都属于 `ingame` 层。
4. `black_magic.yaml` 末点描述为狄安娜，但黑魔技能格配置在德鲁伊大祭司锚点上，需确认末点 NPC 是否写错。
5. 若干杀怪点/组合路线注释标 TODO 未实测：迁移后坐标若仍非实测值必须保留 todo，不参与自动导航。
6. `upgrade_stigmata*.yaml` 中圣痕/守卫队长/负责人坐标与现有锚点坐标存在约 100px 偏移，迁移时应使用锚点 `walk_offset`/点位 offset 保留原行为，需确认偏移方向。
