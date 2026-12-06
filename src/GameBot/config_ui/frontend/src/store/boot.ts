// 启动引导数据——main.ts 在挂载前拉取填充，store 模块求值时消费。
// 设计约束：store 的派生常量（物品表/英雄池/任务快照）在模块 import 时同步求值，
// 因此快照必须先于整个 store 模块图就绪（main.ts 动态 import 保证时序）。
export const boot: {
  snapshot: any | null
  profiles: any[]
  accounts: any[]
  processes: any[]
  // 首个方案的编辑视图（与首屏方案一并预取，避免挂载后闪烁换数据）
  firstPlanview: any | null
} = { snapshot: null, profiles: [], accounts: [], processes: [], firstPlanview: null }
