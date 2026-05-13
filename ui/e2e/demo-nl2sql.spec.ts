import { test, expect } from '@playwright/test';

// Mock API responses matching the updated 3-phase pipeline

const MOCK_PARSE = {
  request_id: 'req-parse-1',
  status: 'SUCCESS',
  concepts: [
    { text: 'revenue', type: 'METRIC', confidence: 0.98 },
    { text: 'customers', type: 'ENTITY', confidence: 0.92 },
    { text: 'this quarter', type: 'TEMPORAL', confidence: 0.90 },
    { text: 'top 10', type: 'RANKING', confidence: 0.95 },
  ],
  intent: { type: 'AGGREGATE_RANK', confidence: 0.88, secondary_intents: [] },
  ambiguities: [],
  confidence_scores: {},
  resolved_terms: {},
  processing_time_ms: 120,
};

const MOCK_CONTEXT_SEARCH = {
  success: true,
  result: {
    question: 'Top 10 customers by revenue this quarter',
    tables: [
      {
        entity_id: 'bigquery:project.analytics.fct_orders',
        name: 'fct_orders',
        description: 'Fact table containing all order transactions',
        dataset: 'analytics',
        columns: [
          { name: 'customer_id', data_type: 'STRING', description: 'Customer FK', is_key: true, relevance: 'join' },
          { name: 'revenue', data_type: 'FLOAT64', description: 'Net revenue in USD', is_key: false, relevance: 'metric' },
          { name: 'order_date', data_type: 'DATE', description: 'Order date', is_key: false, relevance: 'filter' },
        ],
        relevance_reasoning: 'Contains revenue data for aggregation',
        confidence: 0.95,
      },
      {
        entity_id: 'bigquery:project.analytics.dim_customers',
        name: 'dim_customers',
        description: 'Customer dimension table',
        dataset: 'analytics',
        columns: [
          { name: 'customer_id', data_type: 'STRING', description: 'Primary key', is_key: true, relevance: 'join' },
          { name: 'customer_name', data_type: 'STRING', description: 'Display name', is_key: false, relevance: 'display' },
          { name: 'segment', data_type: 'STRING', description: 'Customer segment', is_key: false, relevance: 'dimension' },
        ],
        relevance_reasoning: 'Customer names and segments for grouping',
        confidence: 0.91,
      },
    ],
    joins: [
      { from_table: 'fct_orders', to_table: 'dim_customers', join_condition: 'fct_orders.customer_id = dim_customers.customer_id', confidence: 0.92, source: 'agent' },
    ],
    concepts: [
      { concept: 'revenue', resolved_entity_id: 'bigquery:project.analytics.fct_orders', resolved_name: 'fct_orders.revenue', definition: 'Net revenue in USD', confidence: 0.95 },
      { concept: 'customer', resolved_entity_id: 'bigquery:project.analytics.dim_customers', resolved_name: 'dim_customers', definition: 'Business or individual who purchases products', confidence: 0.90 },
    ],
    example_queries: [],
    sql_guidance: {},
    confidence: 0.92,
    reasoning: 'Found revenue in fct_orders and customer info in dim_customers. Tables join on customer_id.',
    tool_calls: [
      { tool_name: 'search_tables', arguments: { query: 'revenue customers' }, duration_ms: 120 },
      { tool_name: 'discover_joins', arguments: { table_ids: ['fct_orders', 'dim_customers'] }, duration_ms: 85 },
      { tool_name: 'enrich_tables', arguments: { table_ids: ['fct_orders', 'dim_customers'] }, duration_ms: 200 },
    ],
    processing_time_ms: 2400,
    model_used: 'gemini-2.5-flash',
  },
  processing_time_ms: 2400,
};

const MOCK_GENERATE = {
  request_id: 'req-generate-1',
  status: 'SUCCESS',
  sql: 'SELECT\n  c.customer_name,\n  SUM(o.revenue) AS total_revenue\nFROM `project.analytics.fct_orders` o\nJOIN `project.analytics.dim_customers` c\n  ON o.customer_id = c.customer_id\nWHERE o.order_date >= DATE_TRUNC(CURRENT_DATE(), QUARTER)\nGROUP BY c.customer_name\nORDER BY total_revenue DESC\nLIMIT 10',
  explanation: 'Joins orders with customers, filters to current quarter, ranks by total revenue.',
  confidence: 0.87,
  alternatives: [],
  llm_trace: {
    model: 'gemini-2.5-flash',
    turns: [{ turn: 1, role: 'assistant', content: 'SQL generated', tokens: 1250 }],
    total_tokens: 1250,
    input_tokens: 900,
    output_tokens: 350,
    time_ms: 2340,
  },
  processing_time_ms: 2500,
};

function setupMockRoutes(page: import('@playwright/test').Page) {
  // Mock the 3-phase pipeline endpoints
  page.route(/\/api\/v1\/nl2sql\/parse$/, route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_PARSE) })
  );
  page.route('**/api/v1/deep/context-search', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_CONTEXT_SEARCH) })
  );
  page.route('**/api/v1/nl2sql/generate', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_GENERATE) })
  );
  // Mock reasoning events (fire-and-forget)
  page.route('**/api/v1/reasoning/events', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' })
  );
  page.route('**/api/v1/feedback/**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' })
  );
}

