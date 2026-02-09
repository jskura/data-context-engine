import { test, expect } from '@playwright/test';

const MOCK_CHAT_RESPONSE = {
  answer: 'Found 12 tables with customer-related data:\n\nCore:\n* dim_customers -- Primary customer dimension (dbt, 0.95)\n* fct_customer_orders -- Customer order facts (dbt, 0.91)\n* stg_customers -- Customer staging table (BigQuery, 0.88)',
  confidence: 0.92,
  citations: [
    { source: 'dbt', entity_id: 'table_dim_customers', confidence: 0.95 },
    { source: 'dbt', entity_id: 'table_fct_customer_orders', confidence: 0.91 },
    { source: 'BigQuery', entity_id: 'table_stg_customers', confidence: 0.88 },
  ],
  graph_data: {
    nodes: [
      { id: 'n1', label: 'dim_customers', type: 'Table' },
      { id: 'n2', label: 'fct_customer_orders', type: 'Table' },
      { id: 'n3', label: 'stg_customers', type: 'Table' },
      { id: 'n4', label: 'customer', type: 'GlossaryTerm' },
    ],
    edges: [
      { source: 'n4', target: 'n1', type: 'DEFINES', label: 'DEFINES' },
      { source: 'n3', target: 'n1', type: 'DERIVES_FROM', label: 'DERIVES_FROM' },
      { source: 'n1', target: 'n2', type: 'JOINS', label: 'JOINS' },
    ],
  },
  follow_ups: [
    'How does dim_customers get populated?',
    'What joins to dim_customers?',
    'Show lineage for dim_customers',
  ],
  technical_details: 'Query type: Schema Discovery\nEntities found: 12\nTraversal depth: 2\nProcessing time: 145ms',
  query_type: 'schema_discovery',
  entities_referenced: ['table_dim_customers', 'table_fct_customer_orders', 'table_stg_customers'],
};

function setupMockRoutes(page: import('@playwright/test').Page) {
  page.route('**/api/v1/nl2sql/model/chat', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_CHAT_RESPONSE) })
  );
  page.route('**/api/v1/nl2sql/model/stats', route =>
    route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({ total_entities: 417, total_relationships: 900, entity_types: {}, relationship_types: {} }),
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

    // Starter questions
    await expect(page.getByText('What tables contain customer data?')).toBeVisible();
    await expect(page.getByText('Show lineage for dim_customers')).toBeVisible();
    await expect(page.getByText('How many tables are in the system?')).toBeVisible();
  });

  test('chat input is present', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await expect(page.getByPlaceholder('Ask about your data model...')).toBeVisible();
  });

  test('clicking onboarding question sends message and shows response', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    // Click a starter question from the onboarding card
    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();

    // System response should appear
    await expect(page.getByText('Found 12 tables with customer-related data:')).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('dim_customers -- Primary customer dimension')).toBeVisible();
  });

  test('typing and sending a message works', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    // Type a question
    const input = page.getByPlaceholder('Ask about your data model...');
    await input.fill('What tables contain customer data?');

    // Press Enter to send
    await input.press('Enter');

    // Response should appear
    await expect(page.getByText('Found 12 tables with customer-related data:')).toBeVisible({ timeout: 10000 });
  });

  test('citations are displayed in response', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();

    // Wait for response
    await expect(page.getByText('Found 12 tables')).toBeVisible({ timeout: 10000 });

    // Citations should be visible as badge spans with source and confidence
    await expect(page.getByText('(dbt, 0.95)', { exact: true })).toBeVisible();
    await expect(page.getByText('(BigQuery, 0.88)', { exact: true })).toBeVisible();
  });

  test('follow-up suggestions are displayed and clickable', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();

    // Wait for response
    await expect(page.getByText('Found 12 tables')).toBeVisible({ timeout: 10000 });

    // Follow-up chips
    await expect(page.getByText('How does dim_customers get populated?')).toBeVisible();
    await expect(page.getByText('What joins to dim_customers?')).toBeVisible();

    // Click a follow-up
    await page.getByText('How does dim_customers get populated?').click();

    // Should send as new message
    await expect(page.getByText('How does dim_customers get populated?').last()).toBeVisible();
  });

  test('thumbs up/down feedback works', async ({ page }) => {
    const reasoningRequests: unknown[] = [];
    await page.route('**/api/v1/reasoning/events', route => {
      reasoningRequests.push(route.request().postDataJSON());
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' });
    });

    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();
    await expect(page.getByText('Found 12 tables')).toBeVisible({ timeout: 10000 });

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

    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();
    await expect(page.getByText('Found 12 tables')).toBeVisible({ timeout: 10000 });

    // Click thumbs down
    const thumbsDown = page.getByTitle('Not helpful');
    await thumbsDown.click();

    await expect(page.getByText('Noted')).toBeVisible();
  });

  test('technical details expand/collapse', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();
    await expect(page.getByText('Found 12 tables')).toBeVisible({ timeout: 10000 });

    // Click Technical Details toggle
    await page.getByText('Technical Details').click();

    // Should show technical details
    await expect(page.getByText('Query type: Schema Discovery')).toBeVisible();
    await expect(page.getByText('Entities found: 12')).toBeVisible();
  });

  test('confidence score is displayed', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();
    await expect(page.getByText('Found 12 tables')).toBeVisible({ timeout: 10000 });

    // Confidence badge
    await expect(page.getByText('92%')).toBeVisible();
  });

  test('multiple messages create a conversation', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    // Send first message
    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();
    await expect(page.getByText('Found 12 tables')).toBeVisible({ timeout: 10000 });

    // Send second message
    const input = page.getByPlaceholder('Ask about your data model...');
    await input.fill('Show lineage for dim_customers');
    await input.press('Enter');

    // Both messages should be in the chat
    await expect(page.locator('text=What tables contain customer data?').first()).toBeVisible();
    await expect(page.locator('text=Show lineage for dim_customers').first()).toBeVisible();
  });

  test('loading indicator shown while waiting for response', async ({ page }) => {
    // Add a delay to the mock to observe loading state
    await page.route('**/api/v1/nl2sql/model/chat', async route => {
      await new Promise(r => setTimeout(r, 500));
      return route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify(MOCK_CHAT_RESPONSE),
      });
    });

    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: 'What tables contain customer data?' }).click();

    // Loading indicator should appear briefly
    await expect(page.getByText('Thinking...')).toBeVisible({ timeout: 5000 });

    // Then response should replace it
    await expect(page.getByText('Found 12 tables')).toBeVisible({ timeout: 10000 });
  });
});
