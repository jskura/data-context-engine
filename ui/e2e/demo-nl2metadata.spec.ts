import { test, expect } from '@playwright/test';

// modelChat.ts delegates to the server-side NL2Metadata agent — mock that one
// endpoint rather than the individual graph queries the agent makes internally.
const ASK_RESPONSE = {
  question: 'What tables contain customer data?',
  answer_text: 'Customer data lives in dim_customers, fct_customer_orders and stg_customers.',
  entity_names: ['dim_customers', 'fct_customer_orders', 'stg_customers'],
  entity_ids: ['table_dim_customers', 'table_fct_customer_orders', 'table_stg_customers'],
  intent_detected: 'search',
  confidence: 0.91,
  tool_calls: ['search_entities', 'get_table_details'],
  has_definition: true,
  has_lineage: false,
  has_path: false,
  has_stats: false,
  status: 'SUCCESS',
  error: null,
  processing_time_ms: 1234.5,
  model_used: 'gemini-2.5-flash',
  conversation_id: 'conv-e2e-001',
};

const LINEAGE_ANSWER = {
  ...ASK_RESPONSE,
  answer_text: 'dim_customers is built from stg_customers, which reads raw Stripe exports.',
  intent_detected: 'lineage',
  has_lineage: true,
  entity_names: ['stg_customers'],
  entity_ids: ['table_stg_customers'],
};

// Matches OnboardingCard STARTER_QUESTIONS[0]
const STARTER_QUESTION = 'What tables contain customer data across Stripe and Salesforce?';

/** Mock /nl2metadata/ask; returns the list of request bodies it received. */
function mockAgent(
  page: import('@playwright/test').Page,
  opts: { delayMs?: number; responses?: unknown[] } = {},
) {
  const requests: Record<string, unknown>[] = [];
  let call = 0;

  page.route('**/api/v1/nl2metadata/ask', async route => {
    requests.push(route.request().postDataJSON());
    const body = opts.responses?.[call] ?? opts.responses?.[opts.responses.length - 1] ?? ASK_RESPONSE;
    call += 1;
    if (opts.delayMs) await new Promise(r => setTimeout(r, opts.delayMs));
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(body),
    });
  });

  page.route('**/api/v1/reasoning/events', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' })
  );
  page.route('**/api/v1/feedback/**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' })
  );

  return requests;
}

test.describe('NL2 Metadata Demo Page', () => {
  test.beforeEach(async ({ page }) => {
    mockAgent(page);
  });

  test('page loads with title and onboarding card', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await expect(page.getByRole('heading', { name: 'NL2 Metadata Explorer' })).toBeVisible();
    await expect(page.getByText('Explore your data model')).toBeVisible();

    await expect(page.getByText(STARTER_QUESTION)).toBeVisible();
    await expect(page.getByText('Show lineage for fct_mrr')).toBeVisible();
    await expect(page.getByText('What is the difference between revenue, MRR, and ARR?')).toBeVisible();
  });

  test('chat input is present', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await expect(page.getByPlaceholder('Ask about your data model...')).toBeVisible();
  });

  test('clicking onboarding question sends message and shows the agent answer', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();

    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });
  });

  test('typing and sending a message works', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    const input = page.getByPlaceholder('Ask about your data model...');
    await input.fill('What tables contain customer data?');
    await input.press('Enter');

    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });
  });

  test('citations are derived from the agent entity list', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });

    // One citation per returned entity, each carrying the answer confidence.
    await expect(page.getByText('(dim_customers, 0.91)', { exact: true })).toBeVisible();
    await expect(page.getByText('(stg_customers, 0.91)', { exact: true })).toBeVisible();
  });

  test('conversation_id from the agent is threaded into follow-up requests', async ({ page }) => {
    const requests = mockAgent(page);
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });

    const input = page.getByPlaceholder('Ask about your data model...');
    await input.fill('What columns does it have?');
    await input.press('Enter');

    await expect.poll(() => requests.length, { timeout: 10000 }).toBeGreaterThan(1);

    // First turn opens the conversation; the second resumes it server-side.
    expect(requests[0].conversation_id).toBeFalsy();
    expect(requests[1].conversation_id).toBe('conv-e2e-001');
  });

  test('thumbs up/down feedback works', async ({ page }) => {
    const reasoningRequests: unknown[] = [];
    await page.route('**/api/v1/reasoning/events', route => {
      reasoningRequests.push(route.request().postDataJSON());
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' });
    });

    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });

    const thumbsUp = page.getByTitle('Helpful', { exact: true });
    await thumbsUp.click();

    await expect(page.getByText('Thanks!')).toBeVisible();

    await page.waitForTimeout(500);
    expect(reasoningRequests.length).toBeGreaterThan(0);
  });

  test('thumbs down feedback works', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });

    const thumbsDown = page.getByTitle('Not helpful');
    await thumbsDown.click();

    await expect(page.getByText('Noted')).toBeVisible();
  });

  test('technical details expand to show the agent trace', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });

    await page.getByText('Technical Details').click();

    await expect(page.getByText('Intent: search')).toBeVisible();
    await expect(page.getByText('Model: gemini-2.5-flash')).toBeVisible();
    await expect(page.getByText('Tools: search_entities, get_table_details')).toBeVisible();
  });

  test('confidence score is displayed', async ({ page }) => {
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });

    // Confidence comes straight from the agent (0.91 → 91%).
    await expect(page.getByText('91%')).toBeVisible();
  });

  test('multiple messages create a conversation', async ({ page }) => {
    mockAgent(page, { responses: [ASK_RESPONSE, LINEAGE_ANSWER] });
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();
    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });

    const input = page.getByPlaceholder('Ask about your data model...');
    await input.fill('Show lineage for dim_customers');
    await input.press('Enter');

    await expect(page.locator(`text=${STARTER_QUESTION}`).first()).toBeVisible();
    await expect(page.locator('text=Show lineage for dim_customers').first()).toBeVisible();
    await expect(page.getByText(LINEAGE_ANSWER.answer_text)).toBeVisible({ timeout: 10000 });
  });

  test('agent errors surface in the chat', async ({ page }) => {
    mockAgent(page, {
      responses: [{ ...ASK_RESPONSE, status: 'ERROR', error: 'Agent timed out after 60s', answer_text: '' }],
    });
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();

    await expect(page.getByText('Agent timed out after 60s')).toBeVisible({ timeout: 10000 });
  });

  test('loading indicator shown while waiting for response', async ({ page }) => {
    mockAgent(page, { delayMs: 500 });
    await page.goto('/demo/nl2metadata');

    await page.getByRole('button', { name: STARTER_QUESTION }).click();

    await expect(page.getByText('Thinking...')).toBeVisible({ timeout: 5000 });
    await expect(page.getByText(ASK_RESPONSE.answer_text)).toBeVisible({ timeout: 10000 });
  });
});
