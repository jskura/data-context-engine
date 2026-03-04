import { test, expect } from '@playwright/test';

// Mock API responses matching the actual TypeScript types used by output components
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

const MOCK_TRAVERSE = {
  request_id: 'req-traverse-1',
  status: 'SUCCESS',
  traversal_path: {
    algorithm: 'concept_driven',
    steps: [
      { step: 1, action: 'Lookup glossary terms', input: ['revenue', 'customer'] },
      { step: 2, action: 'Traverse to physical tables', from: ['glossary_revenue'], to: ['fct_orders'] },
    ],
    statistics: { nodes_visited: 12, edges_traversed: 18, max_depth: 3, time_ms: 45 },
  },
  tables_found: [
    { id: 'table_fct_orders', name: 'fct_orders', relevance_score: 0.94, reason: 'Glossary match: revenue', columns: ['customer_id', 'revenue', 'order_date'], layer: 'physical' },
    { id: 'table_dim_customers', name: 'dim_customers', relevance_score: 0.91, reason: 'Join dependency', columns: ['customer_id', 'customer_name', 'segment'], layer: 'physical' },
  ],
  join_paths: [
    { tables: ['fct_orders', 'dim_customers'], condition: 'fct_orders.customer_id = dim_customers.customer_id', type: 'INNER', confidence: 0.92 },
  ],
  processing_time_ms: 85,
};

const MOCK_CONTEXT = {
  request_id: 'req-context-1',
  status: 'SUCCESS',
  context_package: {
    schema: {
      tables: [
        { name: 'fct_orders', full_name: 'project.dataset.fct_orders', columns: [
          { name: 'customer_id', type: 'STRING' },
          { name: 'revenue', type: 'FLOAT64' },
          { name: 'order_date', type: 'DATE' },
        ] },
        { name: 'dim_customers', full_name: 'project.dataset.dim_customers', columns: [
          { name: 'customer_id', type: 'STRING' },
          { name: 'customer_name', type: 'STRING' },
        ] },
      ],
      relationships: [
        { from: 'fct_orders.customer_id', to: 'dim_customers.customer_id', type: 'FOREIGN_KEY' },
      ],
    },
    semantic: {
      metrics: [
        { name: 'total_revenue', expression: 'SUM(revenue)', description: 'Total revenue from orders' },
      ],
      dimensions: [
        { name: 'customer', table: 'dim_customers', key_column: 'customer_id' },
      ],
      business_terms: [
        { term: 'Revenue', definition: 'Income from sales orders', synonyms: ['income', 'sales'], related_columns: ['fct_orders.revenue'] },
      ],
    },
    temporal: { current_date: '2026-02-09', current_quarter: 'Q1 2026', fiscal_year_start_month: 1 },
    samples: {
      queries: [
        { question: 'What is total revenue?', sql: 'SELECT SUM(revenue) FROM fct_orders' },
      ],
      values: {},
    },
  },
  processing_time_ms: 200,
};

