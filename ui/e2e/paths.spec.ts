import { test, expect } from '@playwright/test';

// ---------------------------------------------------------------------------
// Mock data matching BACKEND Pydantic models (pathfinder/models.py)
// ---------------------------------------------------------------------------

const MOCK_SEARCH_RESPONSE = {
  query: 'orders',
  results: [
    {
      entity: {
        canonical_id: 'bigquery:proj.analytics.orders',
        entity_type: 'table',
        name: 'orders',
        source_system: 'BigQuery',
        extracted_at: '2026-01-01T00:00:00Z',
        properties: { dataset_id: 'analytics' },
      },
      score: 0.95,
      matched_fields: ['name'],
    },
    {
      entity: {
        canonical_id: 'bigquery:proj.analytics.customers',
        entity_type: 'table',
        name: 'customers',
        source_system: 'BigQuery',
        extracted_at: '2026-01-01T00:00:00Z',
        properties: { dataset_id: 'analytics' },
      },
      score: 0.85,
      matched_fields: ['name'],
    },
  ],
  total: 2,
  took_ms: 10,
};

const MOCK_PATHS_RESPONSE = {
  source_id: 'bigquery:proj.analytics.orders',
  target_id: 'bigquery:proj.analytics.customers',
  algorithm: 'shortest',
  max_hops: 5,
  paths: [
    {
      path_id: 'path-1',
      nodes: [
        { canonical_id: 'bigquery:proj.analytics.orders', entity_type: 'table', name: 'orders', source_system: 'BigQuery', properties: {} },
        { canonical_id: 'bigquery:proj.analytics.customers', entity_type: 'table', name: 'customers', source_system: 'BigQuery', properties: {} },
      ],
      relationships: [
        { source_id: 'bigquery:proj.analytics.orders', target_id: 'bigquery:proj.analytics.customers', relationship_type: 'FOREIGN_KEY', properties: {} },
      ],
      hop_count: 1,
      scores: { composite: 0.85, hop_score: 1.0, quality_score: 0.8, freshness_score: 0.9, usage_score: 0.7, test_score: 0.6 },
    },
  ],
  total_paths_found: 1,
  truncated: false,
  took_ms: 42,
};

const MOCK_RECOMMEND_RESPONSE = {
  tables: ['bigquery:proj.analytics.orders', 'bigquery:proj.analytics.customers'],
  optimization_goal: 'shortest',
  recommendations: [
    {
      recommendation_id: 'rec-1',
      join_sequence: [
        {
          from_table: 'bigquery:proj.analytics.orders',
          to_table: 'bigquery:proj.analytics.customers',
          via_path: ['orders', 'customers'],
          nodes: [
            { canonical_id: 'bigquery:proj.analytics.orders', entity_type: 'table', name: 'orders', source_system: 'BigQuery', properties: {} },
            { canonical_id: 'bigquery:proj.analytics.customers', entity_type: 'table', name: 'customers', source_system: 'BigQuery', properties: {} },
          ],
          relationships: [
            { source_id: 'bigquery:proj.analytics.orders', target_id: 'bigquery:proj.analytics.customers', relationship_type: 'FOREIGN_KEY', properties: {} },
          ],
          join_type: 'INNER',
          score: 0.9,
        },
      ],
      total_hops: 1,
      composite_score: 0.9,
      notes: ['Direct foreign key relationship'],
    },
  ],
  warnings: [],
  took_ms: 35,
};

const MOCK_SIMILARITY_RESPONSE = {
  source_entity_id: 'bigquery:proj.analytics.orders',
  similar_entities: [
    {
      entity: {
        canonical_id: 'bigquery:proj.analytics.order_items',
        entity_type: 'table',
        name: 'order_items',
        source_system: 'BigQuery',
        extracted_at: '2026-01-01T00:00:00Z',
        properties: {},
      },
      similarity_score: 0.82,
      matching_columns: ['order_id', 'customer_id'],
    },
  ],
  total_found: 1,
  algorithm: 'composite',
  min_score_threshold: 0.1,
  took_ms: 25,
};

