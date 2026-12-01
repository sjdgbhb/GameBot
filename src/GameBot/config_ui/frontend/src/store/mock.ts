import { defineStore } from 'pinia'
// 真实配置快照：由 `uv run python -m GameBot.config_ui.snapshot` 从 TOML 继承链导出，
// 重新生成后本 store 自动跟随——禁止手抄配置数据进本文件（手抄会与真实配置漂移）
import snapshotJson from './snapshot.json'

// ============ 类型 ============
export interface Plan {
  id: string
  name: string
  account: string
  hero?: string
  running?: boolean
}

export interface PlanGroup {
  id: string
  name: string
  collapsed?: boolean
  plans: Plan[]
}

export interface Account {
  nickname: string
  floatY: number
  running: boolean
  note: string
  color: string
}

// 物品表条目：对齐真实 items（id/key/name/cd + need_target），char/bg/color 为前端展示质感
export interface CatalogItem {
  id: number
  key: string
  char: string
  name: string
  bg: string
  color: string
  needTarget: boolean
}

// 物品栏格位：slot 0-5 对应游戏内 2列×3行（1/2 第一行、3/4 第二行、5/6 第三行）
// item 存 item key（UI 内部表示；真实配置存 item_id，key↔id 双射无损）
export interface InvSlot {
  slot: number
  item: string | null
}

// 技能池条目：对齐真实 heroes/*.toml skills 结构
export interface Skill {
  id: number
  key: string            // 游戏内快捷键（格子 Q/W/E/R/T）
  desc: string           // 完整标识：元素技能带激活序括号后缀，同 key 内唯一
  target_type: string    // self | ground | enemy | ally
  position?: string      // target | target_area（需目标坐标）
  level?: number         // 元素技能等阶 1-4
  elements?: string[]    // 元素激活顺序（首→末）
  fixed_key?: boolean
  // 前端展示质感（原型）
  bg?: string
  // 派生：target_type 非 self 即需要目标坐标
  needTarget: boolean
}

// 技能格：固定五格 Q/W/E/R/T，每格存所选技能 desc（null = 不裁剪进池）。
// 语义（用户定稿 2026-11-30）：五格选中集合 = hero.skills 子树补丁，
// 即该方案实际使用的技能子集；组合英雄（构造师）W/E/R/T 候选按元素链规则联动收敛
export interface SkillKeys {
  Q: string | null
  W: string | null
  E: string | null
  R: string | null
  T: string | null
}

// 元素激活序解析：优先用真实 elements 数组；desc 括号兜底（容错）
export function skillElements(s: Skill | null | undefined): string[] {
  if (!s) return []
  if (s.elements?.length) return s.elements
  const inner = s.desc?.match(/（([^）]*)）$/)?.[1] ?? ''
  return Array.from(inner).filter(Boolean)
}
export function parseSkillElements(desc: string | null | undefined): string[] {
  const inner = desc?.match(/（([^）]*)）$/)?.[1] ?? ''
  return Array.from(inner).filter(Boolean)
}

// 路线动作：对齐真实 TOML 结构
// skill 动作：{type, skill, key?, target_coords?}；item 动作：{type, item, coords?}；
// msg 动作：{type, content}（item 在 UI 内存 key，真实配置为 item_id/物品名）
export interface RouteAction {
  type: 'skill' | 'item' | 'msg'
  skill?: string
  key?: string
  item?: string
  content?: string
  target_coords?: [number, number] | null
  coords?: [number, number] | null
}
// 路线节点：字段名对齐真实 TOML（coords/mini_coords/walk_mode）。
// index 为 UI 编号（真实配置按数组顺序）；scene 为原型设计稿要求保留的编辑维度，
// 真实配置当前无此键——不写入即不产出
export interface RoutePoint {
  index: number
  desc: string
  scene: string | null
  coords: [number, number] | null
  mini_coords: [number, number] | null
  time: number
  walk_mode: number   // 0 右键移动 / 1 A地板 / 2 M键
  actions: RouteAction[]
  entrance_to_start_time?: number
}

// ============ 快照适配层 ============
const snap = snapshotJson as any

// 物品展示质感（原型视觉，非配置数据）：key → [char, bg, color]
const ITEM_STYLE: Record<string, [string, string, string]> = {
  pickup: ['拾', 'linear-gradient(135deg,#4a4a4a,#333333)', '#c0c0c0'],
  hp_potion: ['血', 'linear-gradient(135deg,#5a2c3a,#422029)', '#e06a8a'],
  mp_potion: ['蓝', 'linear-gradient(135deg,#2c3a5a,#202942)', '#6a8ae0'],
  invincible: ['敌', 'linear-gradient(135deg,#5a5232,#423d22)', '#e0d06a'],
  menethil_scroll: ['传', 'linear-gradient(135deg,#4a2c5a,#362042)', '#b06ae0'],
  forest_entrance_scroll: ['森', 'linear-gradient(135deg,#2c5a42,#204231)', '#6ae09a'],
  blink_dagger: ['跳', 'linear-gradient(135deg,#5a4a2c,#423620)', '#e0b86a'],
  fishing_rod: ['竿', 'linear-gradient(135deg,#4a3a2c,#362920)', '#c08a5a'],
  crystal: ['晶', 'linear-gradient(135deg,#2c4a5a,#203642)', '#6ab8e0'],
  pet_food: ['宠', 'linear-gradient(135deg,#3d5a3d,#2c422c)', '#8fce8f']
}
const FALLBACK_STYLE: [string, string, string] = ['?', 'linear-gradient(135deg,#4a4a4a,#333)', '#aaa']

const itemCatalog: CatalogItem[] = (snap.items as any[]).map(it => {
  const [char, bg, color] = ITEM_STYLE[it.key] ?? [it.name?.[0] ?? '?', FALLBACK_STYLE[1], FALLBACK_STYLE[2]]
  return { id: it.id, key: it.key, char, name: it.name, bg, color, needTarget: !!it.need_target }
})
const itemKeyById: Record<number, string> = Object.fromEntries(itemCatalog.map(i => [i.id, i.key]))

