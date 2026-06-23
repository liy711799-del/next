import { app, BrowserWindow, shell, ipcMain } from "electron";
import { spawn, ChildProcess } from "child_process";
import * as path from "path";
import * as fs from "fs";
import * as http from "http";
import * as net from "net";

const POLL_INTERVAL_MS = 500;
const POLL_TIMEOUT_MS = 30_000;

// Port is chosen dynamically at startup (see pickFreePort) so the bundled backend
// never collides with a dev server (e.g. `make dev` on 8001) or any other process.
let PORT = 0;
let HEALTH_URL = "";
let APP_URL = "";

let backendProcess: ChildProcess | null = null;
let mainWindow: BrowserWindow | null = null;

// ── Free port selection ───────────────────────────────────────────────────────

function pickFreePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    // listen on port 0 → OS assigns a free ephemeral port, bound to loopback only
    srv.listen(0, "127.0.0.1", () => {
      const addr = srv.address();
      if (addr && typeof addr === "object") {
        const port = addr.port;
        srv.close(() => resolve(port));
      } else {
        srv.close(() => reject(new Error("could not determine free port")));
      }
    });
  });
}

// ── Resource paths ────────────────────────────────────────────────────────────

function resourcesDir(): string {
  // In packaged app: process.resourcesPath
  // In dev (electron dist/main.js from desktop/): go up to repo root
  return app.isPackaged
    ? process.resourcesPath
    : path.resolve(__dirname, "../../");
}

function backendDir(): string {
  return app.isPackaged
    ? path.join(resourcesDir(), "backend")
    : path.resolve(__dirname, "../../backend");
}

function venvDir(): string {
  return app.isPackaged
    ? path.join(resourcesDir(), "venv")
    : path.resolve(__dirname, "../../.venv");
}

function frontendDist(): string {
  return app.isPackaged
    ? path.join(resourcesDir(), "frontend")
    : path.resolve(__dirname, "../../frontend/dist");
}

// ── Backend launch ────────────────────────────────────────────────────────────

function startBackend(): void {
  const venv = venvDir();
  const pythonBin = path.join(venv, "bin", "python");
  const runScript = path.join(backendDir(), "run.py");

  if (!fs.existsSync(pythonBin)) {
    console.error(`[atoms] python not found at ${pythonBin}`);
    app.quit();
    return;
  }

  const userData = app.getPath("userData");
  fs.mkdirSync(userData, { recursive: true });

  const env: NodeJS.ProcessEnv = {
    ...process.env,
    PORT: String(PORT),
    APP_ENV: "dev",
    ATOMS_BACKEND_RELOAD: "0",
    ATOMS_DATA_ROOT: userData,
    ATOMS_FRONTEND_DIST: frontendDist(),
    ATOMS_VENV_DIR: venv,
  };

  console.log(`[atoms] starting backend: ${pythonBin} ${runScript}`);
  backendProcess = spawn(pythonBin, [runScript], {
    env,
    cwd: backendDir(),
    stdio: ["ignore", "pipe", "pipe"],
  });

  backendProcess.stdout?.on("data", (d) => process.stdout.write(`[backend] ${d}`));
  backendProcess.stderr?.on("data", (d) => process.stderr.write(`[backend] ${d}`));
  backendProcess.on("exit", (code) => {
    console.log(`[atoms] backend exited (code=${code})`);
    backendProcess = null;
  });
}

// ── Health polling ────────────────────────────────────────────────────────────

function pollHealth(): Promise<void> {
  return new Promise((resolve, reject) => {
    const deadline = Date.now() + POLL_TIMEOUT_MS;

    function check() {
      if (Date.now() > deadline) {
        reject(new Error("Backend health check timed out"));
        return;
      }
      http
        .get(HEALTH_URL, (res) => {
          if (res.statusCode === 200) {
            resolve();
          } else {
            setTimeout(check, POLL_INTERVAL_MS);
          }
        })
        .on("error", () => setTimeout(check, POLL_INTERVAL_MS));
    }

    check();
  });
}

// ── Window ────────────────────────────────────────────────────────────────────

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 800,
    minHeight: 600,
    title: "ATOMS",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.loadURL(APP_URL);

  // Open external links in the default browser
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("http://127.0.0.1") || url.startsWith("http://localhost")) {
      return { action: "allow" };
    }
    shell.openExternal(url);
    return { action: "deny" };
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

// ── App lifecycle ─────────────────────────────────────────────────────────────

app.whenReady().then(async () => {
  // Choose a free port BEFORE launching the backend, so we never attach to a
  // foreign server already listening on a fixed port.
  try {
    PORT = await pickFreePort();
  } catch (err) {
    console.error("[atoms] could not find a free port:", err);
    app.quit();
    return;
  }
  HEALTH_URL = `http://127.0.0.1:${PORT}/health`;
  APP_URL = `http://127.0.0.1:${PORT}`;
  console.log(`[atoms] using port ${PORT}`);

  startBackend();

  try {
    await pollHealth();
  } catch (err) {
    console.error("[atoms] backend failed to start:", err);
    app.quit();
    return;
  }

  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  if (backendProcess) {
    console.log("[atoms] killing backend…");
    backendProcess.kill("SIGTERM");
    backendProcess = null;
  }
});

// ── IPC ───────────────────────────────────────────────────────────────────────

ipcMain.handle("app:version", () => app.getVersion());
ipcMain.handle("app:userData", () => app.getPath("userData"));
ipcMain.handle("shell:openExternal", (_e, url: string) => shell.openExternal(url));
