import { defineStore } from 'pinia'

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

// 物品表条目：key 对齐真实 ItemTable 语义，char/bg/color 为原型 mock 质感
export interface CatalogItem {
  key: string
  char: string
  name: string
  bg: string
  color: string
  // 是否需要落点坐标（跳刀类 true，血瓶/水晶/传送卷轴类 false）
  needTarget: boolean
}

// 物品栏格位：slot 0-5 对应游戏内 2列×3行（1/2 第一行、3/4 第二行、5/6 第三行）
export interface InvSlot {
  slot: number
  item: string | null
}

export interface Skill {
  key: string
  name: string
  // 完整标识标签：含元素激活顺序（如 '火焰冲击（火）'），同名技能在不同键位是不同条目，
  // 下拉 value / 动作 text 统一用 desc（同 key 内唯一）
  desc: string
  bg: string
  selected?: boolean
  // 技能等阶（1-4），保留备用
  level?: number
  // target_type 为 target/target_area 的技能必须指定目标坐标；self 类不需要
  needTarget: boolean
}

// 技能格：固定五格 Q/W/E/R/T，每格独立存所选技能 desc（null = 不使用）。
// 元素组合英雄（构造师/元素法师）的 W/E/R/T 格存在跨格约束：合法配置构成无跳跃元素链
export interface SkillKeys {
  Q: string | null
  W: string | null
  E: string | null
  R: string | null
  T: string | null
}

// 从 desc 末尾括号提取元素激活序（无括号/格式异常时返回空数组，原型容错优先）
export function parseSkillElements(desc: string | null | undefined): string[] {
  const inner = desc?.match(/（([^）]*)）$/)?.[1] ?? ''
  return Array.from(inner).filter(Boolean)
}

// 技能等阶对应底色（原型 mock 质感：初级偏绿、二级偏蓝、三级偏紫、终极偏金）
const SKILL_LV_BG: Record<number, string> = {
  1: 'linear-gradient(135deg,rgba(80,130,110,.24),rgba(55,90,78,.18))',
  2: 'linear-gradient(135deg,rgba(90,110,150,.28),rgba(60,75,105,.22))',
  3: 'linear-gradient(135deg,rgba(100,90,140,.26),rgba(70,62,100,.2))',
  4: 'linear-gradient(135deg,rgba(150,110,60,.28),rgba(105,80,45,.22))'
}
// 构造技能条目：elems 为元素激活顺序（空 = 无括号后缀，如法术重构）
function sk(key: string, name: string, elems: string, level: number, needTarget: boolean): Skill {
  return {
    key, name,
    desc: elems ? `${name}（${elems}）` : name,
    level, needTarget,
    bg: SKILL_LV_BG[level] ?? ''
  }
}

// 路线点：对齐真实 TOML 结构（desc/坐标/停留/移动方式/多个动作）
export interface RouteAction {
  type: 'skill' | 'item' | 'msg'
  text: string
  // 目标坐标（技能/物品常带目标点），可选，[x, y] 或 null
  target?: [number, number] | null
}
export interface RoutePoint {
  index: number
  desc: string
  // 场景名（跨场景路线），可清空
  scene: string | null
  // 窗口坐标 [x, y]，null = 未设置
  coord: [number, number] | null
  // 小地图坐标（对齐真实 mini_coords），可选
  mini: [number, number] | null
  time: number
  // 移动方式：0 右键移动 / 1 A地板 / 2 M键
  walkMode: number
  actions: RouteAction[]
}

// 序列化可编辑配置状态，用于 dirty 快照对比
function snapOf(s: any): string {
  return JSON.stringify({
    form: s.form, patrolForm: s.patrolForm, fishingForm: s.fishingForm,
    invSlots: s.invSlots, stigmataSet: s.stigmataSet, shardPages: s.shardPages,
    cardGrid: s.cardGrid, skillKeys: s.skillKeys, routePoints: s.routePoints,
    patrolTargets: s.patrolTargets
  })
}

