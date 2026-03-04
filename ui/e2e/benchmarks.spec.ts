import { test, expect } from '@playwright/test';

// ---------------------------------------------------------------------------
// Mock data matching BACKEND Pydantic models (eval_models.py).
// The frontend eval.ts transforms these into frontend TypeScript types.
// ---------------------------------------------------------------------------

function makeRunSummary(overrides: Record<string, unknown> = {}) {
  return {
    run_id: 'run_20260211_083000',
    eval_type: 'nl2sql',
    timestamp: '2026-02-11T08:30:00Z',
    git_commit: 'abc1234def5678',
    git_branch: 'main',
    total_runs: 48,
    questions: 8,
    roles: 6,
    success_rate: 0.75,
    clarification_rate: 0.125,
    error_rate: 0.125,
    validation_pass_rate: 0.70,
    table_match_rate: 0.80,
    avg_confidence: 0.82,
    avg_latency_ms: 1250,
    deltas: { success_rate: 0.05, avg_confidence: 0.02, avg_latency_ms: -100 },
    ...overrides,
  };
}

// Backend shape: { types: [{ eval_type, run_count, latest_run_id, latest_timestamp, latest_success_rate }] }
const MOCK_EVAL_TYPES_RESPONSE = {
  types: [
    {
      eval_type: 'nl2sql',
      run_count: 12,
      latest_run_id: 'run_20260211_083000',
      latest_timestamp: '2026-02-11T08:30:00Z',
      latest_success_rate: 0.85,
    },
    {
      eval_type: 'graph_traversal',
      run_count: 5,
      latest_run_id: 'run_20260210_140000',
      latest_timestamp: '2026-02-10T14:00:00Z',
      latest_success_rate: 0.65,
    },
    {
      eval_type: 'context_assembly',
      run_count: 3,
      latest_run_id: 'run_20260209_120000',
      latest_timestamp: '2026-02-09T12:00:00Z',
      latest_success_rate: 0.40,
    },
  ],
};

const MOCK_RUN_A = makeRunSummary({
  run_id: 'run_20260210_120000',
  timestamp: '2026-02-10T12:00:00Z',
  git_commit: 'aaa1111bbb2222',
  success_rate: 0.65,
  avg_confidence: 0.78,
  avg_latency_ms: 1400,
  validation_pass_rate: 0.60,
  table_match_rate: 0.70,
  deltas: null,
});

const MOCK_RUN_B = makeRunSummary();

const MOCK_PAGINATED_RUNS = {
  runs: [MOCK_RUN_B, MOCK_RUN_A],
  total: 2,
  offset: 0,
  limit: 20,
  has_more: false,
};

function makeResultItem(overrides: Record<string, unknown> = {}) {
  return {
    question_id: 'Q1.1',
    question_text: 'What was our revenue last quarter?',
    category: 'revenue_disambiguation',
    role: 'FINANCE',
    pipeline_status: 'SUCCESS',
    confidence: 0.85,
    total_time_ms: 1200,
    concepts_extracted: ['revenue', 'last quarter'],
    ambiguities_detected: [],
    clarification_question: null,
    tables_selected: ['fct_revenue'],
    join_paths_found: 1,
    validation_pass: true,
    validation_errors: [],
    table_match: true,
    disambiguation_correct: null,
    error_message: null,
    ...overrides,
  };
}

