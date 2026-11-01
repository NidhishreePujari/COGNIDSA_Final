// @ts-check
const { test, expect, _electron: electron } = require('@playwright/test');
const path = require('path');
const http = require('http');
const { execSync } = require('child_process');

/**
 * main.js reuses an already-running server on port 8765 (isServerAlreadyRunning),
 * which would silently serve the test-phase seam-less LLM path. Free the port
 * first so the launched app spawns a fresh server with our env.
 */
function freeServerPort() {
  if (process.platform !== 'win32') return;
  try {
    const out = execSync('netstat -ano | findstr :8765').toString();
    const pids = new Set();
    for (const line of out.split('\n')) {
      if (!line.includes('LISTENING')) continue;
      const parts = line.trim().split(/\s+/);
      const pid = parseInt(parts[parts.length - 1], 10);
      if (pid > 0 && pid !== process.pid) pids.add(pid);
    }
    for (const pid of pids) {
      try { execSync(`taskkill /pid ${pid} /F /T`, { stdio: 'ignore' }); } catch (e) {}
    }
  } catch (e) {
    // Port is free — netstat found nothing listening.
  }
}

/**
 * Integration e2e for the coding test phase, running against the REAL server and
 * REAL pipeline:
 *   run a session -> drive the visualization to its final step -> the CTA
 *   unlocks -> open the test -> write a correct solution in the (Monaco) editor
 *   -> run tests -> verdict lowers the misconception -> wrong solution raises it.
 *
 * COGNIDSA_TEST_TEMPLATE=1 (set below, inherited by the spawned Python server)
 * makes /test/start serve the hand-verified concept template, and
 * COGNIDSA_SESSION_TEMPLATE=1 makes /session render the real tracer/explainer/
 * renderer pipeline on that reference solution without the LLM codegen — so
 * both sides of the flow are deterministic.
 */
test.describe.configure({ retries: 1 });

const GOOD_POWER = 'def power(b, e):\n    if e == 0:\n        return 1\n    return b * power(b, e - 1)\n';
const BAD_POWER = 'def power(b, e):\n    return b * e\n';

/**
 * Write a solution through the APP's own setEditorValue/getEditorValue helpers
 * (top-level functions in index.html) and RE-WRITE until the round-trip reads
 * back exactly what we sent. The editor surface can upgrade from "nothing" to
 * "Monaco" (or the fallback) while openTestWorkspace is still finishing, so a
 * single write can land on the wrong surface.
 */
async function writeSolution(win, code) {
  await expect
    .poll(async () => {
      await win.evaluate((c) => window.setEditorValue(c), code);
      return win.evaluate(() => window.getEditorValue());
    }, { timeout: 30000, intervals: [250, 500, 1000] })
    .toBe(code);
}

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