const MOCK_DUPLICATES_RESPONSE = {
  duplicate_pairs: [
    {
      entity_a: {
        canonical_id: 'bigquery:proj.analytics.orders',
        entity_type: 'table',
        name: 'orders',
        source_system: 'BigQuery',
        extracted_at: '2026-01-01T00:00:00Z',
        properties: {},
      },
      entity_b: {
        canonical_id: 'dbt:proj.stg_orders',
        entity_type: 'dbt_model',
        name: 'stg_orders',
        source_system: 'Dbt',
        extracted_at: '2026-01-01T00:00:00Z',
        properties: {},
      },
      similarity_score: 0.78,
      components: { name: 0.85, schema: 0.7 },
      reason: 'Similar name and schema',
    },
  ],
  total_pairs: 1,
  threshold: 0.5,
  scanned_entities: 100,
  took_ms: 200,
};

// ---------------------------------------------------------------------------
// Route setup: intercept API calls with mock data
// ---------------------------------------------------------------------------

function setupMockRoutes(page: import('@playwright/test').Page) {
  // Search endpoint used by EntityPicker (calls /search/ with trailing slash)
  page.route(/\/api\/v1\/search/, route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_SEARCH_RESPONSE) })
  );

  // Paths endpoint
  page.route(/\/api\/v1\/paths(\?.*)?$/, route => {
    const url = route.request().url();
    if (route.request().method() === 'GET') {
      return route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_PATHS_RESPONSE) });
    }
    return route.continue();
  });

  // Recommend endpoint
  page.route('**/api/v1/paths/recommend', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_RECOMMEND_RESPONSE) })
  );

  // Similarity endpoint
  page.route(/\/api\/v1\/similarity\/[^/]+(\?.*)?$/, route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_SIMILARITY_RESPONSE) })
  );

  // Duplicates endpoint
  page.route('**/api/v1/similarity/duplicates*', route =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(MOCK_DUPLICATES_RESPONSE) })
  );

  // Fast search (may be used by some components)
  page.route('**/api/v1/fast/search*', route =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ query: 'test', results: [], total_found: 0, sources_searched: [], needs_disambiguation: false, took_ms: 5 }),
    })
  );
}

function mainContent(page: import('@playwright/test').Page) {
  return page.locator('main, [class*="max-w-7xl"]').first();
}