const MOCK_RESULT_ITEMS = [
  makeResultItem({ role: 'FINANCE', pipeline_status: 'SUCCESS', confidence: 0.85 }),
  makeResultItem({ role: 'SALES', pipeline_status: 'SUCCESS', confidence: 0.80 }),
  makeResultItem({ role: 'MARKETING', pipeline_status: 'CLARIFICATION_NEEDED', confidence: null }),
  makeResultItem({ role: 'ENGINEERING', pipeline_status: 'SUCCESS', confidence: 0.78 }),
  makeResultItem({ role: 'DATA', pipeline_status: 'SUCCESS', confidence: 0.92 }),
  makeResultItem({ role: 'EXECUTIVE', pipeline_status: 'ERROR', confidence: null, error_message: 'timeout' }),
  makeResultItem({
    question_id: 'Q2.1',
    question_text: "What's our churn rate?",
    category: 'churn_retention',
    role: 'FINANCE',
    pipeline_status: 'SUCCESS',
    confidence: 0.90,
    tables_selected: ['fct_subscriptions'],
  }),
  makeResultItem({
    question_id: 'Q2.1',
    question_text: "What's our churn rate?",
    category: 'churn_retention',
    role: 'SALES',
    pipeline_status: 'SUCCESS',
    confidence: 0.88,
    tables_selected: ['fct_subscriptions'],
  }),
];

// Backend shape: { run_id, results, total, filters_applied }
const MOCK_RESULTS_RESPONSE = {
  run_id: 'run_20260211_083000',
  results: MOCK_RESULT_ITEMS,
  total: MOCK_RESULT_ITEMS.length,
  filters_applied: {},
};

const MOCK_RUN_DETAIL = {
  ...MOCK_RUN_B,
  by_category: {
    revenue_disambiguation: {
      total: 6,
      success_rate: 0.667,
      clarification_rate: 0.167,
      error_rate: 0.167,
      avg_confidence: 0.84,
    },
    churn_retention: {
      total: 2,
      success_rate: 1.0,
      clarification_rate: 0.0,
      error_rate: 0.0,
      avg_confidence: 0.89,
    },
  },
  by_role: {
    FINANCE: { total: 2, success_rate: 1.0, avg_confidence: 0.875 },
    SALES: { total: 2, success_rate: 1.0, avg_confidence: 0.84 },
    MARKETING: { total: 1, success_rate: 0.0, avg_confidence: 0 },
    ENGINEERING: { total: 1, success_rate: 1.0, avg_confidence: 0.78 },
    DATA: { total: 1, success_rate: 1.0, avg_confidence: 0.92 },
    EXECUTIVE: { total: 1, success_rate: 0.0, avg_confidence: 0 },
  },
  results: MOCK_RESULT_ITEMS,
};

// Backend shape: { eval_type, days, data_points: [...] }
const MOCK_TRENDS_RESPONSE = {
  eval_type: 'all',
  days: 30,
  data_points: [
    {
      timestamp: '2026-02-09T00:00:00Z',
      run_id: 'run_001',
      git_commit: '111aaa',
      eval_type: 'nl2sql',
      success_rate: 0.60,
      avg_confidence: 0.75,
      avg_latency_ms: 1500,
      validation_pass_rate: 0.55,
      table_match_rate: 0.65,
    },
    {
      timestamp: '2026-02-10T00:00:00Z',
      run_id: 'run_002',
      git_commit: 'aaa111',
      eval_type: 'nl2sql',
      success_rate: 0.65,
      avg_confidence: 0.78,
      avg_latency_ms: 1400,
      validation_pass_rate: 0.60,
      table_match_rate: 0.70,
    },
    {
      timestamp: '2026-02-11T00:00:00Z',
      run_id: 'run_003',
      git_commit: 'abc1234',
      eval_type: 'nl2sql',
      success_rate: 0.75,
      avg_confidence: 0.82,
      avg_latency_ms: 1250,
      validation_pass_rate: 0.70,
      table_match_rate: 0.80,
    },
  ],
};

// Backend shape: { baselines: [{ eval_type, baseline_run_id, baseline_timestamp, ... }] }
const MOCK_BASELINES_RESPONSE = {
  baselines: [
    {
      eval_type: 'nl2sql',
      baseline_run_id: 'run_baseline_1',
      baseline_timestamp: '2026-02-08T00:00:00Z',
      success_rate: 0.70,
      avg_confidence: 0.80,
      avg_latency_ms: 1300,
      validation_pass_rate: 0.65,
      table_match_rate: 0.75,
    },
  ],
};

