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
  // Step 2: Parsing - Extract Multiple Concepts with Visual NLP
  // ==========================================================================
  {
    id: 'parse',
    title: 'NLP Concept Extraction',
    stageLabel: 'Parse',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The NLP parser scans the question and extracts <span class="text-purple-400 font-medium">semantic concepts</span>:
        </p>

        <!-- Visual question breakdown -->
        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Question Analysis</div>
          <div class="text-sm leading-relaxed">
            <span class="text-gray-500">"Show me</span>
            <span class="parse-concept metric mx-1">revenue</span>
            <span class="text-gray-500">by</span>
            <span class="parse-concept dimension mx-1">customer segment</span>
            <span class="text-gray-500">with</span>
            <span class="parse-concept metric mx-1">engagement</span>
            <span class="text-gray-500">and</span>
            <span class="parse-concept metric mx-1">satisfaction</span>
            <span class="text-gray-500">"</span>
          </div>
        </div>

        <!-- Extracted structure -->
        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">Extracted Structure</div>
          <div class="space-y-2">
            <div class="flex items-start">
              <span class="text-[10px] uppercase tracking-wider text-gray-600 w-24">Metrics</span>
              <div class="flex flex-wrap gap-1">
                <span class="parse-concept metric">revenue</span>
                <span class="parse-concept metric">engagement</span>
                <span class="parse-concept metric">satisfaction</span>
              </div>
            </div>
            <div class="flex items-start">
              <span class="text-[10px] uppercase tracking-wider text-gray-600 w-24">Dimensions</span>
              <span class="parse-concept dimension">segment</span>
            </div>
            <div class="flex items-start">
              <span class="text-[10px] uppercase tracking-wider text-gray-600 w-24">Aggregation</span>
              <span class="parse-concept aggregation">SUM / AVG</span>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-indigo-500/30">
          <p class="text-xs text-indigo-400">
            <span class="font-medium">3 metrics detected</span> — each will require its own table lookup and potential joins.
          </p>
        </div>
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
  // Step 3: The Ambiguity Problem - Visual Decision Tree
  // ==========================================================================
  {
    id: 'ambiguity',
    title: 'The Disambiguation Challenge',
    stageLabel: 'Disambiguate',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Each extracted concept branches into <span class="text-pink-400 font-medium">multiple valid interpretations</span>:
        </p>

        <!-- Visual disambiguation tree -->
        <div class="glass rounded-lg p-4">
          <div class="space-y-4">
            <!-- Revenue branch -->
            <div>
              <div class="flex items-center space-x-2 mb-2">
                <span class="parse-concept metric">revenue</span>
                <svg class="w-4 h-4 text-pink-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7l5 5m0 0l-5 5"/>
                </svg>
              </div>
              <div class="disambig-branch">
                <div class="disambig-option"><span class="text-xs text-gray-400">Recognized Revenue</span> <span class="text-[10px] text-gray-600 ml-2">→ fct_revenue</span></div>
                <div class="disambig-option"><span class="text-xs text-gray-400">ARR</span> <span class="text-[10px] text-gray-600 ml-2">→ fct_arr</span></div>
                <div class="disambig-option"><span class="text-xs text-gray-400">Gross Revenue</span> <span class="text-[10px] text-gray-600 ml-2">→ orders</span></div>
                <div class="disambig-option"><span class="text-xs text-gray-400">Net Revenue</span> <span class="text-[10px] text-gray-600 ml-2">→ orders</span></div>
              </div>
            </div>

            <!-- Engagement branch -->
            <div>
              <div class="flex items-center space-x-2 mb-2">
                <span class="parse-concept metric">engagement</span>
                <svg class="w-4 h-4 text-pink-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7l5 5m0 0l-5 5"/>
                </svg>
              </div>
              <div class="disambig-branch">
                <div class="disambig-option"><span class="text-xs text-gray-400">Login frequency</span> <span class="text-[10px] text-gray-600 ml-2">→ user_sessions</span></div>
                <div class="disambig-option"><span class="text-xs text-gray-400">Feature usage</span> <span class="text-[10px] text-gray-600 ml-2">→ user_activity</span></div>
                <div class="disambig-option"><span class="text-xs text-gray-400">Session duration</span> <span class="text-[10px] text-gray-600 ml-2">→ user_sessions</span></div>
              </div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-amber-500/30">
          <div class="flex items-center space-x-2 text-amber-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
              <path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
            </svg>
            <span class="font-medium">Combinatorial Explosion</span>
          </div>
          <p class="text-xs text-gray-400">
            <span class="text-white">4 × 3 × 3 = 36</span> possible interpretations — without context, how do we choose?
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
  // Step 4: Role Context Resolution - Show selected branches
  // ==========================================================================
  {
    id: 'context',
    title: 'Role-Based Path Selection',
    stageLabel: 'Disambiguate',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The graph selects <span class="text-white font-medium">different branches</span> based on who's asking:
        </p>

        <!-- Side-by-side role comparison with tree selection -->
        <div class="grid grid-cols-2 gap-3">
          <!-- Finance selections -->
          <div class="glass rounded-lg p-3 border border-cyan-500/30">
            <div class="flex items-center space-x-2 mb-3">
              <div class="w-3 h-3 rounded-full bg-cyan-400"></div>
              <span class="text-sm font-medium text-cyan-400">Finance</span>
            </div>
            <div class="space-y-2">
              <div class="disambig-option selected finance">
                <div class="flex justify-between items-center">
                  <span class="text-xs text-cyan-300">Recognized Revenue</span>
                  <span class="text-[10px] font-mono text-cyan-400">fct_revenue</span>
                </div>
              </div>
              <div class="disambig-option selected finance">
                <div class="flex justify-between items-center">
                  <span class="text-xs text-cyan-300">Feature usage score</span>
                  <span class="text-[10px] font-mono text-cyan-400">user_activity</span>
                </div>
              </div>
              <div class="disambig-option selected finance">
                <div class="flex justify-between items-center">
                  <span class="text-xs text-cyan-300">CSAT score</span>
                  <span class="text-[10px] font-mono text-cyan-400">support_tickets</span>
                </div>
              </div>
            </div>
          </div>

          <!-- Sales selections -->
          <div class="glass rounded-lg p-3 border border-purple-500/30">
            <div class="flex items-center space-x-2 mb-3">
              <div class="w-3 h-3 rounded-full bg-purple-400"></div>
              <span class="text-sm font-medium text-purple-400">Sales</span>
            </div>
            <div class="space-y-2">
              <div class="disambig-option selected sales">
                <div class="flex justify-between items-center">
                  <span class="text-xs text-purple-300">ARR (Annual Recurring)</span>
                  <span class="text-[10px] font-mono text-purple-400">fct_arr</span>
                </div>
              </div>
              <div class="disambig-option selected sales">
                <div class="flex justify-between items-center">
                  <span class="text-xs text-purple-300">Activity score</span>
                  <span class="text-[10px] font-mono text-purple-400">user_activity</span>
                </div>
              </div>
              <div class="disambig-option selected sales">
                <div class="flex justify-between items-center">
                  <span class="text-xs text-purple-300">CSAT + churn risk</span>
                  <span class="text-[10px] font-mono text-purple-400">support_tickets</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-green-500/30">
          <div class="flex items-center space-x-2 text-xs text-green-400 mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">Key Difference</span>
          </div>
          <p class="text-xs text-gray-400">
            Same concepts, <span class="text-white">different starting tables</span>: <span class="text-cyan-400">fct_revenue</span> vs <span class="text-purple-400">fct_arr</span>. This fundamentally changes the graph traversal.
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
  // Step 9: Graph Traversal Detail - Explain WHY paths differ
  // ==========================================================================
  {
    id: 'traversal-detail',
    title: 'Why Two Different Paths?',
    stageLabel: 'Traverse',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          Look at the <span class="text-amber-400 font-medium">graph comparison below</span> — same question, completely different traversals:
        </p>

        <!-- Key divergence point -->
        <div class="glass rounded-lg p-4">
          <div class="text-xs text-gray-500 mb-3 uppercase tracking-wider">The Divergence Point</div>
          <div class="space-y-3">
            <div class="flex items-center space-x-2">
              <span class="layer-badge business">term_revenue</span>
              <span class="text-gray-500 text-xs">starts the same...</span>
            </div>
            <div class="pl-4 space-y-2">
              <div class="flex items-center space-x-2">
                <div class="w-3 h-3 rounded-full bg-cyan-400"></div>
                <span class="text-cyan-400 text-xs">Finance: → metric_total_revenue → <span class="font-mono">fct_revenue</span></span>
              </div>
              <div class="flex items-center space-x-2">
                <div class="w-3 h-3 rounded-full bg-purple-400"></div>
                <span class="text-purple-400 text-xs">Sales: → metric_arr → <span class="font-mono">fct_arr</span></span>
              </div>
            </div>
          </div>
        </div>

        <!-- Relationship types used -->
        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-2">Relationship Types Traversed</div>
          <div class="space-y-1 text-xs">
            <div class="flex items-center justify-between">
              <span class="text-gray-400">MATERIALIZES</span>
              <span class="text-amber-400">Business → Semantic</span>
            </div>
            <div class="flex items-center justify-between">
              <span class="text-gray-400">IMPLEMENTS</span>
              <span class="text-purple-400">Semantic → Logical</span>
            </div>
            <div class="flex items-center justify-between border-t border-white/10 pt-1 mt-1">
              <span class="text-cyan-400 font-medium">QUERIED_TOGETHER</span>
              <span class="text-cyan-400">Usage-discovered joins</span>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-green-500/30">
          <div class="flex items-center space-x-2 text-green-400 text-xs mb-1">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
            </svg>
            <span class="font-medium">The Graph's Value</span>
          </div>
          <p class="text-xs text-gray-400">
            Both paths use the <span class="text-cyan-400">same QUERIED_TOGETHER relationships</span> to reach user_activity and support_tickets — but from different starting points!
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
