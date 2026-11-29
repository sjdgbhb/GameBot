// 变体对比页共用假数据：与 mock store 的 planGroups 结构一致，附带英雄字段
export interface LabPlan {
  id: string
  name: string
  account: string
  running?: boolean
  hero?: string
}

export interface LabGroup {
  id: string
  name: string
  collapsed?: boolean
  plans: LabPlan[]
}

export const labGroups: LabGroup[] = [
  {
    id: 'g1',
    name: '多局无尽',
    collapsed: false,
    plans: [
      { id: 'p1', name: '无尽刷分·术士', account: '善木木', running: true, hero: '术士' },
      { id: 'p2', name: '无尽刷分·剑圣', account: '善木木', hero: '剑圣' }
    ]
  },
  {
    id: 'g2',
    name: '钓鱼挂机',
    collapsed: false,
    plans: [{ id: 'p3', name: '钓鱼挂机', account: '山大王', hero: '月之女祭司' }]
  },
  {
    id: 'g3',
    name: '巡逻拾荒',
    collapsed: false,
    plans: [{ id: 'p4', name: '巡逻拾荒·夜', account: '山大王' }]
  },
  {
    id: 'g4',
    name: '圣痕强化',
    collapsed: true,
    plans: [{ id: 'p5', name: '圣痕升级·主力', account: '善木木', hero: '术士' }]
  }
]

// 英雄配色（变体 B 的彩色 chip 用）
export const heroColors: Record<string, string> = {
  术士: '#b06ae0',
  剑圣: '#5b8def',
  月之女祭司: '#3fb8af'
}

export function heroColor(hero?: string): string {
  return (hero && heroColors[hero]) || '#8a919e'
}
