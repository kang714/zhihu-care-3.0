/* =====================================================================
 *  智护 · 桌面壳（Electron 主进程）
 *  加载与前端 / 后端共用同一份 frontend/ 代码。
 *  - 开发：npm start → 加载 ../frontend/index.html（自动探测本机后端）
 *  - 打包：electron-builder 把 frontend 打进 extraResources，从 resources 读
 * ===================================================================== */
const { app, BrowserWindow } = require("electron");
const path = require("path");
const fs = require("fs");

function resolveIndex() {
  // 打包后：resources/frontend/index.html
  const bundled = path.join((process.resourcesPath || ""), "frontend", "index.html");
  // 开发：仓库内 ../frontend/index.html
  const dev = path.join(__dirname, "..", "frontend", "index.html");
  if (fs.existsSync(bundled)) return bundled;
  return dev;
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 980,
    minHeight: 680,
    title: "智护 · 重点人群主动安全守护平台",
    backgroundColor: "#f5f1e8",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  // Start the backend first. The competition edition requires same-origin APIs.
  win.loadURL(process.env.ZHIHU_SERVER_URL || 'http://127.0.0.1:8000');
}

app.whenReady().then(() => {
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