// ============ Mock 数据（搬运自 mockup.html） ============
export const useMockStore = defineStore('mock', {
  state: () => ({
    // 保存点快照（JSON）：dirty = 当前状态序列化后与快照不一致。
    // 语义化对比——改出去再改回来等于没改过，不显示未保存
    savedSnapshot: '',
    activePlanId: 'p1',
    planGroups: [
      {
        id: 'g1',
        name: '多局无尽',
        collapsed: false,
        plans: [
          { id: 'p1', name: '无尽刷分', account: '善木木', hero: '构造师', running: true },
          { id: 'p2', name: '无尽刷分', account: '善木木', hero: '月骑' },
          { id: 'p2b', name: '无尽刷分', account: '风之语', hero: '炎魔' }
        ]
      },
      {
        id: 'g2',
        name: '钓鱼挂机',
        collapsed: false,
        plans: [{ id: 'p3', name: '钓鱼挂机', account: '山大王' }]
      },
      {
        id: 'g3',
        name: '巡逻拾荒',
        collapsed: false,
        plans: [{ id: 'p4', name: '巡逻拾荒·夜', account: '山大王', hero: '圣骑士' }]
      },
      {
        id: 'g4',
        name: '圣痕强化',
        collapsed: true,
        plans: [{ id: 'p5', name: '圣痕升级·主力', account: '善木木', hero: '萨满' }]
      }
    ] as PlanGroup[],

    accounts: [
      { nickname: '善木木', floatY: 0, running: true, note: '主力号，无尽刷分', color: '#5b8def' },
      { nickname: '山大王', floatY: 120, running: false, note: '小号，钓鱼与拾荒', color: '#e0a75a' },
      { nickname: '风之语', floatY: 240, running: false, note: '备用号', color: '#b06ae0' }
    ] as Account[],

    // 任务配置
    accountOptions: ['善木木', '山大王', '风之语'].map(v => ({ label: v, value: v })),
    heroOptions: ['构造师', '术士', '圣骑士', '炎魔', '山丘之王', '月骑'].map(v => ({ label: v, value: v })),
    difficultyOptions: ['普通', '困难', '噩梦', '地狱', '诸神的黄昏', '折磨一', '折磨二', '折磨三', '折磨四', '折磨五'].map(v => ({ label: v, value: v })),
    // 场景选项（路线点位跨场景）
    sceneOptions: ['无尽之地', '米奈希尔', '皇宫', '奇异之地', '破碎荒漠'].map(v => ({ label: v, value: v })),
    // 移动方式：0 右键移动 / 1 A地板 / 2 M键（值对齐真实 walk_mode）
    walkModeOptions: [
      { label: '右键移动', value: 0 },
      { label: 'A地板', value: 1 },
      { label: 'M键', value: 2 }
    ],
    // 对齐 endless/endless_single.toml 的真实字段
    form: {
      account: '善木木',
      hero: '构造师',
      games: 8,
      waitTime: 180,
      minLevel: 15,
      maxLevel: 46,
      difficulty: '困难',
      useShardFloor: 20,
      drinkFloor: 20,
      petFeedInterval: 100,
      refreshTimer: 20
    },

    // 巡逻拾荒（patrol_loot）表单：对齐 patrol_loot.toml 真实结构
    patrolForm: {
      account: '山大王',
      hero: '月之女祭司',
      patrol_rounds: 0,
      route_scheme: 'strange_land_right',
      feed_only_interval: 10,
      clear_nearby_interval: 0,
      difficulty: '困难'
    },
    // 目标装备清单：巡逻拾荒的核心诉求（装备名 + 件数）
    patrolTargets: [
      { name: '玄武盔', count: 3 },
      { name: '龙王盔', count: 5 },
      { name: '白眼魔盔', count: 3 },
      { name: '抗魔指环', count: 4 },
      { name: '封魔指环', count: 4 },
      { name: '神殿守卫者战靴', count: 1 },
      { name: '神殿监察者皮靴', count: 1 }
    ] as { name: string; count: number }[],
    // 巡逻预设路线：用户只选预设不编辑点位
    routeSchemeOptions: [
      { label: '奇异之地（右）', value: 'strange_land_right' },
      { label: '奇异之地（左）', value: 'strange_land_left' },
      { label: '破碎荒漠', value: 'shattered_desert' }
    ],
    routeSchemes: {
      strange_land_right: [
        { index: 1, desc: '入口坡道', scene: '奇异之地', coord: [1520, 380], mini: [240, 860], time: 2, walkMode: 0, actions: [{ type: 'skill', text: '法术重构' }] },
        { index: 2, desc: '右侧祭坛', scene: '奇异之地', coord: [1890, 512], mini: [180, 700], time: 6, walkMode: 1, actions: [{ type: 'item', text: '血瓶' }] },
        { index: 3, desc: '三岔口', scene: '奇异之地', coord: [1640, 700], mini: [250, 600], time: 8, walkMode: 1, actions: [] },
        { index: 4, desc: '右下巢穴', scene: '奇异之地', coord: [1980, 860], mini: [120, 520], time: 10, walkMode: 2, actions: [{ type: 'skill', text: '火焰冲击（火）', target: [1980, 880] }] }
      ],
      strange_land_left: [
        { index: 1, desc: '入口坡道', scene: '奇异之地', coord: [1520, 380], mini: [240, 860], time: 2, walkMode: 0, actions: [] },
        { index: 2, desc: '左侧废墟', scene: '奇异之地', coord: [1080, 460], mini: [160, 780], time: 6, walkMode: 1, actions: [{ type: 'item', text: '拾取' }] },
        { index: 3, desc: '西侧石桥', scene: '奇异之地', coord: [820, 620], mini: [100, 660], time: 8, walkMode: 2, actions: [] }
      ],
      shattered_desert: [
        { index: 1, desc: '荒漠入口', scene: '破碎荒漠', coord: [1300, 500], mini: [200, 850], time: 3, walkMode: 0, actions: [{ type: 'skill', text: '法术重构' }] },
        { index: 2, desc: '枯骨堆', scene: '破碎荒漠', coord: [1500, 640], mini: [150, 750], time: 5, walkMode: 1, actions: [{ type: 'item', text: '拾取' }] },
        { index: 3, desc: '风蚀岩柱', scene: '破碎荒漠', coord: [1700, 420], mini: [230, 680], time: 6, walkMode: 1, actions: [] },
        { index: 4, desc: '绿洲边缘', scene: '破碎荒漠', coord: [1450, 820], mini: [180, 580], time: 8, walkMode: 2, actions: [{ type: 'item', text: '血瓶' }] }
      ]
    } as Record<string, RoutePoint[]>,

    // 钓鱼挂机（fishing）表单：对齐 fishing.toml 真实结构
    fishingForm: {
      account: '山大王',
      hero: '构造师',
      max_times: 10000,
      clear_nearby_probability: 0,
      difficulty: '普通'
    },

    // 物品表：可选物品全集（颜色/质感为原型 mock）
    itemCatalog: [
      { key: 'pickup', char: '拾', name: '拾取', bg: 'linear-gradient(135deg,#4a4a4a,#333333)', color: '#c0c0c0', needTarget: false },
      { key: 'hp_potion', char: '血', name: '血瓶', bg: 'linear-gradient(135deg,#5a2c3a,#422029)', color: '#e06a8a', needTarget: false },
      { key: 'mp_potion', char: '蓝', name: '蓝瓶', bg: 'linear-gradient(135deg,#2c3a5a,#202942)', color: '#6a8ae0', needTarget: false },
      { key: 'invincible', char: '敌', name: '无敌', bg: 'linear-gradient(135deg,#5a5232,#423d22)', color: '#e0d06a', needTarget: false },
      { key: 'tp_mine', char: '传', name: '米奈希尔传送卷轴', bg: 'linear-gradient(135deg,#4a2c5a,#362042)', color: '#b06ae0', needTarget: false },
      { key: 'tp_forest', char: '森', name: '远古森林外围入口传送卷轴', bg: 'linear-gradient(135deg,#2c5a42,#204231)', color: '#6ae09a', needTarget: false },
      { key: 'blink', char: '跳', name: '跳刀', bg: 'linear-gradient(135deg,#5a4a2c,#423620)', color: '#e0b86a', needTarget: true },
      { key: 'fishing_rod', char: '竿', name: '鱼竿', bg: 'linear-gradient(135deg,#4a3a2c,#362920)', color: '#c08a5a', needTarget: false },
      { key: 'crystal', char: '晶', name: '水晶', bg: 'linear-gradient(135deg,#2c4a5a,#203642)', color: '#6ab8e0', needTarget: false },
      { key: 'pet_food', char: '宠', name: '宠物食物', bg: 'linear-gradient(135deg,#3d5a3d,#2c422c)', color: '#8fce8f', needTarget: false }
    ] as CatalogItem[],

    // 物品栏按英雄分库：key 英雄名，值为该英雄默认物品栏（格位 0-5）。
    // 构造师对齐 engineer.toml（格1血瓶/格2蓝瓶/格6拾取）；
    // 圣骑士对齐 paladin.toml（格5远古森林外围入口传送卷轴，另补格6拾取）
    heroInventories: {
      '构造师': [
        { slot: 0, item: 'hp_potion' },
        { slot: 1, item: 'mp_potion' },
        { slot: 2, item: null },
        { slot: 3, item: null },
        { slot: 4, item: null },
        { slot: 5, item: 'pickup' }
      ],
      '圣骑士': [
        { slot: 0, item: null },
        { slot: 1, item: null },
        { slot: 2, item: null },
        { slot: 3, item: null },
        { slot: 4, item: 'tp_forest' },
        { slot: 5, item: 'pickup' }
      ]
    } as Record<string, InvSlot[]>,

    // 物品栏：按格存 item key，初始对齐构造师默认（切英雄时由 setHero 重置）
    invSlots: [
      { slot: 0, item: 'hp_potion' },
      { slot: 1, item: 'mp_potion' },
      { slot: 2, item: null },
      { slot: 3, item: null },
      { slot: 4, item: null },
      { slot: 5, item: 'pickup' }
    ] as InvSlot[],

    // 圣痕：3 套选 1，当前使用的套数（1-3）；null = 不启用（无总开关，有选中即启用）
    stigmataSet: 1 as number | null,

    // 神碎：3 页 × 4 位置，use_index 为 [页,位置] 对多选（空 = 不装备）；
    // absorb_index 为唯一吸收位（全矩阵单选），null = 无吸收位
    shardPages: {
      // 对齐 endless.toml 真实数据（最多 4 条）
      use_index: [[1, 2], [1, 3], [1, 4], [3, 1]] as [number, number][],
      absorb_index: [1, 1] as [number, number] | null
    },

    // 卡牌：5行×7列矩阵，use_index 为 [行,列] 对多选（空 = 不启用）
    cardGrid: {
      use_index: [[1, 1], [1, 2], [2, 2], [5, 2], [5, 5], [4, 5]] as [number, number][]
    },

    // 技能池按英雄分库：key 英雄名。当前英雄池经 getter skills 暴露（英雄无池 = 空数组）。
    // 构造师真实技能池（41 条目，来自 engineer.toml）：Q 基础技 + W/E/R/T 四格元素组合技。
    // 技能落格由最后激活元素决定：火→W、水→E、土→R、气→T；desc 括号内为完整元素激活顺序，
    // 同名技能在不同格子是不同条目（激活顺序不同）。
    // 圣骑士（paladin.toml）是标准 war3 英雄：无元素系统，desc 无括号后缀，每格多技能独立选择
    heroPools: {
      '构造师': [
      sk('Q', '法术重构', '', 0, false),
      // W 格（主元素火，10 个）
      sk('W', '火焰冲击', '火', 1, true),
      sk('W', '阿科玛强酸吐息', '水火', 2, true),
      sk('W', '灼热岩盾', '土火', 2, false),
      sk('W', '灼热之风', '气火', 2, true),
      sk('W', '复苏之光', '水土火', 3, true),
      sk('W', '精神风暴', '水气火', 3, false),
      sk('W', '流星陨落', '土气火', 3, true),
      sk('W', '寒天之钉', '水土气火', 4, true),
      sk('W', '奇点裂隙', '土水气火', 4, true),
      sk('W', '雷云风暴', '气水土火', 4, true),
      // E 格（主元素水，10 个）
      sk('E', '寒冰爆破', '水', 1, true),
      sk('E', '阿科玛强酸吐息', '火水', 2, true),
      sk('E', '土龙波动', '土水', 2, true),
      sk('E', '寒冰之环', '气水', 2, true),
      sk('E', '复苏之光', '火土水', 3, true),
      sk('E', '精神风暴', '火气水', 3, false),
      sk('E', '魔力火墙', '土气水', 3, true),
      sk('E', '奇点裂隙', '土火气水', 4, true),
      sk('E', '雷云风暴', '气火土水', 4, true),
      sk('E', '燃烧之怒', '火土气水', 4, false),
      // R 格（主元素土，10 个）
      sk('R', '岩石投掷', '土', 1, false),
      sk('R', '灼热岩盾', '火土', 2, false),
      sk('R', '土龙波动', '水土', 2, true),
      sk('R', '奥古斯振波', '气土', 2, false),
      sk('R', '复苏之光', '火水土', 3, true),
      sk('R', '流星陨落', '火气土', 3, true),
      sk('R', '魔力火墙', '水气土', 3, true),
      sk('R', '寒天之钉', '水火气土', 4, true),
      sk('R', '雷云风暴', '气火水土', 4, true),
      sk('R', '燃烧之怒', '火水气土', 4, false),
      // T 格（主元素气，10 个）
      sk('T', '飓风扫荡', '气', 1, true),
      sk('T', '灼热之风', '火气', 2, true),
      sk('T', '寒冰之环', '水气', 2, true),
      sk('T', '奥古斯振波', '土气', 2, false),
      sk('T', '精神风暴', '火水气', 3, false),
      sk('T', '流星陨落', '火土气', 3, true),
      sk('T', '魔力火墙', '水土气', 3, true),
      sk('T', '寒天之钉', '水火土气', 4, true),
      sk('T', '奇点裂隙', '土火水气', 4, true),
      sk('T', '燃烧之怒', '火水土气', 4, false)
      ],
      // 圣骑士真实技能池（9 条目，来自 paladin.toml）：无元素组合系统，同一键位多个技能
      // 独立任选其一；needTarget 由 target_type/position 决定（target/target_area 需坐标，self 不需要）
      '圣骑士': [
        sk('Q', '降临', '', 0, false),
        sk('W', '光明礼赞', '', 0, true),
        sk('W', '圣光闪耀', '', 0, true),
        sk('W', '祝福之锤', '', 0, false),
        sk('R', '辉耀之盾', '', 0, false),
        sk('R', '牺牲', '', 0, true),
        sk('T', '神圣复仇', '', 0, false),
        sk('T', '生命甲胄', '', 0, true),
        sk('T', '天堂拳', '', 0, true)
      ]
    } as Record<string, Skill[]>,
    // 技能配置的领域真相：固定五格 Q/W/E/R/T，每格独立存 desc。
    // 组合英雄的 W/E/R/T 跨格约束由 UI 候选过滤 + setSkillKey 级联清空共同保证；
    // Q 与元素组合系统无关（不同英雄 Q 池不同，hxd 可隐身/轨道炮），不参与级联。
    // 默认链覆盖 W/E/R 三格（火→火水→火水土），便于路线动作演示。
    skillKeys: {
      Q: '法术重构',
      W: '火焰冲击（火）',
      E: '阿科玛强酸吐息（火水）',
      R: '复苏之光（火水土）',
      T: null
    } as SkillKeys,

    learnSeq: ['1·1', '1·3', '1·1', '2·1'],

    // 无尽路线：取自 endless_single.toml 真实点位（walk_mode：0右键/1A+左键/2M+左键）
    // mini 取自真实 mini_coords 小地图坐标
    routePoints: [
      { index: 1, desc: '3点（循环起点）', scene: '无尽之地', coord: [1482, 439], mini: [302, 897], time: 3, walkMode: 0, actions: [{ type: 'skill', text: '法术重构' }] },
      { index: 2, desc: '4点位置', scene: '无尽之地', coord: [1802, 291], mini: [272, 962], time: 8, walkMode: 2, actions: [{ type: 'skill', text: '阿科玛强酸吐息（火水）', target: [1802, 320] }] },
      { index: 3, desc: '5点', scene: '无尽之地', coord: [1401, 684], mini: [272, 962], time: 8, walkMode: 1, actions: [{ type: 'skill', text: '复苏之光（火水土）', target: [1401, 710] }] },
      { index: 4, desc: '5点坡道下方墙边', scene: '无尽之地', coord: [827, 534], mini: [239, 920], time: 8, walkMode: 1, actions: [{ type: 'item', text: '血瓶' }] },
      { index: 5, desc: '5点坡道下方高台', scene: '无尽之地', coord: [833, 243], mini: [239, 920], time: 4, walkMode: 0, actions: [{ type: 'skill', text: '复苏之光（火水土）', target: [833, 270] }, { type: 'skill', text: '法术重构' }] },
      { index: 6, desc: '6点', scene: '无尽之地', coord: [1700, 716], mini: [103, 941], time: 6, walkMode: 1, actions: [] },
      { index: 7, desc: '12点石笋', scene: '无尽之地', coord: [718, 459], mini: [281, 845], time: 12, walkMode: 2, actions: [{ type: 'skill', text: '法术重构' }] },
      { index: 8, desc: 'BOSS 右侧台阶', scene: '皇宫', coord: [1340, 370], mini: [150, 897], time: 1.5, walkMode: 0, actions: [{ type: 'skill', text: '火焰冲击（火）', target: [1340, 400] }, { type: 'skill', text: '复苏之光（火水土）', target: [1340, 370] }, { type: 'skill', text: '法术重构' }, { type: 'item', text: '跳刀', target: [1280, 360] }] }
    ] as RoutePoint[]
  }),
  getters: {
    // 语义化未保存：当前状态与保存点快照不一致才算 dirty（改出去又改回来 = 没改过）
    dirty(): boolean {
      if (!this.savedSnapshot) return false
      return snapOf(this) !== this.savedSnapshot
    },
    // 当前选中任务的类型：g1 多局无尽 / g2 钓鱼 / g3 巡逻拾荒 / g4 圣痕（先用 endless 字段兜底）
    activePlanType(): 'endless' | 'fishing' | 'patrol' {
      for (const g of this.planGroups) {
        if (g.plans.some(p => p.id === this.activePlanId)) {
          if (g.id === 'g2') return 'fishing'
          if (g.id === 'g3') return 'patrol'
          return 'endless'
        }
      }
      return 'endless'
    },
    // 当前巡逻预设的点位预览
    patrolSchemePoints(): RoutePoint[] {
      return this.routeSchemes[this.patrolForm.route_scheme] ?? []
    },
    // 按 item key 查物品表条目
    catalogItem() {
      return (key: string | null) => this.itemCatalog.find(i => i.key === key) ?? null
    },
    // 当前英雄技能池：英雄无池时返回空数组，技能区自然呈空态
    skills(): Skill[] {
      return this.heroPools[this.form.hero] ?? []
    },
    // 元素组合英雄判定：构造师/元素法师的 W/E/R/T 格按元素链规则联动。
    // TODO（实施期）：应来自英雄 TOML 元数据（技能池类型），而非英雄名称匹配
    isComboHero(): boolean {
      return this.form.hero === '构造师' || this.form.hero === '元素法师'
    },
    // 实际携带技能：五格中已选的技能（保持 Q/W/E/R/T 键位顺序）。
    // 路线动作只能用这份"已学习"清单，而不是 41 条完整池。
    learnedSkills(): Skill[] {
      return (['Q', 'W', 'E', 'R', 'T'] as const)
        .map(k => this.skills.find(s => s.desc === this.skillKeys[k]))
        .filter((s): s is Skill => !!s)
    }
  },
  actions: {
    // 英雄切换联动：写 form.hero，并重置已选技能链与物品栏为该英雄默认。
    // 各英雄默认链：构造师=元素链默认（火→火水→火水土）；圣骑士=每格独立首选技能；
    // 未实现池的英雄（术士/炎魔/山丘之王/月骑）技能全 null、物品栏仅格6拾取
    setHero(name: string) {
      this.form.hero = name
      const defaults: Record<string, SkillKeys> = {
        '构造师': { Q: '法术重构', W: '火焰冲击（火）', E: '阿科玛强酸吐息（火水）', R: '复苏之光（火水土）', T: null },
        '圣骑士': { Q: '降临', W: '光明礼赞', E: null, R: '辉耀之盾', T: '神圣复仇' }
      }
      this.skillKeys = { ...(defaults[name] ?? { Q: null, W: null, E: null, R: null, T: null }) }
      // 深拷贝防止物品栏库被编辑污染
      const inv = this.heroInventories[name] ?? [
        { slot: 0, item: null }, { slot: 1, item: null }, { slot: 2, item: null },
        { slot: 3, item: null }, { slot: 4, item: null }, { slot: 5, item: 'pickup' }
      ]
      this.invSlots = inv.map(s => ({ ...s }))
    },
    // 设置某键位技能并级联清空：所有"元素数大于该技能"的已选组合技能置 null（链断了必须重选）。
    // 清空时按原技能的元素数算；Q 与组合系统无关——改 Q 不清其他，清组合技能也不影响 Q。
    setSkillKey(key: keyof SkillKeys, desc: string | null) {
      // 基准元素数：改选按新技能算，清空按原技能算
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
    // 物品栏：设置某格物品 / 清空某格
    setInventoryItem(slotIdx: number, itemKey: string) {
      const s = this.invSlots.find(x => x.slot === slotIdx)
      if (s) { s.item = itemKey }
    },
    clearSlot(slotIdx: number) {
      const s = this.invSlots.find(x => x.slot === slotIdx)
      if (s) { s.item = null }
    },
    // 圣痕：选择当前使用的套数（1-3，单选）；再点已选中的套数取消（null = 不启用）
    setStigmataSet(idx: number) {
      this.stigmataSet = this.stigmataSet === idx ? null : idx
    },
    // 神碎：切换 [页,位置] 选中状态（多选，全矩阵最多激活 4 条）
    toggleShardPos(page: number, pos: number) {
      const arr = this.shardPages.use_index
      const i = arr.findIndex(([p, q]) => p === page && q === pos)
      if (i >= 0) arr.splice(i, 1)
      else if (arr.length < 4) arr.push([page, pos])
    },
    // 神碎吸收位：全矩阵唯一；开一个其他自动关，再点已开的取消（null = 无吸收位）
    toggleAbsorb(page: number, pos: number) {
      const ab = this.shardPages.absorb_index
      if (ab && ab[0] === page && ab[1] === pos) this.shardPages.absorb_index = null
      else this.shardPages.absorb_index = [page, pos]
    },
    // 卡牌：切换 [行,列] 选中状态（多选，最多装备 8 张）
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
    selectPlan(id: string) {
      this.activePlanId = id
      // 切换任务视为载入新配置，以当前状态为保存点
      this.savedSnapshot = snapOf(this)
    },
    // 保存（mock 不落盘）：把当前状态记为保存点快照
    saveAll() {
      this.savedSnapshot = snapOf(this)
    },
    // 首次挂载时建立初始基线快照（幂等）
    initSnapshot() {
      if (!this.savedSnapshot) this.savedSnapshot = snapOf(this)
    },
    // 路线点编号重排：按数组顺序重排 1..n（新增/删除后调用）
    _renumberRoutePoints() {
      this.routePoints.forEach((p, i) => { p.index = i + 1 })
    },
    // 加点：在路线末尾新增点；scene 继承末点（无末点用第一个场景），mini 留空待填
    addRoutePoint() {
      this.insertRoutePoint(this.routePoints.length)
    },
    // 全部清除：用户从零设计自己的路线
    clearRoutePoints() {
      this.routePoints.splice(0, this.routePoints.length)
    },
    // 在数组位置 pos 插入新点（0 = 最前，length = 末尾）；scene 继承前一点
    insertRoutePoint(pos: number) {
      const n = this.routePoints.length + 1
      const prev = this.routePoints[pos - 1] ?? this.routePoints[pos]
      this.routePoints.splice(pos, 0, {
        index: n,
        desc: `新点位${n}`,
        scene: prev?.scene ?? this.sceneOptions[0].value,
        coord: null,
        mini: null,
        time: 5,
        walkMode: 1,
        actions: []
      })
      this._renumberRoutePoints()
    },
    // 拖拽重排：把 from 下标的点移动到 to 下标，编号自动重排
    moveRoutePoint(from: number, to: number) {
      if (from === to || from < 0 || to < 0 || from >= this.routePoints.length || to >= this.routePoints.length) return
      const [moved] = this.routePoints.splice(from, 1)
      this.routePoints.splice(to, 0, moved)
      this._renumberRoutePoints()
    },
    // 删点：按点编号删除，编号自动重排
    removeRoutePoint(index: number) {
      const i = this.routePoints.findIndex(p => p.index === index)
      if (i === -1) return
      this.routePoints.splice(i, 1)
      this._renumberRoutePoints()
    },
    // 更新点位字段（desc/time/walkMode/coord/mini 等部分字段补丁）
    updateRoutePoint(index: number, patch: Partial<RoutePoint>) {
      const pt = this.routePoints.find(p => p.index === index)
      if (pt) { Object.assign(pt, patch) }
    },
    // 点位动作：新增（简化原型，仅 type + text）
    addPointAction(index: number, action: RouteAction) {
      const pt = this.routePoints.find(p => p.index === index)
      if (pt) { pt.actions.push(action) }
    },
    // 点位动作：按动作下标删除
    removePointAction(index: number, ai: number) {
      const pt = this.routePoints.find(p => p.index === index)
      if (pt) { pt.actions.splice(ai, 1) }
    },
    // 启动当前任务（mock：仅置运行标记，真实实现由后端接管）
    startActive() {
      for (const g of this.planGroups) {
        const pl = g.plans.find((x: any) => x.id === this.activePlanId)
        if (pl) { pl.running = true; return }
      }
    },
    // 删除任务：从所在组移除，选中状态顺延给同组下一个或任意剩余任务
    removePlan(id: string) {
      for (const g of this.planGroups) {
        const idx = g.plans.findIndex(p => p.id === id)
        if (idx === -1) continue
        g.plans.splice(idx, 1)
        if (this.activePlanId === id) {
          const next = g.plans[idx] ?? g.plans[idx - 1] ?? this.planGroups.flatMap(x => x.plans)[0]
          this.activePlanId = next?.id ?? ''
        }
        return
      }
    },
    // 新建任务：以模板任务副本为起点创建自定义任务（原型为假数据演示）
    addPlan(groupId: string, plan: { name: string; account: string; hero?: string }) {
      const g = this.planGroups.find(x => x.id === groupId)
      if (!g) return
      const id = 'p' + Math.random().toString(36).slice(2, 8)
      g.plans.push({ id, ...plan })
      g.collapsed = false
      this.activePlanId = id
    }
  }
})