function postJson(urlPath, body) {
  return new Promise((resolve, reject) => {
    const payload = JSON.stringify(body);
    const req = http.request(`http://127.0.0.1:8765${urlPath}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload) },
    }, (res) => {
      let data = '';
      res.on('data', (c) => data += c);
      res.on('end', () => resolve(res.statusCode < 400 ? JSON.parse(data || '{}') : Promise.reject(data)));
    });
    req.on('error', reject);
    req.write(payload);
    req.end();
  });
}

test('Coding test phase end-to-end: unlock -> solve -> pass lowers -> fail raises', async () => {
  test.setTimeout(420000);
  freeServerPort();

  const app = await electron.launch({
    args: [path.join(__dirname, '../../main.js')],
    env: {
      ...process.env,
      COGNIDSA_NO_BROWSER: '1',
      COGNIDSA_TEST_TEMPLATE: '1',
      COGNIDSA_SESSION_TEMPLATE: '1',
    },
  });

  const win = await app.firstWindow();
  win.on('pageerror', (e) => console.log('PAGE_ERROR:', e.message));
  await win.waitForLoadState('domcontentloaded');
  await expect(waitForServer()).resolves.toBe(true);

  // A named learner so the test is scored against their model.
  await win.fill('#newLearnerInput', 'e2e_tester');
  await win.click('#btnCreateLearner');
  await expect(win.locator('#learnerSelect option', { hasText: 'e2e_tester' })).toHaveCount(1);

  // Seed an active misconception like a chat/viz phase would, so the test
  // verdict has something real to weaken/strengthen.
  await postJson('/evidence/chat', {
    learner_id: 'e2e_tester',
    concept: 'recursion',
    user_prompt: 'why does my recursion never stop running forever',
    misconception_id: 'REC-01',
    severity: 'medium',
  });

  await win.fill('#problemInput', 'Compute base raised to an integer exponent using recursion. Example: power(2, 10) -> 1024.');
  await win.selectOption('#conceptSelect', 'recursion');
  await win.click('#btnRun');

  // Visualization must load before we can finish it.
  const frame = win.frameLocator('#vizFrame');
  await expect(frame.locator('#chatPanel')).toBeAttached({ timeout: 280000 });
  await expect(win.locator('#btnTakeTest')).toBeVisible();
  await expect(win.locator('#btnTakeTest')).toBeDisabled();

  // Speed up playback and ride it to the last step; the frame then posts
  // cognidsa:viz-complete and unlocks the CTA.
  await frame.locator('#speedSel, #speed').selectOption('120');
  await frame.locator('#btnPlay').click();
  await expect(win.locator('#btnTakeTest')).toBeEnabled({ timeout: 120000 });
  await win.screenshot({ path: 'test-proof/screenshots/23_test_gate_unlocked.png', animations: 'disabled', caret: 'hide' });

  // --- Open the test phase ---
  await win.click('#btnTakeTest');
  await expect(win.locator('#testScreen')).toBeVisible();
  await expect(win.locator('#testTitle')).toContainText('Recursive integer power', { timeout: 30000 });
  await expect(win.locator('#testCases .case-example')).toHaveCount(2);
  await expect(win.locator('#testCases .case-pill')).toHaveCount(3);
  await expect(win.locator('#testCases .case-pill .state', { hasText: 'hidden' })).toHaveCount(3);
  // Public cases render LeetCode-style: Input / Output / Explanation.
  const firstExample = win.locator('#testCases .case-example').first();
  await expect(firstExample).toContainText('Input:');
  await expect(firstExample).toContainText('Expected/Output:');
  await expect(firstExample).toContainText('Explanation:');
  await expect(win.locator('#attemptLabel')).toHaveText('0 / 3');

  // Write the solution through the app's own editor helpers and verify the
  // round-trip before running (race-proof against Monaco/fallback mismatch).
  await expect.poll(
    () => win.evaluate(() => !!(window.setEditorValue && window.getEditorValue)),
    { timeout: 20000 }
  ).toBe(true);
  await writeSolution(win, GOOD_POWER);

  // --- Correct submission: all 5 pass, misconception weakened ---
  await win.click('#btnTestRun');
  await expect(win.locator('#testResults .result-row')).toHaveCount(5, { timeout: 120000 });
  await expect(win.locator('#testResults .result-row.pass')).toHaveCount(5);
  // The side panel mirrors the verdicts: 2 example cards + 3 hidden pills pass.
  await expect(win.locator('#testCases .case-example.pass')).toHaveCount(2);
  await expect(win.locator('#testCases .case-pill.pass')).toHaveCount(3);
  await expect(win.locator('#attemptLabel')).toHaveText('1 / 3');
  await expect(win.locator('#testStatus')).toContainText('passed');
  await expect(win.locator('#testVerdict')).toBeVisible();
  const verdictPass = await win.locator('#testVerdict').innerText();
  expect(verdictPass).toMatch(/-|↓/);
  await win.screenshot({ path: 'test-proof/screenshots/23_test_passed.png', animations: 'disabled', caret: 'hide' });

  // Full pass earns the LeetCode-style hidden-case reveal: every hidden case
  // is click-to-reveal, and clicking one shows its input/expected data.
  await expect(win.locator('#testCases .case-pill.revealable')).toHaveCount(3);
  await expect(win.locator('#testResults .result-row.revealable')).toHaveCount(3);
  await win.locator('#testCases .case-pill.revealable').first().click();
  await expect(win.locator('#testCases .case-pill.revealed')).toHaveCount(1);
  await expect(win.locator('#testCases .case-pill.revealed .pill-detail')).toContainText('Input:');

  // --- Wrong submission: fails hidden cases, misconception strengthened ---
  await writeSolution(win, BAD_POWER);

  await win.click('#btnTestRun');
  await expect(win.locator('#testResults .result-row.fail').first()).toBeVisible({ timeout: 120000 });
  await expect(win.locator('#attemptLabel')).toHaveText('2 / 3');
  await expect(win.locator('#testStatus')).toContainText('failed');

  // Regression (scroll fix): the side panel must stay clipped to its grid row
  // and scroll INTERNALLY once submission content (verdict + status) lands.
  // The old grid blowout let the panel grow to its content height past the
  // viewport, where body's overflow:hidden clipped it and no scrollbar could
  // ever engage.
  const sideScroll = await win.evaluate(() => {
    const side = document.querySelector('.test-side');
    if (!side) return null;
    const rect = side.getBoundingClientRect();
    // Fling to the bottom and back to prove the scroller actually moves.
    const probe = side.scrollTop;
    side.scrollTop = 100000;
    const moved = side.scrollTop;
    side.scrollTop = probe;
    return {
      overflowY: getComputedStyle(side).overflowY,
      withinViewport: rect.bottom <= window.innerHeight + 1,
      hasOverflow: side.scrollHeight > side.clientHeight,
      scrollEngages: moved > 0,
    };
  });
  expect(sideScroll.overflowY).toBe('auto');
  expect(sideScroll.withinViewport).toBe(true);
  if (sideScroll.hasOverflow) expect(sideScroll.scrollEngages).toBe(true);

  // LeetCode pattern for hidden failures: the FIRST failing hidden case is
  // auto-revealed with its input/expected/got, while the other two hidden
  // cases stay sealed (no reveal affordance, no data).
  await expect(win.locator('#testCases .case-example.fail')).toHaveCount(3); // 2 visible + 1 revealed hidden
  const revealedHidden = win.locator('#testCases .case-example.fail', { hasText: 'Case 3' });
  await expect(revealedHidden).toHaveCount(1);
  await expect(revealedHidden).toContainText('Got:');
  await expect(win.locator('#testCases .case-pill')).toHaveCount(2);
  await expect(win.locator('#testCases .case-pill.revealable')).toHaveCount(0);
  // BAD_POWER happens to satisfy hidden Case 5 (2*1 == 2), so the sealed
  // pills are one failed and one passed — neither may reveal its data.
  await expect(win.locator('#testCases .case-pill.fail')).toHaveCount(1);
  await expect(win.locator('#testCases .case-pill.pass')).toHaveCount(1);
  // The results panel mirrors the reveal for the failing hidden case.
  await expect(
    win.locator('#testResults .result-row.fail', { hasText: 'Case 3' })
  ).toContainText('got');

  await win.screenshot({ path: 'test-proof/screenshots/23_test_failed.png', animations: 'disabled', caret: 'hide' });

  // The learner drawer should reflect the updated model.
  await win.click('#btnLearnerDrawer');
  await expect(win.locator('#drawerBody, #conceptList').first()).toBeVisible();

  await app.close();
});
