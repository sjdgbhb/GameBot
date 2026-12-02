// 配置器后端 API 客户端——所有端点调用唯一入口，禁止组件内直接 fetch
const BASE = '/api'

// Electron 壳令牌：主进程以 ?token= 启动页加载，取出后内存保存并抹掉地址栏痕迹
const TOKEN = (() => {
  const q = new URLSearchParams(location.search).get('token')
  if (q) {
    sessionStorage.setItem('cfg-token', q)
    history.replaceState(null, '', location.pathname)
    return q
  }
  return sessionStorage.getItem('cfg-token') ?? ''
})()

async function req<T = any>(method: string, path: string, body?: any): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (TOKEN) headers['x-config-token'] = TOKEN
  const r = await fetch(BASE + path, {
    method,
    headers: Object.keys(headers).length ? headers : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined
  })
  if (!r.ok) {
    let detail = String(r.status)
    try { detail = (await r.json()).detail ?? detail } catch { /* 非 JSON 错误页 */ }
    throw new Error(method + ' ' + path + ' 失败: ' + detail)
  }
  return r.json()
}

export const api = {
  snapshot: () => req('GET', '/snapshot'),
  profiles: () => req('GET', '/profiles'),
  accounts: () => req('GET', '/accounts'),
  processes: () => req('GET', '/processes'),
  planview: (profileId: number | string) => req('GET', '/planview?profile_id=' + profileId),
  savePlanview: (body: any) => req('POST', '/planview/save', body),
  createProfile: (p: { name: string; task: string; account: string; hero?: string }) =>
    req('POST', '/profiles', p),
  copyProfile: (id: number | string, name: string) => req('POST', '/profiles/' + id + '/copy', { name }),
  deleteProfile: (id: number | string) => req('DELETE', '/profiles/' + id),
  updateProfileHero: (id: number | string, hero: string) => req('PUT', '/profiles/' + id, { hero }),
  createAccount: (a: { nickname: string; float_y?: number; note?: string }) => req('POST', '/accounts', a),
  deleteAccount: (nickname: string) => req('DELETE', '/accounts/' + encodeURIComponent(nickname)),
  updateAccount: (nickname: string, a: { float_y?: number; note?: string }) => req('PUT', '/accounts/' + encodeURIComponent(nickname), a),
  putOverride: (scope: string, path: string, value: any) => req('PUT', '/override', { scope, path, value }),
  deleteOverride: (scope: string, path: string) => req('DELETE', '/override', { scope, path }),
  deleteOverrideById: (id: number) => req('DELETE', '/override/' + id),
  reassignOverride: (id: number, scope: string) => req('POST', '/override/' + id + '/reassign', { scope }),
  launch: (profileId: number | string) => req('POST', '/launch', { profile_id: Number(profileId) }),
  stop: (profileId: number | string) => req('POST', '/stop/' + profileId),
}
