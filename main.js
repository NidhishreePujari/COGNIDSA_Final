/**
 * CogniDSA Electron Main Process.
 * 
 * Spawns the local FastAPI server as a child process using the OS user-data directory
 * for SQLite database persistence (app.getPath('userData')/clm.db).
 * Supports both development (uv run python server.py) and production (PyInstaller executable).
 */

const { app, BrowserWindow, ipcMain } = require('electron');
const { spawn, execSync } = require('child_process');
const fs = require('fs');
const http = require('http');
const path = require('path');

// Windows occlusion tracking throttles rendering of occluded windows, which
// can leave a fully covered window with no composited frames to capture —
// hanging screenshot-based tooling and tests. Disable it; CogniDSA is a
// lightweight local desktop app, so the tiny cost of rendering while covered
// is irrelevant next to the reliability gain.
if (process.platform === 'win32') {
  app.commandLine.appendSwitch('disable-features', 'CalculateNativeWinOcclusion');
}

let mainWindow = null;
let pythonProcess = null;
const SERVER_HOST = '127.0.0.1';
const SERVER_PORT = 8765;
const SERVER_URL = `http://${SERVER_HOST}:${SERVER_PORT}`;

function getDbPath() {
  const userDataDir = app.getPath('userData');
  return path.join(userDataDir, 'clm.db');
}

function getPidFilePath() {
  try { return path.join(app.getPath('userData'), 'server.pid'); }
  catch (_) { return path.join(__dirname, 'server.pid'); }
}

function freePortIfOccupied(port) {
  const pidFile = getPidFilePath();
  try {
    if (fs.existsSync(pidFile)) {
      const oldPid = parseInt(fs.readFileSync(pidFile, 'utf8').trim(), 10);
      if (oldPid > 0) {
        if (process.platform === 'win32') execSync(`taskkill /pid ${oldPid} /F /T`, { stdio: 'ignore' });
        else execSync(`kill -9 ${oldPid}`, { stdio: 'ignore' });
      }
      fs.unlinkSync(pidFile);
    }
  } catch (e) {}
  if (process.platform === 'win32') {
    try {
      const output = execSync(`netstat -ano | findstr :${port}`).toString();
      const lines = output.split('\n');
      for (const line of lines) {
        if (line.includes('LISTENING')) {
          const parts = line.trim().split(/\s+/);
          const pid = parts[parts.length - 1];
          if (pid && parseInt(pid, 10) > 0) {
            console.log(`Freeing occupied port ${port} by terminating old PID ${pid}...`);
            execSync(`taskkill /pid ${pid} /F /T`, { stdio: 'ignore' });
          }
        }
      }
    } catch (e) {
      // Port is free or netstat found no listening sockets
    }
  } else {
    try {
      const output = execSync(`lsof -ti:${port}`).toString().trim();
      if (output) {
        for (const pid of output.split('\n')) {
          if (pid && parseInt(pid, 10) > 0) {
            console.log(`Freeing occupied port ${port} by terminating old PID ${pid}...`);
            execSync(`kill -9 ${pid}`, { stdio: 'ignore' });
          }
        }
      }
    } catch (e) {
      // Port is free
    }
  }
}

function isServerAlreadyRunning(timeoutMs = 1500) {
  return new Promise((resolve) => {
    const req = http.get(`${SERVER_URL}/health`, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => {
        try {
          const parsed = JSON.parse(data);
          resolve(res.statusCode === 200 && parsed.status === 'ok' && parsed.graph_ready !== false);
        } catch (_) {
          resolve(res.statusCode === 200);
        }
      });
    });
    req.on('error', () => resolve(false));
    req.setTimeout(timeoutMs, () => {
      req.destroy();
      resolve(false);
    });
  });
}