/** Helper to select an entity from an EntityPicker dropdown. Index 0 = first result. */
async function pickEntity(page: import('@playwright/test').Page, placeholder: string, searchText: string, index = 0) {
  const input = page.getByPlaceholder(placeholder);
  await input.fill(searchText);
  await page.waitForTimeout(400);
  // Dropdown options are buttons with title=entity_id inside a dropdown panel
  const dropdown = page.locator('.absolute.z-50');
  await dropdown.locator('button').nth(index).click();
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

test.describe('Paths Page', () => {
  test.beforeEach(async ({ page }) => {
    setupMockRoutes(page);
  });

  // ===== Navigation & Layout =====

  test('page loads with title and 4 tabs', async ({ page }) => {
    await page.goto('/paths');

    await expect(page.getByRole('heading', { name: 'Paths & Similarity' })).toBeVisible();

    const content = mainContent(page);
    await expect(content.getByRole('button', { name: 'Path Finder' })).toBeVisible();
    await expect(content.getByRole('button', { name: 'Join Paths' })).toBeVisible();
    await expect(content.getByRole('button', { name: 'Similarity' })).toBeVisible();
    await expect(content.getByRole('button', { name: 'Duplicates' })).toBeVisible();
  });

  test('tab switching renders correct content for each tab', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    // Path Finder is default - has From/To labels
    await expect(content.getByText('From')).toBeVisible();
    await expect(content.getByText('To')).toBeVisible();

    // Switch to Join Paths
    await content.getByRole('button', { name: 'Join Paths' }).click();
    await expect(content.getByText('Add tables (2–10)')).toBeVisible();

    // Switch to Similarity
    await content.getByRole('button', { name: 'Similarity' }).click();
    await expect(content.getByText('Mode:')).toBeVisible();

    // Switch to Duplicates
    await content.getByRole('button', { name: 'Duplicates' }).click();
    await expect(content.getByText('Entity (optional)')).toBeVisible();

    // Switch back to Path Finder
    await content.getByRole('button', { name: 'Path Finder' }).click();
    await expect(content.getByText('Algorithm:')).toBeVisible();
  });

  // ===== Filters =====

  test('filters button visible, clicking expands filter panel', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    // Filters button visible (collapsed by default)
    const filtersBtn = content.getByRole('button', { name: /Filters/ });
    await expect(filtersBtn).toBeVisible();

    // Click to expand
    await filtersBtn.click();

    // Layer and Relationship sections visible
    await expect(content.getByText('Layers')).toBeVisible();
    await expect(content.getByText('Relationship Types')).toBeVisible();
  });

  test('layer chips render all 5 layers, toggling changes styling', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    // Expand filters
    await content.getByRole('button', { name: /Filters/ }).click();

    // All 5 layer chips present
    for (const layer of ['Physical', 'Logical', 'Semantic', 'Business', 'Metadata']) {
      await expect(content.getByRole('button', { name: layer })).toBeVisible();
    }

    // Physical chip is active (has blue styling)
    const physicalChip = content.getByRole('button', { name: 'Physical' });
    await expect(physicalChip).toHaveClass(/bg-blue-500/);

    // Click to toggle off
    await physicalChip.click();

    // Now should NOT have blue active class
    await expect(physicalChip).not.toHaveClass(/bg-blue-500/);

    // Click again to toggle back on
    await physicalChip.click();
    await expect(physicalChip).toHaveClass(/bg-blue-500/);
  });

  test('relationship group checkboxes render all 7 groups, default checked', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    await content.getByRole('button', { name: /Filters/ }).click();

    const groups = ['Lineage', 'Structural', 'Referential', 'Semantic', 'Resolution', 'Quality', 'Metadata'];
    for (const group of groups) {
      const checkbox = content.getByRole('checkbox', { name: group });
      await expect(checkbox).toBeVisible();
      await expect(checkbox).toBeChecked();
    }
  });

  test('toggling a relationship group unchecks it', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    await content.getByRole('button', { name: /Filters/ }).click();

    const lineageCheckbox = content.getByRole('checkbox', { name: 'Lineage' });
    await expect(lineageCheckbox).toBeChecked();

    await lineageCheckbox.click();
    await expect(lineageCheckbox).not.toBeChecked();
  });

  test('disabling a layer sends entity_types param in API request', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    // Track requests before any interaction
    const pathRequests: string[] = [];
    page.on('request', req => {
      if (req.url().includes('/api/v1/paths') && req.method() === 'GET' && !req.url().includes('recommend')) {
        pathRequests.push(req.url());
      }
    });

    // Select entities first
    await pickEntity(page, 'Select source entity...', 'orders');
    await pickEntity(page, 'Select target entity...', 'customers');

    // Expand filters and disable Physical layer
    await content.getByRole('button', { name: /Filters/ }).click();
    await content.getByRole('button', { name: 'Physical' }).click();

    // Click Find Paths
    await content.getByRole('button', { name: 'Find Paths' }).click();
    await page.waitForTimeout(500);

    // At least one request should have entity_types
    const hasEntityTypes = pathRequests.some(url => url.includes('entity_types'));
    expect(hasEntityTypes).toBe(true);
  });

  test('disabling a relationship group sends relationship_types param', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    const pathRequests: string[] = [];
    page.on('request', req => {
      if (req.url().includes('/api/v1/paths') && req.method() === 'GET' && !req.url().includes('recommend')) {
        pathRequests.push(req.url());
      }
    });

    // Select entities first
    await pickEntity(page, 'Select source entity...', 'orders');
    await pickEntity(page, 'Select target entity...', 'customers');

    // Expand filters and uncheck Lineage
    await content.getByRole('button', { name: /Filters/ }).click();
    await content.getByRole('checkbox', { name: 'Lineage' }).click();

    await content.getByRole('button', { name: 'Find Paths' }).click();
    await page.waitForTimeout(500);

    const hasRelTypes = pathRequests.some(url => url.includes('relationship_types'));
    expect(hasRelTypes).toBe(true);
  });

  // ===== Join Paths Tab =====

  test('Join Paths tab shows table picker, goal selector, max hops slider', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    await content.getByRole('button', { name: 'Join Paths' }).click();

    // Table picker
    await expect(content.getByText('Add tables (2–10)')).toBeVisible();
    await expect(content.getByPlaceholder('Search for a table to add...')).toBeVisible();

    // Goal radio buttons
    await expect(content.getByText('Goal:')).toBeVisible();
    for (const goal of ['shortest', 'quality', 'performance']) {
      await expect(content.getByLabel(goal, { exact: false })).toBeVisible();
    }

    // Max hops slider
    await expect(content.getByText(/Max Hops:/)).toBeVisible();
  });

  test('Find Join Paths button disabled with < 2 tables', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    await content.getByRole('button', { name: 'Join Paths' }).click();

    const findBtn = content.getByRole('button', { name: 'Find Join Paths' });
    await expect(findBtn).toBeDisabled();
  });

  test('Join Paths results render recommendation cards with join steps', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    await content.getByRole('button', { name: 'Join Paths' }).click();

    // Add two tables via entity picker (first result = orders, second result = customers)
    await pickEntity(page, 'Search for a table to add...', 'orders', 0);
    await pickEntity(page, 'Search for a table to add...', 'cust', 1);

    // Both table chips should be visible
    await expect(content.locator('span.font-mono').filter({ hasText: 'orders' })).toBeVisible();
    await expect(content.locator('span.font-mono').filter({ hasText: 'customers' })).toBeVisible();

    // Click Find Join Paths
    await content.getByRole('button', { name: 'Find Join Paths' }).click();

    // Wait for results
    await expect(content.getByText('Recommendation #1')).toBeVisible({ timeout: 5000 });
    await expect(content.getByText('1 recommendation')).toBeVisible();
    await expect(content.getByText('INNER')).toBeVisible();

    // Verify full path nodes are rendered (not just hop counts)
    // The path visualizer should show node names with entity type badges
    await expect(content.getByText('FOREIGN_KEY')).toBeVisible();
    // Both node names should appear as clickable links in the path
    const pathSection = content.locator('.rounded-lg').filter({ hasText: 'Recommendation #1' });
    await expect(pathSection.getByText('orders')).toBeVisible();
    await expect(pathSection.getByText('customers')).toBeVisible();
  });

  // ===== Path Finder with results =====

  test('Path Finder with filters returns filtered results', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    // Select entities
    await pickEntity(page, 'Select source entity...', 'orders');
    await pickEntity(page, 'Select target entity...', 'customers');

    await content.getByRole('button', { name: 'Find Paths' }).click();

    // Results should appear
    await expect(content.getByText('1 paths found')).toBeVisible({ timeout: 5000 });
    await expect(content.getByText('42ms')).toBeVisible();
  });

  // ===== Empty States =====

  test('empty states render correctly for path finder', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    // Path finder empty state: shows From/To pickers, Find Paths disabled
    const findBtn = content.getByRole('button', { name: 'Find Paths' });
    await expect(findBtn).toBeDisabled();
  });

  test('Join Paths tab shows empty state text', async ({ page }) => {
    await page.goto('/paths');
    const content = mainContent(page);

    await content.getByRole('button', { name: 'Join Paths' }).click();
    await expect(content.getByText('Add at least 2 tables to discover join paths between them')).toBeVisible();
  });
});
