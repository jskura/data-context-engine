import { test, expect } from '@playwright/test';

test.describe('Demo Clients Navigation', () => {
  test('sidebar shows Demo Clients nav group when expanded', async ({ page }) => {
    // Navigate directly to a demo page (no API calls needed on mount)
    await page.goto('/demo/nl2sql', { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('h1');

    // Hover over the sidebar to expand it
    const nav = page.locator('nav');
    await nav.hover();
    await page.waitForTimeout(400);

    // Demo Clients group should be visible
    await expect(page.getByText('Demo Clients')).toBeVisible({ timeout: 5000 });
  });

  test('NL2SQL nav item navigates to /demo/nl2sql', async ({ page }) => {
    await page.goto('/demo/sql-assistant', { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('h1');

    const nav = page.locator('nav');
    await nav.hover();
    await page.waitForTimeout(400);

    await page.locator('nav').getByText('NL2SQL', { exact: true }).click();
    await expect(page).toHaveURL('/demo/nl2sql');
    await expect(page.getByRole('heading', { name: 'NL2SQL Pipeline' })).toBeVisible();
  });

  test('SQL Assistant nav item navigates to /demo/sql-assistant', async ({ page }) => {
    await page.goto('/demo/nl2sql', { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('h1');

    const nav = page.locator('nav');
    await nav.hover();
    await page.waitForTimeout(400);

    await page.locator('nav').getByText('SQL Assistant', { exact: true }).click();
    await expect(page).toHaveURL('/demo/sql-assistant');
    await expect(page.getByRole('heading', { name: 'SQL Assistant' })).toBeVisible();
  });

  test('NL2 Metadata nav item navigates to /demo/nl2metadata', async ({ page }) => {
    await page.goto('/demo/nl2sql', { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('h1');

    const nav = page.locator('nav');
    await nav.hover();
    await page.waitForTimeout(400);

    await page.locator('nav').getByText('NL2 Metadata', { exact: true }).click();
    await expect(page).toHaveURL('/demo/nl2metadata');
    await expect(page.getByRole('heading', { name: 'NL2 Metadata Explorer' })).toBeVisible();
  });

  test('direct URL navigation works for all 3 demo routes', async ({ page }) => {
    await page.goto('/demo/nl2sql', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'NL2SQL Pipeline' })).toBeVisible();

    await page.goto('/demo/sql-assistant', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'SQL Assistant' })).toBeVisible();

    await page.goto('/demo/nl2metadata', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'NL2 Metadata Explorer' })).toBeVisible();
  });

  test('demo page nav items show active state when on demo route', async ({ page }) => {
    await page.goto('/demo/nl2sql', { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('h1');

    const nav = page.locator('nav');
    await nav.hover();
    await page.waitForTimeout(400);

    // The NL2SQL button should have the active styling (blue text)
    const nl2sqlBtn = page.locator('nav button').filter({ hasText: 'NL2SQL' });
    await expect(nl2sqlBtn).toHaveClass(/text-blue-500/);
  });
});
