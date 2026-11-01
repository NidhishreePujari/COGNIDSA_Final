// @ts-check
const { test, expect, _electron: electron } = require('@playwright/test');
const path = require('path');
const http = require('http');

async function waitForServer(url = 'http://127.0.0.1:8765/health', maxAttempts = 40) {
  for (let i = 0; i < maxAttempts; i++) {
    const ok = await new Promise((resolve) => {
      const req = http.get(url, (res) => resolve(res.statusCode === 200));
      req.on('error', () => resolve(false));
      req.setTimeout(800, () => { req.destroy(); resolve(false); });
    });
    if (ok) return true;
    await new Promise((r) => setTimeout(r, 500));
  }
  return false;
}

test('Focus + learner creation over real Electron IPC', async () => {
  test.setTimeout(60000);
  const app = await electron.launch({
    args: [path.join(__dirname, '../../main.js')],
    env: { ...process.env, COGNIDSA_NO_BROWSER: '1' },
  });
  const win = await app.firstWindow();
  win.on('dialog', d => d.accept());
  await win.waitForLoadState('domcontentloaded');
  await waitForServer();

  // 1) The problem box should be focused without a click.
  await win.waitForTimeout(800);
  const active = await win.evaluate(() => document.activeElement && document.activeElement.id);
  console.log('ACTIVE_ELEMENT:', active);
  expect(active).toBe('problemInput');

  // Typing should land immediately.
  await win.keyboard.type('bubble sort test');
  const typed = await win.inputValue('#problemInput');
  console.log('TYPED:', typed);

  // 2) Create a learner via the real IPC bridge.
  const unique = 'pw_' + Date.now();
  await win.fill('#newLearnerInput', unique);
  await win.click('#btnCreateLearner');
  await win.waitForTimeout(2500);

  const learners = await win.evaluate(() =>
    Array.from(document.querySelectorAll('#learnerSelect option')).map(o => o.value)
  );
  console.log('LEARNERS_HAS_NEW:', learners.includes(unique));
  expect(learners).toContain(unique);

  const status = await win.textContent('#statusBox');
  console.log('STATUS:', status);
  expect(status).not.toMatch(/ECONNREFUSED/);

  const chip = await win.textContent('#learnerChipLabel');
  expect(chip).toBe(unique);

  // 3) Learner drawer opens and can load concept records.
  await win.click('#btnLearnerDrawer');
  await win.waitForTimeout(600);
  const drawerOpen = await win.evaluate(() =>
    document.getElementById('learnerDrawer').classList.contains('open')
  );
  console.log('DRAWER_OPEN:', drawerOpen);
  expect(drawerOpen).toBe(true);

  await app.close();
});