function startPythonServer() {
  freePortIfOccupied(SERVER_PORT);
  const dbPath = getDbPath();
  const isPackaged = app.isPackaged;
  console.log(`Spawning CogniDSA Python server (isPackaged=${isPackaged}) DB: ${dbPath}`);

  const isWindows = process.platform === 'win32';
  const exeName = isWindows ? 'cognidsa-server.exe' : 'cognidsa-server';
  const prodExePath = path.join(process.resourcesPath || __dirname, 'cognidsa-server', exeName);

  const envVars = {
    ...process.env,
    COGNIDSA_HOST: SERVER_HOST,
    COGNIDSA_PORT: String(SERVER_PORT),
    COGNIDSA_DB_PATH: dbPath,
    COGNIDSA_NO_BROWSER: '1'   // Prevent webbrowser.open() inside Electron subprocess (Errno 22 on Windows)
  };

  if (isPackaged && fs.existsSync(prodExePath)) {
    console.log(`[Production Build] Spawning PyInstaller binary: ${prodExePath}`);
    pythonProcess = spawn(prodExePath, [], { env: envVars });
  } else {
    const venvPython = isWindows
      ? path.join(__dirname, '.venv', 'Scripts', 'python.exe')
      : path.join(__dirname, '.venv', 'bin', 'python');

    if (fs.existsSync(venvPython)) {
      console.log(`[Development Mode] Spawning via local virtual environment: ${venvPython}`);
      pythonProcess = spawn(venvPython, ['server.py'], {
        cwd: __dirname,
        env: envVars
      });
    } else {
      console.log(`[Development Mode] Spawning via uv run python server.py`);
      const command = isWindows ? 'uv.exe' : 'uv';
      try {
        pythonProcess = spawn(command, ['run', 'python', 'server.py'], {
          cwd: __dirname,
          env: envVars
        });
      } catch (err) {
        console.warn('uv command failed, falling back to system python server.py:', err);
        pythonProcess = spawn('python', ['server.py'], {
          cwd: __dirname,
          env: envVars
        });
      }
    }
  }

  try { fs.writeFileSync(getPidFilePath(), String(pythonProcess.pid)); } catch (e) {}
  pythonProcess.on('error', (err) => {
    console.error(`[Python Server Process Error]:`, err.message);
  });

  pythonProcess.stdout.on('data', (data) => {
    console.log(`[Python Server]: ${data.toString().trim()}`);
  });

  pythonProcess.stderr.on('data', (data) => {
    console.error(`[Python Server Error]: ${data.toString().trim()}`);
  });

  pythonProcess.on('exit', (code, signal) => {
    console.log(`Python server process exited with code ${code} and signal ${signal}`);
  });
}

function checkServerHealth(maxAttempts = 30, intervalMs = 500) {
  return new Promise((resolve, reject) => {
    let attempts = 0;

    const poll = () => {
      attempts++;
      const req = http.get(`${SERVER_URL}/health`, (res) => {
        if (res.statusCode === 200) {
          console.log('CogniDSA Python server is healthy and ready!');
          resolve(true);
        } else if (attempts < maxAttempts) {
          setTimeout(poll, intervalMs);
        } else {
          reject(new Error(`Server health check failed with status ${res.statusCode}`));
        }
      });

      req.on('error', () => {
        if (attempts < maxAttempts) {
          setTimeout(poll, intervalMs);
        } else {
          reject(new Error('Server health check timed out.'));
        }
      });
      req.end();
    };

    poll();
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 850,
    title: 'CogniDSA Desktop',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false
    }
  });

  mainWindow.loadFile(path.join(__dirname, 'index.html'));

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

function makeHttpRequest(urlPath, method = 'GET', data = null, timeoutMs = 120000, retries = 3) {
  return new Promise((resolve, reject) => {
    const attempt = (remaining) => {
      const payload = data ? JSON.stringify(data) : null;
      const options = { method, headers: { 'Content-Type': 'application/json' } };
      if (payload) options.headers['Content-Length'] = Buffer.byteLength(payload);

      const req = http.request(`${SERVER_URL}${urlPath}`, options, (res) => {
        let body = '';
        res.on('data', (chunk) => body += chunk);
        res.on('end', () => {
          let parsed = null;
          try { parsed = body ? JSON.parse(body) : {}; }
          catch (_) { parsed = { detail: body || `HTTP ${res.statusCode}` }; }
          if (res.statusCode >= 400) reject(new Error(parsed.detail || `Request failed with status ${res.statusCode}`));
          else resolve(parsed);
        });
      });

      req.setTimeout(timeoutMs, () => { req.destroy(); reject(new Error(`Request to ${urlPath} timed out after ${timeoutMs / 1000}s`)); });
      req.on('error', (err) => {
        if (remaining > 0 && (err.code === 'ECONNREFUSED' || err.code === 'ECONNRESET' || err.code === 'ETIMEDOUT' || err.code === 'ENOTFOUND')) {
          console.warn(`[IPC] ${urlPath} not ready (${err.code}), retrying in 1s… (${remaining} left)`);
          setTimeout(() => attempt(remaining - 1), 1000);
        } else {
          reject(err);
        }
      });
      if (payload) req.write(payload);
      req.end();
    };
    attempt(retries);
  });
}

// IPC Handlers
ipcMain.handle('run-session', async (event, { learnerId, concept, problem }) => {
  console.log(`[IPC run-session] Launching session for learner='${learnerId}', concept='${concept}'`);
  return makeHttpRequest('/session', 'POST', {
    learner_id: learnerId || null,
    concept: concept || null,
    problem: problem
  }, 300000);
});

ipcMain.handle('get-learners', async () => {
  return makeHttpRequest('/learners', 'GET');
});

ipcMain.handle('create-learner', async (event, { learnerId }) => {
  console.log(`[IPC create-learner] Registering learner='${learnerId}'`);
  return makeHttpRequest('/learners', 'POST', { learner_id: learnerId });
});

ipcMain.handle('get-learner-concepts', async (event, { learnerId }) => {
  return makeHttpRequest(`/learners/${encodeURIComponent(learnerId)}/concepts`, 'GET');
});

