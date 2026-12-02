// GameBot 配置器 Electron 主进程
// 职责：spawn Python 后端（loopback 随机端口 + 一次性令牌），加载其服务的 Vue 页面
const { app, BrowserWindow } = require('electron')
const { spawn } = require('child_process')
const crypto = require('crypto')
const net = require('net')
const path = require('path')
const fs = require('fs')

let backend = null
let mainWin = null

function freePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer()
    srv.listen(0, '127.0.0.1', () => {
      const port = srv.address().port
      srv.close(() => resolve(port))
    })
    srv.on('error', reject)
  })
}

// 后端可执行命令：打包形态 = resources/backend 内的 PyInstaller 产物；
// 开发形态 = 仓库 .venv 的 python -m GameBot.config_ui.server
function backendCommand(port, token) {
  const bundled = path.join(process.resourcesPath || '', 'backend', 'gamebot-config-server.exe')
  if (app.isPackaged && fs.existsSync(bundled)) {
    return { cmd: bundled, args: ['--port', String(port), '--token', token] }
  }
  // dev：定位仓库 .venv（electron/ -> config_ui/ -> GameBot/ -> src/ -> 仓库根）
  const repoRoot = path.resolve(__dirname, '..', '..', '..', '..')
  const venvPy = path.join(repoRoot, '.venv', 'Scripts', 'python.exe')
  return {
    cmd: fs.existsSync(venvPy) ? venvPy : 'python',
    args: ['-m', 'GameBot.config_ui.server', '--port', String(port), '--token', token],
    cwd: repoRoot
  }
}

function waitReady(port, timeoutMs) {
  const deadline = Date.now() + (timeoutMs || 15000)
  return new Promise((resolve, reject) => {
    const tryOnce = () => {
      const req = require('http').get('http://127.0.0.1:' + port + '/', res => {
        res.resume()
        resolve()
      })
      req.on('error', () => {
        if (Date.now() > deadline) reject(new Error('后端启动超时'))
        else setTimeout(tryOnce, 300)
      })
      req.setTimeout(1000, () => req.destroy())
    }
    tryOnce()
  })
}

async function boot() {
  const port = await freePort()
  const token = crypto.randomUUID()
  const c = backendCommand(port, token)
  backend = spawn(c.cmd, c.args, { cwd: c.cwd, stdio: 'ignore', windowsHide: true })
  backend.on('exit', code => {
    // 后端异常退出时关闭窗口，避免用户面对空壳界面
    if (mainWin && !mainWin.isDestroyed()) mainWin.close()
  })
  await waitReady(port)
  mainWin = new BrowserWindow({
    width: 1440,
    height: 900,
    autoHideMenuBar: true,
    backgroundColor: '#17181c',
    webPreferences: { contextIsolation: true, nodeIntegration: false }
  })
  mainWin.loadURL('http://127.0.0.1:' + port + '/?token=' + token)
}

function killBackend() {
  if (backend && !backend.killed) {
    try { backend.kill() } catch (e) { /* 已退出 */ }
  }
}

app.whenReady().then(boot)
app.on('window-all-closed', () => { killBackend(); app.quit() })
app.on('will-quit', killBackend)
