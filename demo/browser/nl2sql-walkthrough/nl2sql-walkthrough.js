/**
 * NL2SQL Walkthrough Main Controller
 *
 * Alpine.js app that orchestrates the NL2SQL walkthrough experience.
 * Handles mode switching, step navigation, pipeline state, and role comparison.
 */

function nl2sqlWalkthroughApp() {
  return {
    // ==========================================================================
    // State
    // ==========================================================================
    loading: true,
    mobileMenuOpen: false,
    mode: 'guided', // 'guided' or 'explore'
    currentStep: 0,
    steps: [],

    // Pipeline state
    pipelineState: {
      question: 'pending',
      parse: 'pending',
      disambiguate: 'pending',
      traverse: 'pending',
      sql: 'pending'
    },

    // Role comparison state
    showRoleComparison: false,
    showGraphPath: false,
    currentExample: null,
    financeData: null,
    salesData: null,

    // Graph path state - now supports dual paths
    graphPathNodes: [],
    highlightedPathIndex: -1,
    financeTraversal: [],
    salesTraversal: [],

    // Explore mode state
    nl2sqlExamples: {},
    selectedExploreQuestion: null,
    exploreFinanceData: null,
    exploreSalesData: null,

    // ==========================================================================
    // Initialization
    // ==========================================================================
    async init() {
      console.log('[NL2SQL Walkthrough] Starting initialization...');

      try {
        // Wait for dependencies to load
        await this.waitForDependencies();

        // Load step definitions
        this.steps = window.NL2SQL_STEPS || [];
        console.log('[NL2SQL Walkthrough] Loaded', this.steps.length, 'steps');

        // Load NL2SQL examples
        this.nl2sqlExamples = window.NL2SQL_EXAMPLES || {};
        console.log('[NL2SQL Walkthrough] Loaded examples:', Object.keys(this.nl2sqlExamples));

        // Set up event handlers
        this.setupEventHandlers();

        // Apply initial state
        if (this.steps.length > 0) {
          await this.goToStep(0);
        }

        // Done loading
        this.loading = false;
        console.log('[NL2SQL Walkthrough] Initialization complete!');

        // Highlight SQL after load
        this.$nextTick(() => {
          Prism.highlightAll();
        });
      } catch (error) {
        console.error('[NL2SQL Walkthrough] Initialization error:', error);
        this.loading = false;
      }
    },

    async waitForDependencies() {
      console.log('[NL2SQL Walkthrough] Waiting for dependencies...');

      // Wait for GSAP
      let attempts = 0;
      while (typeof gsap === 'undefined' && attempts < 100) {
        await new Promise(resolve => setTimeout(resolve, 50));
        attempts++;
      }
      console.log('[NL2SQL Walkthrough] GSAP ready');

      // Wait for NL2SQL examples
      attempts = 0;
      while (!window.NL2SQL_EXAMPLES && attempts < 100) {
        await new Promise(resolve => setTimeout(resolve, 50));
        attempts++;
      }
      console.log('[NL2SQL Walkthrough] NL2SQL examples ready');

      // Wait for step definitions
      attempts = 0;
      while (!window.NL2SQL_STEPS && attempts < 100) {
        await new Promise(resolve => setTimeout(resolve, 50));
        attempts++;
      }
      console.log('[NL2SQL Walkthrough] Steps ready:', window.NL2SQL_STEPS?.length, 'steps');

      // Wait for Prism.js
      attempts = 0;
      while (typeof Prism === 'undefined' && attempts < 100) {
        await new Promise(resolve => setTimeout(resolve, 50));
        attempts++;
      }
      console.log('[NL2SQL Walkthrough] Prism.js ready');
    },

    setupEventHandlers() {
      // Keyboard navigation
      document.addEventListener('keydown', (e) => {
        if (this.mode === 'guided') {
          if (e.key === 'ArrowRight' || e.key === ' ') {
            e.preventDefault();
            this.nextStep();
          } else if (e.key === 'ArrowLeft') {
            e.preventDefault();
            this.prevStep();
          }
        }
      });
    },

    // ==========================================================================
    // Step Navigation
    // ==========================================================================
    getCurrentStep() {
      return this.steps[this.currentStep] || null;
    },

    async goToStep(index) {
      if (index < 0 || index >= this.steps.length) return;

      this.currentStep = index;
      const step = this.steps[index];

      if (step) {
        // Update pipeline state
        this.pipelineState = { ...step.pipelineState };

        // Update visibility flags
        this.showRoleComparison = step.showRoleComparison || false;
        this.showGraphPath = step.showGraphPath || false;

        // Load example data if specified
        if (step.example && this.nl2sqlExamples[step.example]) {
          this.currentExample = this.nl2sqlExamples[step.example];
          this.loadRoleData(step);
        } else {
          this.currentExample = null;
          this.financeData = null;
          this.salesData = null;
        }

        // Handle graph path
        if (step.showGraphPath && this.currentExample) {
          this.loadGraphPath(step);
          if (step.animatePath) {
            this.animateGraphPath();
          }
        } else {
          this.graphPathNodes = [];
          this.highlightedPathIndex = -1;
        }
      }

      // Animate panel content
      this.animateStepContent();

      // Re-highlight SQL after content update
      this.$nextTick(() => {
        Prism.highlightAll();
      });
    },

    async nextStep() {
      if (this.currentStep < this.steps.length - 1) {
        await this.goToStep(this.currentStep + 1);
      } else {
        // Restart from beginning
        await this.goToStep(0);
      }
    },

    async prevStep() {
      if (this.currentStep > 0) {
        await this.goToStep(this.currentStep - 1);
      }
    },

    animateStepContent() {
      // Animate the tour panel content
      const content = document.querySelector('.tour-panel');
      if (content && gsap) {
        gsap.fromTo(content,
          { opacity: 0, x: 20 },
          { opacity: 1, x: 0, duration: 0.4, ease: 'power2.out' }
        );
      }
    },

    // ==========================================================================
    // Role Data Loading
    // ==========================================================================
    loadRoleData(step) {
      if (!this.currentExample) return;

      const roleConfig = step.roleData || { finance: { show: false }, sales: { show: false } };

      // Load Finance data
      if (roleConfig.finance?.show && this.currentExample.interpretations?.FINANCE) {
        const financeInterp = this.currentExample.interpretations.FINANCE;
        this.financeData = {
          interpretation: financeInterp.interpretation,
          description: financeInterp.description,
          table: financeInterp.table,
          column: financeInterp.column,
          sql: roleConfig.finance.showSql ? financeInterp.sql : null
        };
      } else {
        this.financeData = null;
      }

      // Load Sales data
      if (roleConfig.sales?.show && this.currentExample.interpretations?.SALES) {
        const salesInterp = this.currentExample.interpretations.SALES;
        this.salesData = {
          interpretation: salesInterp.interpretation,
          description: salesInterp.description,
          table: salesInterp.table,
          column: salesInterp.column,
          sql: roleConfig.sales.showSql ? salesInterp.sql : null
        };
      } else {
        this.salesData = null;
      }
    },

    // ==========================================================================
    // Graph Path - Now supports dual paths for Finance vs Sales comparison
    // ==========================================================================
    loadGraphPath(step) {
      if (!this.currentExample) {
        this.graphPathNodes = [];
        this.financeTraversal = [];
        this.salesTraversal = [];
        return;
      }

      // Load Finance traversal with layer info
      const financeGraph = this.currentExample.interpretations?.FINANCE?.graphTraversal || [];
      this.financeTraversal = financeGraph.map(edge => ({
        from: edge.from,
        to: edge.to,
        type: edge.type,
        confidence: edge.confidence,
        layerFrom: this.getLayerFromNode(edge.from),
        layerTo: this.getLayerFromNode(edge.to)
      }));

      // Load Sales traversal with layer info
      const salesGraph = this.currentExample.interpretations?.SALES?.graphTraversal || [];
      this.salesTraversal = salesGraph.map(edge => ({
        from: edge.from,
        to: edge.to,
        type: edge.type,
        confidence: edge.confidence,
        layerFrom: this.getLayerFromNode(edge.from),
        layerTo: this.getLayerFromNode(edge.to)
      }));

      // Legacy support for simple path display
      const financePath = this.currentExample.interpretations?.FINANCE?.path || [];
      this.graphPathNodes = financePath;
      this.highlightedPathIndex = -1;
    },

    getLayerFromNode(nodeName) {
      if (nodeName.startsWith('term_')) return 'business';
      if (nodeName.startsWith('metric_')) return 'semantic';
      if (nodeName.startsWith('fct_') || nodeName.startsWith('dim_') || nodeName.startsWith('stg_')) return 'logical';
      return 'physical'; // user_activity, support_tickets, etc.
    },

    getLayerColor(layer) {
      const colors = {
        business: '#fbbf24',  // Amber
        semantic: '#a78bfa',  // Purple
        logical: '#f472b6',   // Pink
        physical: '#22d3ee'   // Cyan
      };
      return colors[layer] || '#22d3ee';
    },

    async animateGraphPath() {
      this.highlightedPathIndex = -1;

      for (let i = 0; i < this.graphPathNodes.length; i++) {
        await new Promise(resolve => {
          setTimeout(() => {
            this.highlightedPathIndex = i;
            resolve();
          }, 400);
        });
      }
    },

    getNodeColor(nodeName) {
      // Determine color based on node name prefix/pattern
      if (nodeName.startsWith('term_')) return '#fbbf24'; // Business - amber
      if (nodeName.startsWith('metric_')) return '#a78bfa'; // Semantic - purple
      if (nodeName.startsWith('fct_') || nodeName.startsWith('dim_') || nodeName.startsWith('stg_')) return '#f472b6'; // Logical - pink
      return '#22d3ee'; // Physical - cyan
    },

    // ==========================================================================
    // Pipeline Helpers
    // ==========================================================================
    getPipelineStageClass(stage) {
      const state = this.pipelineState[stage];
      if (state === 'active') {
        return 'active bg-gradient-to-br from-white/10 to-white/5 border border-white/20';
      } else if (state === 'complete') {
        return 'complete bg-green-500/10 border border-green-500/30';
      }
      return 'pending';
    },

    // ==========================================================================
    // Explore Mode
    // ==========================================================================
    selectExploreQuestion(key) {
      this.selectedExploreQuestion = key;
      const example = this.nl2sqlExamples[key];

      if (example) {
        // Load Finance data
        if (example.interpretations?.FINANCE) {
          this.exploreFinanceData = {
            interpretation: example.interpretations.FINANCE.interpretation,
            description: example.interpretations.FINANCE.description,
            sql: example.interpretations.FINANCE.sql
          };
        } else {
          this.exploreFinanceData = null;
        }

        // Load Sales data
        if (example.interpretations?.SALES) {
          this.exploreSalesData = {
            interpretation: example.interpretations.SALES.interpretation,
            description: example.interpretations.SALES.description,
            sql: example.interpretations.SALES.sql
          };
        } else {
          this.exploreSalesData = null;
        }

        // Re-highlight SQL
        this.$nextTick(() => {
          Prism.highlightAll();
        });
      }
    }
  };
}

// Make available globally for Alpine
window.nl2sqlWalkthroughApp = nl2sqlWalkthroughApp;