ipcMain.handle('log-chat-evidence', async (event, payload) => {
  console.log(`[IPC log-chat-evidence] Forwarding chat evidence for learner='${payload.learner_id}', concept='${payload.concept}', misconception='${payload.misconception_id}'`);
  return makeHttpRequest('/evidence/chat', 'POST', payload);
});

ipcMain.handle('log-hesitation-evidence', async (event, payload) => {
  console.log(`[IPC log-hesitation-evidence] Forwarding hesitation for learner='${payload.learner_id}', concept='${payload.concept}', event='${payload.event_type}'`);
  return makeHttpRequest('/evidence/hesitation', 'POST', payload);
});

ipcMain.handle('ask-tutor', async (event, payload) => {
  console.log(`[IPC ask-tutor] Forwarding tutor query for learner='${payload.learner_id}', concept='${payload.concept}', step=${payload.step_index}: "${payload.user_prompt}"`);
  return makeHttpRequest('/chat/ask', 'POST', payload);
});

ipcMain.handle('start-test', async (event, { learnerId, concept, problem }) => {
  console.log(`[IPC start-test] Generating coding test for learner='${learnerId}', concept='${concept}'`);
  return makeHttpRequest('/test/start', 'POST', {
    learner_id: learnerId || null,
    concept: concept || null,
    problem: problem
  }, 180000);
});

ipcMain.handle('evaluate-test', async (event, payload) => {
  console.log(`[IPC evaluate-test] Evaluating submission for learner='${payload.learner_id}', concept='${payload.concept}', suite='${payload.suite_id}'`);
  return makeHttpRequest('/test/evaluate', 'POST', payload, 180000);
});

ipcMain.handle('generate-quiz', async (event, payload) => {
  console.log(`[IPC generate-quiz] Generating theory quiz for learner='${payload.learner_id}', concept='${payload.concept}'`);
  return makeHttpRequest('/quiz/generate', 'POST', payload, 300000);
});

ipcMain.handle('submit-quiz', async (event, payload) => {
  console.log(`[IPC submit-quiz] Submitting quiz for learner='${payload.learner_id}', quiz='${payload.quiz_id}'`);
  return makeHttpRequest('/quiz/submit', 'POST', payload, 300000);
});

ipcMain.handle('quiz-state', async (event, { learnerId, concept, suiteId }) => {
  console.log(`[IPC quiz-state] Checking quiz state for learner='${learnerId}', concept='${concept}', suite='${suiteId || ''}'`);
  const params = `learner_id=${encodeURIComponent(learnerId || '')}&concept=${encodeURIComponent(concept || '')}&suite_id=${encodeURIComponent(suiteId || '')}`;
  return makeHttpRequest(`/quiz/state?${params}`, 'GET', null, 30000);
});

process.on('SIGINT', () => { cleanupSubprocess(); process.exit(0); });
process.on('SIGTERM', () => { cleanupSubprocess(); process.exit(0); });
if (process.platform === 'win32') process.on('SIGBREAK', () => { cleanupSubprocess(); process.exit(0); });

app.whenReady().then(async () => {
  console.log('[CogniDSA] Reclaiming port and spawning fresh Python backend...');
  freePortIfOccupied(SERVER_PORT);
  startPythonServer();
  try {
    await checkServerHealth();
    console.log('[CogniDSA] Background Python server is healthy and ready.');
  } catch (err) {
    console.warn('[CogniDSA] Server health check note:', err.message);
    cleanupSubprocess();
  }

  createWindow();
  if (mainWindow) {
    mainWindow.webContents.on('did-finish-load', () => {
      try { mainWindow.focus(); mainWindow.webContents.focus(); } catch (e) {}
    });
  }
});

function cleanupSubprocess() {
  const pidFile = getPidFilePath();
  try {
    if (fs.existsSync(pidFile)) {
      const oldPid = parseInt(fs.readFileSync(pidFile, 'utf8').trim(), 10);
      if (oldPid > 0) {
        if (process.platform === 'win32') execSync(`taskkill /pid ${oldPid} /F /T`, { stdio: 'ignore' });
        else execSync(`kill -9 ${oldPid}`, { stdio: 'ignore' });
      }
      fs.unlinkSync(pidFile);
    }
  } catch (e) {}
  if (pythonProcess && pythonProcess.pid) {
    console.log(`Terminating spawned Python server process (PID ${pythonProcess.pid}) cleanly...`);
    if (process.platform === 'win32') {
      try {
        execSync(`taskkill /pid ${pythonProcess.pid} /F /T`, { stdio: 'ignore' });
      } catch (e) {}
    } else {
      try {
        pythonProcess.kill('SIGTERM');
      } catch (e) {}
    }
    pythonProcess = null;
  }
}

app.on('before-quit', cleanupSubprocess);

app.on('window-all-closed', () => {
  cleanupSubprocess();
  if (process.platform !== 'darwin') {
    app.quit();
  }
});
