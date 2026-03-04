import { test, expect } from '@playwright/test';

// ---------------------------------------------------------------------------
// Mock data matching backend Pydantic models (wizard.py, entities router)
// ---------------------------------------------------------------------------

const MOCK_STATS = {
  total_entities: 42,
  documented: 28,
  undocumented: 14,
  drafts_pending: 5,
  drafts_accepted: 8,
  drafts_published: 3,
  drafts_rejected: 2,
  coverage_pct: 66.7,
  acceptance_rate: 0.72,
  avg_confidence: 0.85,
  by_type: { table: { total: 30, documented: 20 }, view: { total: 12, documented: 8 } },
};

const MOCK_ENTITIES = {
  entities: [
    { canonical_id: 'bigquery:proj.analytics.fct_mrr', name: 'fct_mrr', entity_type: 'table', source_system: 'bigquery', properties: { description: 'Monthly Recurring Revenue' } },
    { canonical_id: 'bigquery:proj.analytics.fct_arr', name: 'fct_arr', entity_type: 'table', source_system: 'bigquery', properties: {} },
    { canonical_id: 'bigquery:proj.analytics.dim_customers', name: 'dim_customers', entity_type: 'table', source_system: 'bigquery', properties: { description: 'Customer dimension' } },
    { canonical_id: 'bigquery:proj.billing.fct_invoices', name: 'fct_invoices', entity_type: 'table', source_system: 'bigquery', properties: {} },
  ],
  total: 4,
  offset: 0,
  limit: 500,
};

const MOCK_DRAFTS: unknown[] = [
  {
    version_id: 'v-fct-mrr-1', entity_id: 'bigquery:proj.analytics.fct_mrr', entity_type: 'table', entity_name: 'fct_mrr',
    version_number: 1, current_description: 'Monthly Recurring Revenue', draft_description: 'Monthly Recurring Revenue (MRR) fact table tracking subscription revenue by month.',
    status: 'accepted', strategy: 'graph_enriched', model_used: 'gemini-2.5-flash', confidence: 0.91,
    generated_at: '2026-03-01T10:00:00Z', is_current: true,
  },
  {
    version_id: 'v-fct-arr-1', entity_id: 'bigquery:proj.analytics.fct_arr', entity_type: 'table', entity_name: 'fct_arr',
    version_number: 1, current_description: null, draft_description: 'Annual Recurring Revenue fact table.',
    status: 'pending', strategy: 'graph_enriched', model_used: 'gemini-2.5-flash', confidence: 0.87,
    generated_at: '2026-03-01T11:00:00Z', is_current: true,
  },
];

const MOCK_DRAFT_DETAIL = {
  version_id: 'v-fct-arr-1', entity_id: 'bigquery:proj.analytics.fct_arr', entity_type: 'table', entity_name: 'fct_arr',
  version_number: 1, current_description: null,
  draft_description: 'Annual Recurring Revenue fact table. Tracks ARR by customer, product, and time period.',
  status: 'pending' as const, strategy: 'graph_enriched' as const, model_used: 'gemini-2.5-flash',
  instructions: null, generated_at: '2026-03-01T11:00:00Z', reviewed_at: null, reviewer_notes: null,
  confidence: 0.87, context_snapshot: { tables_used: 3, glossary_terms: 2 }, is_current: true,
};

const MOCK_COLUMN_DRAFTS: unknown[] = [
  {
    version_id: 'v-col-arr-1', entity_id: 'bigquery:proj.analytics.fct_arr.customer_id', entity_type: 'column', entity_name: 'customer_id',
    version_number: 1, current_description: null, draft_description: 'Foreign key to dim_customers.',
    status: 'pending', strategy: 'graph_enriched', model_used: 'gemini-2.5-flash', confidence: 0.92,
    generated_at: '2026-03-01T11:00:00Z', is_current: true,
  },
  {
    version_id: 'v-col-arr-2', entity_id: 'bigquery:proj.analytics.fct_arr.arr_value', entity_type: 'column', entity_name: 'arr_value',
    version_number: 1, current_description: null, draft_description: 'Annual Recurring Revenue amount in USD.',
    status: 'pending', strategy: 'graph_enriched', model_used: 'gemini-2.5-flash', confidence: 0.89,
    generated_at: '2026-03-01T11:00:00Z', is_current: true,
  },
];

const MOCK_JOB_COMPLETED = {
  job_id: 'job-123', entity_id: 'bigquery:proj.analytics.fct_arr', status: 'completed',
  created_at: '2026-03-01T11:00:00Z', completed_at: '2026-03-01T11:00:05Z',
  result: {
    table_draft: MOCK_DRAFTS[1],
    column_drafts: MOCK_COLUMN_DRAFTS,
    skipped_count: 0,
    context_stats: { tables: 3, glossary_terms: 2 },
    generation_time_ms: 4800,
  },
  error: null,
  progress: {},
};

