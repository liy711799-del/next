import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("atomsDesktop", {
  getVersion: (): Promise<string> => ipcRenderer.invoke("app:version"),
  getUserDataPath: (): Promise<string> => ipcRenderer.invoke("app:userData"),
  openExternal: (url: string): Promise<void> => ipcRenderer.invoke("shell:openExternal", url),
});