test.describe('NL2SQL Demo Page', () => {
  test.beforeEach(async ({ page }) => {
    setupMockRoutes(page);
  });

  test('page loads with title, input, and example questions', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    // Title
    await expect(page.getByRole('heading', { name: 'NL2SQL Pipeline' })).toBeVisible();

    // Question input
    await expect(page.getByPlaceholder('Enter a business question...')).toBeVisible();

    // Run button (no Step button anymore)
    await expect(page.getByRole('button', { name: 'Run' })).toBeVisible();

    // Example question chips
    await expect(page.getByText('What is our ARR by customer segment?')).toBeVisible();
    await expect(page.getByText('Show me churn rate for enterprise customers this quarter')).toBeVisible();
  });

  test('pipeline stepper shows 3 phases in pending state initially', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    for (const label of ['Parse', 'Context Search', 'Generate']) {
      await expect(page.locator('button', { hasText: label }).first()).toBeVisible();
    }

    // Old phases should not be present
    await expect(page.locator('button', { hasText: 'Traverse' })).not.toBeVisible();
    await expect(page.locator('button', { hasText: 'Validate' })).not.toBeVisible();
  });

  test('clicking example question populates input', async ({ page }) => {
    await page.goto('/demo/nl2sql');
    await page.getByText('What is our ARR by customer segment?').click();

    const input = page.getByPlaceholder('Enter a business question...');
    await expect(input).toHaveValue('What is our ARR by customer segment?');
  });

  test('Run executes full 3-phase pipeline and shows generate output', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue this quarter');
    await page.getByRole('button', { name: 'Run' }).click();

    // Wait for pipeline to complete - feedback bar appears
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });

    // Generate output should be shown (last phase)
    await expect(page.getByText('Generated SQL')).toBeVisible();
    await expect(page.getByText('87% confidence')).toBeVisible();
  });

  test('Run shows feedback bar on completion', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run' }).click();

    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole('button', { name: /Reject/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /Edit SQL/ })).toBeVisible();
  });

  test('phase tabs are clickable and switch views', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run' }).click();

    // Wait for pipeline to complete
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });

    // Click Parse phase
    await page.getByRole('button', { name: 'Parse', exact: true }).click();
    await expect(page.getByText('METRIC')).toBeVisible();
    await expect(page.getByText('AGGREGATE_RANK')).toBeVisible();

    // Click Context Search phase
    await page.getByRole('button', { name: 'Context Search', exact: true }).click();
    await expect(page.getByText('Context Search Results')).toBeVisible();
    await expect(page.getByText('Agent Reasoning')).toBeVisible();
    await expect(page.getByText('fct_orders')).toBeVisible();
    await expect(page.getByText('dim_customers')).toBeVisible();

    // Click Generate phase
    await page.getByRole('button', { name: 'Generate', exact: true }).click();
    await expect(page.getByText('Generated SQL')).toBeVisible();
    await expect(page.getByText('87% confidence')).toBeVisible();
  });

  test('context search output shows tables, joins, concepts, and tool calls', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run' }).click();

    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });

    // Navigate to Context Search tab
    await page.getByRole('button', { name: 'Context Search', exact: true }).click();

    // Stats badges
    await expect(page.getByText('Tables').first()).toBeVisible();
    await expect(page.getByText('Joins').first()).toBeVisible();
    await expect(page.getByText('Concepts').first()).toBeVisible();
    await expect(page.getByText('Tool Calls').first()).toBeVisible();

    // Resolved concepts
    await expect(page.getByText('revenue')).toBeVisible();
    await expect(page.getByText('customer')).toBeVisible();

    // Tables
    await expect(page.getByText('analytics.fct_orders')).toBeVisible();
    await expect(page.getByText('analytics.dim_customers')).toBeVisible();

    // Joins
    await expect(page.getByText('fct_orders.customer_id = dim_customers.customer_id')).toBeVisible();
  });

  test('clicking Accept submits feedback', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run' }).click();

    const acceptBtn = page.getByRole('button', { name: /Accept/ });
    await expect(acceptBtn).toBeVisible({ timeout: 10000 });
    await acceptBtn.click();

    await expect(page.getByText('Feedback submitted: Accepted')).toBeVisible();
  });

  test('clicking Reject submits negative feedback', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run' }).click();

    const rejectBtn = page.getByRole('button', { name: /Reject/ });
    await expect(rejectBtn).toBeVisible({ timeout: 10000 });
    await rejectBtn.click();

    await expect(page.getByText('Feedback submitted: Rejected')).toBeVisible();
  });

  test('LLM Trace viewer is present after pipeline run', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run' }).click();

    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('LLM Trace')).toBeVisible();
  });

  test('Edit SQL mode opens correction editor', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run' }).click();

    const editBtn = page.getByRole('button', { name: /Edit SQL/ });
    await expect(editBtn).toBeVisible({ timeout: 10000 });
    await editBtn.click();

    await expect(page.getByText('Corrected SQL:')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Submit Correction' })).toBeVisible();
  });

  test('reasoning events are emitted during pipeline', async ({ page }) => {
    const reasoningRequests: unknown[] = [];
    await page.route('**/api/v1/reasoning/events', route => {
      const body = route.request().postDataJSON();
      reasoningRequests.push(body);
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' });
    });

    await page.goto('/demo/nl2sql');
    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run' }).click();

    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });
    expect(reasoningRequests.length).toBeGreaterThan(0);
  });

  test('no disambiguation or clarification UI exists', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    // No Step button
    await expect(page.getByRole('button', { name: 'Step' })).not.toBeVisible();

    // No clarification dialog elements
    await expect(page.locator('text=Clarification Needed')).not.toBeVisible();
  });

  test('pipeline handles context search error gracefully', async ({ page }) => {
    // Override context search to return error
    await page.route('**/api/v1/deep/context-search', route =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ success: false, error: 'Agent timeout after 60s' }),
      })
    );

    await page.goto('/demo/nl2sql');
    await page.getByPlaceholder('Enter a business question...').fill('Some question');
    await page.getByRole('button', { name: 'Run' }).click();

    // Error should be displayed
    await expect(page.getByText('Agent timeout after 60s')).toBeVisible({ timeout: 10000 });
  });
});