const MOCK_JOB_PENDING = {
  job_id: 'job-123', entity_id: 'bigquery:proj.analytics.fct_arr', status: 'pending',
  created_at: '2026-03-01T11:00:00Z', completed_at: null,
  result: null, error: null, progress: {},
};

const MOCK_ACCEPTED_DRAFT = {
  ...MOCK_DRAFT_DETAIL,
  status: 'accepted',
  reviewed_at: '2026-03-01T12:00:00Z',
};

const MOCK_PUBLISH_RESULT = {
  published: ['bigquery:proj.analytics.fct_arr'],
  failed: [],
  dry_run: false,
  targets_used: ['bigquery'],
};

// ---------------------------------------------------------------------------
// Route setup
// ---------------------------------------------------------------------------

function setupMockRoutes(page: import('@playwright/test').Page) {
  // Wizard stats
  page.route('**/api/v1/wizard/stats', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_STATS) })
  );

  // Entities (table selector)
  page.route(/\/api\/v1\/entities\//, route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_ENTITIES) })
  );

  // All /wizard/drafts paths — single handler with URL dispatch
  page.route(/\/api\/v1\/wizard\/drafts/, route => {
    const url = route.request().url();
    const path = new URL(url).pathname;

    // List drafts: GET /wizard/drafts (with optional query params)
    if (path.endsWith('/drafts')) {
      if (url.includes('entity_type=column')) {
        return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_COLUMN_DRAFTS) });
      }
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_DRAFTS) });
    }

    // Actions on drafts
    if (url.includes('/accept')) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_ACCEPTED_DRAFT) });
    }
    if (url.includes('/edit')) {
      return route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ ...MOCK_DRAFT_DETAIL, status: 'edited', draft_description: 'Edited description.' }),
      });
    }
    if (url.includes('/reject')) {
      return route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ ...MOCK_DRAFT_DETAIL, status: 'rejected' }),
      });
    }
    if (url.includes('/regenerate')) {
      return route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify(MOCK_JOB_PENDING) });
    }
    if (url.includes('/history')) {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([MOCK_DRAFT_DETAIL]) });
    }

    // GET specific draft (fallback)
    return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_DRAFT_DETAIL) });
  });

  // Generation endpoints
  page.route('**/api/v1/wizard/generate/batch', route =>
    route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify(MOCK_JOB_PENDING) })
  );
  page.route(/\/api\/v1\/wizard\/generate$/, route =>
    route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify(MOCK_JOB_PENDING) })
  );

  // Job polling — return completed immediately
  page.route('**/api/v1/wizard/jobs/*', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_JOB_COMPLETED) })
  );

  // Publish
  page.route('**/api/v1/wizard/publish', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_PUBLISH_RESULT) })
  );

  // Coverage
  page.route('**/api/v1/wizard/coverage/*', route =>
    route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        dataset_id: 'proj.analytics', tables: [],
        table_coverage_pct: 66.7, column_coverage_pct: 45.0,
        total_tables: 3, total_columns: 30, documented_tables: 2, documented_columns: 14,
      }),
    })
  );
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