// Backend shape: { run_a, run_b, metric_deltas: [...], category_deltas: [...], role_deltas: [...], status_changes: [...] }
const MOCK_COMPARE_RESPONSE = {
  run_a: MOCK_RUN_A,
  run_b: MOCK_RUN_B,
  metric_deltas: [
    { metric: 'success_rate', run_a_value: 0.65, run_b_value: 0.75, delta: 0.10, delta_pct: 15.38 },
    { metric: 'avg_confidence', run_a_value: 0.78, run_b_value: 0.82, delta: 0.04, delta_pct: 5.13 },
    { metric: 'avg_latency_ms', run_a_value: 1400, run_b_value: 1250, delta: -150, delta_pct: -10.71 },
    { metric: 'validation_pass_rate', run_a_value: 0.60, run_b_value: 0.70, delta: 0.10, delta_pct: 16.67 },
    { metric: 'table_match_rate', run_a_value: 0.70, run_b_value: 0.80, delta: 0.10, delta_pct: 14.29 },
  ],
  category_deltas: [
    { category: 'revenue_disambiguation', run_a_success_rate: 0.50, run_b_success_rate: 0.667, delta: 0.167 },
    { category: 'churn_retention', run_a_success_rate: 0.80, run_b_success_rate: 1.0, delta: 0.20 },
  ],
  role_deltas: [
    { role: 'FINANCE', run_a_success_rate: 0.80, run_b_success_rate: 1.0, delta: 0.20 },
    { role: 'SALES', run_a_success_rate: 0.60, run_b_success_rate: 1.0, delta: 0.40 },
  ],
  status_changes: [
    {
      question_id: 'Q1.1',
      question_text: 'What was our revenue last quarter?',
      category: 'revenue_disambiguation',
      role: 'SALES',
      status_a: 'ERROR',
      status_b: 'SUCCESS',
      confidence_a: null,
      confidence_b: 0.80,
    },
  ],
};

// ---------------------------------------------------------------------------
// Route setup: intercept all /api/v1/eval/* calls with mock data
// ---------------------------------------------------------------------------

function setupMockRoutes(page: import('@playwright/test').Page) {
  page.route('**/api/v1/eval/types', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_EVAL_TYPES_RESPONSE) })
  );

  // Match runs endpoint with or without query params
  page.route(/\/api\/v1\/eval\/runs(\?.*)?$/, route => {
    const url = new URL(route.request().url());
    const limit = parseInt(url.searchParams.get('limit') ?? '20');
    if (limit === 1) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ runs: [MOCK_RUN_B], total: 2, offset: 0, limit: 1, has_more: true }),
      });
    }
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(MOCK_PAGINATED_RUNS),
    });
  });

  // Run results endpoint (must be registered before run detail)
  page.route(/\/api\/v1\/eval\/runs\/[^/]+\/results/, route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_RESULTS_RESPONSE) })
  );

  // Single run detail endpoint
  page.route(/\/api\/v1\/eval\/runs\/[^/?]+$/, route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_RUN_DETAIL) })
  );

  page.route('**/api/v1/eval/trends*', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_TRENDS_RESPONSE) })
  );

  page.route('**/api/v1/eval/baselines*', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_BASELINES_RESPONSE) })
  );

  page.route('**/api/v1/eval/compare*', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_COMPARE_RESPONSE) })
  );
}

