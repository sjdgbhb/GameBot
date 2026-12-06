# 成就任务

## 个人任务成就

- **类名**：`PersonalAchievementTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/achievements/personal.py`
- **配置**：`config/data/war3/jiubing2/tasks/achievements/personal.toml`
- **运行命令**：`uv run python -m GameBot.runner.tasks.war3.jiubing2.achievements.personal`
- **依赖**：`war3.jiubing2.tasks.atomic.venomous_snake` + `war3.jiubing2.tasks.atomic.snake_egg` + `war3.jiubing2.tasks.atomic.little_flame_snake` + `war3.jiubing2.heroes.hxd`
- **继承**：`MultiAtomicLoopTask`

## 功能

完成一定次数的个人任务成就。当前配置为卡米村村民杰菲特的 3 个原子任务：毒蛇、蛇蛋、小炎蛇（LV4）。个人成就不是独立路线实体，也不复制原子路线；路线组合显式写在 `personal.toml` 的 `orchestration.route_segments` 中：先 `venomous_snake`（映射毒蛇+蛇蛋），后 `little_flame_snake`（映射小炎蛇）。更换执行路线、调整顺序或改共享映射时只改配置，不改脚本。

## 每轮流程

1. **状态同步**：先用 `-rw` 查询任务弹窗，按任务名恢复“未接取 / 进行中 / 目标完成未提交”的状态；已接取任务继续完成，不放弃重接。
2. **接取阶段**：
   - 跳过前置未完成、执行间隔未到或弹窗状态无法确认的新任务；
   - 新接取后再次用 `-rw` 按任务名验证，未出现任务行则本轮不执行该任务。
3. **组合路线阶段**：
   - 只组合本轮需要杀怪的路线片段；片段顺序、路线引用和任务映射均来自 `personal.toml` 的 `orchestration.route_segments`；
   - 同一路线只走一次，中间路线去掉返程点，交界点去重；
   - `first_kill` 点执行完成后记录对应任务的保守执行间隔起点。
4. **提交阶段**：走到各 NPC 附近自动提交，再用 `-rw` 按任务名检查；任务行消失才计数。

循环按成功提交总数达到 `loop.count` 结束。某任务未完成时不计数：若仍显示进行中，等待该任务执行间隔后继续；若显示“已完成”但未消失，下轮直接补提交。

## 前置任务机制

小炎蛇（LV4）有前置要求：本局必须完成至少一次毒蛇才能接取。

- `LittleFlameSnakeTask.prerequisite_done` 类属性默认 `False`；
- 第一轮通常只接取毒蛇 + 蛇蛋；
- 毒蛇提交后经 `-rw` 确认消失，才设置 `prerequisite_done = True`；
- 后续轮次小炎蛇解锁，按自身 300 秒执行间隔参与编排。

## 执行间隔

- 毒蛇 / 蛇蛋：`respawn_type = "normal"`，公共规则 60 秒，第一个杀怪点是“毒蛇1”；
- 小炎蛇（LV4）：`respawn_type = "boss"`，公共规则 300 秒，第一个杀怪点是“小炎蛇”；
- 轮间等待 `max(最短任务执行间隔剩余时间, loop.interval)`；
- 共享毒蛇路线的任务会一起记录间隔起点，因为它们杀的是同一批怪物。

## 关键配置

| 配置项 | 说明 |
|--------|------|
| `loop.count` | 需要成功提交的任务总次数 |
| `loop.interval` | 无执行间隔约束时两轮之间的最小间隔（秒） |
| `monitor_interval` | OCR 监测线程轮询间隔（秒） |
| `clear_nearby_probability` | 每个路线点清理英雄附近物品的概率 |
| `orchestration.atomic_tasks` | 原子任务接取编排列表（key + walk_time），控制接取/前置/顺序 |
| `orchestration.route_segments` | 杀怪路线组合列表（route + tasks）；数组顺序就是执行顺序，配置引擎会把 route 引用注入为 points |
