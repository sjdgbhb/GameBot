// dev 启动器：本机存在 ELECTRON_RUN_AS_NODE=1 全局污染，会使 electron 退化为纯 node
// （表现为 require('electron') 只拿到路径字符串、app undefined）——先清再起
delete process.env.ELECTRON_RUN_AS_NODE
const { spawnSync } = require('child_process')
const electron = require('electron')
const r = spawnSync(electron, ['.'], { stdio: 'inherit', env: process.env })
process.exit(r.status ?? 0)
