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

test('Full generation -> visualization -> tutor', async () => {
  test.setTimeout(300000);
  const app = await electron.launch({
    args: [path.join(__dirname, '../../main.js')],
    env: { ...process.env, COGNIDSA_NO_BROWSER: '1' },
  });
  const win = await app.firstWindow();
  win.on('dialog', d => d.accept());
  win.on('console', m => console.log('PAGE:', m.text()));
  win.on('pageerror', e => console.log('PAGE_ERROR:', e.message));
  await win.waitForLoadState('domcontentloaded');
  await waitForServer();

  await win.fill('#problemInput', 'Sort the array [3, 1, 2] in ascending order using bubble sort.');
  await win.selectOption('#conceptSelect', 'sorting');

  const t0 = Date.now();
  await win.click('#btnRun');

  const frame = win.frameLocator('#vizFrame');
  await expect(frame.locator('#chatPanel')).toBeAttached({ timeout: 280000 });
  console.log('GENERATION_SECONDS:', Math.round((Date.now() - t0) / 1000));

  await expect(win.locator('#vizFrame')).toBeVisible({ timeout: 10000 });
  const steps = await frame.locator('#totalSteps').textContent();
  const title = await frame.locator('#title').textContent();
  console.log('TITLE:', title);
  console.log('STEPS:', steps);

  await frame.locator('#btnNext').click();
  await win.waitForTimeout(400);
  console.log('CUR_STEP:', await frame.locator('#curStep').textContent());

  await win.screenshot({ path: 'test-proof/screenshots/20_full_generated.png' });
  await app.close();
});