const MOCK_GENERATE = {
  request_id: 'req-generate-1',
  status: 'SUCCESS',
  sql: 'SELECT\n  c.customer_name,\n  SUM(o.revenue) AS total_revenue\nFROM `project.dataset.fct_orders` o\nJOIN `project.dataset.dim_customers` c\n  ON o.customer_id = c.customer_id\nWHERE o.order_date >= DATE_TRUNC(CURRENT_DATE(), QUARTER)\nGROUP BY c.customer_name\nORDER BY total_revenue DESC\nLIMIT 10',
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

const MOCK_VALIDATE = {
  request_id: 'req-validate-1',
  status: 'SUCCESS',
  validation: {
    syntax_valid: true,
    tables_exist: true,
    columns_exist: true,
    permissions_ok: true,
    errors: [],
  },
  execution_plan: {
    estimated_bytes_processed: 52428800,
    estimated_bytes_billed: 52428800,
    estimated_cost_usd: 0.0025,
    stages: [
      { stage: 1, operation: 'Scan', table: 'fct_orders', rows_estimated: 50000 },
      { stage: 2, operation: 'Join', table: 'dim_customers', rows_estimated: 10000 },
      { stage: 3, operation: 'Aggregate + Sort + Limit' },
    ],
  },
  warnings: [],
  suggestions: [],
  processing_time_ms: 150,
};

function setupMockRoutes(page: import('@playwright/test').Page) {
  // Mock all NL2SQL pipeline endpoints
  // Use regex to match /parse and /parse/clarify separately (glob **/parse also matches /parse/clarify)
  page.route(/\/api\/v1\/nl2sql\/parse$/, route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_PARSE) })
  );
  page.route('**/api/v1/nl2sql/parse/clarify', route =>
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
    await expect(page.getByText('What is our ARR by customer segment?')).toBeVisible();
    await expect(page.getByText('Show me churn rate for enterprise customers this quarter')).toBeVisible();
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
    await page.getByText('What is our ARR by customer segment?').click();

    const input = page.getByPlaceholder('Enter a business question...');
    await expect(input).toHaveValue('What is our ARR by customer segment?');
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
          intent: { type: 'AGGREGATE', confidence: 0.5, secondary_intents: [] },
          status: 'CLARIFICATION_NEEDED',
          ambiguities: [],
          confidence_scores: {},
          resolved_terms: {},
          processing_time_ms: 100,
          request_id: 'req-1',
          clarification: {
            question: 'What do you mean by "revenue"?',
            options: [
              { value: 'e1', label: 'Gross Revenue', description: 'Total before deductions' },
              { value: 'e2', label: 'Net Revenue', description: 'After refunds and discounts' },
              { value: 'e3', label: 'ARR', description: 'Annual Recurring Revenue' },
            ],
            round: 1,
            max_rounds: 3,
          },
        }),
      })
    );

    await page.goto('/demo/nl2sql');
    await page.getByPlaceholder('Enter a business question...').fill('Show revenue');
    await page.getByRole('button', { name: 'Run All' }).click();

    // Clarification dialog should appear
    await expect(page.getByRole('heading', { name: 'Clarification Needed' })).toBeVisible({ timeout: 10000 });
    // The question text appears in both the parse output and the dialog; check the dialog specifically
    const dialog = page.locator('.fixed.inset-0');
    await expect(dialog.getByText('What do you mean by "revenue"?')).toBeVisible();
    await expect(dialog.getByText('Gross Revenue')).toBeVisible();
    await expect(dialog.getByText('Net Revenue')).toBeVisible();
    await expect(dialog.getByText('ARR')).toBeVisible();
  });

  test('selecting a clarification option re-runs pipeline with disambiguated question', async ({ page }) => {
    // Override parse to return CLARIFICATION_NEEDED with ambiguities (concept required for handleClarificationSelect)
    await page.route('**/api/v1/nl2sql/parse', route => {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          question: 'What is our ARR by customer segment?',
          concepts: [{ text: 'ARR', type: 'METRIC', confidence: 0.6, position: 0 }],
          intent: { type: 'AGGREGATE', confidence: 0.5, secondary_intents: [] },
          status: 'CLARIFICATION_NEEDED',
          ambiguities: [
            {
              concept: 'segment',
              options: [
                { value: 'account_id', label: 'Account Id', description: 'Segment by account identifier' },
                { value: 'industry', label: 'Industry', description: 'Segment by industry vertical' },
              ],
              clarification_question: 'Which segmentation do you mean?',
            },
          ],
          confidence_scores: {},
          resolved_terms: {},
          processing_time_ms: 100,
          request_id: 'req-1',
          clarification: {
            question: 'Which segmentation do you mean?',
            options: [
              { value: 'account_id', label: 'Account Id', description: 'Segment by account identifier' },
              { value: 'industry', label: 'Industry', description: 'Segment by industry vertical' },
            ],
            round: 1,
            max_rounds: 3,
          },
        }),
      });
    });

    // Mock /parse/clarify — called after user picks a clarification option
    let clarifyCallCount = 0;
    await page.route('**/api/v1/nl2sql/parse/clarify', route => {
      clarifyCallCount++;
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(MOCK_PARSE),
      });
    });

    await page.goto('/demo/nl2sql');
    await page.getByPlaceholder('Enter a business question...').fill('What is our ARR by customer segment?');
    await page.getByRole('button', { name: 'Run All' }).click();

    // Clarification dialog should appear
    await expect(page.getByRole('heading', { name: 'Clarification Needed' })).toBeVisible({ timeout: 10000 });

    // Select "Account Id" option (click the button containing the label)
    await page.getByRole('button', { name: /Account Id/ }).click();

    // Dialog should close and pipeline should complete without looping
    await expect(page.getByRole('heading', { name: 'Clarification Needed' })).not.toBeVisible({ timeout: 5000 });

    // Pipeline should complete - feedback bar should appear
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible({ timeout: 10000 });

    // Clarify endpoint was called exactly once
    expect(clarifyCallCount).toBe(1);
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