// 技能等阶对应底色（原型视觉：初级偏绿、二级偏蓝、三级偏紫、终极偏金、无等阶中性灰）
const SKILL_LV_BG: Record<number, string> = {
  0: 'linear-gradient(135deg,rgba(110,110,120,.22),rgba(80,80,92,.16))',
  1: 'linear-gradient(135deg,rgba(80,130,110,.24),rgba(55,90,78,.18))',
  2: 'linear-gradient(135deg,rgba(90,110,150,.28),rgba(60,75,105,.22))',
  3: 'linear-gradient(135deg,rgba(100,90,140,.26),rgba(70,62,100,.2))',
  4: 'linear-gradient(135deg,rgba(150,110,60,.28),rgba(105,80,45,.22))'
}
function adaptSkill(raw: any): Skill {
  return {
    ...raw,
    needTarget: raw.target_type !== 'self',
    bg: SKILL_LV_BG[raw.level ?? 0] ?? ''
  }
}

// 英雄池/物品栏按英雄 key 分库（真实数据）
const heroPools: Record<string, Skill[]> = {}
const heroInventories: Record<string, InvSlot[]> = {}
const heroNames: Record<string, string> = {}
for (const [key, h] of Object.entries(snap.heroes as Record<string, any>)) {
  heroNames[key] = h.name || key
  heroPools[key] = (h.skills ?? []).map(adaptSkill)
  const filled = new Map<number, string | null>((h.inventory ?? []).map((e: any) => [e.slot, itemKeyById[e.item_id] ?? null]))
  // 第6格（slot 5）恒为拾取：游戏内固定分配不可配置，未写入 TOML 的英雄（stub/缺省）同样补足
  filled.set(5, 'pickup')
  heroInventories[key] = [0, 1, 2, 3, 4, 5].map(slot => ({ slot, item: filled.get(slot) ?? null }))
}

// 路线动作适配：真实 item_id → UI item key
function adaptAction(a: any): RouteAction {
  if (a.type === 'item') {
    return { type: 'item', item: itemKeyById[a.item_id] ?? String(a.item_id), coords: a.coords ?? null }
  }
  if (a.type === 'skill') {
    return { type: 'skill', skill: a.skill, key: a.key, target_coords: a.target_coords ?? null }
  }
  return { type: 'msg', content: a.content ?? '' }
}
function adaptPoints(raw: any[] | undefined): RoutePoint[] {
  // 扩展字段透传（task/kill_start/entrance_to_start_time 等任务特有标记），
  // 编辑往返不丢数据——适配只规范化核心字段，未知字段原样保留
  return (raw ?? []).map((p, i) => ({
    ...p,
    index: i + 1,
    desc: p.desc ?? '',
    scene: p.scene ?? null,
    coords: p.coords ?? null,
    mini_coords: p.mini_coords ?? null,
    time: p.time ?? 5,
    walk_mode: p.walk_mode ?? 0,
    actions: (p.actions ?? []).map(adaptAction)
  }))
}

// 任务快照
const endlessTask = snap.tasks.endless
const patrolTask = snap.tasks.patrol_loot
const fishingTask = snap.tasks.fishing
const stigmataTask = snap.tasks.upgrade_stigmata
const windDragonTask = snap.tasks.paladin_wind_dragon
const endlessSingleTask = snap.tasks.endless_single
const gameCountTask = snap.tasks.game_count
const timedQuitTask = snap.tasks.timed_quit
const reputationTask = snap.tasks.daily_reputation
const specialTask = snap.tasks.ingame_special
const personalTask = snap.tasks.personal

// 巡逻预设：真实 route_presets（key = preset name）
const routeSchemes: Record<string, RoutePoint[]> = {}
const routeSchemeOptions: { label: string; value: string }[] = []
const SCENE_LABEL: Record<string, string> = {
  strange_land_right: '奇异之地（右）',
  strange_land_left: '奇异之地（左）',
  shattered_desert: '破碎荒漠'
}
for (const preset of patrolTask.view.route_presets ?? []) {
  routeSchemes[preset.name] = adaptPoints(preset.points)
  routeSchemeOptions.push({ label: SCENE_LABEL[preset.name] ?? preset.name, value: preset.name })
}

// 格子键位 → 对应元素（最后激活的元素决定落格）
const SLOT_ELEMENT: Record<string, string> = { W: '火', E: '水', R: '土', T: '气' }

// 英雄默认技能链：切英雄时初始化五格选择。
// 非元素英雄：W/E/R/T 优先取 preferred（任务技能列表 this.skills——学习选择
// 本就由它派生，五格默认应对齐它）中本键位的技能，缺省取池内第一条；
// 元素组合英雄（构造师等）必须构造**合法无跳跃元素链**——
// W/E/R/T 顺序递进，每格元素集合 = 已有链 + 恰好本格元素（四格独立单元素是非法配置：
// 元素激活是累积过程，不可能同时持有四个单元素技能），链断了即止（后续格留空）
function defaultSkillKeys(pool: Skill[], preferred: string[] = []): SkillKeys {
  const out: SkillKeys = { Q: null, W: null, E: null, R: null, T: null }
  const qEntries = pool.filter(s => s.key === 'Q')
  if (qEntries.length) out.Q = qEntries.sort((a, b) => a.id - b.id)[0].desc

  const isCombo = pool.some(s => s.elements?.length)
  if (!isCombo) {
    for (const k of ['W', 'E', 'R', 'T'] as const) {
      const entries = pool.filter(s => s.key === k)
      if (!entries.length) continue
      entries.sort((a, b) => a.id - b.id)
      const hit = entries.find(s => preferred.includes(s.desc))
      out[k] = (hit ?? entries[0]).desc
    }
    return out
  }

  // 组合英雄：按 W→E→R→T 递进构链
  const chain: string[] = []
  let chainFirst = ''
  for (const k of ['W', 'E', 'R', 'T'] as const) {
    const slotEl = SLOT_ELEMENT[k]
    const n = chain.length
    const candidates = pool.filter(s => {
      if (s.key !== k) return false
      const elems = skillElements(s)
      if (elems.length !== n + 1) return false
      for (const el of chain) if (!elems.includes(el)) return false
      const added = elems.filter(el => !chain.includes(el))
      if (!(added.length === 1 && added[0] === slotEl)) return false
      // 终级技能种类由第一个激活的元素决定，必须承接链首
      if (elems.length === 4 && chainFirst && elems[0] !== chainFirst) return false
      return true
    })
    if (!candidates.length) break
    candidates.sort((a, b) => a.id - b.id)
    out[k] = candidates[0].desc
    if (!chainFirst) chainFirst = slotEl
    chain.push(slotEl)
  }
  return out
}

