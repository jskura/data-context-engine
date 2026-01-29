/**
 * Walkthrough Main Controller
 *
 * Alpine.js app that orchestrates the walkthrough experience.
 * Handles mode switching, step navigation, and graph state management.
 */

function walkthroughApp() {
  return {
    // ==========================================================================
    // State
    // ==========================================================================
    loading: true,
    mobileMenuOpen: false,
    mode: 'guided', // 'guided' or 'explore'
    currentStep: 0,
    steps: [],
    selectedNode: null,
    cytoscape: null,

    // ==========================================================================
    // Initialization
    // ==========================================================================
    async init() {
      // Wait for dependencies to load
      await this.waitForDependencies();

      // Load step definitions
      this.steps = window.WALKTHROUGH_STEPS || [];

      // Initialize the graph
      await this.initGraph();

      // Set up event handlers
      this.setupEventHandlers();

      // Apply initial state
      if (this.steps.length > 0) {
        await this.goToStep(0);
      }

      // Done loading
      this.loading = false;

      // Log for debugging
      console.log('Walkthrough initialized with', this.steps.length, 'steps');
    },

    async waitForDependencies() {
      // Wait for GSAP
      while (typeof gsap === 'undefined') {
        await new Promise(resolve => setTimeout(resolve, 50));
      }

      // Wait for graph data
      while (!window.GRAPH_NODES || !window.GRAPH_EDGES) {
        await new Promise(resolve => setTimeout(resolve, 50));
      }

      // Wait for step definitions
      while (!window.WALKTHROUGH_STEPS) {
        await new Promise(resolve => setTimeout(resolve, 50));
      }

      // Wait for graph module
      while (!window.WalkthroughGraph) {
        await new Promise(resolve => setTimeout(resolve, 50));
      }
    },

    async initGraph() {
      const container = document.getElementById('cy');
      if (!container) {
        console.error('Graph container not found');
        return;
      }

      try {
        this.cytoscape = await window.WalkthroughGraph.init(
          container,
          window.GRAPH_NODES,
          window.GRAPH_EDGES
        );
        console.log('Graph initialized successfully');
      } catch (error) {
        console.error('Failed to initialize graph:', error);
      }
    },

    setupEventHandlers() {
      // Node click handler for explore mode
      window.WalkthroughGraph.onNodeClick((nodeData) => {
        if (this.mode === 'explore') {
          this.selectedNode = this.enrichNodeData(nodeData);
        }
      });

      // Background click to deselect
      window.WalkthroughGraph.onBackgroundClick(() => {
        this.selectedNode = null;
      });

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

      if (step && step.graphState) {
        await window.WalkthroughGraph.applyState(step.graphState);
      }

      // Animate panel content
      this.animateStepContent();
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
    // Node Data Enrichment
    // ==========================================================================
    enrichNodeData(nodeData) {
      if (!nodeData) return null;

      // Add layer label
      const layerLabels = {
        physical: 'Physical',
        logical: 'Logical',
        semantic: 'Semantic',
        business: 'Business'
      };

      // Get description from mock data
      let description = '';
      let stats = null;

      if (nodeData.layer === 'physical') {
        const table = window.MOCK_DATA.tables.find(t => t.id === nodeData.id);
        if (table) {
          description = table.description;
          stats = {
            rows: table.rows?.toLocaleString() || 'N/A',
            columns: table.columns?.length || 0,
            freshness: `${table.freshnessHours}h` || 'N/A',
            quality: `${table.qualityScore}%` || 'N/A'
          };
        }
      } else if (nodeData.layer === 'logical') {
        const model = window.MOCK_DATA.dbtModels.find(m => m.id === nodeData.id);
        if (model) {
          description = model.description;
          stats = {
            type: model.modelType,
            materialization: model.materialization
          };
        }
      } else if (nodeData.layer === 'semantic') {
        const metric = window.MOCK_DATA.metrics.find(m => m.id === nodeData.id);
        if (metric) {
          description = metric.description;
          stats = {
            type: metric.metricType,
            base_table: metric.baseTable
          };
        }
      } else if (nodeData.layer === 'business') {
        // Extract term name from ID (e.g., 'term_revenue' -> 'revenue')
        const termName = nodeData.id.replace('term_', '');
        const term = window.GLOSSARY_TERMS[termName];
        if (term) {
          description = term.description;
          stats = {
            interpretations: term.interpretations?.length || 0,
            category: term.category
          };
        }
      }

      return {
        ...nodeData,
        layerLabel: layerLabels[nodeData.layer] || nodeData.layer,
        description: description || `${nodeData.nodeType} in ${nodeData.layer} layer`,
        stats
      };
    },

    // ==========================================================================
    // Graph Controls
    // ==========================================================================
    zoomIn() {
      window.WalkthroughGraph.zoomIn();
    },

    zoomOut() {
      window.WalkthroughGraph.zoomOut();
    },

    fitGraph() {
      window.WalkthroughGraph.fitGraph();
    }
  };
}

// Make available globally for Alpine
window.walkthroughApp = walkthroughApp;
