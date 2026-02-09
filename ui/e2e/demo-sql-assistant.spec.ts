import { test, expect } from '@playwright/test';

const MOCK_ANALYSIS = {
  tables: [
    {
      entity_id: 'table_dim_customers',
      name: 'dim_customers',
      confidence: 0.94,
      reasons: ['matches customer_name column reference', 'frequently joined with fct_orders'],
      relevant_columns: [
        { name: 'customer_id', data_type: 'INT64' },
        { name: 'customer_name', data_type: 'STRING' },
        { name: 'email', data_type: 'STRING', description: 'Customer email' },
      ],
      match_type: 'column_reference',
    },
    {
      entity_id: 'table_dim_products',
      name: 'dim_products',
      confidence: 0.72,
      reasons: ['frequently co-queried with fct_orders'],
      relevant_columns: [
        { name: 'product_id', data_type: 'INT64' },
        { name: 'product_name', data_type: 'STRING' },
      ],
      match_type: 'usage_pattern',
    },
  ],
  joins: [
    {
      left_table: 'fct_orders',
      right_table: 'dim_customers',
      join_condition: 'fct_orders.customer_id = dim_customers.customer_id',
      confidence: 0.96,
      source: 'foreign_key',
      sql_snippet: 'JOIN dim_customers ON fct_orders.customer_id = dim_customers.customer_id',
    },
  ],
  security: [
    {
      column: 'email',
      table: 'dim_customers',
      tag: 'PII_EMAIL',
      severity: 'high',
      description: 'Email addresses are personally identifiable information',
      remediation: 'Use HASH() or mask the column',
      auto_fix_sql: 'SHA256(email)',
    },
  ],
  performance: [
    {
      type: 'Full Table Scan',
      severity: 'medium',
      description: 'No partition filter on fct_orders',
      suggestion: 'Add WHERE order_date filter to use partitioning',
      estimated_cost: 0.05,
    },
  ],
  disambiguation: [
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

    // Analyze button
    await expect(page.getByRole('button', { name: 'Analyze' })).toBeVisible();

    // Component checkboxes
    await expect(page.getByText('Components:')).toBeVisible();
    await expect(page.getByLabel('Tables')).toBeChecked();
    await expect(page.getByLabel('Joins')).toBeChecked();
    await expect(page.getByLabel('Security')).toBeChecked();
  });

  test('clicking example SQL populates editor', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    // Click first example
    const exampleChips = page.locator('button').filter({ hasText: 'SELECT' });
    await exampleChips.first().click();

    const editor = page.getByPlaceholder('Write your SQL query here...');
    await expect(editor).not.toHaveValue('');
  });

  test('analyze button triggers analysis and shows table suggestions', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    // Type SQL
    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT c.customer_name, SUM(o.revenue) FROM fct_orders o'
    );

    // Click Analyze
    await page.getByRole('button', { name: 'Analyze' }).click();

    // Table suggestions should appear
    await expect(page.getByText('dim_customers')).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('(0.94)')).toBeVisible();
    await expect(page.getByText('matches customer_name column reference')).toBeVisible();
  });

  test('tab switching shows different analysis panels', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill('SELECT * FROM fct_orders');
    await page.getByRole('button', { name: 'Analyze' }).click();

    // Wait for results
    await expect(page.getByText('dim_customers')).toBeVisible({ timeout: 10000 });

    // Switch to Joins tab
    await page.getByRole('button', { name: 'Joins' }).first().click();
    await expect(page.getByText('fct_orders → dim_customers')).toBeVisible();
    await expect(page.getByText('FK')).toBeVisible();

    // Switch to Security tab
    await page.getByRole('button', { name: 'Security' }).first().click();
    await expect(page.getByText('dim_customers.email')).toBeVisible();
    await expect(page.getByText('PII_EMAIL')).toBeVisible();
    await expect(page.getByText('HIGH')).toBeVisible();

    // Switch to Performance tab
    await page.getByRole('button', { name: 'Performance' }).first().click();
    await expect(page.getByText('Full Table Scan')).toBeVisible();

    // Switch to Terms tab
    await page.getByRole('button', { name: 'Terms' }).first().click();
    await expect(page.getByText('"revenue" could mean:')).toBeVisible();
    await expect(page.getByText('Gross Revenue')).toBeVisible();
    await expect(page.getByText('Role default')).toBeVisible();
  });

  test('[+ Add] table suggestion inserts into editor and emits event', async ({ page }) => {
    const reasoningRequests: unknown[] = [];
    await page.route('**/api/v1/reasoning/events', route => {
      reasoningRequests.push(route.request().postDataJSON());
      return route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' });
    });

    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT c.customer_name\nFROM fct_orders o'
    );
    await page.getByRole('button', { name: 'Analyze' }).click();

    // Wait for results
    await expect(page.getByText('dim_customers')).toBeVisible({ timeout: 10000 });

    // Click Add button for dim_customers
    const addButtons = page.getByRole('button', { name: 'Add' });
    await addButtons.first().click();

    // Editor should now contain dim_customers
    const editor = page.getByPlaceholder('Write your SQL query here...');
    await expect(editor).toContainText('dim_customers');

    // Reasoning event should have been emitted
    expect(reasoningRequests.length).toBeGreaterThan(0);
  });

  test('Apply security fix modifies SQL', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill(
      'SELECT email FROM dim_customers'
    );
    await page.getByRole('button', { name: 'Analyze' }).click();

    // Switch to Security tab
    await page.getByRole('button', { name: 'Security' }).first().click();
    await expect(page.getByText('dim_customers.email')).toBeVisible({ timeout: 10000 });

    // Click Apply fix
    await page.getByRole('button', { name: 'Apply' }).click();

    // SQL should be modified with the fix
    const editor = page.getByPlaceholder('Write your SQL query here...');
    await expect(editor).toContainText('SHA256(email)');
  });

  test('feedback bar appears after analysis', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    await page.getByPlaceholder('Write your SQL query here...').fill('SELECT * FROM fct_orders');
    await page.getByRole('button', { name: 'Analyze' }).click();

    // Wait for results
    await expect(page.getByText('dim_customers')).toBeVisible({ timeout: 10000 });

    // Feedback bar should be visible
    await expect(page.getByRole('button', { name: /Accept/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /Reject/ })).toBeVisible();
  });

  test('component checkboxes can be toggled', async ({ page }) => {
    await page.goto('/demo/sql-assistant');

    // Uncheck Security
    await page.getByLabel('Security').uncheck();
    await expect(page.getByLabel('Security')).not.toBeChecked();

    // Re-check Security
    await page.getByLabel('Security').check();
    await expect(page.getByLabel('Security')).toBeChecked();
  });
});