// endless 初始英雄 = 继承链真实英雄（hxd 异界之人）
const endlessHeroKey: string = endlessTask.hero_key ?? 'hxd'

// 序列化可编辑配置状态，用于 dirty 快照对比
function snapOf(s: any): string {
  return JSON.stringify({
    form: s.form, patrolForm: s.patrolForm, fishingForm: s.fishingForm, stigmataForm: s.stigmataForm,
    invSlots: s.invSlots, stigmataSet: s.stigmataSet, shardPages: s.shardPages,
    heroKey: s.heroKey,
    cardGrid: s.cardGrid, skillKeys: s.skillKeys, routePoints: s.routePoints,
    patrolTargets: s.patrolTargets, windDragonForm: s.windDragonForm, wdSkills: s.wdSkills, endlessSingleForm: s.endlessSingleForm, gameCountForm: s.gameCountForm, timedQuitForm: s.timedQuitForm, specialForm: s.specialForm, reputationForm: s.reputationForm, personalForm: s.personalForm
  })
}

// ============ 方案隔离：per-plan 独立草稿 ============
// 可编辑状态全部方案级私有：切换方案时当前草稿stash、目标草稿恢复；
// 未保存修改不丢（独立草稿），dirty 按方案各自追踪

// 任务级物品栏基线：任务 TOML 自带 [hero] inventory 的以任务为准
// （钓鱼=仅第4格鱼竿；刷装备=跳刀/宠物食物/拾取），不再继承英雄满配物品栏
function adaptInventory(rawList: any[]): { slot: number; item: string | null }[] {
  // 补齐六格：未配置的槽位为空（第6格默认拾取），物品栏完整镜像war3背包UI
  const items = new Map((rawList ?? []).map(e => [e.slot, itemKeyById[e.item_id] ?? null]))
  return [0, 1, 2, 3, 4, 5].map(slot => ({ slot, item: items.has(slot) ? items.get(slot)! : slot === 5 ? 'pickup' : null }))
}
const TASK_INVENTORY: Record<string, { slot: number; item: string | null }[]> = {
  fishing: adaptInventory((fishingTask as any).hero?.inventory),
  patrol: adaptInventory((patrolTask as any).hero?.inventory),
}

// 方案类型 → 基线英雄（新建/首访方案的初始英雄）
const TYPE_HERO: Record<string, string> = {
  endless: endlessHeroKey, endless_single: endlessHeroKey,
  patrol: '', fishing: endlessHeroKey, stigmata: 'shaman', wind_dragon: 'paladin',
  game_count: endlessHeroKey, timed_quit: endlessHeroKey,
  ingame_special: endlessHeroKey, reputation: endlessHeroKey, personal: endlessHeroKey
}

function planTypeOfGroup(groups: any[], planId: string): string {
  for (const g of groups) {
    if (g.plans.some((p: any) => p.id === planId)) {
      if (g.id === 'g2') return 'fishing'
      if (g.id === 'g3') return 'patrol'
      if (g.id === 'g4') return 'stigmata'
      if (g.id === 'g5') return 'wind_dragon'
      if (g.id === 'g6') return 'endless_single'
      if (g.id === 'g7') return 'game_count'
      if (g.id === 'g8') return 'timed_quit'
      if (g.id === 'g9') return 'ingame_special'
      if (g.id === 'g10') return 'reputation'
      if (g.id === 'g11') return 'personal'
      return 'endless'
    }
  }
  return 'endless'
}

function deepClone<T>(v: T): T { return JSON.parse(JSON.stringify(v)) }

// 方案可编辑状态键（捕获/恢复/基线共用清单）
const DRAFT_KEYS = [
  'heroKey', 'form', 'endlessSingleForm', 'patrolForm', 'fishingForm', 'stigmataForm', 'windDragonForm',
  'gameCountForm', 'timedQuitForm', 'specialForm', 'reputationForm', 'personalForm',
  'invSlots', 'stigmataSet', 'shardPages', 'cardGrid', 'skillKeys', 'routePoints', 'patrolTargets', 'wdSkills'
] as const

function captureDraft(s: any): Record<string, any> {
  const d: Record<string, any> = {}
  for (const k of DRAFT_KEYS) d[k] = deepClone(s[k])
  return d
}
function applyDraft(s: any, d: Record<string, any>) {
  for (const k of DRAFT_KEYS) if (k in d) s[k] = deepClone(d[k])
}

