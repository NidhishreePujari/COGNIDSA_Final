// @ts-check
const { test, expect, _electron: electron } = require('@playwright/test');
const path = require('path');
const http = require('http');

async function waitForServer(url = 'http://127.0.0.1:8765/health', maxAttempts = 30) {
  for (let i = 0; i < maxAttempts; i++) {
    try {
      const ok = await new Promise((resolve) => {
        const req = http.get(url, (res) => {
          resolve(res.statusCode === 200);
        });
        req.on('error', () => resolve(false));
        req.setTimeout(800, () => { req.destroy(); resolve(false); });
      });
      if (ok) return true;
    } catch (_) {}
    await new Promise((r) => setTimeout(r, 500));
  }
  return false;
}

test('Verify Right Drawer Closes Completely (Just like left sidebar)', async () => {
  // LLM-backed session generation can take 40–120s depending on provider latency.
  test.setTimeout(240000);

  const electronApp = await electron.launch({
    args: [path.join(__dirname, '../../main.js')],
    env: { ...process.env, COGNIDSA_NO_BROWSER: '1' },
  });

  const window = await electronApp.firstWindow();
  window.on('dialog', dialog => dialog.accept());
  await window.waitForLoadState('domcontentloaded');
  await waitForServer();

  // Enter Fibonacci problem as seen in user's screenshot
  const problemInput = window.locator('#problemInput');
  await problemInput.fill('Given n, calculate F(n).\nExample 1\n• Input: n = 2\n• Output: 1\n• Explanation: F(2) = F(1) + F(0) = 1 + 0 = 1.');

  const conceptSelect = window.locator('#conceptSelect');
  await conceptSelect.selectOption('recursion');

  const btnRun = window.locator('#btnRun');
  await btnRun.click();

  const vizFrame = window.locator('#vizFrame');
  await expect(vizFrame).toBeVisible({ timeout: 180000 });

  const frame = window.frameLocator('#vizFrame');
  const chatPanel = frame.locator('#chatPanel');
  const btnToggleChat = frame.locator('#btnToggleChat');
  const btnFloating = frame.locator('#btnFloatingChatDrawer');
  const btnToggleRight = window.locator('#btnToggleRightSidebar');

  // Verify initial state: ensure it is collapsed
  const isInitiallyCollapsed = await chatPanel.evaluate(el => el.classList.contains('chat-collapsed'));
  if (!isInitiallyCollapsed) {
    await btnToggleRight.click();
  }
  await expect(chatPanel).toHaveClass(/chat-collapsed/);
  await window.waitForTimeout(400);

  // Verify it is completely off screen and hidden
  const closedStyles = await chatPanel.evaluate(el => {
    const s = window.getComputedStyle(el);
    return { visibility: s.visibility, opacity: s.opacity, right: s.right };
  });
  console.log('CLOSED_STYLES:', closedStyles);
  expect(closedStyles.visibility).toBe('hidden');
  expect(closedStyles.opacity).toBe('0');

  // Take screenshot of completely closed right drawer with full canvas width
  await window.screenshot({ path: 'test-proof/screenshots/17_right_drawer_completely_closed.png' });

  // Now open it via desktop header button
  await btnToggleRight.click();
  await expect(chatPanel).toHaveClass(/chat-expanded/);
  await window.waitForTimeout(400);

  const openStyles = await chatPanel.evaluate(el => {
    const s = window.getComputedStyle(el);
    return { visibility: s.visibility, opacity: s.opacity, right: s.right };
  });
  console.log('OPEN_STYLES:', openStyles);
  expect(openStyles.visibility).toBe('visible');
  expect(openStyles.opacity).toBe('1');
  expect(openStyles.right).toBe('0px');

  // Take screenshot of open right drawer
  await window.screenshot({ path: 'test-proof/screenshots/18_right_drawer_open.png' });

  // Close via the ✕ Close button inside the drawer header
  await btnToggleChat.click();
  await expect(chatPanel).toHaveClass(/chat-collapsed/);
  await window.waitForTimeout(400);

  const closedAgainStyles = await chatPanel.evaluate(el => {
    const s = window.getComputedStyle(el);
    return { visibility: s.visibility, opacity: s.opacity };
  });
  expect(closedAgainStyles.visibility).toBe('hidden');
  expect(closedAgainStyles.opacity).toBe('0');

  // Take screenshot of closed again via internal close button
  await window.screenshot({ path: 'test-proof/screenshots/19_right_drawer_closed_via_btn.png' });

  await electronApp.close();
});
