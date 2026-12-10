import { defineStore } from 'pinia'
// 真实配置快照：启动时由 main.ts 从 /api/snapshot 实时拉取（与 YAML 继承链同源），
// 经 boot 模块注入——禁止手抄配置数据进本文件（手抄会与真实配置漂移）
import { boot } from './boot'
import { api } from '../api'
const snapshotJson = boot.snapshot as any

// 中文下拉选项统一按拼音排序；语义有先后顺序的选项（难度/移动方式/模板频率）不得使用
export function comparePinyinText(a: string, b: string): number {
  return String(a).localeCompare(String(b), 'zh-Hans-CN-u-co-pinyin')
}
export function sortOptionsPinyin<T extends { label: string }>(options: T[]): T[] {
  return [...options].sort((a, b) => comparePinyinText(a.label, b.label))
}

// 真实用户账号冻结：页面只读展示，测试一律使用专用测试账号
export const PROTECTED_ACCOUNTS = new Set(['善木木', '岁月神偷'])
export function isProtectedAccount(nickname: string | null | undefined): boolean {
  return !!nickname && PROTECTED_ACCOUNTS.has(nickname)
}
function assertEditableAccount(nickname: string | null | undefined) {
  if (isProtectedAccount(nickname)) throw new Error(`账号「${nickname}」已冻结为只读，请使用测试账号验证 UI`)
}
function accountOfPlan(groups: PlanGroup[], id: string): string {
  for (const g of groups) {
    const pl = g.plans.find(x => String(x.id) === String(id))
    if (pl) return pl.account
  }
  return ''
}

// ============ 类型 ============
export interface Plan {
  id: string
  name: string       // 页面显示名（后端已把旧英文自动命名归一为中文任务名）
  rawName?: string   // 数据库存储名；重命名/排查用，页面不直接展示
  account: string
  task: string       // 后端 task_key（组.任务），多模板分组内用于区分真实任务类型
  type: string       // 前端编辑器类型键
  hero?: string
  running?: boolean
}

export interface PlanGroup {
  id: string
  name: string
  taskKeys: string[]  // 分组是展示分类；一个分类可包含多个任务模板（如风龙）
  collapsed?: boolean
  plans: Plan[]
}

export interface Account {
  nickname: string
  floatX: number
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

// 物品栏格位：slot 1-6 即游戏内格子编号/快捷键（2列×3行：1/2 第一行、3/4 第二行、5/6 第三行）
// item 存 item key（UI 内部表示；真实配置存 item_id，key↔id 双射无损）
export interface InvSlot {
  slot: number
  item: string | null
}

// 技能池条目：对齐真实 heroes/*.yaml skills 结构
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

// 路线动作：对齐真实 YAML 结构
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
// 路线节点：字段名对齐真实 YAML（coords/mini_coords/walk_mode）。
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
  first_kill?: boolean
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
const itemKeyByName: Record<string, string> = Object.fromEntries(itemCatalog.map(i => [i.name, i.key]))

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
  // 第6格（slot 6）恒为拾取：游戏内固定分配不可配置，未写入 YAML 的英雄（stub/缺省）同样补足
  filled.set(6, 'pickup')
  heroInventories[key] = [1, 2, 3, 4, 5, 6].map(slot => ({ slot, item: filled.get(slot) ?? null }))
}

