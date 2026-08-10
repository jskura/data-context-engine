import { test, expect } from '@playwright/test';

// modelChat.ts calls the Graph API directly — mock the fast endpoints it uses.
const SEARCH_RESULTS = {
  results: [
    { entity_id: 'table_dim_customers', name: 'dim_customers', entity_type: 'table', combined_confidence: 0.95, description: 'Primary customer dimension' },
    { entity_id: 'table_fct_customer_orders', name: 'fct_customer_orders', entity_type: 'table', combined_confidence: 0.91, description: 'Customer order facts' },
    { entity_id: 'table_stg_customers', name: 'stg_customers', entity_type: 'table', combined_confidence: 0.88, description: 'Customer staging table' },
  ],
  total_found: 3,
};

const COLUMN_SUGGESTIONS = {
  suggestions: [
    { name: 'customer_id', data_type: 'STRING', description: 'Unique customer identifier' },
    { name: 'customer_name', data_type: 'STRING', description: 'Full customer name' },
  ],
};

// Matches OnboardingCard STARTER_QUESTIONS[0]
const STARTER_QUESTION = 'What tables contain customer data across Stripe and Salesforce?';

function setupMockRoutes(page: import('@playwright/test').Page) {
  page.route('**/api/v1/fast/search**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(SEARCH_RESULTS) })
  );
  page.route('**/api/v1/fast/tables/search**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(SEARCH_RESULTS) })
  );
  page.route('**/api/v1/fast/columns/suggest**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(COLUMN_SUGGESTIONS) })
  );
  page.route('**/api/v1/paths/**/reachable**', route =>
    route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        source_id: 'table_dim_customers', hops: 4, direction: 'incoming',
        reachable_entities: [
          { entity: { name: 'stg_customers', entity_type: 'table' }, distance: 1, path: [] },
        ],
        total_found: 1, truncated: false, took_ms: 3,
      }),
    })
  );
  page.route('**/api/v1/reasoning/events', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' })
  );
  page.route('**/api/v1/feedback/**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' })
  );
}

test.describe('NL2 Metadata Demo Page', () => {
  test.beforeEach(async ({ page }) => {
    setupMockRoutes(page);
  });

  test('page loads with title and onboarding card', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await expect(page.getByRole('heading', { name: 'NL2 Metadata Explorer' })).toBeVisible();

    // Onboarding card
    await expect(page.getByText('Explore your data model')).toBeVisible();

    // Starter questions (from OnboardingCard component)
    await expect(page.getByText(STARTER_QUESTION)).toBeVisible();
    await expect(page.getByText('Show lineage for fct_mrr')).toBeVisible();
    await expect(page.getByText('What is the difference between revenue, MRR, and ARR?')).toBeVisible();
  });

  test('chat input is present', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await expect(page.getByPlaceholder('Ask about your data model...')).toBeVisible();
  });

  test('clicking onboarding question sends message and shows response', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    // Click a starter question from the onboarding card
    await page.getByRole('button', { name: STARTER_QUESTION }).click();

    // System response should appear
    await expect(page.getByText('Found 3 entities matching "customer":')).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('Primary customer dimension')).toBeVisible();
  });

  test('typing and sending a message works', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    // Type a question
    const input = page.getByPlaceholder('Ask about your data model...');
    await input.fill('What tables contain customer data?');

    // Press Enter to send
    await input.press('Enter');

    // Response should appear
    await expect(page.getByText('Found 3 entities matching "customer":')).toBeVisible({ timeout: 10000 });
  });

  test('citations are displayed in response', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();

    // Wait for response
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });

    // Citations should be visible as badge spans with source and confidence
    await expect(page.getByText('(table: dim_customers, 0.95)', { exact: true })).toBeVisible();
    await expect(page.getByText('(table: stg_customers, 0.88)', { exact: true })).toBeVisible();
  });

  test('follow-up suggestions are displayed and clickable', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();

    // Wait for response
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });

    // Follow-up chips
    await expect(page.getByText('What columns does dim_customers have?')).toBeVisible();
    await expect(page.getByText('What joins to dim_customers?')).toBeVisible();

    // Click a follow-up
    await page.getByText('What columns does dim_customers have?').click();

    // Should send as new message and answer from the columns endpoint
    await expect(page.getByText('dim_customers').first()).toBeVisible();
    await expect(page.getByText('customer_id')).toBeVisible({ timeout: 10000 });
  });

  test('referential follow-up resolves against previous entity', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    // First question establishes conversation context
    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });

    // Follow-up refers to "it" — should resolve to dim_customers from context
    const input = page.getByPlaceholder('Ask about your data model...');
    await input.fill('What columns does it have?');
    await input.press('Enter');

    await expect(page.getByText('customer_id')).toBeVisible({ timeout: 10000 });
    await expect(page.getByText(/dim_customers.*has 2 columns/)).toBeVisible();
  });

  test('thumbs up/down feedback works', async ({ page }) => {
    const reasoningRequests: unknown[] = [];
    await page.route('**/api/v1/reasoning/events', route => {
      reasoningRequests.push(route.request().postDataJSON());
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' });
    });

    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });

    // Click thumbs up (use exact title to avoid matching "Not helpful")
    const thumbsUp = page.getByTitle('Helpful', { exact: true });
    await thumbsUp.click();

    // Should show confirmation
    await expect(page.getByText('Thanks!')).toBeVisible();

    // Wait a bit for the fire-and-forget event to land
    await page.waitForTimeout(500);

    // Reasoning event should have been emitted (context_assembly for question + outcome for feedback)
    expect(reasoningRequests.length).toBeGreaterThan(0);
  });

  test('thumbs down feedback works', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });

    // Click thumbs down
    const thumbsDown = page.getByTitle('Not helpful');
    await thumbsDown.click();

    await expect(page.getByText('Noted')).toBeVisible();
  });

  test('technical details expand/collapse', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });

    // Click Technical Details toggle
    await page.getByText('Technical Details').click();

    // Should show the routing metadata
    await expect(page.getByText('"intent": "search"')).toBeVisible();
  });

  test('confidence score is displayed', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });

    // Confidence badge: mean of (0.95, 0.91, 0.88) → 91%
    await expect(page.getByText('91%')).toBeVisible();
  });

  test('multiple messages create a conversation', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    // Send first message
    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });

    // Send second message
    const input = page.getByPlaceholder('Ask about your data model...');
    await input.fill('Show lineage for dim_customers');
    await input.press('Enter');

    // Both messages should be in the chat
    await expect(page.locator(`text=${STARTER_QUESTION}`).first()).toBeVisible();
    await expect(page.locator('text=Show lineage for dim_customers').first()).toBeVisible();
    // Lineage answer resolves via /paths/{id}/reachable
    await expect(page.getByText(/stg_customers.*1 hop/)).toBeVisible({ timeout: 10000 });
  });

  test('loading indicator shown while waiting for response', async ({ page }) => {
    // Add a delay to the mock to observe loading state
    await page.route('**/api/v1/fast/search**', async route => {
      await new Promise(r => setTimeout(r, 500));
      return route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify(SEARCH_RESULTS),
      });
    });

    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();

    // Loading indicator should appear briefly
    await expect(page.getByText('Thinking...')).toBeVisible({ timeout: 5000 });

    // Then response should replace it
    await expect(page.getByText('Found 3 entities')).toBeVisible({ timeout: 10000 });
  });
});
