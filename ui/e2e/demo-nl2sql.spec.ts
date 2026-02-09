import { test, expect } from '@playwright/test';

// Mock API responses for the NL2SQL pipeline
const MOCK_PARSE = {
  question: 'Top 10 customers by revenue this quarter',
  concepts: [
    { text: 'revenue', type: 'METRIC', confidence: 0.98, position: 0 },
    { text: 'customers', type: 'ENTITY', confidence: 0.92, position: 1 },
    { text: 'this quarter', type: 'TEMPORAL', confidence: 0.90, position: 2 },
    { text: 'top 10', type: 'RANKING', confidence: 0.95, position: 3 },
  ],
  intent: 'AGGREGATE_RANK',
  intent_confidence: 0.88,
  status: 'SUCCESS',
};

const MOCK_TRAVERSE = {
  traversal_strategy: 'concept_driven',
  layers_traversed: ['business', 'semantic', 'logical', 'physical'],
  glossary_matches: [
    { term: 'revenue', entity_id: 'glossary_revenue', confidence: 0.95 },
    { term: 'customer', entity_id: 'glossary_customer', confidence: 0.91 },
  ],
  tables_found: [
    { canonical_id: 'table_fct_orders', name: 'fct_orders', relevance: 0.94 },
    { canonical_id: 'table_dim_customers', name: 'dim_customers', relevance: 0.91 },
  ],
  join_paths: [
    { tables: ['fct_orders', 'dim_customers'], confidence: 0.92, join_keys: ['customer_id'] },
  ],
  graph_data: {
    nodes: [
      { id: 'n1', label: 'revenue', layer: 'business', entity_type: 'GlossaryTerm' },
      { id: 'n2', label: 'fct_orders', layer: 'physical', entity_type: 'Table' },
      { id: 'n3', label: 'dim_customers', layer: 'physical', entity_type: 'Table' },
    ],
    edges: [
      { source: 'n1', target: 'n2', relationship_type: 'DEFINES', confidence: 0.95 },
      { source: 'n2', target: 'n3', relationship_type: 'JOINS', confidence: 0.92 },
    ],
  },
};

const MOCK_CONTEXT = {
  schema_tables: 2,
  semantic_metrics: 3,
  temporal_resolution: 'quarterly',
  sample_queries_count: 5,
  context_summary: 'Context assembled from 2 tables with 3 semantic metrics.',
  tables: [
    { name: 'fct_orders', columns: 12, relevance: 0.94 },
    { name: 'dim_customers', columns: 8, relevance: 0.91 },
  ],
  metrics: [
    { name: 'total_revenue', expression: 'SUM(revenue)', source: 'dbt' },
  ],
};

const MOCK_GENERATE = {
  sql: 'SELECT\n  c.customer_name,\n  SUM(o.revenue) AS total_revenue\nFROM `project.dataset.fct_orders` o\nJOIN `project.dataset.dim_customers` c\n  ON o.customer_id = c.customer_id\nWHERE o.order_date >= DATE_TRUNC(CURRENT_DATE(), QUARTER)\nGROUP BY c.customer_name\nORDER BY total_revenue DESC\nLIMIT 10',
  explanation: 'Joins orders with customers, filters to current quarter, ranks by total revenue.',
  confidence: 0.87,
  dialect: 'BigQuery',
  tables_used: ['fct_orders', 'dim_customers'],
  llm_model: 'gemini-2.5-flash',
  tokens_used: 1250,
  latency_ms: 2340,
};

const MOCK_VALIDATE = {
  valid: true,
  syntax_check: { passed: true },
  table_existence: { passed: true },
  permissions: { passed: true },
  cost_estimate: { estimated_bytes: 52428800, estimated_cost_usd: 0.0025 },
  execution_plan: { stages: 3, description: 'Scan → Join → Aggregate → Sort → Limit' },
};

