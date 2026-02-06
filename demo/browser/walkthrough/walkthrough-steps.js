/**
 * Walkthrough Steps - 12 step narrative for the Data Context Engine demo
 *
 * Each step defines:
 * - title: Step heading
 * - layer: Which layer to highlight (physical, logical, semantic, business, all)
 * - layerLabel: Display label for the layer badge
 * - content: HTML content for the tour panel
 * - graphState: What nodes/edges to show/highlight
 */

const WALKTHROUGH_STEPS = [
  // ==========================================================================
  // Step 1: The Problem
  // ==========================================================================
  {
    id: 'problem',
    title: 'The Problem',
    layer: 'all',
    layerLabel: 'Challenge',
    content: `
      <div class="space-y-4">
        <div class="text-center py-4">
          <div class="text-4xl mb-4">?</div>
          <p class="text-2xl font-light text-gray-200 mb-2">"What's our revenue?"</p>
          <p class="text-sm text-gray-500">A simple question with many valid answers</p>
        </div>

        <div class="space-y-2">
          <p class="text-xs text-gray-500 uppercase tracking-wider mb-2">This could mean:</p>

          <div class="interpretation-card glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-cyan-500/20 flex items-center justify-center text-cyan-400">$</div>
            <div>
              <div class="font-medium text-sm">Gross Revenue</div>
              <div class="text-xs text-gray-500">Total before deductions</div>
            </div>
          </div>

          <div class="interpretation-card glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-green-500/20 flex items-center justify-center text-green-400">$</div>
            <div>
              <div class="font-medium text-sm">Net Revenue</div>
              <div class="text-xs text-gray-500">After discounts & returns</div>
            </div>
          </div>

          <div class="interpretation-card glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-purple-500/20 flex items-center justify-center text-purple-400">$</div>
            <div>
              <div class="font-medium text-sm">Recognized Revenue</div>
              <div class="text-xs text-gray-500">GAAP compliant (Finance)</div>
            </div>
          </div>

          <div class="interpretation-card glass rounded-lg p-3 flex items-center space-x-3">
            <div class="w-8 h-8 rounded-lg bg-pink-500/20 flex items-center justify-center text-pink-400">$</div>
            <div>
              <div class="font-medium text-sm">ARR</div>
              <div class="text-xs text-gray-500">Annual Recurring (Sales)</div>
            </div>
          </div>
        </div>

        <p class="text-sm text-gray-400 pt-2">
          The <span class="text-white font-medium">Data Context Engine</span> resolves this ambiguity automatically based on who's asking.
        </p>
      </div>
    `,
    graphState: {
      showNodes: ['term_revenue'],
      highlightNodes: ['term_revenue'],
      showEdges: [],
      centerOn: 'term_revenue'
    }
  },

  // ==========================================================================
  // Step 2: Data Sources - FIXED: Show all physical nodes immediately
  // ==========================================================================
  {
    id: 'sources',
    title: 'Data Sources',
    layer: 'physical',
    layerLabel: 'Physical',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The Context Engine connects to your existing data infrastructure through <span class="text-cyan-400 font-medium">pluggable extractors</span>.
        </p>

        <div class="grid grid-cols-2 gap-3">
          <div class="glass rounded-lg p-3 text-center">
            <div class="w-10 h-10 mx-auto mb-2 rounded-lg bg-blue-500/20 flex items-center justify-center">
              <svg class="w-5 h-5 text-blue-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582-4 8-4s8 1.79 8 4"/>
              </svg>
            </div>
            <div class="text-xs font-medium">BigQuery</div>
            <div class="text-[10px] text-gray-500">6 tables</div>
          </div>

          <div class="glass rounded-lg p-3 text-center">
            <div class="w-10 h-10 mx-auto mb-2 rounded-lg bg-orange-500/20 flex items-center justify-center">
              <svg class="w-5 h-5 text-orange-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10"/>
              </svg>
            </div>
            <div class="text-xs font-medium">dbt</div>
            <div class="text-[10px] text-gray-500">5 models</div>
          </div>

          <div class="glass rounded-lg p-3 text-center">
            <div class="w-10 h-10 mx-auto mb-2 rounded-lg bg-green-500/20 flex items-center justify-center">
              <svg class="w-5 h-5 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
              </svg>
            </div>
            <div class="text-xs font-medium">Dataform</div>
            <div class="text-[10px] text-gray-500">SQLX</div>
          </div>

          <div class="glass rounded-lg p-3 text-center">
            <div class="w-10 h-10 mx-auto mb-2 rounded-lg bg-purple-500/20 flex items-center justify-center">
              <svg class="w-5 h-5 text-purple-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A1.994 1.994 0 013 12V7a4 4 0 014-4z"/>
              </svg>
            </div>
            <div class="text-xs font-medium">Dataplex</div>
            <div class="text-[10px] text-gray-500">Tags</div>
          </div>
        </div>

        <p class="text-xs text-gray-500 pt-2">
          <span class="text-cyan-400">Click any node</span> in the graph to see details. Each source contributes different metadata.
        </p>
      </div>
    `,
    graphState: {
      showNodes: ['customers', 'orders', 'products', 'subscriptions', 'user_activity', 'support_tickets'],
      highlightNodes: ['customers', 'orders', 'products', 'subscriptions', 'user_activity', 'support_tickets'],
      showEdges: []
    }
  },

  // ==========================================================================
  // Step 3: Graph Overview - Added click instruction
  // ==========================================================================
  {
    id: 'overview',
    title: 'Knowledge Graph Overview',
    layer: 'all',
    layerLabel: 'All Layers',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          All metadata is unified into a <span class="text-white font-medium">dense knowledge graph</span> with multiple layers and relationship types.
        </p>

        <div class="glass rounded-xl p-4">
          <div class="grid grid-cols-2 gap-4 text-center">
            <div>
              <div class="text-2xl font-bold gradient-text">19</div>
              <div class="text-xs text-gray-500">Entities</div>
            </div>
            <div>
              <div class="text-2xl font-bold gradient-text">20+</div>
              <div class="text-xs text-gray-500">Relationships</div>
            </div>
            <div>
              <div class="text-2xl font-bold gradient-text">4</div>
              <div class="text-xs text-gray-500">Layers</div>
            </div>
            <div>
              <div class="text-2xl font-bold gradient-text">3</div>
              <div class="text-xs text-gray-500">Edge Types</div>
            </div>
          </div>
        </div>

        <div class="space-y-2 text-sm">
          <div class="flex items-center space-x-2">
            <div class="w-3 h-3 rounded-sm" style="background: #22d3ee"></div>
            <span class="text-gray-400">Physical: Raw tables & columns</span>
          </div>
          <div class="flex items-center space-x-2">
            <div class="w-3 h-3 rounded-sm" style="background: #f472b6"></div>
            <span class="text-gray-400">Logical: dbt models & views</span>
          </div>
          <div class="flex items-center space-x-2">
            <div class="w-3 h-3 rounded-sm" style="background: #a78bfa"></div>
            <span class="text-gray-400">Semantic: Metrics & dimensions</span>
          </div>
          <div class="flex items-center space-x-2">
            <div class="w-3 h-3 rounded-sm" style="background: #fbbf24"></div>
            <span class="text-gray-400">Business: Glossary terms</span>
          </div>
        </div>

        <div class="glass rounded-lg p-3 mt-2">
          <p class="text-xs text-cyan-400 flex items-center">
            <svg class="w-4 h-4 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 15l-2 5L9 9l11 4-5 2zm0 0l5 5M7.188 2.239l.777 2.897M5.136 7.965l-2.898-.777M13.95 4.05l-2.122 2.122m-5.657 5.656l-2.12 2.122"/>
            </svg>
            Click any node to see its details
          </p>
        </div>
      </div>
    `,
    graphState: {
      showNodes: 'all',
      highlightNodes: [],
      showEdges: 'all'
    }
  },

  // ==========================================================================
  // Step 4: Physical Layer
  // ==========================================================================
  {
    id: 'physical',
    title: 'Physical Layer',
    layer: 'physical',
    layerLabel: 'Physical',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The foundation: <span class="text-cyan-400 font-medium">raw database tables</span> with their schemas, columns, and relationships.
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="font-medium text-cyan-400">customers</span>
              <span class="text-xs text-gray-500">15.4K rows</span>
            </div>
            <div class="text-xs text-gray-500">customer_id, email, segment, industry...</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="font-medium text-cyan-400">orders</span>
              <span class="text-xs text-gray-500">128K rows</span>
            </div>
            <div class="text-xs text-gray-500">order_id, gross_amount, net_amount...</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="font-medium text-cyan-400">subscriptions</span>
              <span class="text-xs text-gray-500">8.4K rows</span>
            </div>
            <div class="text-xs text-gray-500">subscription_id, mrr, arr, status...</div>
          </div>
        </div>

        <div class="flex items-center space-x-2 text-xs text-gray-500 pt-2">
          <svg class="w-4 h-4 text-yellow-500" fill="currentColor" viewBox="0 0 20 20">
            <path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"/>
          </svg>
          <span>PII columns like <code class="text-yellow-500">email</code> are automatically tagged</span>
        </div>
      </div>
    `,
    graphState: {
      showNodes: ['customers', 'orders', 'products', 'subscriptions', 'user_activity', 'support_tickets'],
      highlightNodes: ['customers', 'orders', 'products', 'subscriptions', 'user_activity', 'support_tickets'],
      showEdges: [],
      highlightLayer: 'physical'
    }
  },

  // ==========================================================================
  // Step 5: Logical Layer
  // ==========================================================================
  {
    id: 'logical',
    title: 'Logical Layer',
    layer: 'logical',
    layerLabel: 'Logical',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          <span class="text-pink-400 font-medium">dbt models</span> that transform raw data into analytics-ready structures.
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-1">
              <span class="font-medium text-pink-400">stg_customers</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-pink-500/20 text-pink-400">staging</span>
            </div>
            <div class="text-xs text-gray-500">Cleaned customer data with standardized formats</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-1">
              <span class="font-medium text-pink-400">fct_revenue</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-pink-500/20 text-pink-400">fact</span>
            </div>
            <div class="text-xs text-gray-500">Revenue transactions with calculated metrics</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-1">
              <span class="font-medium text-pink-400">dim_customers</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-pink-500/20 text-pink-400">dimension</span>
            </div>
            <div class="text-xs text-gray-500">Customer dimension with enriched attributes</div>
          </div>
        </div>

        <p class="text-xs text-gray-500 pt-2">
          Models capture transformation logic, tests, and documentation from your dbt project.
        </p>
      </div>
    `,
    graphState: {
      showNodes: ['stg_customers', 'stg_orders', 'fct_revenue', 'dim_customers', 'fct_arr'],
      highlightNodes: ['stg_customers', 'stg_orders', 'fct_revenue', 'dim_customers', 'fct_arr'],
      showEdges: [],
      highlightLayer: 'logical'
    }
  },

  // ==========================================================================
  // Step 6: Semantic Layer
  // ==========================================================================
  {
    id: 'semantic',
    title: 'Semantic Layer',
    layer: 'semantic',
    layerLabel: 'Semantic',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          <span class="text-purple-400 font-medium">Business metrics</span> with precise definitions, calculations, and filters.
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-1">
              <span class="font-medium text-purple-400">Total Revenue</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-purple-500/20 text-purple-400">SUM</span>
            </div>
            <div class="font-mono text-xs text-gray-400 mt-1">SUM(net_amount) WHERE status='completed'</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-1">
              <span class="font-medium text-purple-400">ARR</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-purple-500/20 text-purple-400">SUM</span>
            </div>
            <div class="font-mono text-xs text-gray-400 mt-1">SUM(arr) WHERE status='active'</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-1">
              <span class="font-medium text-purple-400">Customer Count</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-purple-500/20 text-purple-400">COUNT</span>
            </div>
            <div class="font-mono text-xs text-gray-400 mt-1">COUNT(DISTINCT customer_id)</div>
          </div>
        </div>

        <p class="text-xs text-gray-500 pt-2">
          Metrics ensure everyone uses the same calculation, eliminating "whose numbers are right?" debates.
        </p>
      </div>
    `,
    graphState: {
      showNodes: ['metric_total_revenue', 'metric_arr', 'metric_customer_count', 'metric_avg_order_value'],
      highlightNodes: ['metric_total_revenue', 'metric_arr', 'metric_customer_count', 'metric_avg_order_value'],
      showEdges: [],
      highlightLayer: 'semantic'
    }
  },

  // ==========================================================================
  // Step 7: Business Layer - FIXED zoom
  // ==========================================================================
  {
    id: 'business',
    title: 'Business Layer',
    layer: 'business',
    layerLabel: 'Business',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          <span class="text-amber-400 font-medium">Business glossary terms</span> with definitions, synonyms, and role-specific interpretations.
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3">
            <div class="font-medium text-amber-400 mb-1">Revenue</div>
            <div class="text-xs text-gray-500 mb-2">Monetary income from business operations</div>
            <div class="flex flex-wrap gap-1">
              <span class="text-[10px] px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-400">Finance: Recognized</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-purple-500/20 text-purple-400">Sales: ARR</span>
            </div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="font-medium text-amber-400 mb-1">Customer</div>
            <div class="text-xs text-gray-500 mb-2">Entity that purchases products or services</div>
            <div class="flex flex-wrap gap-1">
              <span class="text-[10px] px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-400">Finance: Billing Account</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-green-500/20 text-green-400">Product: User</span>
            </div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="font-medium text-amber-400 mb-1">Active</div>
            <div class="text-xs text-gray-500 mb-2">Engaged or current status</div>
            <div class="flex flex-wrap gap-1">
              <span class="text-[10px] px-2 py-0.5 rounded bg-purple-500/20 text-purple-400">Sales: Has Subscription</span>
              <span class="text-[10px] px-2 py-0.5 rounded bg-green-500/20 text-green-400">Product: Login 30d</span>
            </div>
          </div>
        </div>
      </div>
    `,
    graphState: {
      showNodes: ['term_revenue', 'term_customer', 'term_churn', 'term_active'],
      highlightNodes: ['term_revenue', 'term_customer', 'term_churn', 'term_active'],
      showEdges: [],
      highlightLayer: 'business'
    }
  },

  // ==========================================================================
  // Step 8: Direct Lineage - Interactive edges
  // ==========================================================================
  {
    id: 'lineage',
    title: 'Direct Lineage',
    layer: 'physical',
    layerLabel: 'Lineage',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          <span class="text-white font-medium">Transformation-aware lineage</span> tracks how data flows and transforms.
        </p>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="text-cyan-400 font-mono text-sm">customers</div>
            <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7l5 5m0 0l-5 5m5-5H6"/>
            </svg>
            <div class="text-pink-400 font-mono text-sm">stg_customers</div>
            <span class="text-[10px] px-2 py-0.5 rounded bg-blue-500/20 text-blue-400">TRANSFORMED</span>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="text-pink-400 font-mono text-sm">stg_orders</div>
            <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7l5 5m0 0l-5 5m5-5H6"/>
            </svg>
            <div class="text-pink-400 font-mono text-sm">fct_revenue</div>
            <span class="text-[10px] px-2 py-0.5 rounded bg-green-500/20 text-green-400">AGGREGATED</span>
          </div>

          <div class="glass rounded-lg p-3 flex items-center space-x-3">
            <div class="text-cyan-400 font-mono text-sm">subscriptions</div>
            <svg class="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7l5 5m0 0l-5 5m5-5H6"/>
            </svg>
            <div class="text-pink-400 font-mono text-sm">dim_customers</div>
            <span class="text-[10px] px-2 py-0.5 rounded bg-purple-500/20 text-purple-400">JOINED</span>
          </div>
        </div>

        <div class="glass rounded-lg p-3 mt-2">
          <p class="text-xs text-cyan-400 flex items-center">
            <svg class="w-4 h-4 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 15l-2 5L9 9l11 4-5 2zm0 0l5 5M7.188 2.239l.777 2.897M5.136 7.965l-2.898-.777M13.95 4.05l-2.122 2.122m-5.657 5.656l-2.12 2.122"/>
            </svg>
            Click any edge to see its relationship type
          </p>
        </div>

        <p class="text-xs text-gray-500 pt-2">
          Lineage types affect tag propagation: PII tags flow through TRANSFORMED but not AGGREGATED.
        </p>
      </div>
    `,
    graphState: {
      showNodes: ['customers', 'orders', 'subscriptions', 'stg_customers', 'stg_orders', 'fct_revenue', 'dim_customers', 'fct_arr'],
      highlightNodes: [],
      showEdges: 'lineage'
    }
  },

  // ==========================================================================
  // Step 9: Semantic Relations - Interactive edges
  // ==========================================================================
  {
    id: 'semantic-relations',
    title: 'Semantic Relations',
    layer: 'semantic',
    layerLabel: 'Semantic',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          <span class="text-purple-400 font-medium">IMPLEMENTS</span> and <span class="text-purple-400 font-medium">MATERIALIZES</span> connect technical assets to business concepts.
        </p>

        <div class="space-y-3">
          <div class="glass rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-2">Metric Implementation</div>
            <div class="flex items-center space-x-2">
              <span class="text-pink-400 font-mono text-sm">fct_revenue</span>
              <span class="text-purple-400 text-xs">IMPLEMENTS</span>
              <span class="text-purple-400 font-mono text-sm">Total Revenue</span>
            </div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="text-xs text-gray-500 mb-2">Business Term Materialization</div>
            <div class="flex items-center space-x-2">
              <span class="text-purple-400 font-mono text-sm">ARR</span>
              <span class="text-amber-400 text-xs">MATERIALIZES</span>
              <span class="text-amber-400 font-mono text-sm">Revenue</span>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 mt-2">
          <p class="text-xs text-cyan-400 flex items-center">
            <svg class="w-4 h-4 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 15l-2 5L9 9l11 4-5 2zm0 0l5 5M7.188 2.239l.777 2.897M5.136 7.965l-2.898-.777M13.95 4.05l-2.122 2.122m-5.657 5.656l-2.12 2.122"/>
            </svg>
            Click edges to explore semantic relationships
          </p>
        </div>

        <div class="glass rounded-lg p-3 mt-4">
          <div class="text-xs text-gray-500 mb-2">Why this matters:</div>
          <p class="text-sm text-gray-400">
            When someone asks about "Revenue", the graph traverses from the business term through metrics to find the right tables.
          </p>
        </div>
      </div>
    `,
    graphState: {
      showNodes: ['fct_revenue', 'fct_arr', 'dim_customers', 'metric_total_revenue', 'metric_arr', 'metric_customer_count', 'term_revenue', 'term_customer'],
      highlightNodes: [],
      showEdges: 'semantic'
    }
  },

  // ==========================================================================
  // Step 10: Usage-Based Relations - Shows weight and role context
  // ==========================================================================
  {
    id: 'usage',
    title: 'Usage-Based Relations',
    layer: 'physical',
    layerLabel: 'Usage',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          <span class="text-cyan-400 font-medium">Learned from actual queries</span>: which tables are used together, and how important those connections are.
        </p>

        <div class="glass rounded-lg p-3 mb-3">
          <div class="text-xs text-gray-500 mb-2">Edge thickness shows relevance to your role</div>
          <div class="flex items-center space-x-4 text-xs">
            <div class="flex items-center space-x-1">
              <div class="w-8 h-1 bg-cyan-400 rounded"></div>
              <span class="text-gray-400">Strong</span>
            </div>
            <div class="flex items-center space-x-1">
              <div class="w-8 h-0.5 bg-cyan-400/60 rounded"></div>
              <span class="text-gray-400">Medium</span>
            </div>
            <div class="flex items-center space-x-1">
              <div class="w-8 h-px bg-cyan-400/40 rounded"></div>
              <span class="text-gray-400">Weak</span>
            </div>
          </div>
        </div>

        <div class="space-y-2">
          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="text-sm">orders + customers</span>
              <span class="text-xs px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-400">95% match</span>
            </div>
            <div class="text-xs text-gray-500">QUERIED_TOGETHER · High relevance for Sales</div>
          </div>

          <div class="glass rounded-lg p-3">
            <div class="flex items-center justify-between mb-2">
              <span class="text-sm">subscriptions + customers</span>
              <span class="text-xs px-2 py-0.5 rounded bg-cyan-500/20 text-cyan-400">92% match</span>
            </div>
            <div class="text-xs text-gray-500">QUERIED_TOGETHER · High relevance for Finance</div>
          </div>
        </div>

        <div class="glass rounded-lg p-3 border border-indigo-500/30">
          <div class="flex items-center space-x-2 text-xs text-indigo-400 mb-2">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
            </svg>
            <span class="font-medium">Personalized Context</span>
          </div>
          <p class="text-xs text-gray-400">
            Edge strength adapts to your role. Sales sees subscription links as stronger; Finance prioritizes order-customer joins.
          </p>
        </div>

        <p class="text-xs text-gray-500 pt-2">
          Usage patterns improve over time: every query makes the system smarter.
        </p>
      </div>
    `,
    graphState: {
      showNodes: ['customers', 'orders', 'products', 'subscriptions'],
      highlightNodes: [],
      showEdges: 'usage',
      showEdgeWeights: true
    }
  },

  // ==========================================================================
  // Step 11: NL2SQL Demo - Shows role context in action
  // ==========================================================================
  {
    id: 'nl2sql',
    title: 'NL2SQL in Action',
    layer: 'all',
    layerLabel: 'Query',
    content: `
      <div class="space-y-4">
        <div class="glass rounded-lg p-3">
          <div class="text-xs text-gray-500 mb-1">Question</div>
          <div class="text-lg font-medium">"What's our revenue by segment?"</div>
        </div>

        <div class="space-y-2">
          <div class="flex items-center space-x-2">
            <div class="w-6 h-6 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-xs">1</div>
            <span class="text-sm text-gray-300">Detect ambiguous term: <span class="text-amber-400">revenue</span></span>
          </div>
          <div class="flex items-center space-x-2">
            <div class="w-6 h-6 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-xs">2</div>
            <span class="text-sm text-gray-300">Check user role: <span class="text-purple-400">Sales</span></span>
          </div>
          <div class="flex items-center space-x-2">
            <div class="w-6 h-6 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-xs">3</div>
            <span class="text-sm text-gray-300">Apply default: <span class="text-green-400">ARR</span> (Sales preference)</span>
          </div>
          <div class="flex items-center space-x-2">
            <div class="w-6 h-6 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-xs">4</div>
            <span class="text-sm text-gray-300">Follow strongest paths in graph</span>
          </div>
          <div class="flex items-center space-x-2">
            <div class="w-6 h-6 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center text-xs">5</div>
            <span class="text-sm text-gray-300">Generate SQL with optimal joins</span>
          </div>
        </div>

        <div class="glass rounded-lg p-3 font-mono text-xs text-gray-400 overflow-x-auto">
          <span class="text-purple-400">SELECT</span> c.segment, <span class="text-cyan-400">SUM</span>(s.arr)<br/>
          <span class="text-purple-400">FROM</span> subscriptions s<br/>
          <span class="text-purple-400">JOIN</span> customers c <span class="text-purple-400">ON</span> s.customer_id = c.customer_id<br/>
          <span class="text-purple-400">WHERE</span> s.status = <span class="text-green-400">'active'</span><br/>
          <span class="text-purple-400">GROUP BY</span> c.segment
        </div>

        <div class="glass rounded-lg p-3 border border-purple-500/30">
          <div class="text-xs text-purple-400 mb-1">Role Impact</div>
          <p class="text-xs text-gray-400">
            A Finance user asking the same question would get <code class="text-cyan-400">recognized_revenue</code> from <code class="text-cyan-400">fct_revenue</code> instead.
          </p>
        </div>
      </div>
    `,
    graphState: {
      showNodes: 'all',
      highlightNodes: ['term_revenue', 'metric_arr', 'fct_arr', 'subscriptions', 'customers'],
      showEdges: 'all',
      animatePath: ['term_revenue', 'metric_arr', 'fct_arr', 'subscriptions', 'customers']
    }
  },

  // ==========================================================================
  // Step 12: Summary - REWRITTEN without fake percentages
  // ==========================================================================
  {
    id: 'summary',
    title: 'What This Enables',
    layer: 'all',
    layerLabel: 'Value',
    content: `
      <div class="space-y-4">
        <p class="text-gray-300">
          The Data Context Engine transforms how teams interact with data by providing <span class="text-white font-medium">intelligent, personalized context</span>.
        </p>

        <div class="space-y-3">
          <div class="glass rounded-lg p-4">
            <div class="flex items-start space-x-3">
              <div class="w-8 h-8 rounded-lg bg-cyan-500/20 flex items-center justify-center text-cyan-400 shrink-0">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"/>
                </svg>
              </div>
              <div>
                <div class="font-medium text-sm mb-1">Prevent Duplicate Work</div>
                <p class="text-xs text-gray-500">Discover existing models before building new ones. See what similar tables already exist.</p>
              </div>
            </div>
          </div>

          <div class="glass rounded-lg p-4">
            <div class="flex items-start space-x-3">
              <div class="w-8 h-8 rounded-lg bg-purple-500/20 flex items-center justify-center text-purple-400 shrink-0">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"/>
                </svg>
              </div>
              <div>
                <div class="font-medium text-sm mb-1">Consistent Definitions</div>
                <p class="text-xs text-gray-500">Everyone uses the same metrics. No more "whose numbers are right?" debates.</p>
              </div>
            </div>
          </div>

          <div class="glass rounded-lg p-4">
            <div class="flex items-start space-x-3">
              <div class="w-8 h-8 rounded-lg bg-green-500/20 flex items-center justify-center text-green-400 shrink-0">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/>
                </svg>
              </div>
              <div>
                <div class="font-medium text-sm mb-1">Personalized Context</div>
                <p class="text-xs text-gray-500">Answers adapt to who's asking. Sales gets ARR, Finance gets recognized revenue.</p>
              </div>
            </div>
          </div>

          <div class="glass rounded-lg p-4">
            <div class="flex items-start space-x-3">
              <div class="w-8 h-8 rounded-lg bg-amber-500/20 flex items-center justify-center text-amber-400 shrink-0">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6"/>
                </svg>
              </div>
              <div>
                <div class="font-medium text-sm mb-1">Smarter Over Time</div>
                <p class="text-xs text-gray-500">Usage patterns strengthen connections. The graph learns what matters to your team.</p>
              </div>
            </div>
          </div>
        </div>

        <div class="glass rounded-lg p-4 mt-4 border border-indigo-500/30">
          <div class="flex items-center space-x-3">
            <div class="w-10 h-10 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M14 5l7 7m0 0l-7 7m7-7H3"/>
              </svg>
            </div>
            <div>
              <div class="font-medium">Try it yourself</div>
              <div class="text-sm text-gray-400">Switch to Explore mode or open the SQL Assistant demo.</div>
            </div>
          </div>
        </div>
      </div>
    `,
    graphState: {
      showNodes: 'all',
      highlightNodes: [],
      showEdges: 'all'
    }
  }
];

// Make available globally
window.WALKTHROUGH_STEPS = WALKTHROUGH_STEPS;
