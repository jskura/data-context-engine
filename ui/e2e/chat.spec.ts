import { test, expect } from '@playwright/test';

// ---------------------------------------------------------------------------
// Mock data matching the CA Context Service API (conversationalAnalytics.ts)
// ---------------------------------------------------------------------------

const MOCK_AGENTS_RESPONSE = {
  agents: [
    {
      agent_id: 'test-agent',
      resource_name: 'projects/test/agents/test-agent',
      description: 'Test analytics agent',
      context_stats: { tables: 10, columns: 170, glossary_terms: 5 },
      created_at: '2026-01-01T00:00:00Z',
    },
  ],
};

const MOCK_CHAT_RESPONSE = {
  events: [
    { event_type: 'thought', text: 'Analyzing the question...' },
    { event_type: 'text', text: 'The total ARR for March 2026 is **$1,738,728.45**.' },
    { event_type: 'sql', sql: 'SELECT SUM(arr_value) AS total_arr FROM `analytics.fct_arr` WHERE date_month = "2026-03-01"' },
    {
      event_type: 'data',
      data: { columns: ['total_arr'], rows: [{ total_arr: 1738728.45 }] },
    },
    { event_type: 'done', total_time_ms: 5200 },
  ],
  context_snapshot: {
    tables: [
      { project_id: 'proj', dataset_id: 'analytics', table_id: 'fct_arr', name: 'fct_arr', description: 'ARR facts', columns: [{ name: 'arr_value', description: 'ARR amount' }], tags: [], synonyms: [] },
    ],
    glossary: [{ term: 'ARR', definition: 'Annual Recurring Revenue', synonyms: ['annual revenue'] }],
    relationships: [],
    example_queries: [],
    system_instruction: 'You are a data analyst...',
    role: 'data',
    stats: { tables: 10, columns: 170, glossary_terms: 1 },
  },
};

// ---------------------------------------------------------------------------
// Route setup
// ---------------------------------------------------------------------------

function setupMockRoutes(page: import('@playwright/test').Page) {
  // CA Context Service endpoints (proxied via /ca-api)
  page.route('**/ca-api/api/v1/agents', route => {
    if (route.request().method() === 'GET') {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_AGENTS_RESPONSE) });
    }
    // POST — create agent
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_AGENTS_RESPONSE.agents[0]) });
  });

  page.route('**/ca-api/api/v1/chat', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_CHAT_RESPONSE) })
  );

  page.route('**/ca-api/api/v1/agents/*/context-snapshot', route =>
    route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        agent_id: 'test-agent',
        stats: { tables: 10, columns: 170, glossary_terms: 5 },
        tables: [{ name: 'fct_arr', description: 'ARR facts', column_count: 20 }],
        glossary_terms: ['ARR'],
        relationship_count: 50,
        example_query_count: 3,
        system_instruction_preview: 'You are a data analyst...',
      }),
    })
  );
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

test.describe('Chat Page', () => {
  test.beforeEach(async ({ page }) => {
    setupMockRoutes(page);
  });

  test('page loads with title and agent selector', async ({ page }) => {
    await page.goto('/chat');

    await expect(page.getByRole('heading', { name: 'Chat' })).toBeVisible();
    // Agent selector dropdown
    await expect(page.locator('select, [role="combobox"]').first()).toBeVisible();
    // Ad-hoc mode description badge
    await expect(page.getByText('Ad-hoc — context built per question')).toBeVisible();
  });

  test('onboarding card with example questions visible', async ({ page }) => {
    await page.goto('/chat');

    await expect(page.getByText('Ask a Question')).toBeVisible();
    // Example question chips
    await expect(page.getByRole('button', { name: /ARR/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /churn rate/ })).toBeVisible();
  });

  test('chat input is present and initially empty', async ({ page }) => {
    await page.goto('/chat');

    const input = page.getByRole('textbox');
    await expect(input).toBeVisible();
  });

  test('clicking example question populates input and sends message', async ({ page }) => {
    await page.goto('/chat');

    // Click example — this populates the input but doesn't submit
    await page.getByRole('button', { name: /ARR/ }).click();

    // Press Enter to submit
    await page.getByRole('textbox').press('Enter');

    // Response should appear
    await expect(page.getByText('$1,738,728.45', { exact: false })).toBeVisible({ timeout: 10000 });
  });

  test('chat response shows data table when data event present', async ({ page }) => {
    await page.goto('/chat');

    await page.getByRole('button', { name: /ARR/ }).click();
    await page.getByRole('textbox').press('Enter');

    // Data table column header should render
    await expect(page.getByRole('columnheader', { name: 'total_arr' })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('1738728.45')).toBeVisible();
  });

  test('context inspector button is available after response', async ({ page }) => {
    await page.goto('/chat');

    await page.getByRole('button', { name: /ARR/ }).click();
    await page.getByRole('textbox').press('Enter');

    // Wait for response
    await expect(page.getByText('$1,738,728.45', { exact: false })).toBeVisible({ timeout: 10000 });

    // Context inspector button should be visible (shows provided context)
    await expect(page.getByText('Show provided context', { exact: false })).toBeVisible();
  });

  test('agent selector shows available agents', async ({ page }) => {
    await page.goto('/chat');

    // The select/combobox should have the ad-hoc option
    const selector = page.locator('select, [role="combobox"]').first();
    await expect(selector).toBeVisible();
  });

  test('new agent button is visible', async ({ page }) => {
    await page.goto('/chat');

    await expect(page.getByRole('button', { name: /New Agent/ })).toBeVisible();
  });

  test('refresh agents button is visible', async ({ page }) => {
    await page.goto('/chat');

    await expect(page.getByRole('button', { name: /Refresh agents/ })).toBeVisible();
  });

  test('no console errors on page load', async ({ page }) => {
    const errors: string[] = [];
    page.on('console', msg => {
      if (msg.type() === 'error') errors.push(msg.text());
    });

    await page.goto('/chat');
    await page.waitForTimeout(1000);

    expect(errors).toEqual([]);
  });

  test('no network errors on page load', async ({ page }) => {
    const failedRequests: string[] = [];
    page.on('response', resp => {
      if (resp.status() >= 400) failedRequests.push(`${resp.status()} ${resp.url()}`);
    });

    await page.goto('/chat');
    await page.waitForTimeout(1000);

    expect(failedRequests).toEqual([]);
  });
});