// 基线草稿工厂：系统初始方案的干净副本——每次调用产出全新对象，
// 用户方案从它独立演化（拷贝而非引用，互不影响）
function buildBaselineDraft(heroKey: string, type = 'endless'): Record<string, any> {
  return {
    heroKey,
    form: {
      account: '善木木',
      games: endlessTask.view.games,
      wait_time: endlessTask.view.wait_time,
      min_level: endlessTask.view.min_level,
      max_level: endlessTask.view.max_level,
      use_shard_floor: endlessTask.view.use_shard_floor,
      drink_floor: endlessTask.view.drink_floor,
      pet_feed_interval: endlessTask.view.pet_feed_interval,
      refresh_timer: endlessTask.view.refresh_timer,
      difficulty: endlessTask.view.difficulty,
      load_save: endlessTask.hero.load_save ?? '',
      bind_mode: 'background',  // 默认后台（用户定稿）
      loop_interval_time: endlessTask.view.loop_interval_time
    },
    endlessSingleForm: {
      account: '善木木',
      min_level: endlessSingleTask.view.min_level,
      max_level: endlessSingleTask.view.max_level,
      refresh_timer: endlessSingleTask.view.refresh_timer,
      use_shard_floor: endlessSingleTask.view.use_shard_floor,
      drink_floor: endlessSingleTask.view.drink_floor,
      pet_feed_interval: endlessSingleTask.view.pet_feed_interval,
      loop_interval_time: endlessSingleTask.view.loop_interval_time,
      bind_mode: 'background',
    },
    patrolForm: {
      account: '山大王',
      route_scheme: patrolTask.view.route_scheme,
      feed_only_interval: patrolTask.view.feed_only_interval,
    },
    fishingForm: {
      account: '山大王',
      max_times: fishingTask.view.max_times,
      fishing_interval_time: fishingTask.view.fishing_interval_time,
      clear_nearby_probability: fishingTask.view.clear_nearby_probability,
    },
    stigmataForm: {
      account: '善木木',
      combat_mode: stigmataTask.view.combat_mode,
      clear_nearby_probability: stigmataTask.view.clear_nearby_probability,
    },
    windDragonForm: {
      account: '善木木',
      open_boss: windDragonTask.view.open_boss,
      max_times: windDragonTask.view.max_times,
      pet_feed_interval: windDragonTask.view.pet_feed_interval,
      cast_target_coords: (windDragonTask.view.cast_target_coords ?? [0, 0]).join(','),
      poll_interval: windDragonTask.view.poll_interval,
      ready_delay: windDragonTask.view.ready_delay,
      cast_settle: windDragonTask.view.cast_settle,
      cast_confirm_time: windDragonTask.view.cast_confirm_time,
      reselect_idle_time: windDragonTask.view.reselect_idle_time,
      f1_min_interval: windDragonTask.view.f1_min_interval,
      boss_open_timeout: windDragonTask.view.boss_open_timeout,
      boss_reopen_timeout: windDragonTask.view.boss_reopen_timeout,
      boss_alive_timeout: windDragonTask.view.boss_alive_timeout,
      boss_alive_interval: windDragonTask.view.boss_alive_interval,
      icon_sim: windDragonTask.view.icon_sim,
    },
    personalForm: {
      account: '善木木',
      task_times: personalTask.view.task_times,
      clear_nearby_probability: personalTask.view.clear_nearby_probability,
      route_complete_timeout: personalTask.view.route_complete_timeout,
      bind_mode: 'background',
    },
    specialForm: {
      account: '善木木',
      enable_reputation: specialTask.view.enable_reputation ?? true,
      enable_fishing: specialTask.view.enable_fishing ?? true,
      fish_max_times: specialTask.view.max_times ?? 50,
      bind_mode: 'background',
    },
    reputationForm: {
      account: '善木木',
      enable_blackstone: reputationTask.view.enable_blackstone ?? true,
      enable_forest: reputationTask.view.enable_forest ?? true,
      blackstone_target: reputationTask.view.blackstone?.target_reputation ?? 150,
      forest_target: reputationTask.view.forest?.target_reputation ?? 150,
      clear_nearby_probability: reputationTask.view.clear_nearby_probability,
      bind_mode: 'background',
    },
    gameCountForm: {
      account: '善木木',
      games: gameCountTask.view.games,
      idle_time: gameCountTask.view.idle_time,
      difficulty: gameCountTask.view.difficulty,
      bind_mode: 'background',
    },
    timedQuitForm: {
      account: '善木木',
      quit_time: null as number | null,  // 退出时间（毫秒时间戳，datetime 组件）；null = 未设置
      in_game_wait: timedQuitTask.view.in_game_wait,
    },
    wdSkills: (windDragonTask.view.skills ?? []).map((s: any) => ({ skill: s.skill })),
    patrolTargets: (patrolTask.view.desired_items ?? []).map((d: any) => ({ name: d.name, count: d.count })),
    invSlots: (TASK_INVENTORY[type]?.length ? deepClone(TASK_INVENTORY[type])
      : (heroKey && heroInventories[heroKey]) ? heroInventories[heroKey].map(s => ({ ...s }))
      : [0, 1, 2, 3, 4, 5].map(slot => ({ slot, item: slot === 5 ? 'pickup' : null }))),
    stigmataSet: endlessTask.hero.stigmata?.is_open ? endlessTask.hero.stigmata.use_index : null,
    shardPages: {
      use_index: (endlessTask.hero.shard?.use_index ?? []).map((p: number[]) => [...p]),
      absorb_index: deepClone(endlessTask.hero.shard?.absorb_index ?? null)
    },
    cardGrid: {
      use_index: (endlessTask.hero.card?.use_index ?? []).map((p: number[]) => [...p])
    },
    skillKeys: defaultSkillKeys(heroPools[heroKey] ?? [], (endlessTask.view.skills ?? []).map((s: any) => s.skill)),
    // 路线基线按类型：个人成就用自己的任务分组路线，其余走无尽基线
    routePoints: type === 'personal' ? adaptPoints(personalTask.view.points)
      : type === 'patrol' ? deepClone(routeSchemes[patrolTask.view.route_scheme] ?? [])
      : adaptPoints(endlessTask.view.points),
  }
}

