/**
 * NL2SQL Walkthrough Steps - 12 step narrative for the NL2SQL demo
 *
 * This demo shows how a complex business question requiring 4+ table joins
 * is resolved through graph traversal, where the join paths are discovered
 * from USAGE PATTERNS (query logs), not just foreign key relationships.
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
  // Step 1: The Complex Question
  // ==========================================================================
  {
    id: 'question',
    title: 'A "Simple" Business Question',
    stageLabel: 'Question',
    content: `
      <div class="space-y-4">
        <div class="text-center py-4">
          <p class="text-xl font-light text-gray-200 mb-2 leading-relaxed">"Show me revenue by customer segment with engagement and satisfaction"</p>
          <p class="text-sm text-gray-500">Sounds straightforward...</p>
        </div>

        <div class="glass rounded-lg p-3 border border-amber-500/30">
          <div class="flex items-center space-x-2 text-amber-400 text-sm mb-2">
            <svg class="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
            </svg>
            <span class="font-medium">The Hidden Complexity</span>
          </div>
          <p class="text-xs text-gray-400">
            This question requires <span class="text-white">4 different tables</span> - and the joins between them aren't obvious from schema alone.
          </p>
        </div>

        <div class="space-y-2 text-sm">
          <div class="flex items-center space-x-2 text-gray-400">
            <span class="text-amber-400">?</span>
            <span>"Revenue" - Which table? Which metric?</span>
          </div>
          <div class="flex items-center space-x-2 text-gray-400">
            <span class="text-amber-400">?</span>
            <span>"Engagement" - How do we measure this?</span>
          </div>
          <div class="flex items-center space-x-2 text-gray-400">
            <span class="text-amber-400">?</span>
            <span>"Satisfaction" - CSAT? NPS? Where is it?</span>
          </div>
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
    example: 'revenueBySegment'
  },

  // ==========================================================================
  // Step 2: Parsing - Extract Multiple Concepts
  // ==========================================================================
  {
    id: 'parse',
    title: 'Extracting Multiple Concepts',
    stageLabel: 'Parse',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The parser identifies <span class="text-purple-400 font-medium">three separate metrics</span> and a dimension from the question.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Extracted Concepts</div>
          <div class="space-y-3">
            <div class="flex items-center justify-between">
              <span class="text-gray-400">Metrics:</span>
              <div class="flex space-x-2">
                <span class="text-purple-400 font-mono text-xs px-2 py-1 bg-purple-500/10 rounded">revenue</span>
                <span class="text-purple-400 font-mono text-xs px-2 py-1 bg-purple-500/10 rounded">engagement</span>
                <span class="text-purple-400 font-mono text-xs px-2 py-1 bg-purple-500/10 rounded">satisfaction</span>
              </div>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-gray-400">Dimension:</span>
              <span class="text-cyan-400 font-mono text-xs px-2 py-1 bg-cyan-500/10 rounded">customer segment</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-gray-400">Aggregations:</span>
              <span class="text-purple-400 font-mono">SUM, AVG</span>
            </div>
          </div>
        </div>

        <p class="text-sm text-gray-500">
          Each metric maps to <span class="text-white">different tables</span> - we'll need to join them intelligently.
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
    example: 'revenueBySegment'
  },

  // ==========================================================================
  // Step 3: The Ambiguity Problem
  // ==========================================================================
  {
    id: 'ambiguity',
    title: 'Multiple Ambiguous Terms',
    stageLabel: 'Disambiguate',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          <span class="text-pink-400 font-medium">Each term</span> has multiple valid interpretations:
        </p>

        <div class="space-y-3">
          <div class="glass rounded-lg p-3">
            <div class="text-sm font-medium text-pink-400 mb-2">"Revenue"</div>
            <div class="flex flex-wrap gap-1">
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">Recognized</span>
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">ARR</span>
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">Gross</span>
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">Net</span>
            </div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="text-sm font-medium text-pink-400 mb-2">"Engagement"</div>
            <div class="flex flex-wrap gap-1">
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">Login frequency</span>
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">Feature usage</span>
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">Session time</span>
            </div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="text-sm font-medium text-pink-400 mb-2">"Satisfaction"</div>
            <div class="flex flex-wrap gap-1">
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">CSAT score</span>
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">NPS</span>
              <span class="text-xs px-2 py-1 rounded bg-white/5 text-gray-400">Resolution time</span>
            </div>
          </div>
        </div>

        <p class="text-xs text-gray-500">
          That's <span class="text-white">4 × 3 × 3 = 36</span> possible query combinations!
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
    example: 'revenueBySegment'
  },

  // ==========================================================================
  // Step 4: Role Context Resolution
  // ==========================================================================
  {
    id: 'context',
    title: 'Role-Based Resolution',
    stageLabel: 'Disambiguate',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The graph resolves each term based on the <span class="text-white font-medium">requester's role</span>:
        </p>

        <div class="grid grid-cols-2 gap-3">
          <div class="glass rounded-lg p-3 text-center border border-cyan-500/30">
            <div class="text-sm font-medium text-cyan-400 mb-2">Finance</div>
            <div class="space-y-1 text-xs text-gray-400">
              <div>Revenue → <span class="text-cyan-300">Recognized</span></div>
              <div>Engagement → <span class="text-cyan-300">Feature usage</span></div>
              <div>Satisfaction → <span class="text-cyan-300">CSAT score</span></div>
            </div>
          </div>

          <div class="glass rounded-lg p-3 text-center border border-purple-500/30">
            <div class="text-sm font-medium text-purple-400 mb-2">Sales</div>
            <div class="space-y-1 text-xs text-gray-400">
              <div>Revenue → <span class="text-purple-300">ARR</span></div>
              <div>Engagement → <span class="text-purple-300">Activity score</span></div>
              <div>Satisfaction → <span class="text-purple-300">CSAT + churn risk</span></div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-indigo-500/30">
          <div class="flex items-center space-x-2 text-xs text-indigo-400 mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">Key Insight</span>
          </div>
          <p class="text-xs text-gray-400">
            Sales gets an <span class="text-white">extra column</span> - "at_risk_arr" - because their context includes churn prediction.
          </p>
        </div>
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
    example: 'revenueBySegment'
  },

  // ==========================================================================
  // Step 5: The Tables We Need
  // ==========================================================================
  {
    id: 'tables',
    title: 'Four Tables Required',
    stageLabel: 'Traverse',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          To answer this question, we need data from <span class="text-amber-400 font-medium">4 different tables</span>:
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-pink-500/20 flex items-center justify-center text-pink-400 text-xs font-bold">1</div>
            <div>
              <div class="font-mono text-sm text-pink-400">fct_revenue / fct_arr</div>
              <div class="text-xs text-gray-500">Revenue numbers</div>
            </div>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-pink-500/20 flex items-center justify-center text-pink-400 text-xs font-bold">2</div>
            <div>
              <div class="font-mono text-sm text-pink-400">dim_customers</div>
              <div class="text-xs text-gray-500">Segment information</div>
            </div>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-cyan-500/20 flex items-center justify-center text-cyan-400 text-xs font-bold">3</div>
            <div>
              <div class="font-mono text-sm text-cyan-400">user_activity</div>
              <div class="text-xs text-gray-500">Engagement signals</div>
            </div>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-cyan-500/20 flex items-center justify-center text-cyan-400 text-xs font-bold">4</div>
            <div>
              <div class="font-mono text-sm text-cyan-400">support_tickets</div>
              <div class="text-xs text-gray-500">Satisfaction scores</div>
            </div>
          </div>
        </div>

        <p class="text-xs text-gray-500">
          But here's the problem: tables 3 & 4 have <span class="text-white">no direct FK relationship</span> to the revenue tables!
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
    showRoleComparison: false,
    showGraphPath: false,
    example: 'revenueBySegment'
  },

  // ==========================================================================
  // Step 6: Non-Obvious Joins - The Graph's Value
  // ==========================================================================
  {
    id: 'usage-patterns',
    title: 'Usage-Discovered Joins',
    stageLabel: 'Traverse',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The knowledge graph learned from <span class="text-amber-400 font-medium">query logs</span> that these tables are frequently joined together:
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="font-mono text-xs text-pink-400">fct_revenue ↔ user_activity</span>
              <span class="text-xs px-2 py-0.5 rounded bg-green-500/20 text-green-400">85% confidence</span>
            </div>
            <div class="text-xs text-gray-500">"Revenue queries often analyze engagement patterns"</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="font-mono text-xs text-pink-400">dim_customers ↔ support_tickets</span>
              <span class="text-xs px-2 py-0.5 rounded bg-green-500/20 text-green-400">78% confidence</span>
            </div>
            <div class="text-xs text-gray-500">"Segmentation queries include support metrics"</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="font-mono text-xs text-pink-400">fct_arr ↔ support_tickets</span>
              <span class="text-xs px-2 py-0.5 rounded bg-green-500/20 text-green-400">76% confidence</span>
            </div>
            <div class="text-xs text-gray-500">"Churn models combine ARR with support history"</div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-indigo-500/30">
          <p class="text-xs text-indigo-400">
            <span class="font-medium">QUERIED_TOGETHER</span> relationships are learned from thousands of actual queries - not schema design.
          </p>
        </div>
      </div>
    `,
    pipelineState: {
      question: 'complete',
      parse: 'complete',
      disambiguate: 'complete',
      traverse: 'active',
      sql: 'pending'
    },
    showRoleComparison: false,
    showGraphPath: true,
    example: 'revenueBySegment',
    animatePath: true
  },

  // ==========================================================================
  // Step 7: Finance SQL Generation
  // ==========================================================================
  {
    id: 'sql-finance',
    title: 'Finance: Complex Query Built',
    stageLabel: 'SQL',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The Finance query joins <span class="text-cyan-400 font-medium">4 tables with 2 subqueries</span>:
        </p>

        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-2">Query Components</div>
          <div class="space-y-2 text-xs">
            <div class="flex items-start space-x-2">
              <span class="text-cyan-400">•</span>
              <span class="text-gray-400"><span class="text-white">fct_revenue</span> - recognized revenue amounts</span>
            </div>
            <div class="flex items-start space-x-2">
              <span class="text-cyan-400">•</span>
              <span class="text-gray-400"><span class="text-white">dim_customers</span> - segment & industry</span>
            </div>
            <div class="flex items-start space-x-2">
              <span class="text-cyan-400">•</span>
              <span class="text-gray-400"><span class="text-white">user_activity</span> subquery - engagement score</span>
            </div>
            <div class="flex items-start space-x-2">
              <span class="text-cyan-400">•</span>
              <span class="text-gray-400"><span class="text-white">support_tickets</span> subquery - CSAT average</span>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-cyan-500/30">
          <div class="text-xs text-cyan-400 mb-1">Join Strategy</div>
          <p class="text-xs text-gray-400">
            LEFT JOINs used for engagement & satisfaction to avoid excluding customers without activity data.
          </p>
        </div>

        <p class="text-xs text-gray-500">
          See the full SQL in the <span class="text-cyan-400">Finance column</span> →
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
    example: 'revenueBySegment',
    roleData: {
      finance: { show: true, showSql: true },
      sales: { show: true, showSql: false }
    }
  },

  // ==========================================================================
  // Step 8: Sales SQL Generation
  // ==========================================================================
  {
    id: 'sql-sales',
    title: 'Sales: Different Query, Same Tables',
    stageLabel: 'SQL',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Sales gets a <span class="text-purple-400 font-medium">different query</span> with an extra calculated column:
        </p>

        <div class="glass rounded-lg p-3 border border-purple-500/30">
          <div class="text-xs text-gray-500 mb-2">Key Differences</div>
          <div class="space-y-2 text-xs">
            <div class="flex items-center space-x-2">
              <span class="w-2 h-2 rounded-full bg-purple-400"></span>
              <span class="text-gray-400">Uses <span class="text-purple-400 font-mono">fct_arr</span> instead of fct_revenue</span>
            </div>
            <div class="flex items-center space-x-2">
              <span class="w-2 h-2 rounded-full bg-purple-400"></span>
              <span class="text-gray-400">Filters on <span class="text-purple-400 font-mono">status = 'active'</span></span>
            </div>
            <div class="flex items-center space-x-2">
              <span class="w-2 h-2 rounded-full bg-purple-400"></span>
              <span class="text-gray-400">Adds <span class="text-purple-400 font-mono">at_risk_arr</span> column</span>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-1">The at_risk_arr Column</div>
          <p class="text-xs text-gray-400">
            Sales context automatically includes churn risk calculation: low engagement (<30) + poor satisfaction (<3) flags revenue at risk.
          </p>
        </div>

        <p class="text-xs text-gray-500">
          Compare both queries side by side →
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
    example: 'revenueBySegment',
    roleData: {
      finance: { show: true, showSql: true },
      sales: { show: true, showSql: true }
    }
  },

  // ==========================================================================
  // Step 9: Graph Traversal Detail
  // ==========================================================================
  {
    id: 'traversal-detail',
    title: 'The Graph Traversal',
    stageLabel: 'Complete',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The graph traversed <span class="text-amber-400 font-medium">5 relationship types</span> to build this query:
        </p>

        <div class="space-y-2 text-xs">
          <div class="glass rounded-lg p-2 flex items-center space-x-2">
            <span class="layer-badge business">Business</span>
            <span class="text-gray-400">→</span>
            <span class="layer-badge semantic">Semantic</span>
            <span class="text-gray-500 ml-auto">MATERIALIZES</span>
          </div>

          <div class="glass rounded-lg p-2 flex items-center space-x-2">
            <span class="layer-badge semantic">Semantic</span>
            <span class="text-gray-400">→</span>
            <span class="layer-badge logical">Logical</span>
            <span class="text-gray-500 ml-auto">IMPLEMENTS</span>
          </div>

          <div class="glass rounded-lg p-2 flex items-center space-x-2 border border-cyan-500/30">
            <span class="layer-badge logical">Logical</span>
            <span class="text-gray-400">→</span>
            <span class="layer-badge physical">Physical</span>
            <span class="text-cyan-400 ml-auto">QUERIED_TOGETHER</span>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-green-500/30">
          <div class="flex items-center space-x-2 text-green-400 text-xs mb-2">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">The Magic</span>
          </div>
          <p class="text-xs text-gray-400">
            The QUERIED_TOGETHER edges (in cyan) are the non-obvious joins discovered from usage patterns - this is what makes the graph valuable!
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
    example: 'revenueBySegment',
    roleData: {
      finance: { show: true, showSql: true },
      sales: { show: true, showSql: true }
    }
  },

  // ==========================================================================
  // Step 10: What the Graph Provided
  // ==========================================================================
  {
    id: 'value',
    title: 'What the Graph Provided',
    stageLabel: 'Value',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Without the knowledge graph, an LLM would have to <span class="text-white font-medium">guess</span> these decisions:
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3">
            <div class="flex items-center space-x-2 text-xs mb-1">
              <svg class="w-4 h-4 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
              </svg>
              <span class="text-gray-400">Without Graph</span>
            </div>
            <p class="text-xs text-gray-500">
              "I'll join user_activity... but is customer_id the right key? What time range? Do I need a subquery?"
            </p>
          </div>

          <div class="glass rounded-lg p-3 border border-green-500/30">
            <div class="flex items-center space-x-2 text-xs mb-1">
              <svg class="w-4 h-4 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/>
              </svg>
              <span class="text-green-400">With Graph</span>
            </div>
            <p class="text-xs text-gray-400">
              "85% of similar queries join these tables this way - use this proven pattern."
            </p>
          </div>
        </div>

        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-2">Graph Provided:</div>
          <ul class="space-y-1 text-xs text-gray-400">
            <li>✓ Which 4 tables to join</li>
            <li>✓ How to calculate engagement (subquery pattern)</li>
            <li>✓ Role-specific interpretations</li>
            <li>✓ Confidence in each join path</li>
            <li>✓ Extra columns for Sales context</li>
          </ul>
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
    example: 'revenueBySegment'
  },

  // ==========================================================================
  // Step 11: More Complex Examples
  // ==========================================================================
  {
    id: 'more-examples',
    title: 'More Complex Patterns',
    stageLabel: 'Advanced',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The graph handles even more complex questions:
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3">
            <p class="text-sm text-gray-200 mb-2">"Which products drive the most support tickets from enterprise customers?"</p>
            <div class="flex items-center space-x-2 text-xs">
              <span class="text-amber-400">5 tables:</span>
              <span class="text-gray-500">products → orders → customers → support_tickets → dim_customers</span>
            </div>
          </div>

          <div class="glass rounded-lg p-3">
            <p class="text-sm text-gray-200 mb-2">"Show me revenue trend vs engagement trend by cohort"</p>
            <div class="flex items-center space-x-2 text-xs">
              <span class="text-amber-400">4 tables + time series:</span>
              <span class="text-gray-500">Requires temporal joins and cohort logic</span>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-indigo-500/30">
          <p class="text-xs text-indigo-400">
            <span class="font-medium">Key Principle:</span> The graph learns from how people actually query data, building institutional knowledge into the system.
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
    example: null
  },

  // ==========================================================================
  // Step 12: Try It Yourself
  // ==========================================================================
  {
    id: 'explore',
    title: 'Try Different Questions',
    stageLabel: 'Explore',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Switch to <span class="text-white font-medium">Explore mode</span> to see how different questions are resolved.
        </p>

        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3">Compare Complexity</div>
          <div class="space-y-2">
            <div class="flex items-center justify-between text-sm">
              <span class="text-gray-400">"What's our revenue?"</span>
              <span class="text-xs text-gray-500">1 table</span>
            </div>
            <div class="flex items-center justify-between text-sm">
              <span class="text-gray-400">"What's our churn?"</span>
              <span class="text-xs text-gray-500">2-3 tables</span>
            </div>
            <div class="flex items-center justify-between text-sm">
              <span class="text-amber-400">"Revenue by segment with engagement"</span>
              <span class="text-xs text-amber-400">4 tables</span>
            </div>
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