// Helper: the main content area (excludes sidebar nav)
function mainContent(page: import('@playwright/test').Page) {
  return page.locator('main, [class*="max-w-7xl"]').first();
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

test.describe('Benchmarks Page', () => {
  test.beforeEach(async ({ page }) => {
    setupMockRoutes(page);
  });

  // ===== Navigation & Layout =====

  test('page loads with title, eval type selector, and 4 tabs', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);

    // Title
    await expect(page.getByRole('heading', { name: 'Benchmarks' })).toBeVisible();

    // Eval type buttons (use exact: true to avoid matching sidebar nav items)
    await expect(content.getByRole('button', { name: 'All Types' })).toBeVisible();
    await expect(content.getByRole('button', { name: 'NL2SQL', exact: true })).toBeVisible();
    await expect(content.getByRole('button', { name: 'Graph Traversal', exact: true })).toBeVisible();
    await expect(content.getByRole('button', { name: 'Context Assembly', exact: true })).toBeVisible();

    // 4 tabs
    await expect(content.getByRole('button', { name: 'Dashboard' })).toBeVisible();
    await expect(content.getByRole('button', { name: 'Runs' })).toBeVisible();
    await expect(content.getByRole('button', { name: 'Questions' })).toBeVisible();
    await expect(content.getByRole('button', { name: 'Compare' })).toBeVisible();
  });

  test('sidebar navigation includes Context group', async ({ page }) => {
    await page.goto('/benchmarks', { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('h1');

    const nav = page.locator('nav');
    await nav.hover();
    await page.waitForTimeout(400);

    await expect(page.getByText('Context').first()).toBeVisible({ timeout: 5000 });
  });

  // ===== Dashboard Tab =====

  test('dashboard tab shows KPI cards with data from latest run', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);

    // Wait for loading to finish - KPI card labels
    await expect(content.locator('text=Success Rate').first()).toBeVisible({ timeout: 10000 });

    // KPI values from latestRunDetail (success_rate=0.75, avg_confidence=0.82, avg_latency=1250)
    await expect(content.getByText('75.0%').first()).toBeVisible();
    await expect(content.getByText('0.82').first()).toBeVisible();
    await expect(content.getByText('1250ms')).toBeVisible();
  });

  test('dashboard tab shows category breakdown and role data', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);

    // Wait for data to load
    await expect(content.locator('text=Success Rate').first()).toBeVisible({ timeout: 10000 });

    // Category breakdown uses Recharts bar chart -- category names rendered in bars
    // Role heatmap shows role names
    await expect(content.getByText('FINANCE').first()).toBeVisible();
  });

  test('dashboard shows empty state when no runs exist', async ({ page }) => {
    await page.route(/\/api\/v1\/eval\/runs(\?.*)?$/, route =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ runs: [], total: 0, offset: 0, limit: 20, has_more: false }),
      })
    );

    await page.goto('/benchmarks');

    await expect(page.getByText('No eval runs found')).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('eval_loop.py run')).toBeVisible();
  });

  // ===== Eval Type Selector =====

  test('clicking eval type button re-fetches data', async ({ page }) => {
    const requests: string[] = [];
    page.on('request', req => {
      if (req.url().includes('/eval/')) requests.push(req.url());
    });

    await page.goto('/benchmarks');
    const content = mainContent(page);
    await expect(content.locator('text=Success Rate').first()).toBeVisible({ timeout: 10000 });

    // Click NL2SQL filter
    await content.getByRole('button', { name: 'NL2SQL', exact: true }).click();

    // Wait a moment for re-fetch
    await page.waitForTimeout(500);

    // Should have made requests with type=nl2sql
    const typeFilteredRequests = requests.filter(u => u.includes('type=nl2sql'));
    expect(typeFilteredRequests.length).toBeGreaterThan(0);
  });

  // ===== Runs Tab =====

  test('runs tab displays a table of evaluation runs', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);

    // Switch to Runs tab
    await content.getByRole('button', { name: 'Runs' }).click();

    // Wait for runs table to render -- commit hash sliced to 7 chars
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    // Should show eval type badge and success rate
    await expect(content.getByText('nl2sql').first()).toBeVisible();
  });

  test('runs tab shows pagination', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();

    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    // Pagination shows total count
    await expect(content.getByText(/of 2/)).toBeVisible();
  });

  // ===== Questions Tab =====

  test('questions tab shows questions grouped by ID', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);

    // Go to Runs first to load run data, then Questions
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Questions' }).click();

    // Wait for questions table
    await expect(content.getByText('Q1.1').first()).toBeVisible({ timeout: 10000 });
    await expect(content.getByText('Q2.1').first()).toBeVisible();

    // Question text
    await expect(content.getByText('What was our revenue last quarter?').first()).toBeVisible();
    await expect(content.getByText("What's our churn rate?").first()).toBeVisible();
  });

  test('questions tab shows category badges (underscores as spaces)', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Questions' }).click();
    await expect(content.getByText('Q1.1').first()).toBeVisible({ timeout: 10000 });

    // Categories shown as badges in table rows (not in hidden select options)
    const table = content.locator('table');
    await expect(table.getByText('revenue disambiguation').first()).toBeVisible();
    await expect(table.getByText('churn retention').first()).toBeVisible();
  });

  test('questions tab search filters questions', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Questions' }).click();
    await expect(content.getByText('Q1.1').first()).toBeVisible({ timeout: 10000 });

    // Search for "churn"
    await page.getByPlaceholder('Search questions...').fill('churn');

    // Q2.1 visible, Q1.1 filtered out
    await expect(content.getByText('Q2.1').first()).toBeVisible();
    await expect(content.locator('td').filter({ hasText: 'Q1.1' })).not.toBeVisible();
  });

  test('questions tab row expands to show role result grid', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Questions' }).click();
    await expect(content.getByText('Q1.1').first()).toBeVisible({ timeout: 10000 });

    // Click the Q1.1 row to expand it
    const row = content.locator('tr').filter({ hasText: 'Q1.1' }).first();
    await row.click();

    // Role grid should appear
    await expect(content.getByText('Results by Role')).toBeVisible({ timeout: 5000 });
  });

  test('questions tab shows pass/total count per question', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Questions' }).click();
    await expect(content.getByText('Q1.1').first()).toBeVisible({ timeout: 10000 });

    // Q1.1 has 6 role results total
    const q1Row = content.locator('tr').filter({ hasText: 'Q1.1' }).first();
    await expect(q1Row.getByText('/ 6')).toBeVisible();
  });

  test('clicking question text opens question detail and close returns to table', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Questions' }).click();
    await expect(content.getByText('Q1.1').first()).toBeVisible({ timeout: 10000 });

    // Click the question text (it's a button inside the table)
    const questionBtn = content.locator('button').filter({ hasText: 'What was our revenue last quarter?' }).first();
    await questionBtn.click();

    // Should show question detail view (QuestionDetail component)
    // The close button has aria-label="Close detail"
    await expect(page.getByRole('button', { name: 'Close detail' })).toBeVisible({ timeout: 5000 });

    // Click close
    await page.getByRole('button', { name: 'Close detail' }).click();

    // Should return to questions table
    await expect(content.getByText('Q2.1').first()).toBeVisible({ timeout: 5000 });
  });

  // ===== Compare Tab =====

  test('compare tab shows run selectors with labels', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Compare' }).click();

    await expect(content.getByText('Run A (baseline)')).toBeVisible({ timeout: 5000 });
    await expect(content.getByText('Run B (current)')).toBeVisible();
  });

  test('compare tab shows summary metrics after auto-compare', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Compare' }).click();

    // Wait for auto-compare to complete (auto-selects last 2 runs)
    await expect(content.getByText('Summary Metrics')).toBeVisible({ timeout: 10000 });

    // Metric card labels
    await expect(content.getByText('Avg Confidence')).toBeVisible();
    await expect(content.getByText('Avg Latency')).toBeVisible();
    await expect(content.getByText('Validation Pass Rate')).toBeVisible();
    await expect(content.getByText('Table Match Rate')).toBeVisible();
  });

  test('compare tab shows category and role diff tables', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Compare' }).click();
    await expect(content.getByText('Summary Metrics')).toBeVisible({ timeout: 10000 });

    // Category diff section with heading
    const categorySection = content.locator('h3').filter({ hasText: 'By Category' });
    await expect(categorySection).toBeVisible();

    // Role diff section with heading
    const roleSection = content.locator('h3').filter({ hasText: 'By Role' });
    await expect(roleSection).toBeVisible();

    // Category names in diff table (underscores replaced)
    await expect(content.getByText('revenue disambiguation').first()).toBeVisible();
    await expect(content.getByText('churn retention').first()).toBeVisible();
  });

  test('compare tab shows changed questions list', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Compare' }).click();
    await expect(content.getByText('Summary Metrics')).toBeVisible({ timeout: 10000 });

    await expect(content.getByText('Questions That Changed Status')).toBeVisible();
    // Changed question shows status transition
    await expect(content.getByText('ERROR').first()).toBeVisible();
    await expect(content.getByText('SUCCESS').first()).toBeVisible();
  });

  test('compare tab shows git info with diff link', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Compare' }).click();
    await expect(content.getByText('Summary Metrics')).toBeVisible({ timeout: 10000 });

    // Git info uses specific format "Run A: <hash> (branch)"
    await expect(content.getByText(/Run A:.*aaa1111/)).toBeVisible();
    await expect(content.getByText(/Run B:.*abc1234/)).toBeVisible();

    // View diff link (commits differ)
    await expect(content.getByText('View diff')).toBeVisible();
  });

  test('compare tab shows minimum-runs message when fewer than 2 runs', async ({ page }) => {
    await page.route(/\/api\/v1\/eval\/runs(\?.*)?$/, route =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ runs: [MOCK_RUN_B], total: 1, offset: 0, limit: 20, has_more: false }),
      })
    );

    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Compare' }).click();

    await expect(content.getByText('At least 2 evaluation runs are required')).toBeVisible({ timeout: 10000 });
  });

  // ===== Tab Switching =====

  test('tabs switch content correctly between all 4 tabs', async ({ page }) => {
    await page.goto('/benchmarks');

    const content = mainContent(page);

    // Dashboard loads first - wait for KPI card label
    await expect(content.locator('div').filter({ hasText: /^Success Rate$/ }).first()).toBeVisible({ timeout: 10000 });

    // Switch to Runs
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    // Switch to Questions
    await content.getByRole('button', { name: 'Questions' }).click();
    await expect(content.getByText('Q1.1').first()).toBeVisible({ timeout: 10000 });

    // Switch to Compare
    await content.getByRole('button', { name: 'Compare' }).click();
    await expect(content.getByText('Run A (baseline)')).toBeVisible({ timeout: 5000 });

    // Switch back to Dashboard
    await content.getByRole('button', { name: 'Dashboard' }).click();
    await expect(content.locator('div').filter({ hasText: /^Success Rate$/ }).first()).toBeVisible({ timeout: 5000 });
  });

  // ===== Error Handling =====

  test('handles API errors gracefully on dashboard', async ({ page }) => {
    await page.route('**/api/v1/eval/trends*', route =>
      route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Internal Server Error' }) })
    );

    await page.goto('/benchmarks');

    // Should still render without crashing
    await expect(page.getByRole('heading', { name: 'Benchmarks' })).toBeVisible({ timeout: 10000 });
  });

  test('questions tab shows empty state when no results', async ({ page }) => {
    await page.route(/\/api\/v1\/eval\/runs\/[^/]+\/results/, route =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ run_id: 'run_001', results: [], total: 0, filters_applied: {} }),
      })
    );

    await page.goto('/benchmarks');

    const content = mainContent(page);
    await content.getByRole('button', { name: 'Runs' }).click();
    await expect(content.getByText('abc1234').first()).toBeVisible({ timeout: 10000 });

    await content.getByRole('button', { name: 'Questions' }).click();

    await expect(content.getByText('No results found')).toBeVisible({ timeout: 10000 });
  });
});