// ============ Store ============
export const useMockStore = defineStore('mock', {
  state: () => ({
    // 方案隔离存储：
    // planDrafts — 非活动方案的草稿stash（含未保存修改，切换不丢）；
    // planSnapshots — 各方案保存点快照（dirty = 当前草稿与保存点不一致，按方案独立追踪）
    planDrafts: {} as Record<string, Record<string, any>>,
    planSnapshots: {} as Record<string, string>,
    activePlanId: 'p1',
    planGroups: [
      {
        id: 'g1',
        name: '多局无尽',
        collapsed: false,
        plans: [
          { id: 'p1', name: '无尽刷分', account: '善木木', hero: heroNames[endlessHeroKey], running: true },
          { id: 'p2', name: '无尽刷分', account: '善木木', hero: '月骑' },
          { id: 'p2b', name: '无尽刷分', account: '风之语', hero: '炎魔' }
        ]
      },
      {
        id: 'g6',
        name: '局内无尽',
        collapsed: false,
        plans: [{ id: 'p7', name: '局内无尽刷分', account: '善木木', hero: heroNames[endlessHeroKey] }]
      },
      {
        id: 'g2',
        name: '钓鱼',
        collapsed: false,
        plans: [{ id: 'p3', name: '钓鱼', account: '山大王' }]
      },
      {
        id: 'g3',
        name: '刷装备',
        collapsed: false,
        plans: [{ id: 'p4', name: '刷装备', account: '山大王', hero: '圣骑士' }]
      },
      {
        id: 'g4',
        name: '圣痕强化',
        collapsed: true,
        plans: [{ id: 'p5', name: '圣痕升级·主力', account: '善木木', hero: '萨满' }]
      },
      {
        id: 'g7',
        name: '刷局数',
        collapsed: true,
        plans: [{ id: 'p8', name: '刷局数', account: '善木木' }]
      },
      {
        id: 'g8',
        name: '定时退出',
        collapsed: true,
        plans: [{ id: 'p9', name: '每日定时退出', account: '善木木' }]
      },
      {
        id: 'g10',
        name: '每日声望',
        collapsed: true,
        plans: [{ id: 'p11', name: '每日声望', account: '善木木', hero: heroNames[endlessHeroKey] }]
      },
      {
        id: 'g11',
        name: '个人成就',
        collapsed: true,
        plans: [{ id: 'p12', name: '村民任务成就', account: '善木木', hero: heroNames[endlessHeroKey] }]
      },
      {
        id: 'g5',
        name: '圣骑士风龙',
        collapsed: true,
        plans: [{ id: 'p6', name: '圣骑士风龙', account: '善木木', hero: '圣骑士' }]
      }
    ] as PlanGroup[],

    accounts: [
      { nickname: '善木木', floatY: 0, running: true, note: '主力号，无尽刷分', color: '#5b8def' },
      { nickname: '山大王', floatY: 120, running: false, note: '小号，钓鱼与拾荒', color: '#e0a75a' },
      { nickname: '风之语', floatY: 240, running: false, note: '备用号', color: '#b06ae0' }
    ] as Account[],

    // 选项
    accountOptions: ['善木木', '山大王', '风之语'].map(v => ({ label: v, value: v })),
    // 英雄选项：value = 英雄 key（稳定标识），label = 中文名；全部真实英雄（含空池 stub）
    heroOptions: Object.entries(heroNames).map(([key, name]) => ({ label: name, value: key }))
      .sort((a, b) => a.label.localeCompare(b.label, 'zh-Hans-CN')),
    difficultyOptions: ['普通', '困难', '噩梦', '地狱', '诸神的黄昏', '折磨一', '折磨二', '折磨三', '折磨四', '折磨五'].map(v => ({ label: v, value: v })),
    sceneOptions: (snap.scenes as any[]).map(s => ({ label: s.name, value: s.key })),
    walkModeOptions: [
      { label: '右键移动', value: 0 },
      { label: 'A地板', value: 1 },
      { label: 'M键', value: 2 }
    ],

    // 当前英雄（英雄卡驱动源，各任务类型共享——切换英雄 = 方案级 hero 字段，用户定稿）：
    // 初值 = endless 继承链真实英雄；patrol/stigmata 链无英雄时依然由此选择
    heroKey: endlessHeroKey as string,

    // 多局无尽表单：字段名/初值对齐真实合并视图（endless.endless 链）。
    // difficulty 不属任务节点——绑定全局 war3.jiubing2.game.default_difficulty（用户定稿）
    form: {
      account: '善木木',
      games: endlessTask.view.games,
      wait_time: endlessTask.view.wait_time,
      min_level: endlessTask.view.min_level,
      max_level: endlessTask.view.max_level,
      use_shard_floor: endlessTask.view.use_shard_floor,
      drink_floor: endlessTask.view.drink_floor,
      pet_feed_interval: endlessTask.view.pet_feed_interval,
      refresh_timer: endlessTask.view.refresh_timer,
      difficulty: endlessTask.view.difficulty,
      load_save: endlessTask.hero.load_save ?? '',
      bind_mode: 'background',  // 默认后台（用户定稿）
      loop_interval_time: endlessTask.view.loop_interval_time
    },

    // 巡逻拾荒表单：对齐 patrol_loot 真实结构
    patrolForm: {
      account: '山大王',
      route_scheme: patrolTask.view.route_scheme,
      feed_only_interval: patrolTask.view.feed_only_interval,
    },
    // 目标装备清单：真实 desired_items
    patrolTargets: (patrolTask.view.desired_items ?? []).map((d: any) => ({ name: d.name, count: d.count })) as { name: string; count: number }[],
    routeSchemeOptions,
    routeSchemes,

    // 钓鱼表单：对齐 fishing 真实结构
    fishingForm: {
      account: '山大王',
      max_times: fishingTask.view.max_times,
      fishing_interval_time: fishingTask.view.fishing_interval_time,
      clear_nearby_probability: fishingTask.view.clear_nearby_probability,
    },

    // 圣痕强化表单：对齐 upgrade_stigmata 真实结构
    stigmataForm: {
      account: '善木木',
      combat_mode: stigmataTask.view.combat_mode,
      clear_nearby_probability: stigmataTask.view.clear_nearby_probability,
    },

    // 局内无尽表单：对齐 endless_single 真实结构。
    // 与多局的差异语义：无局数/读档/重置CD（玩家手动开局读档，脚本只管局内刷怪循环），
    // 特有 BOSS 死亡 OCR 检测参数；路线点与多局共享（TOML 层面本就同源）
    endlessSingleForm: {
      account: '善木木',
      min_level: endlessSingleTask.view.min_level,
      max_level: endlessSingleTask.view.max_level,
      refresh_timer: endlessSingleTask.view.refresh_timer,
      use_shard_floor: endlessSingleTask.view.use_shard_floor,
      drink_floor: endlessSingleTask.view.drink_floor,
      pet_feed_interval: endlessSingleTask.view.pet_feed_interval,
      loop_interval_time: endlessSingleTask.view.loop_interval_time,
      bind_mode: 'background',
    },

    // 圣骑士风龙表单：对齐 paladin_wind_dragon 真实结构
    // （响应式轮询任务——无顺序动作序列，技能列表即动作集+优先级）
    windDragonForm: {
      account: '善木木',
      open_boss: windDragonTask.view.open_boss,
      max_times: windDragonTask.view.max_times,
      pet_feed_interval: windDragonTask.view.pet_feed_interval,
      cast_target_coords: (windDragonTask.view.cast_target_coords ?? [0, 0]).join(','),
      poll_interval: windDragonTask.view.poll_interval,
      ready_delay: windDragonTask.view.ready_delay,
      cast_settle: windDragonTask.view.cast_settle,
      cast_confirm_time: windDragonTask.view.cast_confirm_time,
      reselect_idle_time: windDragonTask.view.reselect_idle_time,
      f1_min_interval: windDragonTask.view.f1_min_interval,
      boss_open_timeout: windDragonTask.view.boss_open_timeout,
      boss_reopen_timeout: windDragonTask.view.boss_reopen_timeout,
      boss_alive_timeout: windDragonTask.view.boss_alive_timeout,
      boss_alive_interval: windDragonTask.view.boss_alive_interval,
      icon_sim: windDragonTask.view.icon_sim,
    },
    // 技能优先级列表：顺序 = 轮询优先级（第一个就绪的先放）
    wdSkills: (windDragonTask.view.skills ?? []).map((s: any) => ({ skill: s.skill })) as { skill: string }[],

    // 刷局数表单：对齐 game_count 真实结构（多局挂机——开局挂满时长即有效局）
    gameCountForm: {
      account: '善木木',
      games: gameCountTask.view.games,
      idle_time: gameCountTask.view.idle_time,
      difficulty: gameCountTask.view.difficulty,
      bind_mode: 'background',
    },

    // 定时退出表单：对齐 timed_quit 真实结构
    timedQuitForm: {
      account: '善木木',
      quit_time: null as number | null,  // 退出时间（毫秒时间戳，datetime 组件）；null = 未设置
      in_game_wait: timedQuitTask.view.in_game_wait,
    },

    // 局内特殊表单：对齐 ingame_special 真实结构（组合任务：每日声望→钓鱼）
    specialForm: {
      account: '善木木',
      enable_reputation: specialTask.view.enable_reputation ?? true,
      enable_fishing: specialTask.view.enable_fishing ?? true,
      fish_max_times: specialTask.view.max_times ?? 50,
      bind_mode: 'background',
    },

    // 每日声望表单：对齐 daily_reputation 真实结构（黑石城+森之城两段）
    reputationForm: {
      account: '善木木',
      enable_blackstone: reputationTask.view.enable_blackstone ?? true,
      enable_forest: reputationTask.view.enable_forest ?? true,
      blackstone_target: reputationTask.view.blackstone?.target_reputation ?? 150,
      forest_target: reputationTask.view.forest?.target_reputation ?? 150,
      clear_nearby_probability: reputationTask.view.clear_nearby_probability,
      bind_mode: 'background',
    },

    // 个人成就表单：对齐 achievements.personal 真实结构
    // （一次性接多个原子任务→共享路线同时完成→依次提交计次）
    personalForm: {
      account: '善木木',
      task_times: personalTask.view.task_times,
      clear_nearby_probability: personalTask.view.clear_nearby_probability,
      route_complete_timeout: personalTask.view.route_complete_timeout,
      bind_mode: 'background',
    },
    // 原子任务清单：key + 走到NPC时间（地图固有内容，展示用）
    atomicTasks: (personalTask.view.atomic_tasks ?? []).map((a: any) => ({ key: a.key, walk_time: a.walk_time })),

    itemCatalog,
    heroInventories,
    heroPools,
    heroNames,

    // 物品栏：初始 = endless 继承链英雄（hxd）真实物品栏
    invSlots: heroInventories[endlessHeroKey].map(s => ({ ...s })) as InvSlot[],

    // 圣痕：3 套选 1；初值 = endless 链 hero.stigmata（is_open=true → use_index）
    stigmataSet: (endlessTask.hero.stigmata?.is_open ? endlessTask.hero.stigmata.use_index : null) as number | null,

    // 神碎：use_index [页,位置] 多选（最多4条）；absorb_index 唯一吸收位
    shardPages: {
      use_index: (endlessTask.hero.shard?.use_index ?? []).map((p: number[]) => [...p]) as [number, number][],
      absorb_index: (endlessTask.hero.shard?.absorb_index ?? null) as [number, number] | null
    },

    // 卡牌：5行×7列矩阵，use_index [行,列] 多选（最多8张）
    cardGrid: {
      use_index: (endlessTask.hero.card?.use_index ?? []).map((p: number[]) => [...p]) as [number, number][]
    },

    // 技能格初值 = endless 链英雄（hxd）池默认链
    skillKeys: defaultSkillKeys(heroPools[endlessHeroKey], (endlessTask.view.skills ?? []).map((s: any) => s.skill)) as SkillKeys,

    learnSeq: ['1·1', '1·3', '1·1', '2·1'],

    // 无尽路线：真实 endless_single 21 节点（继承链合并结果）
    routePoints: adaptPoints(endlessTask.view.points) as RoutePoint[],

    // 圣痕任务路线（2 节点：走到圣痕NPC / 返回守卫队长）
    stigmataRoutePoints: adaptPoints(stigmataTask.view.points) as RoutePoint[]
  }),
  getters: {
    dirty(): boolean {
      const base = this.planSnapshots[this.activePlanId]
      if (!base) return false
      return snapOf(this) !== base
    },
    // 当前选中任务的类型
    activePlanType(): 'endless' | 'endless_single' | 'fishing' | 'patrol' | 'stigmata' | 'wind_dragon' | 'game_count' | 'timed_quit' | 'ingame_special' | 'reputation' | 'personal' {
      for (const g of this.planGroups) {
        if (g.plans.some(p => p.id === this.activePlanId)) {
          if (g.id === 'g2') return 'fishing'
          if (g.id === 'g3') return 'patrol'
          if (g.id === 'g4') return 'stigmata'
          if (g.id === 'g5') return 'wind_dragon'
          if (g.id === 'g6') return 'endless_single'
          if (g.id === 'g7') return 'game_count'
          if (g.id === 'g8') return 'timed_quit'
          if (g.id === 'g9') return 'ingame_special'
          if (g.id === 'g10') return 'reputation'
          if (g.id === 'g11') return 'personal'
          return 'endless'
        }
      }
      return 'endless'
    },
    // 当前巡逻预设的节点预览（真实 route_presets）
    patrolSchemePoints(): RoutePoint[] {
      return this.routeSchemes[this.patrolForm.route_scheme] ?? []
    },
    catalogItem() {
      return (key: string | null) => this.itemCatalog.find(i => i.key === key) ?? null
    },
    // 当前英雄技能池（英雄无池 = 空数组）
    skills(): Skill[] {
      return this.heroPools[this.heroKey] ?? []
    },
    // 元素组合英雄判定：池内存在带 elements 元数据的条目即为组合英雄
    isComboHero(): boolean {
      return this.skills.some(s => s.elements?.length)
    },
    // 裁剪后技能子集：五格已选技能（Q/W/E/R/T 键位顺序）——路线动作只能用这份清单
    learnedSkills(): Skill[] {
      return (['Q', 'W', 'E', 'R', 'T'] as const)
        .map(k => this.skills.find(s => s.desc === this.skillKeys[k] && s.key === k))
        .filter((s): s is Skill => !!s)
    }
  },
  actions: {
    // 英雄切换：写 heroKey，技能格重置为该英雄池默认链，物品栏重置为该英雄真实默认
    setHero(key: string | null) {
      // null = 不配置英雄：全程平A，技能池空、物品栏空位起步
      this.heroKey = key ?? ''
      this.skillKeys = key ? defaultSkillKeys(this.heroPools[key] ?? []) : { Q: null, W: null, E: null, R: null, T: null }
      const inv = (key ? this.heroInventories[key] : null) ?? [0, 1, 2, 3, 4, 5].map(slot => ({ slot, item: slot === 5 ? 'pickup' : null }))
      this.invSlots = inv.map(s => ({ ...s }))
    },
    // 设置某键位技能并级联清空：元素数大于基准的已选组合技能置 null（链断须重选）。
    // Q 与组合系统无关——改 Q 不清其他
    setSkillKey(key: keyof SkillKeys, desc: string | null) {
      const baseDesc = desc ?? this.skillKeys[key]
      const baseCount = parseSkillElements(baseDesc).length
      this.skillKeys[key] = desc
      if (key === 'Q') return
      for (const k of ['W', 'E', 'R', 'T'] as const) {
        if (k === key) continue
        const other = this.skillKeys[k]
        if (other && parseSkillElements(other).length > baseCount) {
          this.skillKeys[k] = null
        }
      }
    },
    setInventoryItem(slotIdx: number, itemKey: string) {
      const s = this.invSlots.find(x => x.slot === slotIdx)
      if (s) { s.item = itemKey }
    },
    clearSlot(slotIdx: number) {
      const s = this.invSlots.find(x => x.slot === slotIdx)
      if (s) { s.item = null }
    },
    setStigmataSet(idx: number) {
      this.stigmataSet = this.stigmataSet === idx ? null : idx
    },
    // 返回值：null=成功；string=拒绝原因（激活与吸收同位置互斥规则）
    toggleShardPos(page: number, pos: number): string | null {
      const arr = this.shardPages.use_index
      const i = arr.findIndex(([p, q]) => p === page && q === pos)
      if (i >= 0) { arr.splice(i, 1); return null }
      // 规则：不能在吸收覆盖的位置上激活神碎
      const ab = this.shardPages.absorb_index
      if (ab && ab[0] === page && ab[1] === pos) {
        return `第${page}页位置${pos}已设为吸收覆盖，不能在该位置激活神碎！`
      }
      if (arr.length < 4) { arr.push([page, pos]); return null }
      return null
    },
    toggleAbsorb(page: number, pos: number): string | null {
      const ab = this.shardPages.absorb_index
      if (ab && ab[0] === page && ab[1] === pos) { this.shardPages.absorb_index = null; return null }
      // 规则：不能在激活的位置上吸收覆盖神碎
      if (this.shardPages.use_index.some(([p, q]) => p === page && q === pos)) {
        return `第${page}页位置${pos}已激活神碎，不能在该位置吸收覆盖！`
      }
      this.shardPages.absorb_index = [page, pos]
      return null
    },
    toggleCardPos(row: number, col: number) {
      const arr = this.cardGrid.use_index
      const i = arr.findIndex(([r, c]) => r === row && c === col)
      if (i >= 0) arr.splice(i, 1)
      else if (arr.length < 8) arr.push([row, col])
    },
    addPatrolTarget() {
      this.patrolTargets.push({ name: '', count: 1 })
    },
    removePatrolTarget(idx: number) {
      this.patrolTargets.splice(idx, 1)
    },
    toggleGroup(id: string) {
      const g = this.planGroups.find(x => x.id === id)
      if (g) g.collapsed = !g.collapsed
    },
    // 刷装备切换预设：当前路线整体替换为新预设副本（方案随后独立演化）
    applyPatrolScheme(key: string) {
      this.patrolForm.route_scheme = key
      this.routePoints = deepClone(routeSchemes[key] ?? [])
    },
    selectPlan(id: string) {
      if (!id || id === this.activePlanId) return
      // 当前草稿连未保存修改一起stash——每方案独立草稿，切换不丢
      // （activePlanId 为空 = 来源方案已删除，其草稿随方案销毁不再stash）
      if (this.activePlanId) this.planDrafts[this.activePlanId] = captureDraft(this)
      const stashed = this.planDrafts[id]
      if (stashed) {
        applyDraft(this, stashed)
      } else {
        // 首访方案：从系统基线深拷贝初始化（拷贝而非引用，各方案独立演化）
        const type = planTypeOfGroup(this.planGroups, id)
        applyDraft(this, buildBaselineDraft(TYPE_HERO[type] ?? endlessHeroKey, type))
      }
      this.activePlanId = id
      this._ensureSnapshot()
    },
    // 首访/初始化时建立保存点基线：未动过的方案是干净的
    _ensureSnapshot() {
      if (!this.planSnapshots[this.activePlanId]) {
        this.planSnapshots[this.activePlanId] = snapOf(this)
      }
    },
    saveAll() {
      // 保存当前方案草稿：未来落地为补丁写盘；原型阶段更新保存点
      this.planSnapshots[this.activePlanId] = snapOf(this)
      // stash 同步——避免切走后切回读到保存前的旧草稿
      this.planDrafts[this.activePlanId] = captureDraft(this)
    },
    initSnapshot() {
      this._ensureSnapshot()
    },
    _renumberRoutePoints() {
      this.routePoints.forEach((p, i) => { p.index = i + 1 })
    },
    addRoutePoint() {
      this.insertRoutePoint(this.routePoints.length)
    },
    clearRoutePoints() {
      this.routePoints.splice(0, this.routePoints.length)
    },
    // ============ 风龙技能优先级列表（顺序 = 轮询优先级） ============
    wdSetSkill(index: number, skill: string | null) {
      if (this.wdSkills[index] && skill) this.wdSkills[index].skill = skill
    },
    wdAddSkill() {
      // 默认补池内第一个不在列表中的技能，没有则复制末行占位
      const pool = this.heroPools[this.heroKey] ?? []
      const used = new Set(this.wdSkills.map(s => s.skill))
      const next = pool.find(s => !used.has(s.desc))
      this.wdSkills.push({ skill: next?.desc ?? pool[0]?.desc ?? '' })
    },
    wdRemoveSkill(index: number) {
      this.wdSkills.splice(index, 1)
    },
    wdMoveSkill(index: number, dir: -1 | 1) {
      const j = index + dir
      if (j < 0 || j >= this.wdSkills.length) return
      const [row] = this.wdSkills.splice(index, 1)
      this.wdSkills.splice(j, 0, row)
    },
    insertRoutePoint(pos: number) {
      const n = this.routePoints.length + 1
      const prev = this.routePoints[pos - 1] ?? this.routePoints[pos]
      this.routePoints.splice(pos, 0, {
        index: n,
        desc: '',
        scene: prev?.scene ?? null,
        coords: null,
        mini_coords: null,
        time: 5,
        walk_mode: 1,
        actions: []
      })
      this._renumberRoutePoints()
    },
    moveRoutePoint(from: number, to: number) {
      if (from === to || from < 0 || to < 0 || from >= this.routePoints.length || to >= this.routePoints.length) return
      const [moved] = this.routePoints.splice(from, 1)
      this.routePoints.splice(to, 0, moved)
      this._renumberRoutePoints()
    },
    removeRoutePoint(index: number) {
      const i = this.routePoints.findIndex(p => p.index === index)
      if (i === -1) return
      this.routePoints.splice(i, 1)
      this._renumberRoutePoints()
    },
    updateRoutePoint(index: number, patch: Partial<RoutePoint>) {
      const pt = this.routePoints.find(p => p.index === index)
      if (pt) { Object.assign(pt, patch) }
    },
    addPointAction(index: number, action: RouteAction) {
      const pt = this.routePoints.find(p => p.index === index)
      if (pt) { pt.actions.push(action) }
    },
    removePointAction(index: number, ai: number) {
      const pt = this.routePoints.find(p => p.index === index)
      if (pt) { pt.actions.splice(ai, 1) }
    },
    startActive() {
      for (const g of this.planGroups) {
        const pl = g.plans.find((x: any) => x.id === this.activePlanId)
        if (pl) { pl.running = true; return }
      }
    },
    removePlan(id: string) {
      for (const g of this.planGroups) {
        const idx = g.plans.findIndex(p => p.id === id)
        if (idx === -1) continue
        g.plans.splice(idx, 1)
        delete this.planDrafts[id]
        delete this.planSnapshots[id]
        if (this.activePlanId === id) {
          const next = g.plans[idx] ?? g.plans[idx - 1] ?? this.planGroups.flatMap(x => x.plans)[0]
          const nid = next?.id ?? ''
          // 被删方案的草稿随它销毁，直接跳：手动恢复目标草稿
          this.activePlanId = ''
          if (nid) this.selectPlan(nid)
        }
        return
      }
    },
    addPlan(groupId: string, plan: { name: string; account: string; hero?: string }) {
      const g = this.planGroups.find(x => x.id === groupId)
      if (!g) return
      const id = 'p' + Math.random().toString(36).slice(2, 8)
      g.plans.push({ id, ...plan })
      g.collapsed = false
      this.selectPlan(id)
    }
  }
})