function setupMockRoutes(page: import('@playwright/test').Page) {
  // Mock all NL2SQL pipeline endpoints
  page.route('**/api/v1/nl2sql/parse', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_PARSE) })
  );
  page.route('**/api/v1/nl2sql/traverse', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_TRAVERSE) })
  );
  page.route('**/api/v1/nl2sql/context', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_CONTEXT) })
  );
  page.route('**/api/v1/nl2sql/generate', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_GENERATE) })
  );
  page.route('**/api/v1/nl2sql/validate', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_VALIDATE) })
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

    // Buttons
    await expect(page.getByRole('button', { name: 'Step' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Run All' })).toBeVisible();

    // Example question chips
    await expect(page.getByText('Top 10 customers by revenue this quarter')).toBeVisible();
    await expect(page.getByText('Monthly churn rate by product category')).toBeVisible();
  });

  test('pipeline stepper shows 5 phases in pending state initially', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    // Stepper buttons contain a number + label (e.g., "1 Parse", "2 Traverse")
    for (const label of ['Parse', 'Traverse', 'Context', 'Generate', 'Validate']) {
      await expect(page.locator('button', { hasText: label }).first()).toBeVisible();
    }
  });

  test('clicking example question populates input', async ({ page }) => {
    await page.goto('/demo/nl2sql');
    await page.getByText('Top 10 customers by revenue this quarter').click();

    const input = page.getByPlaceholder('Enter a business question...');
    await expect(input).toHaveValue('Top 10 customers by revenue this quarter');
  });

  test('Run All executes full pipeline and shows validate output', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    // Enter question
    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue this quarter');

    // Click Run All
    await page.getByRole('button', { name: 'Run All' }).click();

    // Wait for pipeline to complete - Run All lands on the last phase (Validate)
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });

    // Validate output should be shown (last phase)
    await expect(page.getByText('Validation Results')).toBeVisible();

    // Click Parse phase to verify parse output exists
    await page.getByRole('button', { name: 'Parse', exact: true }).click();
    await expect(page.getByText('METRIC')).toBeVisible();
    await expect(page.getByText('AGGREGATE_RANK')).toBeVisible();
  });

  test('Run All shows feedback bar on completion', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run All' }).click();

    // Wait for completion - feedback bar should appear
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });
    await expect(page.getByRole('button', { name: /Reject/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /Edit SQL/ })).toBeVisible();
  });

  test('clicking Accept submits feedback', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run All' }).click();

    // Wait for feedback bar
    const acceptBtn = page.getByRole('button', { name: /Accept/ });
    await expect(acceptBtn).toBeVisible({ timeout: 10000 });

    // Click accept
    await acceptBtn.click();

    // Should show submitted state
    await expect(page.getByText('Feedback submitted: Accepted')).toBeVisible();
  });

  test('clicking Reject submits negative feedback', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run All' }).click();

    const rejectBtn = page.getByRole('button', { name: /Reject/ });
    await expect(rejectBtn).toBeVisible({ timeout: 10000 });
    await rejectBtn.click();

    await expect(page.getByText('Feedback submitted: Rejected')).toBeVisible();
  });

  test('phase tabs are clickable and switch views', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run All' }).click();

    // Wait for pipeline to complete
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });

    // Click Generate phase to see SQL output
    await page.getByRole('button', { name: 'Generate', exact: true }).click();
    await expect(page.getByText('Generated SQL')).toBeVisible();
    await expect(page.getByText('BigQuery')).toBeVisible();
    await expect(page.getByText('87% confidence')).toBeVisible();

    // Click Validate phase
    await page.getByRole('button', { name: 'Validate', exact: true }).click();
    await expect(page.getByText('Validation Results')).toBeVisible();
    // Use exact match to avoid matching "Validate" stepper text
    await expect(page.getByText('VALID', { exact: true })).toBeVisible();
    await expect(page.getByText('$0.0025')).toBeVisible();
  });

  test('LLM Trace viewer is present after pipeline run', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run All' }).click();

    // Wait for completion
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });

    // LLM trace should be present
    await expect(page.getByText('LLM Trace')).toBeVisible();
  });

  test('Edit SQL mode opens correction editor', async ({ page }) => {
    await page.goto('/demo/nl2sql');

    await page.getByPlaceholder('Enter a business question...').fill('Top 10 customers by revenue');
    await page.getByRole('button', { name: 'Run All' }).click();

    const editBtn = page.getByRole('button', { name: /Edit SQL/ });
    await expect(editBtn).toBeVisible({ timeout: 10000 });
    await editBtn.click();

    // Correction editor should appear
    await expect(page.getByText('Corrected SQL:')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Submit Correction' })).toBeVisible();
  });

  test('clarification dialog shows when parse returns CLARIFICATION_NEEDED', async ({ page }) => {
    // Override parse mock to return clarification needed
    await page.route('**/api/v1/nl2sql/parse', route =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          question: 'Show revenue',
          concepts: [{ text: 'revenue', type: 'METRIC', confidence: 0.6, position: 0 }],
          intent: 'AGGREGATE',
          intent_confidence: 0.5,
          status: 'CLARIFICATION_NEEDED',
          clarification: {
            term: 'revenue',
            options: [
              { label: 'Gross Revenue', description: 'Total before deductions', entity_id: 'e1' },
              { label: 'Net Revenue', description: 'After refunds and discounts', entity_id: 'e2' },
              { label: 'ARR', description: 'Annual Recurring Revenue', entity_id: 'e3' },
            ],
          },
        }),
      })
    );

    await page.goto('/demo/nl2sql');
    await page.getByPlaceholder('Enter a business question...').fill('Show revenue');
    await page.getByRole('button', { name: 'Run All' }).click();

    // Clarification dialog should appear
    await expect(page.getByRole('heading', { name: 'Clarification Needed' })).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('What do you mean by "revenue"?')).toBeVisible();
    await expect(page.getByText('Gross Revenue')).toBeVisible();
    await expect(page.getByText('Net Revenue')).toBeVisible();
    await expect(page.getByText('ARR')).toBeVisible();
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
    await page.getByRole('button', { name: 'Run All' }).click();

    // Wait for pipeline to complete
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });

    // Should have emitted multiple reasoning events
    expect(reasoningRequests.length).toBeGreaterThan(0);
  });
});
