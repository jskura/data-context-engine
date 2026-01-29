/**
 * NL2SQL Walkthrough Steps - 12 step narrative for the NL2SQL demo
 *
 * Each step defines:
 * - title: Step heading
 * - stageLabel: Which pipeline stage is active
 * - content: HTML content for the tour panel
 * - pipelineState: State of each pipeline stage (pending, active, complete)
 * - showRoleComparison: Whether to show the Finance/Sales comparison
 * - showGraphPath: Whether to show the graph traversal visualization
 * - example: Which NL2SQL example to use
 * - roleData: What data to show in each role column
 */

const NL2SQL_STEPS = [
  // ==========================================================================
  // Step 1: The Question
  // ==========================================================================
  {
    id: 'question',
    title: 'A Simple Question',
    stageLabel: 'Question',
    content: `
      <div class="space-y-4">
        <div class="text-center py-4">
          <div class="text-4xl mb-4">?</div>
          <p class="text-2xl font-light text-gray-200 mb-2">"What's our revenue?"</p>
          <p class="text-sm text-gray-500">Seems simple enough...</p>
        </div>

        <p class="text-gray-400">
          This is one of the most common business questions. But to an NL2SQL system, it's <span class="text-white font-medium">deeply ambiguous</span>.
        </p>

        <div class="glass rounded-lg p-3 border border-amber-500/30">
          <div class="flex items-center space-x-2 text-amber-400 text-sm mb-2">
            <svg class="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
            </svg>
            <span class="font-medium">The Challenge</span>
          </div>
          <p class="text-xs text-gray-400">
            Without context, this question could generate 5 completely different SQL queries - all technically correct!
          </p>
        </div>
      </div>
    `,
    pipelineState: {
      question: 'active',
      parse: 'pending',
      disambiguate: 'pending',
      traverse: 'pending',
      sql: 'pending'
    },
    showRoleComparison: false,
    showGraphPath: false,
    example: 'revenue'
  },

  // ==========================================================================
  // Step 2: Parsing
  // ==========================================================================
  {
    id: 'parse',
    title: 'Understanding Intent',
    stageLabel: 'Parse',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The system extracts <span class="text-purple-400 font-medium">business concepts</span> from the natural language question.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Extracted Concepts</div>
          <div class="space-y-3">
            <div class="flex items-center justify-between">
              <span class="text-gray-400">Metric:</span>
              <span class="text-purple-400 font-mono">revenue</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-gray-400">Aggregation:</span>
              <span class="text-purple-400 font-mono">SUM (implicit)</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-gray-400">Timeframe:</span>
              <span class="text-purple-400 font-mono">current (implicit)</span>
            </div>
          </div>
        </div>

        <p class="text-sm text-gray-500">
          The parser identifies that "revenue" is a <span class="text-white">metric</span> that needs to be summed, but the exact definition isn't clear yet.
        </p>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'active',
      disambiguate: 'pending',
      traverse: 'pending',
      sql: 'pending'
    },
    showRoleComparison: false,
    showGraphPath: false,
    example: 'revenue'
  },

  // ==========================================================================
  // Step 3: The Ambiguity Problem
  // ==========================================================================
  {
    id: 'ambiguity',
    title: '5 Valid Interpretations',
    stageLabel: 'Disambiguate',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The term <span class="text-pink-400 font-medium">"revenue"</span> maps to 5 different interpretations in our data:
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-cyan-500/20 flex items-center justify-center text-cyan-400 text-sm">$</div>
            <div>
              <div class="font-medium text-sm">Gross Revenue</div>
              <div class="text-xs text-gray-500">orders.gross_amount</div>
            </div>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-green-500/20 flex items-center justify-center text-green-400 text-sm">$</div>
            <div>
              <div class="font-medium text-sm">Net Revenue</div>
              <div class="text-xs text-gray-500">orders.net_amount</div>
            </div>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-purple-500/20 flex items-center justify-center text-purple-400 text-sm">$</div>
            <div>
              <div class="font-medium text-sm">Recognized Revenue</div>
              <div class="text-xs text-gray-500">fct_revenue.recognized_amount</div>
            </div>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-pink-500/20 flex items-center justify-center text-pink-400 text-sm">$</div>
            <div>
              <div class="font-medium text-sm">ARR</div>
              <div class="text-xs text-gray-500">subscriptions.arr</div>
            </div>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-amber-500/20 flex items-center justify-center text-amber-400 text-sm">$</div>
            <div>
              <div class="font-medium text-sm">MRR</div>
              <div class="text-xs text-gray-500">subscriptions.mrr</div>
            </div>
          </div>
        </div>

        <p class="text-sm text-gray-500 pt-2">
          Without context, which one should we choose?
        </p>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'active',
      traverse: 'pending',
      sql: 'pending'
    },
    showRoleComparison: false,
    showGraphPath: false,
    example: 'revenue'
  },

  // ==========================================================================
  // Step 4: Enter User Context
  // ==========================================================================
  {
    id: 'context',
    title: 'Who\'s Asking Matters',
    stageLabel: 'Disambiguate',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The <span class="text-white font-medium">Context Engine</span> resolves ambiguity using the requester's role and history.
        </p>

        <div class="grid grid-cols-2 gap-3">
          <div class="glass rounded-lg p-3 text-center border border-cyan-500/30">
            <div class="w-10 h-10 mx-auto mb-2 rounded-lg bg-cyan-500/20 flex items-center justify-center">
              <svg class="w-5 h-5 text-cyan-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
              </svg>
            </div>
            <div class="text-sm font-medium text-cyan-400">Finance</div>
            <div class="text-xs text-gray-500">GAAP metrics</div>
          </div>

          <div class="glass rounded-lg p-3 text-center border border-purple-500/30">
            <div class="w-10 h-10 mx-auto mb-2 rounded-lg bg-purple-500/20 flex items-center justify-center">
              <svg class="w-5 h-5 text-purple-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"/>
              </svg>
            </div>
            <div class="text-sm font-medium text-purple-400">Sales</div>
            <div class="text-xs text-gray-500">ARR/Pipeline</div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-indigo-500/30">
          <div class="flex items-center space-x-2 text-xs text-indigo-400 mb-2">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">Key Insight</span>
          </div>
          <p class="text-xs text-gray-400">
            The same question asked by different roles should return fundamentally different SQL - both correct for their context.
          </p>
        </div>

        <p class="text-sm text-gray-500">
          Let's see how Finance and Sales interpret this differently...
        </p>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'active',
      traverse: 'pending',
      sql: 'pending'
    },
    showRoleComparison: false,
    showGraphPath: false,
    example: 'revenue'
  },

  // ==========================================================================
  // Step 5: Finance Perspective
  // ==========================================================================
  {
    id: 'finance',
    title: 'Finance: Recognized Revenue',
    stageLabel: 'Disambiguate',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          For Finance, "revenue" means <span class="text-cyan-400 font-medium">Recognized Revenue</span> - the GAAP-compliant measure.
        </p>

        <div class="glass rounded-lg p-4 border border-cyan-500/30">
          <div class="text-xs text-gray-500 mb-2">Why this interpretation?</div>
          <ul class="space-y-2 text-sm text-gray-400">
            <li class="flex items-start space-x-2">
              <svg class="w-4 h-4 text-cyan-400 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
              </svg>
              <span>Finance needs revenue that's been <span class="text-white">earned and can be reported</span></span>
            </li>
            <li class="flex items-start space-x-2">
              <svg class="w-4 h-4 text-cyan-400 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
              </svg>
              <span>Default timeframe: <span class="text-white">Fiscal quarter</span></span>
            </li>
            <li class="flex items-start space-x-2">
              <svg class="w-4 h-4 text-cyan-400 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
              </svg>
              <span>Source: <span class="text-cyan-400 font-mono">fct_revenue</span> fact table</span>
            </li>
          </ul>
        </div>

        <p class="text-xs text-gray-500">
          Look at the <span class="text-cyan-400">Finance column</span> on the left to see the interpretation details.
        </p>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'active',
      traverse: 'pending',
      sql: 'pending'
    },
    showRoleComparison: true,
    showGraphPath: false,
    example: 'revenue',
    roleData: {
      finance: { show: true, showSql: false },
      sales: { show: false, showSql: false }
    }
  },

  // ==========================================================================
  // Step 6: Sales Perspective
  // ==========================================================================
  {
    id: 'sales',
    title: 'Sales: ARR',
    stageLabel: 'Disambiguate',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          For Sales, "revenue" means <span class="text-purple-400 font-medium">ARR (Annual Recurring Revenue)</span> - the forecasting measure.
        </p>

        <div class="glass rounded-lg p-4 border border-purple-500/30">
          <div class="text-xs text-gray-500 mb-2">Why this interpretation?</div>
          <ul class="space-y-2 text-sm text-gray-400">
            <li class="flex items-start space-x-2">
              <svg class="w-4 h-4 text-purple-400 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
              </svg>
              <span>Sales tracks <span class="text-white">recurring revenue for quotas</span></span>
            </li>
            <li class="flex items-start space-x-2">
              <svg class="w-4 h-4 text-purple-400 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
              </svg>
              <span>Default filter: <span class="text-white">Active subscriptions</span></span>
            </li>
            <li class="flex items-start space-x-2">
              <svg class="w-4 h-4 text-purple-400 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
              </svg>
              <span>Source: <span class="text-purple-400 font-mono">fct_arr</span> fact table</span>
            </li>
          </ul>
        </div>

        <p class="text-xs text-gray-500">
          Notice how the <span class="text-purple-400">Sales column</span> shows a completely different path!
        </p>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'complete',
      traverse: 'pending',
      sql: 'pending'
    },
    showRoleComparison: true,
    showGraphPath: false,
    example: 'revenue',
    roleData: {
      finance: { show: true, showSql: false },
      sales: { show: true, showSql: false }
    }
  },

  // ==========================================================================
  // Step 7: Graph Traversal
  // ==========================================================================
  {
    id: 'traverse',
    title: 'Following the Path',
    stageLabel: 'Traverse',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Now the engine traverses the <span class="text-amber-400 font-medium">knowledge graph</span> to find the right tables and joins.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3">Graph Layers Traversed</div>
          <div class="space-y-2">
            <div class="flex items-center space-x-3">
              <span class="layer-badge business">Business</span>
              <span class="text-sm text-gray-400">→ term_revenue</span>
            </div>
            <div class="flex items-center space-x-3">
              <span class="layer-badge semantic">Semantic</span>
              <span class="text-sm text-gray-400">→ metric definition</span>
            </div>
            <div class="flex items-center space-x-3">
              <span class="layer-badge logical">Logical</span>
              <span class="text-sm text-gray-400">→ fact table</span>
            </div>
            <div class="flex items-center space-x-3">
              <span class="layer-badge physical">Physical</span>
              <span class="text-sm text-gray-400">→ source tables</span>
            </div>
          </div>
        </div>

        <p class="text-sm text-gray-500">
          Watch the path below - each node lights up as the graph is traversed.
        </p>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'complete',
      traverse: 'active',
      sql: 'pending'
    },
    showRoleComparison: true,
    showGraphPath: true,
    example: 'revenue',
    roleData: {
      finance: { show: true, showSql: false },
      sales: { show: true, showSql: false }
    },
    animatePath: true
  },

  // ==========================================================================
  // Step 8: SQL Generation (Finance)
  // ==========================================================================
  {
    id: 'sql-finance',
    title: 'Building the Query',
    stageLabel: 'SQL',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The Finance path generates SQL that queries <span class="text-cyan-400 font-medium">recognized revenue</span> with fiscal quarter filtering.
        </p>

        <div class="glass rounded-lg p-4 border border-cyan-500/30">
          <div class="text-xs text-gray-500 mb-2">Query Components</div>
          <ul class="space-y-2 text-sm">
            <li class="flex items-center space-x-2">
              <span class="text-cyan-400 font-mono text-xs">SUM()</span>
              <span class="text-gray-400">Aggregation from metric definition</span>
            </li>
            <li class="flex items-center space-x-2">
              <span class="text-cyan-400 font-mono text-xs">fct_revenue</span>
              <span class="text-gray-400">Table from graph traversal</span>
            </li>
            <li class="flex items-center space-x-2">
              <span class="text-cyan-400 font-mono text-xs">DATE_TRUNC</span>
              <span class="text-gray-400">Finance default: fiscal quarter</span>
            </li>
          </ul>
        </div>

        <p class="text-xs text-gray-500">
          See the complete SQL in the <span class="text-cyan-400">Finance column</span>.
        </p>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'complete',
      traverse: 'complete',
      sql: 'active'
    },
    showRoleComparison: true,
    showGraphPath: true,
    example: 'revenue',
    roleData: {
      finance: { show: true, showSql: true },
      sales: { show: true, showSql: false }
    }
  },

  // ==========================================================================
  // Step 9: SQL Generation (Sales)
  // ==========================================================================
  {
    id: 'sql-sales',
    title: 'Different Path, Different SQL',
    stageLabel: 'SQL',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The Sales path generates completely <span class="text-purple-400 font-medium">different SQL</span> - querying ARR with status filtering.
        </p>

        <div class="glass rounded-lg p-4 border border-purple-500/30">
          <div class="text-xs text-gray-500 mb-2">Key Differences</div>
          <ul class="space-y-2 text-sm">
            <li class="flex items-center space-x-2">
              <span class="w-2 h-2 rounded-full bg-purple-400"></span>
              <span class="text-gray-400">Different table: <span class="text-purple-400 font-mono">fct_arr</span></span>
            </li>
            <li class="flex items-center space-x-2">
              <span class="w-2 h-2 rounded-full bg-purple-400"></span>
              <span class="text-gray-400">Different column: <span class="text-purple-400 font-mono">arr</span></span>
            </li>
            <li class="flex items-center space-x-2">
              <span class="w-2 h-2 rounded-full bg-purple-400"></span>
              <span class="text-gray-400">Different filter: <span class="text-purple-400 font-mono">status='active'</span></span>
            </li>
          </ul>
        </div>

        <p class="text-xs text-gray-500">
          Compare the two SQL queries side by side!
        </p>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'complete',
      traverse: 'complete',
      sql: 'active'
    },
    showRoleComparison: true,
    showGraphPath: true,
    example: 'revenue',
    roleData: {
      finance: { show: true, showSql: true },
      sales: { show: true, showSql: true }
    }
  },

  // ==========================================================================
  // Step 10: The Comparison
  // ==========================================================================
  {
    id: 'comparison',
    title: 'Same Question, Right Answers',
    stageLabel: 'Complete',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          <span class="text-white font-medium">Both queries are correct</span> - they just serve different business needs.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3">What Made the Difference</div>
          <div class="space-y-3">
            <div class="flex items-center justify-between text-sm">
              <span class="text-gray-400">Finance</span>
              <span class="text-cyan-400">Recognized Revenue</span>
            </div>
            <div class="flex items-center justify-between text-sm">
              <span class="text-gray-400">Sales</span>
              <span class="text-purple-400">ARR</span>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-green-500/30">
          <div class="flex items-center space-x-2 text-green-400 text-sm mb-2">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">The Power of Context</span>
          </div>
          <p class="text-xs text-gray-400">
            No need to ask clarifying questions - the system knew what each user meant based on their role context.
          </p>
        </div>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'complete',
      traverse: 'complete',
      sql: 'complete'
    },
    showRoleComparison: true,
    showGraphPath: true,
    example: 'revenue',
    roleData: {
      finance: { show: true, showSql: true },
      sales: { show: true, showSql: true }
    }
  },

  // ==========================================================================
  // Step 11: Complex Example Preview
  // ==========================================================================
  {
    id: 'complex',
    title: 'Beyond Simple Questions',
    stageLabel: 'Advanced',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The engine handles <span class="text-white font-medium">multi-term disambiguation</span> too:
        </p>

        <div class="glass rounded-lg p-4">
          <p class="text-lg font-light text-gray-200 mb-4">"Show me top customers by product category with their churn risk"</p>
          <div class="space-y-2">
            <div class="flex items-center space-x-2">
              <span class="text-xs px-2 py-1 rounded bg-pink-500/20 text-pink-400">top</span>
              <span class="text-xs text-gray-500">by revenue? orders? growth?</span>
            </div>
            <div class="flex items-center space-x-2">
              <span class="text-xs px-2 py-1 rounded bg-pink-500/20 text-pink-400">customers</span>
              <span class="text-xs text-gray-500">accounts? organizations? users?</span>
            </div>
            <div class="flex items-center space-x-2">
              <span class="text-xs px-2 py-1 rounded bg-pink-500/20 text-pink-400">churn</span>
              <span class="text-xs text-gray-500">logo? revenue? gross? net?</span>
            </div>
          </div>
        </div>

        <p class="text-sm text-gray-500">
          Each ambiguous term is resolved independently based on the same role context.
        </p>
      </div>
    `,
    pipelineState: {
      question: 'active',
      parse: 'pending',
      disambiguate: 'pending',
      traverse: 'pending',
      sql: 'pending'
    },
    showRoleComparison: false,
    showGraphPath: false,
    example: null
  },

  // ==========================================================================
  // Step 12: Try It Yourself
  // ==========================================================================
  {
    id: 'explore',
    title: 'Try It Yourself',
    stageLabel: 'Explore',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Switch to <span class="text-white font-medium">Explore mode</span> to try different questions and see how context changes the SQL.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3">Example Questions</div>
          <div class="space-y-2">
            <div class="text-sm text-gray-400">"What's our churn rate?"</div>
            <div class="text-sm text-gray-400">"Show me top customers"</div>
            <div class="text-sm text-gray-400">"What's our growth this quarter?"</div>
            <div class="text-sm text-gray-400">"How many active users?"</div>
            <div class="text-sm text-gray-400">"What's our margin?"</div>
          </div>
        </div>

        <div class="glass rounded-lg p-4 border border-indigo-500/30">
          <div class="flex items-center space-x-3">
            <div class="w-10 h-10 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M14 5l7 7m0 0l-7 7m7-7H3"/>
              </svg>
            </div>
            <div>
              <div class="font-medium">Ready to explore?</div>
              <div class="text-sm text-gray-400">Click "Explore" in the top nav.</div>
            </div>
          </div>
        </div>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'complete',
      traverse: 'complete',
      sql: 'complete'
    },
    showRoleComparison: false,
    showGraphPath: false,
    example: null
  }
];

// Make available globally
window.NL2SQL_STEPS = NL2SQL_STEPS;
