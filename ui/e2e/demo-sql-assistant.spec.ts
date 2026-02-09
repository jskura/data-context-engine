import { test, expect } from '@playwright/test';

// Mock backend response format (pre-mapping — mapResponse in sqlAssistant.ts transforms it)
const MOCK_ANALYSIS = {
  request_id: 'req-analysis-1',
  processing_time_ms: 50,
  table_suggestions: [
    {
      table_id: 'table_dim_customers',
      table_name: 'dim_customers',
      fully_qualified_name: 'project.dataset.dim_customers',
      confidence: 94, // 0-100 scale; mapped to 0.94 by frontend
      reasons: ['matches customer_name column reference', 'frequently joined with fct_orders'],
      columns: [
        { name: 'customer_id', data_type: 'INT64' },
        { name: 'customer_name', data_type: 'STRING' },
        { name: 'email', data_type: 'STRING', description: 'Customer email' },
      ],
    },
    {
      table_id: 'table_dim_products',
      table_name: 'dim_products',
      fully_qualified_name: 'project.dataset.dim_products',
      confidence: 72,
      reasons: ['frequently co-queried with fct_orders'],
      columns: [
        { name: 'product_id', data_type: 'INT64' },
        { name: 'product_name', data_type: 'STRING' },
      ],
    },
  ],
  join_suggestions: [
    {
      from_table: 'fct_orders',
      to_table: 'dim_customers',
      join_condition: 'fct_orders.customer_id = dim_customers.customer_id',
      confidence: 96,
      source: 'foreign_key',
      snippet: 'JOIN dim_customers ON fct_orders.customer_id = dim_customers.customer_id',
    },
  ],
  security_warnings: [
    {
      type: 'PII_EMAIL',
      severity: 'high',
      table: 'dim_customers',
      column: 'email',
      message: 'Email addresses are personally identifiable information',
      suggestion: 'Use HASH() or mask the column',
      auto_fix_sql: 'SHA256(email)',
    },
  ],
  performance_warnings: [
    {
      type: 'Full Table Scan',
      severity: 'medium',
      message: 'No partition filter on fct_orders',
      suggestion: 'Add WHERE order_date filter to use partitioning',
      estimated_cost: 0.05,
    },
  ],
  disambiguations: [
    {
      term: 'revenue',
      interpretations: [
        { label: 'Gross Revenue', description: 'Total before deductions', entity_id: 'e_gross', confidence: 0.85, is_role_default: true },
        { label: 'Net Revenue', description: 'After refunds', entity_id: 'e_net', confidence: 0.72, is_role_default: false },
      ],
    },
  ],
};

function setupMockRoutes(page: import('@playwright/test').Page) {
  page.route('**/api/v1/sql-assistant/analyze', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_ANALYSIS) })
  );
  page.route('**/api/v1/reasoning/events', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' })
  );
  page.route('**/api/v1/feedback/**', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' })
  );
}

test.describe('SQL Assistant Demo Page', () => {
  test.beforeEach(async ({ page }) => {
    setupMockRoutes(page);
  });

  test('page loads with title, editor, and example chips', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await expect(page.getByRole('heading', { name: 'SQL Assistant' })).toBeVisible();

    // Editor area (textarea)
    await expect(page.getByPlaceholder('Write your SQL query here...')).toBeVisible();

    // Example chips (first line of each example SQL)
    await expect(page.getByText('SELECT...').first()).toBeVisible();
  });

  test('clicking example SQL populates editor', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    // Click first example chip
    const exampleChips = page.locator('button').filter({ hasText: 'SELECT' });
    await exampleChips.first().click();

    const editor = page.getByPlaceholder('Write your SQL query here...');
    await expect(editor).not.toHaveValue('');
  });

  test('reactive analysis shows table suggestions when SQL is typed', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    // Type SQL — reactive analysis fires after debounce (300ms fast, 800ms full)
    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT c.customer_name, SUM(o.revenue) FROM fct_orders o'
    );

    // Table suggestions should appear (via RecommendationStack)
    await expect(page.getByText('dim_customers').first()).toBeVisible({ timeout: 5000 });
    // Confidence is displayed as 0.94 (mapped from 94/100)
    await expect(page.getByText('0.94')).toBeVisible();
  });

  test('recommendation stack shows all analysis sections', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT email, revenue FROM fct_orders o'
    );

    // Wait for full reactive analysis (800ms debounce)
    // Security section should appear (shown first in priority order)
    await expect(page.getByText('Security Warnings')).toBeVisible({ timeout: 5000 });

    // Table Suggestions section
    await expect(page.getByText('Table Suggestions')).toBeVisible();

    // Join Paths section
    await expect(page.getByText('Join Paths')).toBeVisible();

    // Performance section
    await expect(page.getByText('Performance')).toBeVisible();

    // Disambiguation section
    await expect(page.getByText('Disambiguation')).toBeVisible();
  });

  test('security card shows warning details', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT email FROM dim_customers'
    );

    // Wait for security warnings
    await expect(page.getByText('dim_customers.email')).toBeVisible({ timeout: 5000 });
    await expect(page.getByText('PII_EMAIL')).toBeVisible();
    await expect(page.getByText('high')).toBeVisible();
  });

  test('apply security fix modifies SQL', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT email FROM dim_customers'
    );

    // Wait for security card
    await expect(page.getByText('dim_customers.email')).toBeVisible({ timeout: 5000 });

    // Click Fix button on the security card
    await page.getByRole('button', { name: 'Fix' }).click();

    // SQL should be modified with the fix
    const editor = page.getByPlaceholder('Write your SQL query here...');
    await expect(editor).toHaveValue(/SHA256\(email\)/);
  });

  test('add table suggestion inserts into editor and emits event', async ({ page }) => {
    const reasoningRequests: unknown[] = [];
    await page.route('**/api/v1/reasoning/events', route => {
      reasoningRequests.push(route.request().postDataJSON());
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' });
    });

    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT c.customer_name\nFROM fct_orders o'
    );

    // Wait for table suggestions
    await expect(page.getByText('dim_customers').first()).toBeVisible({ timeout: 5000 });

    // Click Add button for dim_customers
    const addButtons = page.getByRole('button', { name: 'Add' });
    await addButtons.first().click();

    // Editor should now contain dim_customers
    const editor = page.getByPlaceholder('Write your SQL query here...');
    await expect(editor).toHaveValue(/dim_customers/);

    // Reasoning event should have been emitted
    await page.waitForTimeout(500);
    expect(reasoningRequests.length).toBeGreaterThan(0);
  });

  test('feedback bar appears after analysis', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT * FROM fct_orders'
    );

    // Wait for analysis results
    await expect(page.getByText('dim_customers').first()).toBeVisible({ timeout: 5000 });

    // Feedback bar should be visible
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /Reject/ })).toBeVisible();
  });

  test('performance card shows warning info', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT * FROM fct_orders'
    );

    // Wait for performance section
    await expect(page.getByText('Full Table Scan')).toBeVisible({ timeout: 5000 });
    await expect(page.getByText('medium')).toBeVisible();
  });
});