// 路线动作适配：真实 item_id → UI item key
function adaptAction(a: any): RouteAction {
  if (a.type === 'item') {
    // 系统路线文件原始动作写物品名；配置加载管线注入后写 item_id。
    // 编辑器统一用 key，两种来源都无损归一。
    const raw = a.item_id ?? a.item
    const key = typeof raw === 'number' ? itemKeyById[raw] : (itemKeyByName[raw] ?? raw)
    return { type: 'item', item: key ?? String(raw ?? ''), coords: a.coords ?? null }
  }
  if (a.type === 'skill') {
    return { type: 'skill', skill: a.skill, key: a.key, target_coords: a.target_coords ?? null }
  }
  return { type: 'msg', content: a.content ?? '' }
}
function adaptPoints(raw: any[] | undefined): RoutePoint[] {
  // 扩展字段透传（task/first_kill/interval_start/entrance_to_start_time 等任务特有标记），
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
const fishingPlanningTask = snap.tasks.fishing_planning
const stigmataTask = snap.tasks.upgrade_stigmata
const windDragonTask = snap.tasks.paladin_wind_dragon
const endlessSingleTask = snap.tasks.endless_single
const gameCountTask = snap.tasks.game_count
const timedQuitTask = snap.tasks.timed_quit
const reputationTask = snap.tasks.daily_reputation
const specialTask = snap.tasks.ingame_special
const personalTask = snap.tasks.personal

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

// 任务级物品栏基线：任务 YAML 自带 [hero] inventory 的以任务为准
// （钓鱼鱼竿、刷装备跳刀/宠物食物、声望/声望钓鱼转场卷轴等），不继承英雄满配物品栏
function adaptInventory(rawList: any[]): { slot: number; item: string | null }[] {
  // 补齐六格：未配置的槽位为空（第6格默认拾取），物品栏完整镜像war3背包UI
  const items = new Map((rawList ?? []).map(e => [e.slot, itemKeyById[e.item_id] ?? null]))
  return [1, 2, 3, 4, 5, 6].map(slot => ({ slot, item: items.has(slot) ? items.get(slot)! : slot === 6 ? 'pickup' : null }))
}
const TASK_INVENTORY: Record<string, { slot: number; item: string | null }[]> = {
  fishing: adaptInventory((fishingTask as any).hero?.inventory),
  fishing_planning: adaptInventory((fishingPlanningTask as any).hero?.inventory),
  patrol: adaptInventory((patrolTask as any).hero?.inventory),
  reputation: adaptInventory((reputationTask as any).hero?.inventory),
  ingame_special: adaptInventory((specialTask as any).hero?.inventory),
}

// 方案类型 → 基线英雄（新建/首访方案的初始英雄）
const TYPE_HERO: Record<string, string> = {
  endless: endlessHeroKey, endless_single: endlessHeroKey,
  patrol: '', fishing: endlessHeroKey, fishing_planning: endlessHeroKey, stigmata: 'shaman', wind_dragon: 'paladin',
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

// 声望城市编排草稿归一化：旧补丁可能仍写 atomic_task/route 单任务字段。
// 若该任务能映射到 variants 中的单任务方案，草稿直接转成 selected 新结构，
// 避免 UI 显示一套、运行层兼容逻辑却执行旧字段另一套。
function cloneCityOrchestration(city: any): any {
  const out = deepClone(city ?? {})
  const legacyKey = out.atomic_task
  if (!legacyKey || !Array.isArray(out.variants)) return out
  const match = out.variants.find((v: any) =>
    Array.isArray(v?.atomic_tasks) && v.atomic_tasks.length === 1 && v.atomic_tasks[0]?.key === legacyKey
  )
  if (!match) return out
  out.selected = match.key
  delete out.atomic_task
  delete out.route
  delete out.points
  return out
}

// 方案可编辑状态键（捕获/恢复/基线共用清单）
const DRAFT_KEYS = [
  'heroKey', 'form', 'endlessSingleForm', 'patrolForm', 'fishingForm', 'stigmataForm', 'windDragonForm',
  'gameCountForm', 'timedQuitForm', 'specialForm', 'reputationForm', 'personalForm',
  'invSlots', 'stigmataSet', 'shardPages', 'cardGrid', 'skillKeys', 'routePoints', 'patrolTargets', 'wdSkills',
  'routeId', 'routeEntity', 'routeOptions'
] as const

function captureDraft(s: any): Record<string, any> {
  const d: Record<string, any> = {}
  for (const k of DRAFT_KEYS) d[k] = deepClone(s[k])
  return d
}
function applyDraft(s: any, d: Record<string, any>) {
  if ('draftProgrammaticSeq' in s) s.draftProgrammaticSeq++
  for (const k of DRAFT_KEYS) if (k in d) s[k] = deepClone(d[k])
}

// 基线草稿工厂：系统初始方案的干净副本——每次调用产出全新对象，
// 用户方案从它独立演化（拷贝而非引用，互不影响）
function buildBaselineDraft(heroKey: string, type = 'endless'): Record<string, any> {
  return {
    heroKey,
    form: {
      account: '善木木',
      loop: deepClone(endlessTask.view.loop ?? {}),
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
    },
    endlessSingleForm: {
      account: '善木木',
      loop: deepClone(endlessSingleTask.view.loop ?? {}),
      min_level: endlessSingleTask.view.min_level,
      max_level: endlessSingleTask.view.max_level,
      refresh_timer: endlessSingleTask.view.refresh_timer,
      use_shard_floor: endlessSingleTask.view.use_shard_floor,
      drink_floor: endlessSingleTask.view.drink_floor,
      pet_feed_interval: endlessSingleTask.view.pet_feed_interval,
      bind_mode: 'background',
    },
    patrolForm: {
      account: '山大王',
      feed_only_interval: patrolTask.view.feed_only_interval,
    },
    fishingForm: {
      account: '山大王',
      loop: deepClone(fishingTask.view.loop ?? {}),
      clear_nearby_probability: fishingTask.view.clear_nearby_probability,
    },
    stigmataForm: {
      account: '善木木',
      clear_nearby_probability: stigmataTask.view.clear_nearby_probability,
      opportunity: deepClone(stigmataTask.view.opportunity ?? {}),
    },
    windDragonForm: {
      account: '善木木',
      open_boss: windDragonTask.view.open_boss,
      loop: deepClone(windDragonTask.view.loop ?? {}),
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
      loop: deepClone(personalTask.view.loop ?? {}),
      clear_nearby_probability: personalTask.view.clear_nearby_probability,
      route_complete_timeout: personalTask.view.route_complete_timeout,
      bind_mode: 'background',
    },
    specialForm: {
      account: '善木木',
      orchestration: {
        reputation: { enabled: specialTask.view.orchestration?.reputation?.enabled ?? true },
        blackstone: cloneCityOrchestration(specialTask.view.orchestration?.blackstone ?? { enabled: true, target_reputation: 150, reputation_per_run: 5, loop: { interval: 1.5 } }),
        forest: cloneCityOrchestration(specialTask.view.orchestration?.forest ?? { enabled: true, target_reputation: 150, reputation_per_run: 10, loop: { interval: 1.5 } }),
        fishing: deepClone(specialTask.view.orchestration?.fishing ?? { enabled: true }),
      },
      loop: deepClone(specialTask.view.loop ?? {}),
      bind_mode: 'background',
    },
    reputationForm: {
      account: '善木木',
      orchestration: {
        blackstone: cloneCityOrchestration(reputationTask.view.orchestration?.blackstone ?? {}),
        forest: cloneCityOrchestration(reputationTask.view.orchestration?.forest ?? {}),
      },
      clear_nearby_probability: reputationTask.view.clear_nearby_probability,
      bind_mode: 'background',
    },
    gameCountForm: {
      account: '善木木',
      loop: deepClone(gameCountTask.view.loop ?? {}),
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
      : [1, 2, 3, 4, 5, 6].map(slot => ({ slot, item: slot === 6 ? 'pickup' : null }))),
    stigmataSet: endlessTask.hero.stigmata?.is_open ? endlessTask.hero.stigmata.use_index : null,
    shardPages: {
      use_index: (endlessTask.hero.shard?.use_index ?? []).map((p: number[]) => [...p]),
      absorb_index: deepClone(endlessTask.hero.shard?.absorb_index ?? null)
    },
    cardGrid: {
      use_index: (endlessTask.hero.card?.use_index ?? []).map((p: number[]) => [...p])
    },
    skillKeys: defaultSkillKeys(heroPools[heroKey] ?? [], (endlessTask.view.skills ?? []).map((s: any) => s.skill)),
    // 路线基线按类型：刷装备用自身路线，其余单路线任务走无尽基线；
    // 个人成就是多原子路线动态组合，不属于单一路线编辑器
    routePoints: type === 'patrol' ? adaptPoints(patrolTask.view.points)
      : adaptPoints(endlessTask.view.points),
    routeId: endlessTask.view.route ?? 'endless_main',
    routeEntity: null,
    routeOptions: [],
  }
}

// ============ 任务类型注册表 ============
// 前端类型键（PlanPage 模板分支用） ↔ 后端 task_key（组.任务） ↔ 快照键（YAML 文件主名）
const TYPE_DEFS: { type: string; taskKey: string; snapKey: string }[] = [
  { type: 'endless', taskKey: 'endless.endless', snapKey: 'endless' },
  { type: 'endless_single', taskKey: 'endless.endless_single', snapKey: 'endless_single' },
  { type: 'fishing', taskKey: 'others.fishing', snapKey: 'fishing' },
  { type: 'fishing_planning', taskKey: 'others.fishing_planning', snapKey: 'fishing_planning' },
  { type: 'patrol', taskKey: 'others.patrol_loot', snapKey: 'patrol_loot' },
  { type: 'stigmata', taskKey: 'others.upgrade_stigmata', snapKey: 'upgrade_stigmata' },
  { type: 'game_count', taskKey: 'others.game_count', snapKey: 'game_count' },
  { type: 'timed_quit', taskKey: 'others.timed_quit', snapKey: 'timed_quit' },
  { type: 'reputation', taskKey: 'reputation.daily_reputation', snapKey: 'daily_reputation' },
  { type: 'personal', taskKey: 'achievements.personal', snapKey: 'personal' },
  { type: 'ingame_special', taskKey: 'festival.ingame_special', snapKey: 'ingame_special' },
  { type: 'wind_dragon', taskKey: 'wind_dragon.paladin_wind_dragon', snapKey: 'paladin_wind_dragon' },
  { type: 'wind_dragon', taskKey: 'wind_dragon.wind_dragon', snapKey: 'wind_dragon' },
]
function typeOfTaskKey(tk: string): string {
  return TYPE_DEFS.find(d => d.taskKey === tk)?.type ?? 'endless'
}
function snapKeyOfType(t: string): string {
  return TYPE_DEFS.find(d => d.type === t)?.snapKey ?? t
}
function labelOfTypeDef(d: { type: string; snapKey: string }): string {
  return (snap.tasks[d.snapKey] as any)?.view?.name ?? d.type
}

// 二级面板分组是“展示分类”，不等于任务模板：风龙两个模板同属一组；
// 节日活动是分类，里面的模板名仍取任务 YAML（声望+钓鱼）。
// 顺序为 2026-12-05 与用户确认的使用频率顺序。
const GROUP_DEFS: { id: string; name: string; taskKeys: string[] }[] = [
  { id: 'fishing', name: '钓鱼', taskKeys: ['others.fishing', 'others.fishing_planning'] },
  { id: 'game_count', name: '刷局数', taskKeys: ['others.game_count'] },
  { id: 'endless', name: '多局无尽', taskKeys: ['endless.endless'] },
  { id: 'endless_single', name: '局内无尽', taskKeys: ['endless.endless_single'] },
  { id: 'reputation', name: '每日声望', taskKeys: ['reputation.daily_reputation'] },
  { id: 'wind_dragon', name: '风龙', taskKeys: ['wind_dragon.paladin_wind_dragon', 'wind_dragon.wind_dragon'] },
  { id: 'patrol', name: '刷装备', taskKeys: ['others.patrol_loot'] },
  { id: 'personal', name: '个人成就', taskKeys: ['achievements.personal'] },
  { id: 'festival', name: '节日活动', taskKeys: ['festival.ingame_special'] },
  { id: 'stigmata', name: '升级圣痕', taskKeys: ['others.upgrade_stigmata'] },
  { id: 'timed_quit', name: '定时退出', taskKeys: ['others.timed_quit'] },
]

// 新建弹窗模板顺序跟随分组顺序；一组多模板时按组内声明顺序展开。
const ORDERED_TYPE_DEFS: typeof TYPE_DEFS = []
for (const g of GROUP_DEFS) {
  for (const taskKey of g.taskKeys) {
    const def = TYPE_DEFS.find(d => d.taskKey === taskKey)
    if (def && !ORDERED_TYPE_DEFS.includes(def)) ORDERED_TYPE_DEFS.push(def)
  }
}
for (const def of TYPE_DEFS) if (!ORDERED_TYPE_DEFS.includes(def)) ORDERED_TYPE_DEFS.push(def)

function buildTaskTemplates() {
  return ORDERED_TYPE_DEFS.map(d => ({ label: labelOfTypeDef(d), value: d.taskKey, type: d.type }))
}
function findGroupForTask(groups: PlanGroup[], taskKey: string): PlanGroup | undefined {
  return groups.find(g => g.taskKeys.includes(taskKey))
}

// 运行中方案 id 集（启动时快照；启停动作后本地维护）
function runningIds(): Set<string> {
  return new Set((boot.processes ?? []).filter((p: any) => p.running).map((p: any) => String(p.profile_id ?? '')))
}

// 分组骨架恒含全部任务类型：空分组折叠、有方案的展开——
// 新建对话框的模板选项与组头 + 号依赖全量类型在位
function buildPlanGroups(): PlanGroup[] {
  const running = runningIds()
  const groups = GROUP_DEFS.map(d => ({
    id: d.id,
    name: d.name,
    taskKeys: [...d.taskKeys],
    collapsed: true,
    plans: [] as Plan[]
  }))
  for (const p of boot.profiles) {
    const g = findGroupForTask(groups, p.task)
    if (!g) continue
    g.plans.push({
      id: String(p.id),
      name: p.display_name ?? p.name,
      rawName: p.name,
      account: p.account,
      task: p.task,
      type: typeOfTaskKey(p.task),
      hero: p.hero ? (heroNames[p.hero] ?? p.hero) : undefined,
      running: running.has(String(p.id))
    })
  }
  for (const g of groups) g.collapsed = g.plans.length === 0
  return groups
}

// 账号色板：后端不存展示色，按列表序稳定分配
const ACCOUNT_PALETTE = ['#5b8def', '#e0a75a', '#b06ae0', '#4cc38a', '#e06a8a', '#6ab8e0']
function buildAccounts(): Account[] {
  const running = runningIds()
  const runningAccounts = new Set(
    (boot.profiles ?? []).filter((p: any) => running.has(String(p.id))).map((p: any) => p.account)
  )
  return (boot.accounts ?? []).map((a: any, i: number) => ({
    nickname: a.nickname,
    floatX: a.float_x ?? 0,
    floatY: a.float_y ?? 100,
    running: runningAccounts.has(a.nickname),
    note: a.note ?? '',
    color: ACCOUNT_PALETTE[i % ACCOUNT_PALETTE.length]
  }))
}

function typeOfPlan(groups: any[], planId: string): string {
  for (const g of groups) {
    const p = g.plans.find((x: any) => x.id === planId)
    if (p) return p.type ?? typeOfTaskKey(p.task ?? '')
  }
  return 'endless'
}

// timed_quit 配置使用本地时间字符串；naive-ui datetime 使用毫秒时间戳
function quitTimeToMs(value: any): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) return value
  if (typeof value !== 'string' || !value.trim()) return null
  const normalized = value.trim().replace('T', ' ')
  const m = normalized.match(/^(\d{4})-(\d{2})-(\d{2})[ ](\d{2}):(\d{2})(?::(\d{2}))?$/)
  if (!m) return null
  const dt = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]), Number(m[6] ?? 0))
  return Number.isNaN(dt.getTime()) ? null : dt.getTime()
}

