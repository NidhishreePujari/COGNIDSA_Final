// @ts-check
const { test, expect, _electron: electron } = require('@playwright/test');
const path = require('path');

test.describe('CogniDSA Electron Desktop Shell E2E Tests', () => {
  let electronApp;
  let window;

  test.beforeAll(async () => {
    // Launch Electron application using root main.js
    electronApp = await electron.launch({
      args: [path.join(__dirname, '../../main.js')],
      env: {
        ...process.env,
        COGNIDSA_NO_BROWSER: '1',
      },
    });

    // Get the primary BrowserWindow
    window = await electronApp.firstWindow();
    await window.waitForLoadState('domcontentloaded');
  });

  test.afterAll(async () => {
    if (electronApp) {
      await electronApp.close();
    }
  });

  test('1. Desktop shell loads with correct title and branding', async () => {
    const title = await window.title();
    expect(title).toContain('CogniDSA Desktop');

    // Header checks
    await expect(window.locator('.brand')).toContainText('CogniDSA');
    await expect(window.locator('#livePulse')).toBeVisible();
  });

  test('2. Controls sidebar displays learner selector, concept dropdown, and problem input', async () => {
    // Learner Select
    const learnerSelect = window.locator('#learnerSelect');
    await expect(learnerSelect).toBeVisible();

    // Concept Select
    const conceptSelect = window.locator('#conceptSelect');
    await expect(conceptSelect).toBeVisible();
    await expect(conceptSelect.locator('option')).toHaveCount(3); // recursion, sorting, arrays_two_pointer

    // Problem Input & Run Button
    const problemInput = window.locator('#problemInput');
    await expect(problemInput).toBeVisible();

    const btnRun = window.locator('#btnRun');
    await expect(btnRun).toBeVisible();
    await expect(btnRun).toBeEnabled();

    // Capture Screenshot: Full Electron Desktop Shell
    await window.screenshot({ path: 'test-proof/screenshots/06_electron_desktop_shell.png' });
  });

  test('3. Validation check: Empty problem input triggers warning', async () => {
    const problemInput = window.locator('#problemInput');
    await problemInput.fill('');

    const btnRun = window.locator('#btnRun');
    await btnRun.click();

    const statusBox = window.locator('#statusBox');
    await expect(statusBox).toContainText('Error: Please enter a problem statement.');

    // Capture Screenshot: Validation warning in desktop shell
    await window.screenshot({ path: 'test-proof/screenshots/07_electron_validation_warning.png' });
  });

  test('4. Learner profile modal can be opened and closed', async () => {
    // Ensure learner is selected or create one
    const learnerSelect = window.locator('#learnerSelect');
    const newLearnerInput = window.locator('#newLearnerInput');
    const btnCreateLearner = window.locator('#btnCreateLearner');

    await newLearnerInput.fill('e2e_test_learner');
    await btnCreateLearner.click();

    // Verify learner selection is active
    await expect(learnerSelect).toHaveValue('e2e_test_learner');

    // Open profile modal
    const btnFullProfile = window.locator('#btnFullProfile');
    await btnFullProfile.click();

    const profileModal = window.locator('#profileModal');
    await expect(profileModal).toBeVisible();

    // Capture Screenshot: Learner Profile Modal Open
    await window.screenshot({ path: 'test-proof/screenshots/08_electron_learner_profile_modal.png' });

    const btnCloseModal = window.locator('#btnCloseModal');
    await btnCloseModal.click();
    await expect(profileModal).not.toBeVisible();
  });
});
