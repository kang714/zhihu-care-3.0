/* =====================================================================
 *  智护 · 桌面壳预加载脚本（预留：未来可暴露本地能力给前端）
 * ===================================================================== */
const { contextBridge } = require("electron");

contextBridge.exposeInMainWorld("desktop", {
  platform: process.platform,
  versions: process.versions,
});
