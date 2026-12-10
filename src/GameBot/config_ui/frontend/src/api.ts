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
    let detail: any = String(r.status)
    try { detail = (await r.json()).detail ?? detail } catch { /* 非 JSON 错误页 */ }
    if (typeof detail !== 'string') detail = JSON.stringify(detail, null, 2)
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
  updateProfile: (id: number | string, body: { name?: string; hero?: string }) => req('PUT', '/profiles/' + id, body),
  updateProfileHero: (id: number | string, hero: string) => req('PUT', '/profiles/' + id, { hero }),
  createAccount: (a: { nickname: string; float_x?: number; float_y?: number; note?: string }) => req('POST', '/accounts', a),
  deleteAccount: (nickname: string) => req('DELETE', '/accounts/' + encodeURIComponent(nickname)),
  updateAccount: (nickname: string, a: { float_x?: number; float_y?: number; note?: string }) => req('PUT', '/accounts/' + encodeURIComponent(nickname), a),
  putOverride: (scope: string, path: string, value: any) => req('PUT', '/override', { scope, path, value }),
  deleteOverride: (scope: string, path: string) => req('DELETE', '/override', { scope, path }),
  deleteOverrideById: (id: number) => req('DELETE', '/override/' + id),
  reassignOverride: (id: number, scope: string) => req('POST', '/override/' + id + '/reassign', { scope }),
  routes: () => req('GET', '/routes'),
  route: (id: string) => req('GET', '/routes/' + encodeURIComponent(id)),
  routeReferences: (id: string) => req('GET', '/routes/' + encodeURIComponent(id) + '/references'),
  createRoute: (r: { id: string; name: string; type: string; content: any }) => req('POST', '/routes', r),
  updateRoute: (id: string, body: { name?: string; content?: any }) => req('PUT', '/routes/' + encodeURIComponent(id), body),
  deleteRoute: (id: string) => req('DELETE', '/routes/' + encodeURIComponent(id)),
  forkRoute: (body: { source_id: string; id: string; name: string; profile_id?: number }) => req('POST', '/routes/fork', body),
  setProfileRoute: (profileId: number | string, routeId: string) => req('PUT', '/profiles/' + profileId + '/route', { route_id: routeId }),
  launch: (profileId: number | string, extraArgs: string[] = []) =>
    req('POST', '/launch', { profile_id: Number(profileId), extra_args: extraArgs }),
  stop: (profileId: number | string) => req('POST', '/stop/' + profileId),
  clearClaimCache: () => req('POST', '/system/clear-claim-cache'),
}