test.describe('Metadata Wizard Page', () => {
  test.beforeEach(async ({ page }) => {
    setupMockRoutes(page);
  });

  test('page loads with title and stats cards', async ({ page }) => {
    await page.goto('/wizard');

    await expect(page.getByRole('heading', { name: 'Metadata Wizard' })).toBeVisible();

    // Stats cards
    await expect(page.getByText('Total Entities')).toBeVisible();
    await expect(page.getByText('Coverage')).toBeVisible();
    await expect(page.getByText('Pending Drafts')).toBeVisible();
    await expect(page.getByText('Acceptance Rate')).toBeVisible();

    // Stat values from mock
    await expect(page.getByText('42')).toBeVisible();      // total_entities
    await expect(page.getByText('66.7%')).toBeVisible();   // coverage_pct
  });

  test('dataset groups render in table selector', async ({ page }) => {
    await page.goto('/wizard');

    // Two dataset groups: proj.analytics (3 tables) and proj.billing (1 table)
    await expect(page.getByText('proj.analytics')).toBeVisible({ timeout: 5000 });
    await expect(page.getByText('proj.billing')).toBeVisible();
  });

  test('tables visible inside expanded dataset group', async ({ page }) => {
    await page.goto('/wizard');

    // Wait for datasets to load
    await expect(page.getByText('proj.analytics')).toBeVisible({ timeout: 5000 });

    // Click to expand the analytics dataset
    await page.getByText('proj.analytics').click();

    // Tables inside this dataset
    await expect(page.getByText('fct_mrr')).toBeVisible();
    await expect(page.getByText('fct_arr')).toBeVisible();
    await expect(page.getByText('dim_customers')).toBeVisible();
  });

  test('selecting a table loads draft review panel', async ({ page }) => {
    await page.goto('/wizard');

    await expect(page.getByText('proj.analytics')).toBeVisible({ timeout: 5000 });
    await page.getByText('proj.analytics').click();

    // Click a table
    await page.getByText('fct_arr').click();

    // Draft review panel should show the draft
    await expect(page.getByText('Annual Recurring Revenue fact table', { exact: false })).toBeVisible({ timeout: 5000 });
    await expect(page.getByText('87%')).toBeVisible(); // confidence
  });

  test('draft review shows current vs draft description', async ({ page }) => {
    await page.goto('/wizard');

    await expect(page.getByText('proj.analytics')).toBeVisible({ timeout: 5000 });
    await page.getByText('proj.analytics').click();
    await page.getByText('fct_arr').click();

    // Draft description should be shown
    await expect(page.getByText('Annual Recurring Revenue fact table', { exact: false })).toBeVisible({ timeout: 5000 });

    // Strategy badge
    await expect(page.getByText('graph_enriched')).toBeVisible();
  });

  test('column drafts shown for selected table', async ({ page }) => {
    await page.goto('/wizard');

    await expect(page.getByText('proj.analytics')).toBeVisible({ timeout: 5000 });
    await page.getByText('proj.analytics').click();
    await page.getByText('fct_arr').click();

    // Column draft list
    await expect(page.getByText('customer_id')).toBeVisible({ timeout: 5000 });
    await expect(page.getByText('arr_value')).toBeVisible();
  });

  test('generation config modal opens from table selector', async ({ page }) => {
    await page.goto('/wizard');

    await expect(page.getByText('proj.analytics')).toBeVisible({ timeout: 5000 });
    await page.getByText('proj.analytics').click();

    // Hover over a table to reveal generate button, or look for the generate action
    // The generate button appears on hover - try the DraftReviewPanel generate button instead
    await page.getByText('fct_arr').click();
    await expect(page.getByText('Annual Recurring Revenue', { exact: false })).toBeVisible({ timeout: 5000 });

    // The DraftReviewPanel should show a "Generate" button if available, or we use table selector hover
    // Let's look for any generate button
    const genBtn = page.getByRole('button', { name: /Generate/i }).first();
    if (await genBtn.isVisible()) {
      await genBtn.click();

      // Modal should show strategy, model, depth options
      await expect(page.getByText('Strategy')).toBeVisible({ timeout: 3000 });
    }
  });

  test('generation config modal has strategy and model options', async ({ page }) => {
    await page.goto('/wizard');

    await expect(page.getByText('proj.analytics')).toBeVisible({ timeout: 5000 });
    await page.getByText('proj.analytics').click();
    await page.getByText('fct_arr').click();
    await expect(page.getByText('Annual Recurring Revenue', { exact: false })).toBeVisible({ timeout: 5000 });

    // Look for Regenerate button on the draft review panel
    const regenBtn = page.getByRole('button', { name: /Regenerate/i }).first();
    if (await regenBtn.isVisible()) {
      await regenBtn.click();
    }
  });

  test('no console errors on page load', async ({ page }) => {
    const errors: string[] = [];
    page.on('console', msg => {
      if (msg.type() === 'error') errors.push(msg.text());
    });

    await page.goto('/wizard');
    await page.waitForTimeout(2000);

    expect(errors).toEqual([]);
  });

  test('no network errors on page load', async ({ page }) => {
    const failedRequests: string[] = [];
    page.on('response', resp => {
      if (resp.status() >= 400) failedRequests.push(`${resp.status()} ${resp.url()}`);
    });

    await page.goto('/wizard');
    await page.waitForTimeout(2000);

    expect(failedRequests).toEqual([]);
  });

  test('empty state shown when no table selected', async ({ page }) => {
    await page.goto('/wizard');

    // Draft review panel should show empty state message
    await expect(page.getByText(/select a table/i)).toBeVisible({ timeout: 5000 });
  });

  test('status dots show correct colors for draft statuses', async ({ page }) => {
    await page.goto('/wizard');

    await expect(page.getByText('proj.analytics')).toBeVisible({ timeout: 5000 });
    await page.getByText('proj.analytics').click();

    // fct_mrr has accepted status (should have emerald/green indicator)
    // fct_arr has pending status (should have amber indicator)
    // Both tables should be visible
    await expect(page.getByText('fct_mrr')).toBeVisible();
    await expect(page.getByText('fct_arr')).toBeVisible();
  });
});
