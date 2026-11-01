// @ts-check
const { test, expect } = require('@playwright/test');
const path = require('path');
const fs = require('fs');
const os = require('os');
const { createMockVisualization } = require('./fixture_generator');

test.describe('CogniDSA Visualizer Adaptive UI & Interaction Tests', () => {
  let tmpDir;

  test.beforeAll(() => {
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'cognidsa-e2e-'));
  });

  test.afterAll(() => {
    if (tmpDir && fs.existsSync(tmpDir)) {
      fs.rmSync(tmpDir, { recursive: true, force: true });
    }
  });

  test('1. Baseline / Low Severity: UI elements, standard playback speed and controls', async ({ page }) => {
    const fixturePath = path.join(tmpDir, 'viz_low.html');
    createMockVisualization(fixturePath, {
      title: "Factorial Simulation - Standard",
      adaptation: {
        severity: "low",
        mss: 0.15,
        pacing_multiplier: 1.0,
        explanation_depth: "brief",
        emphasis: ["standard"],
        hint_style: "minimal"
      }
    });

    await page.goto(`file:///${fixturePath.replace(/\\/g, '/')}`);

    // Verify Title and MSS Badge
    await expect(page.locator('#title')).toContainText('Factorial Simulation');
    const mssBadge = page.locator('#mssBadge');
    await expect(mssBadge).toBeVisible();
    await expect(mssBadge).toContainText('MSS: Low (Standard)');
    await expect(mssBadge).toHaveClass(/low/);

    // Verify Chat panel starts collapsed for Low severity
    const chatPanel = page.locator('#chatPanel');
    await expect(chatPanel).toHaveClass(/chat-collapsed/);

    // Verify initial step counter
    await expect(page.locator('#curStep')).toHaveText('1');
    await expect(page.locator('#totalSteps')).toHaveText('4');

    // Capture Screenshot: Low Severity Standard State
    await page.screenshot({ path: 'test-proof/screenshots/01_visualizer_low_severity.png', fullPage: true });

    // Test Playback Controls: Next Step
    const btnNext = page.locator('#btnNext');
    await btnNext.click();
    await expect(page.locator('#curStep')).toHaveText('2');
    await expect(page.locator('#eventText')).toContainText('if n');

    // Capture Screenshot: Stepping to Step 2
    await page.screenshot({ path: 'test-proof/screenshots/02_visualizer_step_forward.png', fullPage: true });

    // Test Prev Step
    const btnPrev = page.locator('#btnPrev');
    await btnPrev.click();
    await expect(page.locator('#curStep')).toHaveText('1');

    // Test Play / Pause toggling
    const btnPlay = page.locator('#btnPlay');
    await expect(btnPlay).toContainText('Play');
    await btnPlay.click();
    await expect(btnPlay).toContainText('Pause');
    await btnPlay.click();
    await expect(btnPlay).toContainText('Play');
  });

  test('2. Moderate Severity: Auto-expands Chat Panel and applies concept emphasis glow', async ({ page }) => {
    const fixturePath = path.join(tmpDir, 'viz_moderate.html');
    createMockVisualization(fixturePath, {
      title: "Recursion Stack - Moderate MSS",
      adaptation: {
        severity: "moderate",
        mss: 0.50,
        pacing_multiplier: 0.75,
        explanation_depth: "medium",
        emphasis: ["call_stack_panel"],
        hint_style: "guided"
      }
    });

    await page.goto(`file:///${fixturePath.replace(/\\/g, '/')}`);

    // Verify MSS Badge
    const mssBadge = page.locator('#mssBadge');
    await expect(mssBadge).toContainText('MSS: Moderate (Guided)');
    await expect(mssBadge).toHaveClass(/moderate/);

    // GAP 1 Verification: Chat panel must be AUTO-EXPANDED (not collapsed)
    const chatPanel = page.locator('#chatPanel');
    await expect(chatPanel).not.toHaveClass(/chat-collapsed/);

    // GAP 1 Verification: Variable Panel must receive Call Stack highlight label and glow
    const varPanel = page.locator('#varPanel');
    await expect(varPanel).toContainText('📍 Call Stack — Watch recursion depth carefully');

    // GAP 2 Verification: Body gets depth-medium class
    const body = page.locator('body');
    await expect(body).toHaveClass(/depth-medium/);
    await expect(body).toHaveClass(/mss-moderate-emphasis/);

    // Step explanation prefix check
    const explainText = page.locator('#explainText');
    await expect(explainText).toContainText('[Moderate MSS · Guided]');

    // Capture Screenshot: Moderate Severity with Auto-expanded Chat & Call Stack glow
    await page.screenshot({ path: 'test-proof/screenshots/03_visualizer_moderate_severity.png', fullPage: true });
  });

  test('3. High Severity: Scaffolded breakdown prefix, slower pacing, and step breakdown', async ({ page }) => {
    const fixturePath = path.join(tmpDir, 'viz_high.html');
    createMockVisualization(fixturePath, {
      title: "Two-Pointer - High MSS",
      adaptation: {
        severity: "high",
        mss: 0.82,
        pacing_multiplier: 0.50,
        explanation_depth: "extended",
        emphasis: ["pointer_track", "variable_inspector", "step_breakdown"],
        hint_style: "scaffolded"
      }
    });

    await page.goto(`file:///${fixturePath.replace(/\\/g, '/')}`);

    // Verify MSS Badge
    const mssBadge = page.locator('#mssBadge');
    await expect(mssBadge).toContainText('MSS: High (Scaffolded)');
    await expect(mssBadge).toHaveClass(/high/);

    // GAP 1 Verification: Pointer track emphasis note
    const varPanel = page.locator('#varPanel');
    await expect(varPanel).toContainText('👁 Pointer Positions — Track left/right movement');

    // GAP 2 Verification: Body gets depth-extended class
    const body = page.locator('body');
    await expect(body).toHaveClass(/depth-extended/);
    await expect(body).toHaveClass(/mss-high-emphasis/);

    // Step explanation prefix check for high severity
    const explainText = page.locator('#explainText');
    await expect(explainText).toContainText('[High MSS · Step Breakdown]');

    // GAP 4 Verification: Playback speed dropdown snapped properly to the 0.5x option (1400ms)
    const speedSel = page.locator('#speed');
    const val = await speedSel.inputValue();
    expect(val).toBe('1400');

    // Capture Screenshot: High Severity Scaffolded State with Two-Pointer emphasis
    await page.screenshot({ path: 'test-proof/screenshots/04_visualizer_high_severity.png', fullPage: true });
  });

  test('4. Help Chat Step Binding & UI interactions', async ({ page }) => {
    const fixturePath = path.join(tmpDir, 'viz_chat.html');
    createMockVisualization(fixturePath, {
      title: "Chat Interaction Test",
      adaptation: {
        severity: "moderate",
        mss: 0.45,
        pacing_multiplier: 0.75,
        explanation_depth: "medium",
        emphasis: ["call_stack_panel"],
        hint_style: "guided"
      }
    });

    await page.goto(`file:///${fixturePath.replace(/\\/g, '/')}`);

    // Advance to Step 3
    await page.locator('#btnNext').click();
    await page.locator('#btnNext').click();
    await expect(page.locator('#curStep')).toHaveText('3');

    // Verify Chat step index indicators sync with execution step
    await expect(page.locator('#chatStepIdx')).toHaveText('3');
    await expect(page.locator('#chatStepHint')).toHaveText('3');

    // Type a question into Chat Input
    const chatInput = page.locator('#chatInput');
    await chatInput.fill('Why did n change to 2 at this step?');
    await expect(chatInput).toHaveValue('Why did n change to 2 at this step?');

    // Verify Send button is interactive
    const btnSend = page.locator('#btnSendChat');
    await expect(btnSend).toBeEnabled();

    // Capture Screenshot: Help Chat focused with inquiry on Step 3
    await page.screenshot({ path: 'test-proof/screenshots/05_visualizer_chat_step_sync.png', fullPage: true });
  });
});