function defaultQuitTimeMs(): number {
  const dt = new Date()
  dt.setDate(dt.getDate() + 1)
  dt.setHours(5, 1, 0, 0)
  return dt.getTime()
}

function msToQuitTime(value: number | null): string | null {
  if (value == null || !Number.isFinite(value)) return null
  const dt = new Date(value)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())} ${pad(dt.getHours())}:${pad(dt.getMinutes())}:${pad(dt.getSeconds())}`
}

// ============ 方案编辑视图 → 草稿映射（5.1 核心） ============
// 真实合并数据初始化草稿：先铺类型基线（未知字段兜底），再用 planview 逐字段覆写。
// 只有本类型的表单需要真实值——草稿按方案私有，跨类型表单永远不会被该方案展示。
function draftFromPlanData(type: string, pv: any): Record<string, any> {
  const view = pv.view ?? {}
  const hero = pv.hero ?? {}
  const gl = pv.globals ?? {}
  const heroKey = pv.hero_key ?? ''
  const account = pv.profile?.account ?? ''
  const d = buildBaselineDraft(heroKey, type)

  d.heroKey = heroKey
  // 各类型表单：账户统一取方案行；数值/枚举字段取合并视图（含补丁）
  const bind = gl.war3_bind_mode ?? 'background'
  if (type === 'endless') {
    Object.assign(d.form, {
      account,
      loop: deepClone(view.loop ?? {}), wait_time: view.wait_time,
      min_level: view.min_level, max_level: view.max_level,
      use_shard_floor: view.use_shard_floor, drink_floor: view.drink_floor,
      pet_feed_interval: view.pet_feed_interval, refresh_timer: view.refresh_timer,
      difficulty: view.difficulty,
      load_save: hero.load_save ?? '',
      bind_mode: bind,
    })
  } else if (type === 'endless_single') {
    Object.assign(d.endlessSingleForm, {
      account,
      loop: deepClone(view.loop ?? {}),
      min_level: view.min_level, max_level: view.max_level,
      refresh_timer: view.refresh_timer,
      use_shard_floor: view.use_shard_floor, drink_floor: view.drink_floor,
      pet_feed_interval: view.pet_feed_interval,
      bind_mode: bind
    })
  } else if (type === 'patrol') {
    Object.assign(d.patrolForm, {
      account,
      feed_only_interval: view.feed_only_interval
    })
    d.patrolTargets = (view.desired_items ?? []).map((x: any) => ({ name: x.name, count: x.count }))
  } else if (type === 'fishing') {
    Object.assign(d.fishingForm, {
      account,
      loop: deepClone(view.loop ?? {}),
      clear_nearby_probability: view.clear_nearby_probability
    })
  } else if (type === 'fishing_planning') {
    Object.assign(d.fishingForm, {
      account,
      clear_nearby_probability: view.clear_nearby_probability
    })
  } else if (type === 'stigmata') {
    Object.assign(d.stigmataForm, {
      account,
      clear_nearby_probability: view.clear_nearby_probability,
      opportunity: deepClone(view.opportunity ?? {})
    })
  } else if (type === 'wind_dragon') {
    Object.assign(d.windDragonForm, {
      account,
      open_boss: view.open_boss,
      loop: deepClone(view.loop ?? {}),
      pet_feed_interval: view.pet_feed_interval,
      cast_target_coords: (view.cast_target_coords ?? [0, 0]).join(','),
      poll_interval: view.poll_interval,
      ready_delay: view.ready_delay,
      cast_settle: view.cast_settle,
      cast_confirm_time: view.cast_confirm_time,
      reselect_idle_time: view.reselect_idle_time,
      f1_min_interval: view.f1_min_interval,
      boss_open_timeout: view.boss_open_timeout,
      boss_reopen_timeout: view.boss_reopen_timeout,
      boss_alive_timeout: view.boss_alive_timeout,
      boss_alive_interval: view.boss_alive_interval,
      icon_sim: view.icon_sim
    })
    d.wdSkills = (view.skills ?? []).map((s: any) => ({ skill: s.skill }))
  } else if (type === 'game_count') {
    Object.assign(d.gameCountForm, {
      account,
      loop: deepClone(view.loop ?? {}),
      idle_time: view.idle_time,
      difficulty: view.difficulty,
      bind_mode: bind
    })
  } else if (type === 'timed_quit') {
    Object.assign(d.timedQuitForm, {
      account,
      quit_time: quitTimeToMs(view.quit_time) ?? defaultQuitTimeMs(),
      in_game_wait: view.in_game_wait
    })
  } else if (type === 'ingame_special') {
    Object.assign(d.specialForm, {
      account,
      orchestration: {
        reputation: { enabled: view.orchestration?.reputation?.enabled ?? true },
        blackstone: cloneCityOrchestration(view.orchestration?.blackstone ?? { enabled: true, target_reputation: 150, reputation_per_run: 5, loop: { interval: 1.5 } }),
        forest: cloneCityOrchestration(view.orchestration?.forest ?? { enabled: true, target_reputation: 150, reputation_per_run: 10, loop: { interval: 1.5 } }),
        fishing: deepClone(view.orchestration?.fishing ?? { enabled: true }),
      },
      loop: deepClone(view.loop ?? {}),
      bind_mode: bind
    })
  } else if (type === 'reputation') {
    Object.assign(d.reputationForm, {
      account,
      orchestration: {
        blackstone: cloneCityOrchestration(view.orchestration?.blackstone ?? {}),
        forest: cloneCityOrchestration(view.orchestration?.forest ?? {}),
      },
      clear_nearby_probability: view.clear_nearby_probability,
      bind_mode: bind
    })
  } else if (type === 'personal') {
    Object.assign(d.personalForm, {
      account,
      loop: deepClone(view.loop ?? {}),
      clear_nearby_probability: view.clear_nearby_probability,
      route_complete_timeout: view.route_complete_timeout,
      bind_mode: bind
    })
  }

  // 英雄段：物品栏/圣痕/神碎/卡牌取合并结果（含方案补丁与任务级覆盖）
  d.invSlots = adaptInventory(hero.inventory)
  d.stigmataSet = hero.stigmata?.is_open ? hero.stigmata.use_index : null
  d.shardPages = {
    use_index: (hero.shard?.use_index ?? []).map((x: number[]) => [...x]),
    absorb_index: deepClone(hero.shard?.absorb_index ?? null)
  }
  d.cardGrid = { use_index: (hero.card?.use_index ?? []).map((x: number[]) => [...x]) }
  d.skillKeys = defaultSkillKeys(heroPools[heroKey] ?? [], (view.skills ?? []).map((s: any) => s.skill))

  // 路线：数据归属路线实体。view.points 只是 route 引用注入结果，
  // 编辑器以 pv.route.content.points 为草稿；切换引用时整体换到另一条实体。
  const route = (pv as any).route
  d.routeId = route?.id ?? view.route ?? ''
  d.routeEntity = route ? deepClone(route) : null
  d.routeOptions = deepClone((pv as any).route_options ?? [])
  d.routePoints = adaptPoints(route?.content?.points ?? view.points)
  return d
}

// ============ 草稿 → 编辑视图序列化（保存逆映射） ============
// 叠加式构造：克隆装载时的原始 view/hero/globals，仅覆写编辑器管理的字段——
// 未编辑键自然保持原值，后端 diff 只对真实变化产出补丁。
const itemIdByKey: Record<string, number> = Object.fromEntries(itemCatalog.map(i => [i.key, i.id]))

function invItemId(key: string | null): number | null {
  if (!key) return null
  if (itemIdByKey[key] != null) return itemIdByKey[key]
  const byName = itemCatalog.find(i => i.name === key)?.id
  if (byName != null) return byName
  const n = Number(key)
  return Number.isFinite(n) ? n : null
}

function inverseAction(a: RouteAction): any {
  if (a.type === 'item') {
    const out: any = { type: 'item', item_id: invItemId(a.item ?? null) }
    if (a.coords) out.coords = a.coords
    return out
  }
  if (a.type === 'skill') {
    const out: any = { type: 'skill', skill: a.skill }
    if (a.key) out.key = a.key
    if (a.target_coords) out.target_coords = a.target_coords
    return out
  }
  return { type: 'msg', content: a.content ?? '' }
}

function inversePoints(points: RoutePoint[]): any[] {
  return points.map(p => {
    const out: any = { ...p }
    delete out.index        // UI 编号不入库（真实配置按数组顺序）
    if (out.scene == null) delete out.scene   // scene 为原型编辑维度，空值不产出
    if (!out.first_kill) delete out.first_kill  // false/undefined 与缺省语义一致，避免产生噪音 diff
    // 空动作序列不产出 actions 键——基线中无动作的点本就缺省该键，
    // 恒产出空数组会造成幻影 diff（与缺省语义等价：运行时按空序列迭代）
    if (p.actions?.length) out.actions = p.actions.map(inverseAction)
    else delete out.actions
    return out
  })
}

function serializeDraft(type: string, d: any, ctx: any): { view: any; hero: any; globals: any } {
  const view = deepClone(ctx.view ?? {})
  const hero = deepClone(ctx.hero ?? {})
  const gl = deepClone(ctx.globals ?? {})
  const bind = (v: string | undefined) => {
    if (!v) return
    gl.war3_bind_mode = v
    // kk_bind_mode 只在后端确认闭包含完整 KK 平台配置时存在；
    // 局内任务的 kk.hotkeys 快捷键实体不构成可写 KK 绑定字段。
    if (gl.kk_bind_mode != null) gl.kk_bind_mode = v
  }

  if (type === 'endless') {
    const f = d.form
    Object.assign(view, {
      loop: deepClone(f.loop), wait_time: f.wait_time,
      min_level: f.min_level, max_level: f.max_level,
      use_shard_floor: f.use_shard_floor, drink_floor: f.drink_floor,
      pet_feed_interval: f.pet_feed_interval, refresh_timer: f.refresh_timer,
      difficulty: f.difficulty,
    })
    hero.load_save = f.load_save ?? ''
    bind(f.bind_mode)
  } else if (type === 'endless_single') {
    const f = d.endlessSingleForm
    Object.assign(view, {
      loop: deepClone(f.loop),
      min_level: f.min_level, max_level: f.max_level,
      refresh_timer: f.refresh_timer,
      use_shard_floor: f.use_shard_floor, drink_floor: f.drink_floor,
      pet_feed_interval: f.pet_feed_interval,
    })
    bind(f.bind_mode)
  } else if (type === 'patrol') {
    const f = d.patrolForm
    Object.assign(view, {
      feed_only_interval: f.feed_only_interval,
      desired_items: (d.patrolTargets ?? []).filter((t: any) => t.name?.trim()).map((t: any) => ({ name: t.name.trim(), count: t.count }))
    })
  } else if (type === 'fishing') {
    const f = d.fishingForm
    Object.assign(view, {
      loop: deepClone(f.loop),
      clear_nearby_probability: f.clear_nearby_probability
    })
  } else if (type === 'fishing_planning') {
    // 规划模式的次数目标在 war3.jiubing2.planning 中，不写回继承来的旧钓鱼 loop.count。
    Object.assign(view, { clear_nearby_probability: d.fishingForm.clear_nearby_probability })
    delete view.loop
  } else if (type === 'stigmata') {
    const f = d.stigmataForm
    Object.assign(view, {
      clear_nearby_probability: f.clear_nearby_probability,
      opportunity: deepClone(f.opportunity ?? {})
    })
  } else if (type === 'wind_dragon') {
    const f = d.windDragonForm
    const isPaladin = ctx.task_key === 'wind_dragon.paladin_wind_dragon'
    Object.assign(view, {
      pet_feed_interval: f.pet_feed_interval,
      cast_target_coords: String(f.cast_target_coords ?? '').split(',').map((x: string) => Number(x.trim()) || 0),
      poll_interval: f.poll_interval,
      ready_delay: f.ready_delay,
      cast_settle: f.cast_settle,
      cast_confirm_time: f.cast_confirm_time,
      reselect_idle_time: f.reselect_idle_time,
      f1_min_interval: f.f1_min_interval,
      icon_sim: f.icon_sim,
      skills: (d.wdSkills ?? []).map((s: any) => ({ skill: s.skill }))
    })
    if (isPaladin) {
      Object.assign(view, {
        open_boss: f.open_boss,
        loop: deepClone(f.loop),
        boss_open_timeout: f.boss_open_timeout,
        boss_reopen_timeout: f.boss_reopen_timeout,
        boss_alive_timeout: f.boss_alive_timeout,
        boss_alive_interval: f.boss_alive_interval
      })
    } else {
      // 普通风龙没有开BOSS/轮数概念；此前共用表单可能误写过这些键，保存时清掉
      for (const k of ['open_boss', 'loop', 'boss_open_timeout', 'boss_reopen_timeout', 'boss_alive_timeout', 'boss_alive_interval']) delete view[k]
    }
  } else if (type === 'game_count') {
    const f = d.gameCountForm
    Object.assign(view, { loop: deepClone(f.loop), idle_time: f.idle_time, difficulty: f.difficulty })
    bind(f.bind_mode)
  } else if (type === 'timed_quit') {
    const f = d.timedQuitForm
    Object.assign(view, { quit_time: msToQuitTime(f.quit_time), in_game_wait: f.in_game_wait })
  } else if (type === 'ingame_special') {
    const f = d.specialForm
    Object.assign(view, {
      loop: deepClone(f.loop)
    })
    if (!view.orchestration) view.orchestration = {}
    if (!view.orchestration.reputation) view.orchestration.reputation = {}
    if (!view.orchestration.fishing) view.orchestration.fishing = {}
    view.orchestration.reputation.enabled = !!(f.orchestration.blackstone?.enabled || f.orchestration.forest?.enabled)
    for (const city of ['blackstone', 'forest']) {
      if (!view.orchestration[city]) view.orchestration[city] = {}
      Object.assign(view.orchestration[city], deepClone(f.orchestration[city] ?? {}))
    }
    Object.assign(view.orchestration.fishing, deepClone(f.orchestration.fishing ?? {}))
    bind(f.bind_mode)
  } else if (type === 'reputation') {
    const f = d.reputationForm
    if (!view.orchestration) view.orchestration = {}
    if (!view.orchestration.blackstone) view.orchestration.blackstone = {}
    if (!view.orchestration.forest) view.orchestration.forest = {}
    Object.assign(view, {
      clear_nearby_probability: f.clear_nearby_probability
    })
    for (const city of ['blackstone', 'forest']) {
      Object.assign(view.orchestration[city], deepClone(f.orchestration[city]))
    }
    bind(f.bind_mode)
  } else if (type === 'personal') {
    const f = d.personalForm
    Object.assign(view, {
      loop: deepClone(f.loop),
      clear_nearby_probability: f.clear_nearby_probability,
      route_complete_timeout: f.route_complete_timeout,
    })
    bind(f.bind_mode)
  }

  // 英雄段：物品栏（key→item_id 逆变换，空格位不产出条目）
  hero.inventory = (d.invSlots ?? [])
    .filter((s: any) => s.item)
    .map((s: any) => ({ slot: s.slot, item_id: invItemId(s.item) }))
    .filter((e: any) => e.item_id != null)
  // 圣痕/神碎/卡牌只在多局无尽编辑器暴露。其他类型不得因为草稿归一化
  // 而凭空创建这些 hero 子树，否则会在无该配置能力的继承链上产生失效补丁。
  if (type === 'endless') {
    // 圣痕：null = 关闭（is_open=false 且不留 use_index 补丁）；选中 = 开启+序号
    if (!hero.stigmata) hero.stigmata = {}
    hero.stigmata.is_open = d.stigmataSet != null
    if (d.stigmataSet != null) hero.stigmata.use_index = d.stigmataSet
    // 神碎/卡牌：矩阵选择直写
    if (!hero.shard) hero.shard = {}
    hero.shard.use_index = deepClone(d.shardPages?.use_index ?? [])
    hero.shard.absorb_index = deepClone(d.shardPages?.absorb_index ?? null)
    if (!hero.card) hero.card = {}
    hero.card.use_index = deepClone(d.cardGrid?.use_index ?? [])
  }

  // 技能格五格 → 学习列表（Q/W/E/R/T 顺序，空位不产出）
  const learned = (['Q', 'W', 'E', 'R', 'T'] as const)
    .map(k => d.skillKeys?.[k])
    .filter((x: string | null | undefined) => !!x)
  if (type !== 'wind_dragon' && learned.length) {
    view.skills = learned.map((s: string) => ({ skill: s }))
  }

  // 路线：方案配置只写 route 引用；points 属路线实体，严禁随任务视图落补丁。
  if (d.routeId) view.route = d.routeId
  delete view.points

  return { view, hero, globals: gl }
}

// 首访方案的异步装载竞态守卫（快速连点只认最后一次）
let selectToken = 0

// ============ Store ============
export const useMockStore = defineStore('mock', {
  state: () => ({
    // 方案隔离存储：
    // planDrafts — 非活动方案的草稿stash（含未保存修改，切换不丢）；
    // planSnapshots — 各方案保存点快照（dirty = 当前草稿与保存点不一致，按方案独立追踪）
    planDrafts: {} as Record<string, Record<string, any>>,
    planSnapshots: {} as Record<string, string>,
    // 方案装载上下文（原始 view/hero/globals/hero_key）：保存序列化的叠加底版
    planContexts: {} as Record<string, any>,
    // 未保存编辑撤销栈：按方案独立保存“编辑前草稿签名”；保存/手动回到保存点时清空
    undoStacks: {} as Record<string, string[]>,
    // 程序化草稿替换计数：select/boot/save-reload/undo 调用 applyDraft 时递增
    draftProgrammaticSeq: 0,
    activePlanId: '',
    planGroups: buildPlanGroups() as PlanGroup[],
    // 新建任务模板：真实任务类型清单，按二级面板分组顺序展开；与展示分组解耦
    taskTemplates: buildTaskTemplates(),

    accounts: buildAccounts() as Account[],

    // 选项
    accountOptions: sortOptionsPinyin((boot.accounts ?? []).map((a: any) => ({
      label: a.nickname,
      value: a.nickname,
      disabled: isProtectedAccount(a.nickname),
    }))),
    // 英雄选项：value = 英雄 key（稳定标识），label = 中文名；全部真实英雄（含空池 stub）
    heroOptions: sortOptionsPinyin(Object.entries(heroNames).map(([key, name]) => ({ label: name, value: key }))),
    difficultyOptions: ['普通', '困难', '噩梦', '地狱', '诸神的黄昏', '折磨一', '折磨二', '折磨三', '折磨四', '折磨五'].map(v => ({ label: v, value: v })),
    sceneOptions: sortOptionsPinyin((snap.scenes as any[]).map(s => ({ label: s.name, value: s.key }))),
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
      loop: deepClone(endlessTask.view.loop ?? {}),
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
    },

    // 巡逻拾荒表单：对齐 patrol_loot 真实结构
    patrolForm: {
      account: '山大王',
      feed_only_interval: patrolTask.view.feed_only_interval,
    },
    // 目标装备清单：真实 desired_items
    patrolTargets: (patrolTask.view.desired_items ?? []).map((d: any) => ({ name: d.name, count: d.count })) as { name: string; count: number }[],

    // 钓鱼表单：对齐 fishing 真实结构
    fishingForm: {
      account: '山大王',
      loop: deepClone(fishingTask.view.loop ?? {}),
      clear_nearby_probability: fishingTask.view.clear_nearby_probability,
    },

    // 圣痕强化表单：对齐 upgrade_stigmata 真实结构
    stigmataForm: {
      account: '善木木',
      clear_nearby_probability: stigmataTask.view.clear_nearby_probability,
      opportunity: deepClone(stigmataTask.view.opportunity ?? {}),
    },

    // 局内无尽表单：对齐 endless_single 真实结构。
    // 与多局的差异语义：无局数/读档/重置CD（玩家手动开局读档，脚本只管局内刷怪循环），
    // 特有 BOSS 死亡 OCR 检测参数；路线点与多局共享（YAML 层面本就同源）
    endlessSingleForm: {
      account: '善木木',
      loop: deepClone(endlessSingleTask.view.loop ?? {}),
      min_level: endlessSingleTask.view.min_level,
      max_level: endlessSingleTask.view.max_level,
      refresh_timer: endlessSingleTask.view.refresh_timer,
      use_shard_floor: endlessSingleTask.view.use_shard_floor,
      drink_floor: endlessSingleTask.view.drink_floor,
      pet_feed_interval: endlessSingleTask.view.pet_feed_interval,
      bind_mode: 'background',
    },

    // 圣骑士风龙表单：对齐 paladin_wind_dragon 真实结构
    // （响应式轮询任务——无顺序动作序列，技能列表即动作集+优先级）
    windDragonForm: {
      account: '善木木',
      open_boss: windDragonTask.view.open_boss,
      loop: deepClone(windDragonTask.view.loop ?? {}),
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
      loop: deepClone(gameCountTask.view.loop ?? {}),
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
      orchestration: {
        reputation: { enabled: specialTask.view.orchestration?.reputation?.enabled ?? true },
        blackstone: cloneCityOrchestration(specialTask.view.orchestration?.blackstone ?? { enabled: true, target_reputation: 150, reputation_per_run: 5, loop: { interval: 1.5 } }),
        forest: cloneCityOrchestration(specialTask.view.orchestration?.forest ?? { enabled: true, target_reputation: 150, reputation_per_run: 10, loop: { interval: 1.5 } }),
        fishing: deepClone(specialTask.view.orchestration?.fishing ?? { enabled: true }),
      },
      loop: deepClone(specialTask.view.loop ?? {}),
      bind_mode: 'background',
    },

    // 每日声望表单：对齐 daily_reputation 真实结构（黑石城+森之城两段）
    reputationForm: {
      account: '善木木',
      orchestration: {
        blackstone: cloneCityOrchestration(reputationTask.view.orchestration?.blackstone ?? {}),
        forest: cloneCityOrchestration(reputationTask.view.orchestration?.forest ?? {}),
      },
      clear_nearby_probability: reputationTask.view.clear_nearby_probability,
      bind_mode: 'background',
    },

    // 个人成就表单：对齐 achievements.personal 真实结构
    // （一次性接多个原子任务→动态组合原子路线同时完成→依次提交计次）
    personalForm: {
      account: '善木木',
      loop: deepClone(personalTask.view.loop ?? {}),
      clear_nearby_probability: personalTask.view.clear_nearby_probability,
      route_complete_timeout: personalTask.view.route_complete_timeout,
      bind_mode: 'background',
    },
    // 原子任务清单：key + 走到NPC时间（地图固有内容，展示用）
    atomicTasks: (personalTask.view.orchestration?.atomic_tasks ?? []).map((a: any) => ({ key: a.key, name: a.name ?? a.key, walk_time: a.walk_time })),
    atomicCatalog: (snapshotJson.atomic_tasks ?? []) as any[],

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
    // 当前方案引用的路线实体（编辑归属）与可选路线清单；首访方案时由 planview 真实数据替换
    routeId: (endlessTask.view.route ?? 'endless_main') as string,
    routeEntity: null as any,
    routeOptions: [] as any[],
  }),
  getters: {
    dirty(): boolean {
      const base = this.planSnapshots[this.activePlanId]
      if (!base) return false
      return snapOf(this) !== base
    },
    // 当前方案上次修改时间（服务端派生：方案创建与补丁写入的较晚者）
    activeLastModified(): string {
      return this.planContexts[this.activePlanId]?.last_modified ?? ''
    },
    // 当前方案的失效补丁（含并入提示的全局失效补丁）
    activeOrphans(): any[] {
      return this.planContexts[this.activePlanId]?.orphans ?? []
    },
    // 当前方案任务的中文名：取任务 YAML 自身 name（萨满风龙/圣骑士风龙可区分）
    activeTaskName(): string {
      return this.planContexts[this.activePlanId]?.view?.name ?? ''
    },
    // 当前选中任务的类型
    activePlanType(): 'endless' | 'endless_single' | 'fishing' | 'fishing_planning' | 'patrol' | 'stigmata' | 'wind_dragon' | 'game_count' | 'timed_quit' | 'ingame_special' | 'reputation' | 'personal' {
      return typeOfPlan(this.planGroups, this.activePlanId) as any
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
      // null = 不配置英雄：全程平A，技能池空。
      // 物品栏优先级与配置继承一致：任务 YAML 自带 inventory 整表优先；
      // 只有任务没有强制物品栏时才随英雄切换重置为该英雄默认栏。
      this.heroKey = key ?? ''
      this.skillKeys = key ? defaultSkillKeys(this.heroPools[key] ?? []) : { Q: null, W: null, E: null, R: null, T: null }
      const taskInventory = TASK_INVENTORY[this.activePlanType]
      const inv = taskInventory?.length ? taskInventory
        : (key ? this.heroInventories[key] : null) ?? [1, 2, 3, 4, 5, 6].map(slot => ({ slot, item: slot === 6 ? 'pickup' : null }))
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
    // 切换当前方案的路线引用（草稿态；保存时写 route 引用补丁）。
    // 路线点阵同步换为被引用实体的内容，编辑对象随之改变。
    selectRoute(routeId: string) {
      const row = this.routeOptions.find(r => r.id === routeId)
      if (!row) return
      this.routeId = routeId
      this.routeEntity = deepClone(row)
      this.routePoints = adaptPoints(row.content?.points ?? [])
    },
    // fork 当前路线为用户路线，并让当前方案立即改引用新实体（后端原子完成引用补丁）。
    async forkActiveRoute(routeId: string, name: string) {
      const source = this.routeEntity
      if (!source?.id) throw new Error('当前方案没有可 fork 的路线')
      const r = await api.forkRoute({ source_id: source.id, id: routeId, name, profile_id: Number(this.activePlanId) })
      const row = { ...deepClone(source), id: routeId, name, readonly: false, owner: 'user', reference_count: 1, references: [] }
      const idx = this.routeOptions.findIndex(x => x.id === routeId)
      if (idx >= 0) this.routeOptions.splice(idx, 1, row)
      else this.routeOptions.push(row)
      this.selectRoute(routeId)
      return r
    },
    // 空白创建执行路线并立即切换当前方案引用。
    async createBlankExecutionRoute(routeId: string, name: string) {
      const ctx = this.planContexts[this.activePlanId]
      if (!ctx?.task_key) throw new Error('当前方案上下文未加载')
      const content: any = { points: [] }
      // 升级圣痕的空白往返路线必须继承当前机会任务NPC归属；否则创建后无法通过兼容性过滤。
      if (String(ctx.task_key).includes('upgrade_stigmata')) {
        content.scene = 'blackstone_city'
        content.purpose = 'stigmata_transfer'
        const atomicKey = this.stigmataForm?.opportunity?.atomic_task
        const npcAnchor = (this.atomicCatalog ?? []).find((a: any) => a.key === atomicKey)?.npc_anchor
        if (npcAnchor) content.return_anchor = npcAnchor
      }
      await api.createRoute({ id: routeId, name, type: 'execution', content })
      await api.setProfileRoute(Number(this.activePlanId), routeId)
      const row = { id: routeId, name, type: 'execution', readonly: false, owner: 'user', content: deepClone(content), reference_count: 1, references: [] }
      this.routeOptions.push(row)
      this.selectRoute(routeId)
    },
    async selectPlan(id: string) {
      if (!id || id === this.activePlanId) return
      // 当前草稿连未保存修改一起stash——每方案独立草稿，切换不丢
      // （activePlanId 为空 = 来源方案已删除，其草稿随方案销毁不再stash）
      if (this.activePlanId) this.planDrafts[this.activePlanId] = captureDraft(this)
      const stashed = this.planDrafts[id]
      if (stashed) {
        applyDraft(this, stashed)
        this.activePlanId = id
        this._ensureSnapshot()
        return
      }
      // 首访方案：拉取真实编辑视图（合并+补丁），从实际配置初始化草稿
      const token = ++selectToken
      try {
        const pv = await api.planview(id)
        if (token !== selectToken) return  // 竞态：期间又切换了方案，丢弃过期结果
        this.planContexts[id] = { view: pv.view, hero: pv.hero, globals: pv.globals, hero_key: pv.hero_key, task_key: pv.task_key, last_modified: pv.last_modified, orphans: pv.orphans ?? [], route: pv.route ?? null }
        applyDraft(this, draftFromPlanData(typeOfTaskKey(pv.task_key), pv))
      } catch (e) {
        console.error('加载方案配置失败，回退类型基线', e)
        const type = typeOfPlan(this.planGroups, id)
        applyDraft(this, buildBaselineDraft(TYPE_HERO[type] ?? endlessHeroKey, type))
      }
      this.activePlanId = id
      this.planSnapshots[id] = snapOf(this)
    },
    // 首访/初始化时建立保存点基线：未动过的方案是干净的
    _ensureSnapshot() {
      if (!this.planSnapshots[this.activePlanId]) {
        this.planSnapshots[this.activePlanId] = snapOf(this)
      }
    },
    // 启动引导：首屏方案草稿从预取的 planview 初始化（挂载前调用，无闪烁）
    bootInit() {
      if (boot.firstPlanview && boot.profiles.length) {
        const fid = String(boot.profiles[0].id)
        this.planContexts[fid] = { view: boot.firstPlanview.view, hero: boot.firstPlanview.hero, globals: boot.firstPlanview.globals, hero_key: boot.firstPlanview.hero_key, task_key: boot.firstPlanview.task_key, last_modified: boot.firstPlanview.last_modified, orphans: boot.firstPlanview.orphans ?? [], route: boot.firstPlanview.route ?? null }
        applyDraft(this, draftFromPlanData(typeOfTaskKey(boot.firstPlanview.task_key), boot.firstPlanview))
      }
      if (boot.profiles.length) this.activePlanId = String(boot.profiles[0].id)
      this._ensureSnapshot()
    },
    // 复制任务：后端复制方案行+全部方案级补丁，名称自动加后缀防重
    async copyActivePlan() {
      const cur = this.activePlanId
      if (!cur) return
      assertEditableAccount(accountOfPlan(this.planGroups, cur))
      let baseName = ''
      for (const g of this.planGroups) {
        const pl = g.plans.find(x => x.id === cur)
        if (pl) { baseName = pl.name; break }
      }
      const r = await api.copyProfile(cur, baseName + ' 副本')
      // 刷新分组列表数据（重新拉方案清单代价小、逻辑简单）
      const profiles = await api.profiles()
      const np = profiles.find((x: any) => String(x.id) === String(r.id))
      if (np) {
        const g = findGroupForTask(this.planGroups, np.task)
        if (g) {
          g.plans.push({ id: String(np.id), name: np.display_name ?? np.name, rawName: np.name, account: np.account, task: np.task, type: typeOfTaskKey(np.task), hero: np.hero ? (heroNames[np.hero] ?? np.hero) : undefined })
          g.collapsed = false
        }
        this.selectPlan(String(np.id))
      }
    },
    // 重命名任务：名称是方案行属性，不属于配置补丁
    async renamePlan(id: string, name: string) {
      assertEditableAccount(accountOfPlan(this.planGroups, id))
      const trimmed = name.trim()
      if (!trimmed) throw new Error('任务名称不能为空')
      await api.updateProfile(id, { name: trimmed })
      const profiles = await api.profiles()
      const np = profiles.find((x: any) => String(x.id) === String(id))
      for (const g of this.planGroups) {
        const pl = g.plans.find(x => x.id === id)
        if (pl) {
          pl.name = np?.display_name ?? trimmed
          pl.rawName = np?.name ?? trimmed
          return
        }
      }
    },
    async saveAll() {
      const id = this.activePlanId
      assertEditableAccount(accountOfPlan(this.planGroups, id))
      const ctx = this.planContexts[id]
      if (!ctx) {
        // 无上下文（异常态）——兜底内存保存点，不阻塞交互
        this.planSnapshots[id] = snapOf(this)
        this.planDrafts[id] = captureDraft(this)
        this.clearUndoState(id)
        return null
      }
      const type = typeOfPlan(this.planGroups, id)
      const draft = captureDraft(this)
      const payload = serializeDraft(type, draft, ctx)
      // 路线点阵写入路线实体（而非任务 points 补丁）。只在序列化结果与
      // 选中实体装载内容不同时调用；系统路线 readonly 由 UI 禁编，这里仍兜底。
      const re = draft.routeEntity
      if (
        re?.id && !re.readonly && re.type === 'execution' && draft.routeId === re.id
        && ['endless', 'endless_single', 'patrol'].includes(type)
      ) {
        const nextPoints = inversePoints(draft.routePoints ?? [])
        const oldPoints = re.content?.points ?? []
        if (JSON.stringify(nextPoints) !== JSON.stringify(oldPoints)) {
          await api.updateRoute(re.id, { content: { ...(re.content ?? {}), points: nextPoints } })
        }
      }
      // 英雄变更同步到方案行（hero 是方案属性而非补丁）
      if ((this.heroKey ?? '') !== (ctx.hero_key ?? '')) {
        await api.updateProfileHero(id, this.heroKey ?? '')
      }
      const r = await api.savePlanview({ profile_id: Number(id), ...payload })
      // 保存后重载真实视图：草稿与落库结果对齐（服务端规范化即真相），重置保存点
      const pv = await api.planview(id)
      this.planContexts[id] = { view: pv.view, hero: pv.hero, globals: pv.globals, hero_key: pv.hero_key, task_key: pv.task_key, last_modified: pv.last_modified, orphans: pv.orphans ?? [], route: pv.route ?? null }
      applyDraft(this, draftFromPlanData(typeOfTaskKey(pv.task_key), pv))
      // 侧栏英雄显示同步
      for (const g of this.planGroups) {
        const pl = g.plans.find(x => x.id === id)
        if (pl) { pl.hero = pv.hero_key ? (heroNames[pv.hero_key] ?? pv.hero_key) : undefined; break }
      }
      this.planSnapshots[id] = snapOf(this)
      this.planDrafts[id] = captureDraft(this)
      this.clearUndoState(id)
      return r
    },
    draftSignature(): string {
      return snapOf(this)
    },
    pushUndoState(id: string, sig: string) {
      if (!id || !sig) return
      const stack = this.undoStacks[id] ?? (this.undoStacks[id] = [])
      if (stack[stack.length - 1] !== sig) {
        stack.push(sig)
        if (stack.length > 100) stack.splice(0, stack.length - 100)
      }
    },
    popUndoState(id: string): string | null {
      const stack = this.undoStacks[id]
      if (!stack?.length) return null
      const sig = stack.pop() ?? null
      if (!stack.length) delete this.undoStacks[id]
      return sig
    },
    clearUndoState(id: string) {
      if (id) delete this.undoStacks[id]
    },
    applyDraftSignature(sig: string) {
      applyDraft(this, JSON.parse(sig))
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
    // ============ 账号 CRUD（真实 API） ============
    async addAccount(a: { nickname: string; floatX: number; floatY: number; note: string }) {
      await api.createAccount({ nickname: a.nickname, float_x: a.floatX, float_y: a.floatY, note: a.note })
      const color = ACCOUNT_PALETTE[this.accounts.length % ACCOUNT_PALETTE.length]
      this.accounts.push({ nickname: a.nickname, floatX: a.floatX, floatY: a.floatY, running: false, note: a.note, color })
      this.accountOptions.push({ label: a.nickname, value: a.nickname, disabled: isProtectedAccount(a.nickname) })
      this.accountOptions = sortOptionsPinyin(this.accountOptions)
    },
    async updateAccount(nickname: string, a: { floatX: number; floatY: number; note: string }) {
      assertEditableAccount(nickname)
      await api.updateAccount(nickname, { float_x: a.floatX, float_y: a.floatY, note: a.note })
      const acc = this.accounts.find(x => x.nickname === nickname)
      if (acc) { acc.floatX = a.floatX; acc.floatY = a.floatY; acc.note = a.note }
    },
    async removeAccount(nickname: string) {
      assertEditableAccount(nickname)
      await api.deleteAccount(nickname)
      const i = this.accounts.findIndex(x => x.nickname === nickname)
      if (i >= 0) this.accounts.splice(i, 1)
      const oi = this.accountOptions.findIndex((x: any) => x.value === nickname)
      if (oi >= 0) this.accountOptions.splice(oi, 1)
    },

    // 运行状态轮询：进程可能自然退出或被外部结束，侧栏/启停按钮不能只依赖启动时快照
    async refreshProcesses() {
      try {
        const rows = await api.processes()
        const running = new Set(rows.filter((p: any) => p.running).map((p: any) => String(p.profile_id ?? '')))
        const runningAccounts = new Set<string>()
        for (const g of this.planGroups) {
          for (const pl of g.plans) {
            pl.running = running.has(String(pl.id))
            if (pl.running) runningAccounts.add(pl.account)
          }
        }
        for (const acc of this.accounts) acc.running = runningAccounts.has(acc.nickname)
      } catch (e) {
        console.warn('刷新运行状态失败', e)
      }
    },
    // 真实启动/停止（4.5 启动集成）：后端子进程管理，running 标记本地同步
    async launchActive(extraArgs: string[] = []) {
      const id = this.activePlanId
      if (!id) return
      assertEditableAccount(accountOfPlan(this.planGroups, id))
      await api.launch(id, extraArgs)
      for (const g of this.planGroups) {
        const pl = g.plans.find((x: any) => x.id === id)
        if (pl) { pl.running = true; break }
      }
    },
    async stopActive() {
      const id = this.activePlanId
      if (!id) return
      await api.stop(id)
      for (const g of this.planGroups) {
        const pl = g.plans.find((x: any) => x.id === id)
        if (pl) { pl.running = false; break }
      }
    },
    // 删除失效补丁（单行），并同步当前上下文
    async deleteOrphan(oid: number) {
      assertEditableAccount(accountOfPlan(this.planGroups, this.activePlanId))
      await api.deleteOverrideById(oid)
      const ctx = this.planContexts[this.activePlanId]
      if (ctx?.orphans) ctx.orphans = ctx.orphans.filter((o: any) => o.id !== oid)
    },
    // 失效补丁重指定到新作用域（global 或 profile:<id>）
    async reassignOrphan(oid: number, scope: string) {
      assertEditableAccount(accountOfPlan(this.planGroups, this.activePlanId))
      await api.reassignOverride(oid, scope)
      const ctx = this.planContexts[this.activePlanId]
      if (ctx?.orphans) ctx.orphans = ctx.orphans.filter((o: any) => o.id !== oid)
    },
    async removePlan(id: string) {
      assertEditableAccount(accountOfPlan(this.planGroups, id))
      await api.deleteProfile(id)
      for (const g of this.planGroups) {
        const idx = g.plans.findIndex(p => p.id === id)
        if (idx === -1) continue
        g.plans.splice(idx, 1)
        delete this.planDrafts[id]
        delete this.planSnapshots[id]
        delete this.undoStacks[id]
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
    async addPlan(taskKey: string, plan: { name: string; account: string; heroKey?: string }) {
      assertEditableAccount(plan.account)
      const g = findGroupForTask(this.planGroups, taskKey)
      if (!g) throw new Error('未知任务模板：' + taskKey)
      try {
        const r = await api.createProfile({ name: plan.name, task: taskKey, account: plan.account, hero: plan.heroKey ?? '' })
        const id = String(r.id)
        g.plans.push({ id, name: plan.name, account: plan.account, task: taskKey, type: typeOfTaskKey(taskKey), hero: plan.heroKey ? (heroNames[plan.heroKey] ?? plan.heroKey) : undefined })
        g.collapsed = false
        this.selectPlan(id)
      } catch (e) {
        console.error('创建任务失败', e)
        throw e
      }
    }
  }
})
