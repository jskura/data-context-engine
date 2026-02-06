/**
 * SQL Assistant Walkthrough Steps - Building a Query Step by Step
 *
 * This walkthrough demonstrates how the Context Engine helps build SQL queries
 * by showing the EVOLUTION of a query as decisions are made.
 *
 * Each step shows:
 * 1. What decision/action is being taken
 * 2. How the SQL changes as a result
 * 3. What the assistant contributes
 */

const SQL_ASSISTANT_WALKTHROUGH_STEPS = [
  // ==========================================================================
  // Step 1: The Business Question - Starting Point
  // ==========================================================================
  {
    id: 'start',
    title: 'The Business Question',
    featureLabel: 'Starting Point',
    content: `
      <div class="space-y-4">
        <div class="p-4 rounded-xl bg-gradient-to-r from-cyan-500/20 to-blue-500/20 border border-cyan-500/40">
          <div class="text-xs text-cyan-400 uppercase tracking-wider mb-2">Business Question</div>
          <div class="text-lg font-semibold text-white">"What's our revenue by customer segment?"</div>
        </div>

        <p class="text-gray-300 text-sm">
          We start with an empty query template. The assistant will help us build this step by step.
        </p>

        <div class="p-3 rounded-lg bg-white/5 border border-white/10">
          <div class="text-xs text-gray-500 mb-2">What we need to find:</div>
          <ul class="space-y-1 text-sm">
            <li class="flex items-center gap-2">
              <span class="w-5 h-5 rounded bg-indigo-500/20 flex items-center justify-center text-indigo-400 text-xs">1</span>
              <span class="text-gray-300">Revenue data</span>
            </li>
            <li class="flex items-center gap-2">
              <span class="w-5 h-5 rounded bg-indigo-500/20 flex items-center justify-center text-indigo-400 text-xs">2</span>
              <span class="text-gray-300">Customer segments</span>
            </li>
            <li class="flex items-center gap-2">
              <span class="w-5 h-5 rounded bg-indigo-500/20 flex items-center justify-center text-indigo-400 text-xs">3</span>
              <span class="text-gray-300">How to connect them</span>
            </li>
          </ul>
        </div>

        <div class="flex items-center gap-2 p-3 rounded-lg bg-indigo-500/10 border border-indigo-500/30">
          <svg class="w-5 h-5 text-indigo-400 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7l5 5m0 0l-5 5m5-5H6"/>
          </svg>
          <span class="text-sm text-indigo-300">Watch the SQL editor on the left as we build the query!</span>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
--
-- Let's build this query step by step...

SELECT
  -- We'll add columns here
FROM
  -- We'll add tables here
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [],
      warnings: []
    },
    highlights: [],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 2: Select Role - Context Matters
  // ==========================================================================
  {
    id: 'select-role',
    title: 'Your Role Affects the Query',
    featureLabel: 'Role Selection',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300 text-sm">
          First, we select our role. This changes how ambiguous terms are interpreted.
        </p>

        <div class="p-4 rounded-xl bg-purple-500/20 border border-purple-500/40">
          <div class="flex items-center justify-between mb-3">
            <span class="text-xs text-purple-400 uppercase tracking-wider">Role Selected</span>
            <span class="px-2 py-1 rounded-full bg-purple-500/30 text-purple-300 text-xs font-medium">Sales</span>
          </div>
          <div class="text-sm text-gray-300">
            As a <span class="text-purple-400 font-medium">Sales</span> user, "revenue" will default to <span class="text-white font-medium">ARR</span> (Annual Recurring Revenue).
          </div>
        </div>

        <div class="p-3 rounded-lg bg-white/5">
          <div class="text-xs text-gray-500 mb-2">Role-based interpretations:</div>
          <div class="space-y-2 text-xs">
            <div class="flex justify-between">
              <span class="text-purple-400">Sales:</span>
              <span class="text-gray-400">revenue = ARR</span>
            </div>
            <div class="flex justify-between">
              <span class="text-cyan-400">Finance:</span>
              <span class="text-gray-400">revenue = GAAP recognized</span>
            </div>
            <div class="flex justify-between">
              <span class="text-green-400">Product:</span>
              <span class="text-gray-400">revenue = feature revenue</span>
            </div>
          </div>
        </div>

        <div class="p-3 rounded-lg border border-green-500/30 bg-green-500/10">
          <div class="flex items-center gap-2 text-green-400 text-xs font-medium mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4"/>
            </svg>
            Query Updated
          </div>
          <div class="text-xs text-gray-400">Added role context comment to query</div>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
-- Role: SALES (revenue = ARR)

SELECT
  segment,
  revenue
FROM
  -- Need to find the right tables...
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [],
      warnings: []
    },
    highlights: ['#role-selector'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 3: Table Suggestions
  // ==========================================================================
  {
    id: 'table-suggestions',
    title: 'Finding the Right Tables',
    featureLabel: 'Table Discovery',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300 text-sm">
          The assistant analyzes the knowledge graph to find tables containing revenue and segment data.
        </p>

        <div class="p-4 rounded-xl bg-white/5 border border-white/10">
          <div class="text-xs text-gray-500 uppercase tracking-wider mb-3">Suggested Tables</div>
          <div class="space-y-3">
            <div class="flex items-center justify-between p-2 rounded-lg bg-cyan-500/10 border border-cyan-500/30">
              <div>
                <div class="font-mono text-sm text-cyan-300">subscriptions</div>
                <div class="text-xs text-gray-500">Has ARR column (Sales preference)</div>
              </div>
              <span class="text-green-400 font-bold text-sm">95%</span>
            </div>
            <div class="flex items-center justify-between p-2 rounded-lg bg-white/5">
              <div>
                <div class="font-mono text-sm text-gray-300">customers</div>
                <div class="text-xs text-gray-500">Has segment column</div>
              </div>
              <span class="text-cyan-400 font-bold text-sm">92%</span>
            </div>
            <div class="flex items-center justify-between p-2 rounded-lg bg-white/5">
              <div>
                <div class="font-mono text-sm text-gray-400">orders</div>
                <div class="text-xs text-gray-500">Transaction revenue</div>
              </div>
              <span class="text-amber-400 font-bold text-sm">78%</span>
            </div>
          </div>
        </div>

        <div class="p-3 rounded-lg border border-green-500/30 bg-green-500/10">
          <div class="flex items-center gap-2 text-green-400 text-xs font-medium mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6v6m0 0v6m0-6h6m-6 0H6"/>
            </svg>
            Query Updated
          </div>
          <div class="text-xs text-gray-400">
            Added <code class="text-cyan-300">subscriptions</code> table with <code class="text-cyan-300">arr</code> column
          </div>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
-- Role: SALES (revenue = ARR)

SELECT
  segment,
  SUM(arr) AS total_revenue
FROM
  subscriptions s
-- But wait... where is 'segment'?
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'subscriptions', confidence: 95, reason: 'Contains ARR data' },
        { name: 'customers', confidence: 92, reason: 'Has segment column' },
        { name: 'orders', confidence: 78, reason: 'Transaction revenue' }
      ],
      joinPaths: [],
      warnings: []
    },
    highlights: ['.table-suggestions'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 4: Missing Column - Need Another Table
  // ==========================================================================
  {
    id: 'missing-column',
    title: 'Problem: Missing Column',
    featureLabel: 'Schema Analysis',
    content: `
      <div class="space-y-4">
        <div class="p-4 rounded-xl bg-amber-500/20 border border-amber-500/40">
          <div class="flex items-center gap-2 mb-2">
            <svg class="w-5 h-5 text-amber-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
            </svg>
            <span class="font-medium text-amber-400">Column Not Found</span>
          </div>
          <div class="text-sm text-gray-300">
            <code class="text-amber-300">segment</code> doesn't exist in <code class="text-cyan-300">subscriptions</code>
          </div>
        </div>

        <p class="text-gray-300 text-sm">
          The assistant checks the graph and finds that <span class="text-cyan-400">segment</span> is in the <span class="text-cyan-400">customers</span> table.
        </p>

        <div class="p-3 rounded-lg bg-white/5">
          <div class="text-xs text-gray-500 mb-2">Graph Discovery:</div>
          <div class="flex items-center gap-2 font-mono text-xs">
            <span class="px-2 py-1 rounded bg-cyan-500/20 text-cyan-300">customers.segment</span>
            <span class="text-gray-500">=</span>
            <span class="text-gray-400">'Enterprise' | 'SMB' | 'Startup'</span>
          </div>
        </div>

        <div class="p-3 rounded-lg border border-green-500/30 bg-green-500/10">
          <div class="flex items-center gap-2 text-green-400 text-xs font-medium mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6v6m0 0v6m0-6h6m-6 0H6"/>
            </svg>
            Query Updated
          </div>
          <div class="text-xs text-gray-400">
            Added <code class="text-cyan-300">customers</code> table to access segment
          </div>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
-- Role: SALES (revenue = ARR)

SELECT
  c.segment,           -- From customers table
  SUM(s.arr) AS total_revenue
FROM
  subscriptions s,
  customers c          -- Added to get segment!
-- But how do we connect these tables?
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'subscriptions', confidence: 95, reason: 'In query' },
        { name: 'customers', confidence: 92, reason: 'In query' }
      ],
      joinPaths: [],
      warnings: []
    },
    highlights: [],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 5: Join Path Discovery
  // ==========================================================================
  {
    id: 'join-discovery',
    title: 'Join Path Discovered',
    featureLabel: 'Join Discovery',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300 text-sm">
          The knowledge graph knows how tables relate. It found the optimal join path.
        </p>

        <div class="p-4 rounded-xl bg-amber-500/10 border border-amber-500/40">
          <div class="text-xs text-amber-400 uppercase tracking-wider mb-3">Discovered Join</div>
          <div class="flex items-center gap-3 mb-2">
            <span class="font-mono text-pink-400">subscriptions</span>
            <svg class="w-5 h-5 text-amber-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7l5 5m0 0l-5 5m5-5H6"/>
            </svg>
            <span class="font-mono text-cyan-400">customers</span>
            <span class="ml-auto px-2 py-1 rounded bg-green-500/20 text-green-400 text-xs font-bold">99%</span>
          </div>
          <code class="text-xs text-gray-400 block bg-black/30 p-2 rounded">
            ON s.customer_id = c.customer_id
          </code>
        </div>

        <div class="p-3 rounded-lg bg-white/5">
          <div class="text-xs text-gray-500 mb-2">How the graph found this:</div>
          <ul class="space-y-1 text-xs text-gray-400">
            <li class="flex items-center gap-2">
              <span class="text-amber-400">1.</span>
              Foreign key relationship in schema
            </li>
            <li class="flex items-center gap-2">
              <span class="text-amber-400">2.</span>
              99% of queries use this join
            </li>
            <li class="flex items-center gap-2">
              <span class="text-amber-400">3.</span>
              Column names match exactly
            </li>
          </ul>
        </div>

        <div class="p-3 rounded-lg border border-green-500/30 bg-green-500/10">
          <div class="flex items-center gap-2 text-green-400 text-xs font-medium mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
            </svg>
            Query Updated
          </div>
          <div class="text-xs text-gray-400">
            Added <code class="text-green-300">INNER JOIN</code> with discovered condition
          </div>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
-- Role: SALES (revenue = ARR)

SELECT
  c.segment,
  SUM(s.arr) AS total_revenue
FROM
  subscriptions s
  INNER JOIN customers c           -- JOIN added!
    ON s.customer_id = c.customer_id
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [
        { from: 'subscriptions', to: 'customers', condition: 's.customer_id = c.customer_id', confidence: 99, joinType: 'INNER' }
      ],
      warnings: []
    },
    highlights: ['.join-paths'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 6: Disambiguation - What is Revenue?
  // ==========================================================================
  {
    id: 'disambiguation',
    title: 'Clarifying "Revenue"',
    featureLabel: 'Disambiguation',
    content: `
      <div class="space-y-4">
        <div class="p-4 rounded-xl bg-pink-500/20 border border-pink-500/40">
          <div class="flex items-center gap-2 mb-2">
            <svg class="w-5 h-5 text-pink-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8.228 9c.549-1.165 2.03-2 3.772-2 2.21 0 4 1.343 4 3 0 1.4-1.278 2.575-3.006 2.907-.542.104-.994.54-.994 1.093m0 3h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium text-pink-400">Ambiguous Term Detected</span>
          </div>
          <div class="text-sm text-gray-300">
            "Revenue" can mean different things. Which do you mean?
          </div>
        </div>

        <div class="space-y-2">
          <div class="p-3 rounded-lg bg-purple-500/20 border border-purple-500/40">
            <div class="flex items-center justify-between">
              <span class="text-sm text-purple-300 font-medium">ARR (Annual Recurring Revenue)</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-purple-500/30 text-purple-400">SALES DEFAULT</span>
            </div>
            <div class="text-xs text-gray-500 mt-1">Uses SUM(arr) from subscriptions</div>
          </div>
          <div class="p-3 rounded-lg bg-white/5">
            <span class="text-sm text-gray-400">Recognized Revenue (GAAP)</span>
            <div class="text-xs text-gray-500 mt-1">Uses revenue_recognized from finance tables</div>
          </div>
          <div class="p-3 rounded-lg bg-white/5">
            <span class="text-sm text-gray-400">Gross Revenue</span>
            <div class="text-xs text-gray-500 mt-1">Before discounts and refunds</div>
          </div>
        </div>

        <div class="p-3 rounded-lg border border-green-500/30 bg-green-500/10">
          <div class="flex items-center gap-2 text-green-400 text-xs font-medium mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
            </svg>
            Query Updated
          </div>
          <div class="text-xs text-gray-400">
            Using ARR (Sales default) + added <code class="text-green-300">WHERE status = 'active'</code>
          </div>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
-- Role: SALES (revenue = ARR)
-- Disambiguation: "revenue" = ARR (Sales default)

SELECT
  c.segment,
  SUM(s.arr) AS total_arr          -- Explicit: using ARR
FROM
  subscriptions s
  INNER JOIN customers c
    ON s.customer_id = c.customer_id
WHERE
  s.status = 'active'              -- Only active subscriptions
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [],
      warnings: []
    },
    highlights: [],
    showDisambiguation: true,
    mockResults: null
  },

  // ==========================================================================
  // Step 7: Adding GROUP BY
  // ==========================================================================
  {
    id: 'group-by',
    title: 'Completing the Aggregation',
    featureLabel: 'Query Building',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300 text-sm">
          Since we're using <code class="text-cyan-300">SUM()</code>, we need to group by segment. The assistant adds this automatically.
        </p>

        <div class="p-4 rounded-xl bg-cyan-500/10 border border-cyan-500/30">
          <div class="text-xs text-cyan-400 uppercase tracking-wider mb-2">Auto-detected</div>
          <div class="text-sm text-gray-300">
            Non-aggregated column <code class="text-cyan-300">segment</code> in SELECT requires GROUP BY
          </div>
        </div>

        <div class="p-3 rounded-lg bg-white/5">
          <div class="text-xs text-gray-500 mb-2">Query Progress:</div>
          <div class="space-y-1">
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-[10px]">&#10003;</span>
              <span class="text-gray-400">SELECT columns defined</span>
            </div>
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-[10px]">&#10003;</span>
              <span class="text-gray-400">FROM tables + JOIN</span>
            </div>
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-[10px]">&#10003;</span>
              <span class="text-gray-400">WHERE filter added</span>
            </div>
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-cyan-500/20 flex items-center justify-center text-cyan-400 text-[10px]">+</span>
              <span class="text-white font-medium">GROUP BY added</span>
            </div>
          </div>
        </div>

        <div class="p-3 rounded-lg border border-green-500/30 bg-green-500/10">
          <div class="flex items-center gap-2 text-green-400 text-xs font-medium mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 6v6m0 0v6m0-6h6m-6 0H6"/>
            </svg>
            Query Updated
          </div>
          <div class="text-xs text-gray-400">
            Added <code class="text-green-300">GROUP BY c.segment</code> and customer count
          </div>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
-- Role: SALES | Disambiguation: revenue = ARR

SELECT
  c.segment,
  SUM(s.arr) AS total_arr,
  COUNT(DISTINCT s.customer_id) AS customer_count
FROM
  subscriptions s
  INNER JOIN customers c
    ON s.customer_id = c.customer_id
WHERE
  s.status = 'active'
GROUP BY
  c.segment                        -- Added for aggregation
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [],
      warnings: []
    },
    highlights: [],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 8: PII Warning
  // ==========================================================================
  {
    id: 'pii-warning',
    title: 'Security Alert: PII Detected',
    featureLabel: 'Security Check',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300 text-sm">
          Let's say we added <code class="text-red-300">email</code> for more detail. The assistant flags this as PII.
        </p>

        <div class="p-4 rounded-xl bg-red-500/20 border border-red-500/40">
          <div class="flex items-center gap-2 mb-2">
            <svg class="w-5 h-5 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
            </svg>
            <span class="font-medium text-red-400">PII Column Detected</span>
          </div>
          <div class="text-sm text-gray-300">
            Column <code class="text-red-300">c.email</code> contains personally identifiable information.
          </div>
        </div>

        <div class="p-3 rounded-lg bg-white/5">
          <div class="text-xs text-gray-500 mb-2">Why this matters:</div>
          <ul class="space-y-1 text-xs text-gray-400">
            <li class="flex items-center gap-2">
              <span class="text-red-400">&#8226;</span>
              Email is PII under GDPR/CCPA
            </li>
            <li class="flex items-center gap-2">
              <span class="text-red-400">&#8226;</span>
              Analytics shouldn't expose raw PII
            </li>
            <li class="flex items-center gap-2">
              <span class="text-red-400">&#8226;</span>
              Hash preserves uniqueness safely
            </li>
          </ul>
        </div>

        <div class="p-3 rounded-lg bg-green-500/10 border border-green-500/30">
          <div class="text-xs text-gray-500 mb-1">Suggested fix:</div>
          <code class="text-sm text-green-300">Remove email column (not needed for this analysis)</code>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
-- Role: SALES | Disambiguation: revenue = ARR

SELECT
  c.segment,
  c.email,                         -- WARNING: PII!
  SUM(s.arr) AS total_arr,
  COUNT(DISTINCT s.customer_id) AS customer_count
FROM
  subscriptions s
  INNER JOIN customers c
    ON s.customer_id = c.customer_id
WHERE
  s.status = 'active'
GROUP BY
  c.segment, c.email
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [],
      warnings: [
        { id: 'pii-email', type: 'pii', title: 'PII: email column', message: 'Contains personally identifiable information', suggestion: 'Remove or hash this column' }
      ]
    },
    highlights: ['.warnings-panel'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 9: Final Query
  // ==========================================================================
  {
    id: 'final-query',
    title: 'Query Complete!',
    featureLabel: 'Final Query',
    content: `
      <div class="space-y-4">
        <div class="p-4 rounded-xl bg-gradient-to-r from-green-500/20 to-cyan-500/20 border border-green-500/40">
          <div class="flex items-center gap-2 mb-2">
            <svg class="w-5 h-5 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
            </svg>
            <span class="font-medium text-green-400">Query Ready to Run</span>
          </div>
          <div class="text-sm text-gray-300">
            PII removed, all columns valid, query optimized!
          </div>
        </div>

        <div class="p-3 rounded-lg bg-white/5">
          <div class="text-xs text-gray-500 mb-2">Query journey:</div>
          <div class="space-y-1">
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-[10px]">&#10003;</span>
              <span class="text-gray-400">Role-based context applied</span>
            </div>
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-[10px]">&#10003;</span>
              <span class="text-gray-400">Tables discovered from graph</span>
            </div>
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-[10px]">&#10003;</span>
              <span class="text-gray-400">Join path auto-detected</span>
            </div>
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-[10px]">&#10003;</span>
              <span class="text-gray-400">"Revenue" disambiguated</span>
            </div>
            <div class="flex items-center gap-2 text-xs">
              <span class="w-4 h-4 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-[10px]">&#10003;</span>
              <span class="text-gray-400">PII warning resolved</span>
            </div>
          </div>
        </div>

        <div class="p-3 rounded-lg border border-indigo-500/30 bg-indigo-500/10">
          <div class="flex items-center gap-2 text-indigo-400 text-xs">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7l5 5m0 0l-5 5m5-5H6"/>
            </svg>
            <span>Click Next to see the results!</span>
          </div>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Business Question: "What's our revenue by customer segment?"
-- Role: SALES | Revenue = ARR | PII: Removed

SELECT
  c.segment,
  SUM(s.arr) AS total_arr,
  COUNT(DISTINCT s.customer_id) AS customer_count
FROM
  subscriptions s
  INNER JOIN customers c
    ON s.customer_id = c.customer_id
WHERE
  s.status = 'active'
GROUP BY
  c.segment
ORDER BY
  total_arr DESC
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [],
      warnings: []
    },
    highlights: [],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 10: Results
  // ==========================================================================
  {
    id: 'results',
    title: 'Query Results',
    featureLabel: 'Success!',
    content: `
      <div class="space-y-4">
        <div class="p-4 rounded-xl bg-gradient-to-r from-indigo-500/20 to-purple-500/20 border border-indigo-500/40">
          <div class="flex items-center gap-3">
            <div class="w-10 h-10 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
              </svg>
            </div>
            <div>
              <div class="font-medium text-white">Query Executed Successfully!</div>
              <div class="text-xs text-gray-400">187ms execution time</div>
            </div>
          </div>
        </div>

        <div class="p-4 rounded-xl bg-white/5 border border-white/10">
          <div class="text-xs text-gray-500 uppercase tracking-wider mb-3">Results</div>
          <table class="w-full text-xs">
            <thead>
              <tr class="text-left text-gray-500 border-b border-white/10">
                <th class="pb-2">segment</th>
                <th class="pb-2">total_arr</th>
                <th class="pb-2">customers</th>
              </tr>
            </thead>
            <tbody class="font-mono">
              <tr class="border-b border-white/5">
                <td class="py-2 text-indigo-300">Enterprise</td>
                <td class="py-2 text-green-400">$2,450,000</td>
                <td class="py-2 text-white">124</td>
              </tr>
              <tr class="border-b border-white/5">
                <td class="py-2 text-purple-300">SMB</td>
                <td class="py-2 text-green-400">$890,000</td>
                <td class="py-2 text-white">456</td>
              </tr>
              <tr>
                <td class="py-2 text-pink-300">Startup</td>
                <td class="py-2 text-green-400">$340,000</td>
                <td class="py-2 text-white">892</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="p-3 rounded-lg bg-cyan-500/10 border border-cyan-500/30">
          <p class="text-xs text-gray-400">
            Switch to <span class="text-cyan-400 font-medium">Explore mode</span> to build your own queries with assistant support!
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- FINAL QUERY: Revenue by Customer Segment
-- Built with Context Engine assistance

SELECT
  c.segment,
  SUM(s.arr) AS total_arr,
  COUNT(DISTINCT s.customer_id) AS customer_count
FROM
  subscriptions s
  INNER JOIN customers c
    ON s.customer_id = c.customer_id
WHERE
  s.status = 'active'
GROUP BY
  c.segment
ORDER BY
  total_arr DESC

-- Results: 3 rows returned in 187ms
`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [],
      warnings: []
    },
    highlights: [],
    showDisambiguation: false,
    mockResults: {
      columns: ['segment', 'total_arr', 'customer_count'],
      rows: [
        ['Enterprise', '$2,450,000', '124'],
        ['SMB', '$890,000', '456'],
        ['Startup', '$340,000', '892']
      ]
    }
  }
];

// Make available globally
window.SQL_ASSISTANT_WALKTHROUGH_STEPS = SQL_ASSISTANT_WALKTHROUGH_STEPS;
