/**
 * SQL Assistant Walkthrough Steps - 10 step narrative for the SQL Assistant demo
 *
 * This walkthrough teaches users how to use the SQL Assistant features:
 * - Role selection and its effects
 * - Smart table suggestions with confidence scores
 * - Join path discovery from the knowledge graph
 * - Disambiguation of ambiguous business terms
 * - PII and performance warnings
 *
 * Each step defines:
 * - title: Step heading
 * - featureLabel: Which feature is being demonstrated
 * - content: HTML content for the tour panel
 * - editorState: SQL to inject and editor settings
 * - assistantState: Mock data for the assistant panels
 * - highlights: CSS selectors for elements to highlight
 * - showDisambiguation: Whether to show the disambiguation dialog
 * - mockResults: Query results to display
 */

const SQL_ASSISTANT_WALKTHROUGH_STEPS = [
  // ==========================================================================
  // Step 1: Welcome
  // ==========================================================================
  {
    id: 'welcome',
    title: 'Welcome to the SQL Assistant',
    featureLabel: 'Overview',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The SQL Assistant helps you write queries by providing <span class="text-indigo-400 font-medium">context-aware suggestions</span> powered by the knowledge graph.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Layout Overview</div>
          <div class="space-y-2 text-sm">
            <div class="flex items-start space-x-3">
              <div class="w-8 h-8 rounded-lg bg-indigo-500/20 flex items-center justify-center text-indigo-400 text-xs font-bold shrink-0">1</div>
              <div>
                <div class="font-medium text-white">SQL Editor</div>
                <div class="text-xs text-gray-500">Write and edit your queries with syntax highlighting</div>
              </div>
            </div>
            <div class="flex items-start space-x-3">
              <div class="w-8 h-8 rounded-lg bg-purple-500/20 flex items-center justify-center text-purple-400 text-xs font-bold shrink-0">2</div>
              <div>
                <div class="font-medium text-white">Context Assistant</div>
                <div class="text-xs text-gray-500">Role selector, table suggestions, join paths, and warnings</div>
              </div>
            </div>
            <div class="flex items-start space-x-3">
              <div class="w-8 h-8 rounded-lg bg-green-500/20 flex items-center justify-center text-green-400 text-xs font-bold shrink-0">3</div>
              <div>
                <div class="font-medium text-white">Results Panel</div>
                <div class="text-xs text-gray-500">View query results in a formatted table</div>
              </div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-indigo-500/30">
          <div class="flex items-center space-x-2 text-indigo-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">Knowledge Graph Integration</span>
          </div>
          <p class="text-xs text-gray-400">
            All suggestions come from the knowledge graph - learned from your data, schemas, and query patterns.
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- Welcome to the SQL Assistant!\n-- This walkthrough will show you how to use each feature.\n\nSELECT \n  *\nFROM \n  ',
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
  // Step 2: Setting Your Role
  // ==========================================================================
  {
    id: 'role-selection',
    title: 'Setting Your Role',
    featureLabel: 'Role Selector',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Your <span class="text-purple-400 font-medium">role</span> affects how the assistant interprets your queries and what suggestions it provides.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Available Roles</div>
          <div class="grid grid-cols-2 gap-2">
            <div class="flex items-center space-x-2 p-2 rounded-lg bg-cyan-500/10 border border-cyan-500/30">
              <div class="w-3 h-3 rounded-full bg-cyan-400"></div>
              <span class="text-xs text-cyan-400">Finance</span>
            </div>
            <div class="flex items-center space-x-2 p-2 rounded-lg bg-purple-500/10 border border-purple-500/30">
              <div class="w-3 h-3 rounded-full bg-purple-400"></div>
              <span class="text-xs text-purple-400">Sales</span>
            </div>
            <div class="flex items-center space-x-2 p-2 rounded-lg bg-green-500/10 border border-green-500/30">
              <div class="w-3 h-3 rounded-full bg-green-400"></div>
              <span class="text-xs text-green-400">Product</span>
            </div>
            <div class="flex items-center space-x-2 p-2 rounded-lg bg-pink-500/10 border border-pink-500/30">
              <div class="w-3 h-3 rounded-full bg-pink-400"></div>
              <span class="text-xs text-pink-400">Operations</span>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-2">Role Effects</div>
          <ul class="space-y-1 text-xs text-gray-400">
            <li class="flex items-start space-x-2">
              <span class="text-purple-400">•</span>
              <span>Default interpretations for ambiguous terms</span>
            </li>
            <li class="flex items-start space-x-2">
              <span class="text-purple-400">•</span>
              <span>Preferred tables boosted in suggestions</span>
            </li>
            <li class="flex items-start space-x-2">
              <span class="text-purple-400">•</span>
              <span>Common filters pre-selected</span>
            </li>
          </ul>
        </div>

        <div class="glass rounded-lg p-3 border border-amber-500/30">
          <div class="flex items-center space-x-2 text-amber-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clip-rule="evenodd"/>
            </svg>
            <span class="font-medium">Try It</span>
          </div>
          <p class="text-xs text-gray-400">
            Click on different roles in the Context Assistant panel to see how the interface adapts.
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- Select your role to personalize suggestions\n\nSELECT \n  *\nFROM \n  ',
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
  // Step 3: Starting a Query
  // ==========================================================================
  {
    id: 'sample-questions',
    title: 'Starting a Query',
    featureLabel: 'Sample Questions',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Don't know where to start? Use <span class="text-green-400 font-medium">sample questions</span> as templates for common queries.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Quick Start Options</div>
          <div class="space-y-2">
            <div class="p-2 rounded-lg bg-white/5 border border-white/10 text-sm text-gray-300 cursor-pointer hover:bg-white/10 transition-colors">
              "What's our revenue?"
            </div>
            <div class="p-2 rounded-lg bg-white/5 border border-white/10 text-sm text-gray-300 cursor-pointer hover:bg-white/10 transition-colors">
              "Top customers by segment"
            </div>
            <div class="p-2 rounded-lg bg-white/5 border border-white/10 text-sm text-gray-300 cursor-pointer hover:bg-white/10 transition-colors">
              "Show active subscriptions"
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-green-500/30">
          <div class="flex items-center space-x-2 text-green-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">Instant SQL</span>
          </div>
          <p class="text-xs text-gray-400">
            Clicking a sample question automatically generates a SQL template based on your role context.
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- Click a sample question below to get started\n-- Or start typing your own query\n\nSELECT \n  *\nFROM \n  ',
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [],
      joinPaths: [],
      warnings: []
    },
    highlights: ['.sample-questions'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 4: Smart Table Suggestions
  // ==========================================================================
  {
    id: 'table-suggestions',
    title: 'Smart Table Suggestions',
    featureLabel: 'Table Suggestions',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          As you type, the assistant suggests <span class="text-cyan-400 font-medium">relevant tables</span> from the knowledge graph.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Suggested Tables</div>
          <div class="space-y-2">
            <div class="flex items-center justify-between p-2 rounded-lg bg-white/5">
              <span class="font-mono text-sm text-cyan-300">orders</span>
              <div class="flex items-center space-x-2">
                <div class="w-20 h-1.5 rounded-full bg-gray-700 overflow-hidden">
                  <div class="h-full bg-gradient-to-r from-green-400 to-cyan-400" style="width: 95%"></div>
                </div>
                <span class="text-xs text-green-400">95%</span>
              </div>
            </div>
            <div class="flex items-center justify-between p-2 rounded-lg bg-white/5">
              <span class="font-mono text-sm text-cyan-300">customers</span>
              <div class="flex items-center space-x-2">
                <div class="w-20 h-1.5 rounded-full bg-gray-700 overflow-hidden">
                  <div class="h-full bg-gradient-to-r from-green-400 to-cyan-400" style="width: 88%"></div>
                </div>
                <span class="text-xs text-green-400">88%</span>
              </div>
            </div>
            <div class="flex items-center justify-between p-2 rounded-lg bg-white/5">
              <span class="font-mono text-sm text-cyan-300">subscriptions</span>
              <div class="flex items-center space-x-2">
                <div class="w-20 h-1.5 rounded-full bg-gray-700 overflow-hidden">
                  <div class="h-full bg-gradient-to-r from-yellow-400 to-amber-400" style="width: 72%"></div>
                </div>
                <span class="text-xs text-amber-400">72%</span>
              </div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-cyan-500/30">
          <div class="flex items-center space-x-2 text-cyan-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
            </svg>
            <span class="font-medium">Click to Insert</span>
          </div>
          <p class="text-xs text-gray-400">
            Click any table to insert it at your cursor position in the editor.
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- Table suggestions appear as you type\n\nSELECT \n  *\nFROM \n  ',
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'orders', confidence: 95, reason: 'High query frequency for Sales role' },
        { name: 'customers', confidence: 88, reason: 'Common join target' },
        { name: 'subscriptions', confidence: 72, reason: 'Role preference' }
      ],
      joinPaths: [],
      warnings: []
    },
    highlights: ['.table-suggestions'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 5: Understanding Confidence Scores
  // ==========================================================================
  {
    id: 'confidence-scores',
    title: 'Understanding Confidence',
    featureLabel: 'Confidence Scoring',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Each suggestion includes a <span class="text-green-400 font-medium">confidence score</span> showing how relevant it is to your query.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">What Affects Confidence</div>
          <div class="space-y-3">
            <div class="flex items-start space-x-3">
              <div class="w-6 h-6 rounded-full bg-purple-500/20 flex items-center justify-center text-purple-400 text-xs font-bold shrink-0">1</div>
              <div>
                <div class="text-sm font-medium text-white">Query Patterns</div>
                <div class="text-xs text-gray-500">Tables frequently queried together get boosted</div>
              </div>
            </div>
            <div class="flex items-start space-x-3">
              <div class="w-6 h-6 rounded-full bg-cyan-500/20 flex items-center justify-center text-cyan-400 text-xs font-bold shrink-0">2</div>
              <div>
                <div class="text-sm font-medium text-white">Role Preferences</div>
                <div class="text-xs text-gray-500">Tables your role commonly uses rank higher</div>
              </div>
            </div>
            <div class="flex items-start space-x-3">
              <div class="w-6 h-6 rounded-full bg-green-500/20 flex items-center justify-center text-green-400 text-xs font-bold shrink-0">3</div>
              <div>
                <div class="text-sm font-medium text-white">Column Matches</div>
                <div class="text-xs text-gray-500">Tables with columns matching your SELECT get priority</div>
              </div>
            </div>
            <div class="flex items-start space-x-3">
              <div class="w-6 h-6 rounded-full bg-amber-500/20 flex items-center justify-center text-amber-400 text-xs font-bold shrink-0">4</div>
              <div>
                <div class="text-sm font-medium text-white">Data Quality</div>
                <div class="text-xs text-gray-500">Well-documented, tested tables rank higher</div>
              </div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-2">Confidence Thresholds</div>
          <div class="space-y-1 text-xs">
            <div class="flex items-center justify-between">
              <span class="text-green-400">90%+</span>
              <span class="text-gray-400">Highly recommended</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-cyan-400">70-89%</span>
              <span class="text-gray-400">Good match</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-amber-400">50-69%</span>
              <span class="text-gray-400">Possible match</span>
            </div>
          </div>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- Confidence scores help you choose the right table\n\nSELECT \n  customer_id,\n  segment,\n  lifetime_value\nFROM \n  ',
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'customers', confidence: 98, reason: 'Columns match: customer_id, segment, lifetime_value' },
        { name: 'orders', confidence: 76, reason: 'Frequently joined with customers' },
        { name: 'subscriptions', confidence: 65, reason: 'Contains customer metrics' }
      ],
      joinPaths: [],
      warnings: []
    },
    highlights: ['.confidence-bar'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 6: Discovering Join Paths
  // ==========================================================================
  {
    id: 'join-paths',
    title: 'Discovering Join Paths',
    featureLabel: 'Join Paths',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          When your query involves multiple tables, the assistant shows <span class="text-amber-400 font-medium">optimal join paths</span> discovered from the knowledge graph.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Discovered Joins</div>
          <div class="space-y-2">
            <div class="p-3 rounded-lg bg-white/5 border border-amber-500/30">
              <div class="flex items-center justify-between mb-2">
                <div class="font-mono text-xs">
                  <span class="text-pink-400">orders</span>
                  <span class="text-gray-500 mx-1">→</span>
                  <span class="text-cyan-400">customers</span>
                </div>
                <span class="text-xs px-2 py-0.5 rounded bg-green-500/20 text-green-400">99%</span>
              </div>
              <div class="text-xs text-gray-500 font-mono">
                orders.customer_id = customers.customer_id
              </div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-2">Join Discovery Sources</div>
          <ul class="space-y-1 text-xs text-gray-400">
            <li class="flex items-start space-x-2">
              <span class="text-amber-400">•</span>
              <span><span class="text-white">Foreign Keys</span> - Schema relationships</span>
            </li>
            <li class="flex items-start space-x-2">
              <span class="text-amber-400">•</span>
              <span><span class="text-white">Query Logs</span> - How users join tables</span>
            </li>
            <li class="flex items-start space-x-2">
              <span class="text-amber-400">•</span>
              <span><span class="text-white">Column Names</span> - Matching identifiers</span>
            </li>
          </ul>
        </div>

        <div class="glass rounded-lg p-3 border border-amber-500/30">
          <div class="flex items-center space-x-2 text-amber-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
            </svg>
            <span class="font-medium">Click to Insert</span>
          </div>
          <p class="text-xs text-gray-400">
            Click a join path to insert the complete JOIN clause into your query.
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- Join paths appear when multiple tables are detected\n\nSELECT \n  o.order_id,\n  c.name,\n  c.segment,\n  o.net_amount\nFROM \n  orders o,\n  customers c',
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'orders', confidence: 95, reason: 'Already in query' },
        { name: 'customers', confidence: 95, reason: 'Already in query' }
      ],
      joinPaths: [
        { from: 'orders', to: 'customers', condition: 'orders.customer_id = customers.customer_id', confidence: 99, joinType: 'INNER' }
      ],
      warnings: []
    },
    highlights: ['.join-paths'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 7: Handling Ambiguous Terms
  // ==========================================================================
  {
    id: 'disambiguation',
    title: 'Handling Ambiguous Terms',
    featureLabel: 'Disambiguation',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          When your query contains <span class="text-pink-400 font-medium">ambiguous business terms</span>, the assistant asks you to clarify.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Example: "Revenue"</div>
          <div class="space-y-2">
            <div class="p-2 rounded-lg bg-white/5 border border-pink-500/30">
              <div class="flex items-center justify-between">
                <span class="text-sm text-pink-300">Recognized Revenue</span>
                <span class="text-xs text-gray-500">GAAP-compliant</span>
              </div>
            </div>
            <div class="p-2 rounded-lg bg-white/5 border border-purple-500/30">
              <div class="flex items-center justify-between">
                <span class="text-sm text-purple-300">ARR (Annual Recurring)</span>
                <span class="text-[10px] px-1.5 py-0.5 rounded bg-purple-500/20 text-purple-400">Sales Default</span>
              </div>
            </div>
            <div class="p-2 rounded-lg bg-white/5">
              <div class="flex items-center justify-between">
                <span class="text-sm text-gray-300">Gross Revenue</span>
                <span class="text-xs text-gray-500">Before discounts</span>
              </div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-purple-500/30">
          <div class="flex items-center space-x-2 text-purple-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">Role Defaults</span>
          </div>
          <p class="text-xs text-gray-400">
            Your role provides a default interpretation, but you can always choose a different one.
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- "Revenue" is ambiguous - which definition?\n\nSELECT \n  segment,\n  SUM(revenue) as total_revenue\nFROM \n  customers c\nGROUP BY \n  segment',
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'fct_arr', confidence: 92, reason: 'Sales default for revenue' },
        { name: 'fct_revenue', confidence: 85, reason: 'Recognized revenue' },
        { name: 'orders', confidence: 78, reason: 'Gross revenue source' }
      ],
      joinPaths: [],
      warnings: []
    },
    highlights: ['.disambiguation-dialog'],
    showDisambiguation: true,
    mockResults: null
  },

  // ==========================================================================
  // Step 8: Security Warnings - PII Detection
  // ==========================================================================
  {
    id: 'pii-warnings',
    title: 'PII Detection',
    featureLabel: 'Warnings',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The assistant automatically detects <span class="text-red-400 font-medium">personally identifiable information (PII)</span> in your queries.
        </p>

        <div class="glass rounded-lg p-4 border border-red-500/30">
          <div class="flex items-center space-x-2 mb-3">
            <svg class="w-5 h-5 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
            </svg>
            <span class="font-medium text-red-400">PII Column Detected</span>
          </div>
          <div class="space-y-2">
            <div class="text-sm text-gray-300">
              Column <span class="font-mono text-red-300">email</span> contains personally identifiable information.
            </div>
            <div class="text-xs text-gray-500">
              Consider masking or excluding this column from your query.
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-2">Suggested Fix</div>
          <div class="font-mono text-xs text-green-300 bg-black/30 p-2 rounded">
            HASH(email) AS email_masked
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-green-500/30">
          <div class="flex items-center space-x-2 text-green-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">One-Click Fix</span>
          </div>
          <p class="text-xs text-gray-400">
            Click "Apply fix" to automatically update your query with the safe alternative.
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- This query contains PII columns\n\nSELECT \n  customer_id,\n  email,\n  name,\n  segment\nFROM \n  customers\nWHERE \n  segment = \'Enterprise\'',
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'customers', confidence: 95, reason: 'Already in query' }
      ],
      joinPaths: [],
      warnings: [
        { id: 'pii-email', type: 'pii', title: 'PII Column: email', message: 'The column "email" contains personally identifiable information.', suggestion: 'HASH(email) AS email_masked' },
        { id: 'pii-name', type: 'pii', title: 'PII Column: name', message: 'The column "name" contains personally identifiable information.', suggestion: 'INITCAP(SUBSTRING(name, 1, 1)) || \'***\' AS name_masked' }
      ]
    },
    highlights: ['.warnings-panel'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 9: Performance Warnings
  // ==========================================================================
  {
    id: 'performance-warnings',
    title: 'Performance Warnings',
    featureLabel: 'Warnings',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Get alerts about <span class="text-amber-400 font-medium">potential performance issues</span> before running expensive queries.
        </p>

        <div class="glass rounded-lg p-4 border border-amber-500/30">
          <div class="flex items-center space-x-2 mb-3">
            <svg class="w-5 h-5 text-amber-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
            </svg>
            <span class="font-medium text-amber-400">Large Table Scan</span>
          </div>
          <div class="space-y-2">
            <div class="text-sm text-gray-300">
              Table <span class="font-mono text-amber-300">user_activity</span> has <span class="text-white font-medium">2.4M rows</span>.
            </div>
            <div class="text-xs text-gray-500">
              Consider adding a WHERE clause to filter results.
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-2">Common Performance Issues</div>
          <ul class="space-y-1 text-xs text-gray-400">
            <li class="flex items-start space-x-2">
              <span class="text-amber-400">•</span>
              <span>Full table scans on large tables</span>
            </li>
            <li class="flex items-start space-x-2">
              <span class="text-amber-400">•</span>
              <span>Missing date range filters</span>
            </li>
            <li class="flex items-start space-x-2">
              <span class="text-amber-400">•</span>
              <span>SELECT * without LIMIT</span>
            </li>
            <li class="flex items-start space-x-2">
              <span class="text-amber-400">•</span>
              <span>Cross joins without conditions</span>
            </li>
          </ul>
        </div>

        <div class="glass rounded-lg p-3 border border-cyan-500/30">
          <div class="flex items-center space-x-2 text-cyan-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">Tip</span>
          </div>
          <p class="text-xs text-gray-400">
            Tables containing date/timestamp columns will suggest adding a date filter for better performance.
          </p>
        </div>
      </div>
    `,
    editorState: {
      sql: '-- This query scans a large table without filters\n\nSELECT \n  *\nFROM \n  user_activity',
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'user_activity', confidence: 95, reason: 'Already in query' }
      ],
      joinPaths: [],
      warnings: [
        { id: 'perf-scan', type: 'performance', title: 'Large Table Scan', message: 'Table "user_activity" has 2,400,000 rows. Consider adding a WHERE clause.', suggestion: null },
        { id: 'perf-date', type: 'performance', title: 'Consider Date Filter', message: 'This table contains date columns. Adding a date filter can improve performance.', suggestion: null }
      ]
    },
    highlights: ['.warnings-panel'],
    showDisambiguation: false,
    mockResults: null
  },

  // ==========================================================================
  // Step 10: Running and Viewing Results
  // ==========================================================================
  {
    id: 'run-query',
    title: 'Running Your Query',
    featureLabel: 'Execution',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Click <span class="text-green-400 font-medium">Run Query</span> to execute and see results in the formatted table below.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Sample Results</div>
          <div class="overflow-x-auto">
            <table class="w-full text-xs">
              <thead>
                <tr class="text-left text-gray-500">
                  <th class="pb-2 pr-4">segment</th>
                  <th class="pb-2 pr-4">total_arr</th>
                  <th class="pb-2">customer_count</th>
                </tr>
              </thead>
              <tbody class="font-mono text-gray-300">
                <tr class="border-t border-white/10">
                  <td class="py-2 pr-4">Enterprise</td>
                  <td class="py-2 pr-4 text-green-400">$2,450,000</td>
                  <td class="py-2">124</td>
                </tr>
                <tr class="border-t border-white/10">
                  <td class="py-2 pr-4">SMB</td>
                  <td class="py-2 pr-4 text-green-400">$890,000</td>
                  <td class="py-2">456</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-green-500/30">
          <div class="flex items-center space-x-2 text-green-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
            </svg>
            <span class="font-medium">Execution Time</span>
          </div>
          <p class="text-xs text-gray-400">
            Query execution time is displayed after results load, helping you identify slow queries.
          </p>
        </div>

        <div class="glass rounded-lg p-4 bg-gradient-to-br from-indigo-500/10 to-purple-500/10 border border-indigo-500/30">
          <div class="flex items-center space-x-3 mb-3">
            <div class="w-10 h-10 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M14 5l7 7m0 0l-7 7m7-7H3"/>
              </svg>
            </div>
            <div>
              <div class="font-medium">Ready to Explore?</div>
              <div class="text-xs text-gray-400">Switch to Explore mode to try all features freely.</div>
            </div>
          </div>
        </div>
      </div>
    `,
    editorState: {
      sql: `-- Complete query ready to run

SELECT
  c.segment,
  SUM(s.arr) as total_arr,
  COUNT(DISTINCT c.customer_id) as customer_count
FROM
  subscriptions s
  INNER JOIN customers c ON s.customer_id = c.customer_id
WHERE
  s.status = 'active'
GROUP BY
  c.segment
ORDER BY
  total_arr DESC`,
      readOnly: true
    },
    assistantState: {
      role: 'SALES',
      suggestedTables: [
        { name: 'subscriptions', confidence: 95, reason: 'Already in query' },
        { name: 'customers', confidence: 95, reason: 'Already in query' }
      ],
      joinPaths: [
        { from: 'subscriptions', to: 'customers', condition: 'subscriptions.customer_id = customers.customer_id', confidence: 99, joinType: 'INNER' }
      ],
      warnings: []
    },
    highlights: ['#run-button'],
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
