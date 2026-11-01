const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  const indexPath = path.resolve(__dirname, '../index.html');
  await page.goto(`file:///${indexPath.replace(/\\/g, '/')}`);

  // Screenshot 1: Desktop Shell Empty State
  await page.screenshot({ path: 'scratch/audit_01_shell_empty.png', fullPage: true });

  // Open Learner Profile Modal
  await page.click('#btnFullProfile');
  await page.waitForTimeout(300);
  await page.screenshot({ path: 'scratch/audit_02_modal.png', fullPage: true });
  await page.click('#btnCloseModal');

  // Now let's inspect the visualizer fixture
  const fixturePath = path.resolve(__dirname, '../tests/fixtures/sample_viz.html');
  await page.goto(`file:///${fixturePath.replace(/\\/g, '/')}`);
  await page.screenshot({ path: 'scratch/audit_03_visualizer_standard.png', fullPage: true });

  // Expand Help Chat
  await page.click('#btnToggleChat');
  await page.waitForTimeout(300);
  await page.screenshot({ path: 'scratch/audit_04_visualizer_chat_expanded.png', fullPage: true });

  // Apply High Severity Live Adaptation & Micro-frames
  await page.evaluate(() => {
    window.applyLiveAdaptation({
      severity: 'high',
      mss: 0.85,
      misconception_id: 'ARR-04',
      concept: 'arrays_two_pointer'
    });
  });
  await page.waitForTimeout(300);
  await page.screenshot({ path: 'scratch/audit_05_visualizer_high_adaptation.png', fullPage: true });

  await browser.close();
  console.log('Audit screenshots captured in scratch/');
})();
