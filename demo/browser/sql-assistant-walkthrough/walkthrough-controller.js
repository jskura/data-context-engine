/**
 * SQL Assistant Walkthrough Controller
 *
 * Alpine.js app that orchestrates the SQL Assistant walkthrough experience.
 * Handles mode switching, step navigation, editor state, and mock data injection.
 */

function sqlAssistantWalkthroughApp() {
  return {
    // ==========================================================================
    // State
    // ==========================================================================
    loading: true,
    mobileMenuOpen: false,
    mode: 'guided', // 'guided' or 'explore'
    currentStep: 0,
    steps: [],

    // Editor state
    editor: null,
    currentQuery: '',

    // Role state
    currentRole: 'SALES',
    roles: {
      FINANCE: { name: 'Finance', color: '#22d3ee' },
      SALES: { name: 'Sales', color: '#a78bfa' },
      PRODUCT: { name: 'Product', color: '#34d399' },
      OPERATIONS: { name: 'Operations', color: '#f472b6' }
    },

    // Assistant state
    suggestedTables: [],
    joinPaths: [],
    warnings: [],

    // Disambiguation state
    showDisambiguation: false,
    disambiguationTerm: 'revenue',
    disambiguationOptions: [
      { id: 'recognized', label: 'Recognized Revenue', description: 'GAAP-compliant revenue', isRoleDefault: false },
      { id: 'arr', label: 'ARR (Annual Recurring)', description: 'Annual recurring revenue', isRoleDefault: true },
      { id: 'gross', label: 'Gross Revenue', description: 'Before discounts and refunds', isRoleDefault: false }
    ],
    selectedInterpretation: 'arr',

    // Results state
    queryResults: null,
    queryExecutionTime: null,

    // Highlight state for GSAP animations
    activeHighlights: [],

    // Sample questions
    sampleQuestions: [
      "What's our revenue?",
      "Top customers by segment",
      "Show active subscriptions",
      "Customer churn rate",
      "Orders with PII"
    ],

    // ==========================================================================
    // Initialization
    // ==========================================================================
    async init() {
      console.log('[SQL Walkthrough] Starting initialization...');

      try {
        // Wait for dependencies
        await this.waitForDependencies();

        // Load step definitions
        this.steps = window.SQL_ASSISTANT_WALKTHROUGH_STEPS || [];
        console.log('[SQL Walkthrough] Loaded', this.steps.length, 'steps');

        // Initialize editor
        await this.initEditor();

        // Set up event handlers
        this.setupEventHandlers();

        // Apply initial state
        if (this.steps.length > 0) {
          await this.goToStep(0);
        }

        // Done loading
        this.loading = false;
        console.log('[SQL Walkthrough] Initialization complete!');
      } catch (error) {
        console.error('[SQL Walkthrough] Initialization error:', error);
        this.loading = false;
      }
    },

    async waitForDependencies() {
      console.log('[SQL Walkthrough] Waiting for dependencies...');

      // Wait for GSAP
      let attempts = 0;
      while (typeof gsap === 'undefined' && attempts < 100) {
        await new Promise(resolve => setTimeout(resolve, 50));
        attempts++;
      }
      console.log('[SQL Walkthrough] GSAP ready');

      // Wait for CodeMirror
      attempts = 0;
      while (!window.CodeMirror?.EditorView && attempts < 100) {
        await new Promise(resolve => setTimeout(resolve, 50));
        attempts++;
      }
      console.log('[SQL Walkthrough] CodeMirror ready');

      // Wait for step definitions
      attempts = 0;
      while (!window.SQL_ASSISTANT_WALKTHROUGH_STEPS && attempts < 100) {
        await new Promise(resolve => setTimeout(resolve, 50));
        attempts++;
      }
      console.log('[SQL Walkthrough] Steps ready:', window.SQL_ASSISTANT_WALKTHROUGH_STEPS?.length, 'steps');
    },

    async initEditor() {
      const container = document.getElementById('sql-editor');
      if (!container) {
        console.warn('[SQL Walkthrough] Editor container not found');
        return;
      }

      const { EditorView, basicSetup, sql, PostgreSQL, oneDark } = window.CodeMirror;

      // Create editor with SQL support
      this.editor = new EditorView({
        doc: '-- Welcome to the SQL Assistant!\n\nSELECT * FROM ',
        extensions: [
          basicSetup,
          sql({ dialect: PostgreSQL }),
          oneDark,
          EditorView.updateListener.of((update) => {
            if (update.docChanged) {
              this.currentQuery = update.state.doc.toString();
            }
          }),
          EditorView.theme({
            '&': {
              height: '100%',
              fontSize: '13px'
            },
            '.cm-scroller': {
              fontFamily: "'JetBrains Mono', monospace"
            }
          }),
          EditorView.editable.of(this.mode === 'explore')
        ],
        parent: container
      });

      console.log('[SQL Walkthrough] Editor initialized');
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
    // Mode Management
    // ==========================================================================
    setMode(newMode) {
      this.mode = newMode;

      // Update editor editability
      if (this.editor) {
        const isEditable = newMode === 'explore';

        // Rebuild editor with new editability
        const container = document.getElementById('sql-editor');
        const currentDoc = this.editor.state.doc.toString();
        this.editor.destroy();

        const { EditorView, basicSetup, sql, PostgreSQL, oneDark } = window.CodeMirror;

        this.editor = new EditorView({
          doc: currentDoc,
          extensions: [
            basicSetup,
            sql({ dialect: PostgreSQL }),
            oneDark,
            EditorView.updateListener.of((update) => {
              if (update.docChanged) {
                this.currentQuery = update.state.doc.toString();
                if (this.mode === 'explore') {
                  this.analyzeQuery();
                }
              }
            }),
            EditorView.theme({
              '&': {
                height: '100%',
                fontSize: '13px'
              },
              '.cm-scroller': {
                fontFamily: "'JetBrains Mono', monospace"
              }
            }),
            EditorView.editable.of(isEditable)
          ],
          parent: container
        });
      }

      // Clear highlights when switching to explore
      if (newMode === 'explore') {
        this.clearHighlights();
        // Reset to explore state
        this.suggestedTables = [];
        this.joinPaths = [];
        this.warnings = [];
        this.showDisambiguation = false;
        this.queryResults = null;
      }
    },

    // ==========================================================================
    // Step Navigation
    // ==========================================================================
    getCurrentStep() {
      return this.steps[this.currentStep] || null;
    },

    async goToStep(index) {
      if (index < 0 || index >= this.steps.length) return;

      console.log('[SQL Walkthrough] Going to step', index);
      this.currentStep = index;
      const step = this.steps[index];

      if (step) {
        // Update editor content
        if (step.editorState?.sql) {
          const newSQL = step.editorState.sql;
          console.log('[SQL Walkthrough] Updating editor with:', newSQL.substring(0, 50) + '...');

          // Use the updateEditorContent method for reliable updates
          this.updateEditorContent(newSQL);

          // Flash effect on editor to show change
          const editorContainer = document.getElementById('sql-editor');
          if (editorContainer) {
            editorContainer.style.transition = 'box-shadow 0.3s ease';
            editorContainer.style.boxShadow = '0 0 20px rgba(99, 102, 241, 0.5)';
            setTimeout(() => {
              editorContainer.style.boxShadow = 'none';
            }, 500);
          }
        }

        // Update assistant state
        if (step.assistantState) {
          this.currentRole = step.assistantState.role || 'SALES';
          this.suggestedTables = step.assistantState.suggestedTables || [];
          this.joinPaths = step.assistantState.joinPaths || [];
          this.warnings = step.assistantState.warnings || [];
        }

        // Handle disambiguation
        this.showDisambiguation = step.showDisambiguation || false;

        // Handle mock results
        this.queryResults = step.mockResults || null;
        if (step.mockResults) {
          this.queryExecutionTime = Math.round(150 + Math.random() * 200);
        }

        // Apply highlights
        this.applyHighlights(step.highlights || []);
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
      if (content && typeof gsap !== 'undefined') {
        gsap.fromTo(content,
          { opacity: 0, x: 20 },
          { opacity: 1, x: 0, duration: 0.4, ease: 'power2.out' }
        );
      }
    },

    // ==========================================================================
    // Highlight Management
    // ==========================================================================
    applyHighlights(selectors) {
      // Clear existing highlights
      this.clearHighlights();

      // Apply new highlights
      selectors.forEach(selector => {
        const elements = document.querySelectorAll(selector);
        elements.forEach(el => {
          el.classList.add('walkthrough-highlight');
          this.activeHighlights.push(el);

          // GSAP pulse animation
          if (typeof gsap !== 'undefined') {
            gsap.to(el, {
              boxShadow: '0 0 20px rgba(99, 102, 241, 0.6), 0 0 40px rgba(99, 102, 241, 0.3)',
              duration: 1,
              repeat: -1,
              yoyo: true,
              ease: 'power2.inOut'
            });
          }
        });
      });
    },

    clearHighlights() {
      this.activeHighlights.forEach(el => {
        el.classList.remove('walkthrough-highlight');
        if (typeof gsap !== 'undefined') {
          gsap.killTweensOf(el);
          gsap.set(el, { boxShadow: 'none' });
        }
      });
      this.activeHighlights = [];
    },

    // ==========================================================================
    // Role Management
    // ==========================================================================
    setRole(role) {
      this.currentRole = role;

      // In explore mode, re-analyze query with new role
      if (this.mode === 'explore') {
        this.analyzeQuery();
      }
    },

    getRoleColor(role) {
      return this.roles[role]?.color || '#a78bfa';
    },

    // ==========================================================================
    // Query Analysis (Explore Mode)
    // ==========================================================================
    analyzeQuery() {
      if (!this.currentQuery || this.currentQuery.length < 5) {
        this.suggestedTables = [];
        this.joinPaths = [];
        this.warnings = [];
        return;
      }

      // Simple analysis for demo
      const queryLower = this.currentQuery.toLowerCase();

      // Detect tables mentioned
      const tablePattern = /(?:from|join)\s+(\w+)/gi;
      const matches = [...queryLower.matchAll(tablePattern)];
      const detectedTables = matches.map(m => m[1]);

      // Generate suggestions based on query content
      this.updateSuggestionsForExplore(queryLower, detectedTables);
      this.updateWarningsForExplore(queryLower, detectedTables);

      // Check for ambiguous terms
      if (queryLower.includes('revenue') && !this.showDisambiguation) {
        // Don't auto-show in explore mode, let user discover
      }
    },

    updateSuggestionsForExplore(queryLower, detectedTables) {
      const suggestions = [];

      if (queryLower.includes('customer') || queryLower.includes('segment')) {
        suggestions.push({ name: 'customers', confidence: 92, reason: 'Matches query terms' });
      }
      if (queryLower.includes('order') || queryLower.includes('revenue')) {
        suggestions.push({ name: 'orders', confidence: 88, reason: 'Revenue-related' });
      }
      if (queryLower.includes('subscription') || queryLower.includes('arr')) {
        suggestions.push({ name: 'subscriptions', confidence: 85, reason: 'Subscription metrics' });
      }
      if (queryLower.includes('activity') || queryLower.includes('engagement')) {
        suggestions.push({ name: 'user_activity', confidence: 78, reason: 'Engagement data' });
      }

      // Always show at least some suggestions
      if (suggestions.length === 0) {
        suggestions.push(
          { name: 'customers', confidence: 75, reason: 'Common starting point' },
          { name: 'orders', confidence: 72, reason: 'Transaction data' },
          { name: 'subscriptions', confidence: 68, reason: 'Subscription data' }
        );
      }

      this.suggestedTables = suggestions;
    },

    updateWarningsForExplore(queryLower, detectedTables) {
      const warnings = [];

      // PII detection
      if (queryLower.includes('email')) {
        warnings.push({
          id: 'pii-email',
          type: 'pii',
          title: 'PII Column: email',
          message: 'The column "email" contains personally identifiable information.',
          suggestion: 'HASH(email) AS email_masked'
        });
      }

      if (queryLower.includes('name') && !queryLower.includes('plan_name')) {
        warnings.push({
          id: 'pii-name',
          type: 'pii',
          title: 'PII Column: name',
          message: 'The column "name" may contain personally identifiable information.',
          suggestion: null
        });
      }

      // Performance warnings
      if (detectedTables.includes('user_activity') && !queryLower.includes('where')) {
        warnings.push({
          id: 'perf-activity',
          type: 'performance',
          title: 'Large Table Scan',
          message: 'Table "user_activity" has 2.4M rows. Consider adding a WHERE clause.',
          suggestion: null
        });
      }

      if (queryLower.includes('select *') && !queryLower.includes('limit')) {
        warnings.push({
          id: 'perf-star',
          type: 'performance',
          title: 'SELECT * Without LIMIT',
          message: 'Consider specifying columns or adding a LIMIT clause.',
          suggestion: null
        });
      }

      this.warnings = warnings;
    },

    // ==========================================================================
    // Editor Content Management
    // ==========================================================================
    updateEditorContent(newContent) {
      console.log('[SQL Walkthrough] Updating editor content...');

      // Try to update existing editor first (most reliable)
      if (this.editor && this.editor.state) {
        try {
          const currentLength = this.editor.state.doc.length;
          this.editor.dispatch({
            changes: {
              from: 0,
              to: currentLength,
              insert: newContent
            }
          });
          this.currentQuery = newContent;
          console.log('[SQL Walkthrough] Editor content updated via dispatch');
          return;
        } catch (error) {
          console.warn('[SQL Walkthrough] Dispatch failed, will try recreating:', error);
        }
      }

      // Fallback: recreate editor
      this.recreateEditorWithContent(newContent);
    },

    recreateEditorWithContent(content) {
      console.log('[SQL Walkthrough] Recreating editor with new content...');

      const container = document.getElementById('sql-editor');
      if (!container) {
        console.error('[SQL Walkthrough] Editor container not found');
        return;
      }

      // Check if CodeMirror is available
      if (!window.CodeMirror || !window.CodeMirror.EditorView) {
        console.error('[SQL Walkthrough] CodeMirror not loaded yet');
        return;
      }

      // Destroy old editor if it exists
      if (this.editor) {
        try {
          this.editor.destroy();
        } catch (e) {
          console.warn('[SQL Walkthrough] Error destroying editor:', e);
        }
        this.editor = null;
      }

      // Clear the container
      container.innerHTML = '';

      // Get CodeMirror modules
      const { EditorView, basicSetup, sql, PostgreSQL, oneDark } = window.CodeMirror;

      try {
        // Create new editor with the content
        this.editor = new EditorView({
          doc: content,
          extensions: [
            basicSetup,
            sql({ dialect: PostgreSQL }),
            oneDark,
            EditorView.updateListener.of((update) => {
              if (update.docChanged) {
                this.currentQuery = update.state.doc.toString();
              }
            }),
            EditorView.theme({
              '&': {
                height: '100%',
                fontSize: '13px'
              },
              '.cm-scroller': {
                fontFamily: "'JetBrains Mono', monospace"
              }
            }),
            EditorView.editable.of(this.mode === 'explore')
          ],
          parent: container
        });

        this.currentQuery = content;
        console.log('[SQL Walkthrough] Editor recreated successfully');
      } catch (error) {
        console.error('[SQL Walkthrough] Failed to create editor:', error);
      }
    },

    // ==========================================================================
    // Editor Actions
    // ==========================================================================
    setQuestion(question) {
      if (!this.editor || this.mode !== 'explore') return;

      // Simple SQL stub generation
      let sqlStub = `-- ${question}\n\nSELECT \n  *\nFROM \n  `;

      if (question.toLowerCase().includes('revenue')) {
        sqlStub = `-- ${question}\n\nSELECT \n  SUM(net_amount) AS revenue\nFROM \n  orders\nWHERE \n  status = 'completed'`;
      } else if (question.toLowerCase().includes('customer')) {
        sqlStub = `-- ${question}\n\nSELECT \n  segment,\n  COUNT(*) AS customer_count\nFROM \n  customers\nGROUP BY \n  segment`;
      } else if (question.toLowerCase().includes('subscription')) {
        sqlStub = `-- ${question}\n\nSELECT \n  plan_name,\n  COUNT(*) AS count,\n  SUM(mrr) AS total_mrr\nFROM \n  subscriptions\nWHERE \n  status = 'active'\nGROUP BY \n  plan_name`;
      }

      this.editor.dispatch({
        changes: {
          from: 0,
          to: this.editor.state.doc.length,
          insert: sqlStub
        }
      });

      this.analyzeQuery();
    },

    insertTable(tableName) {
      if (!this.editor || this.mode !== 'explore') return;

      const pos = this.editor.state.selection.main.head;
      this.editor.dispatch({
        changes: { from: pos, insert: tableName }
      });
      this.editor.focus();
    },

    insertJoin(join) {
      if (!this.editor || this.mode !== 'explore') return;

      const joinClause = `\n  ${join.joinType || 'INNER'} JOIN ${join.to} ON ${join.condition}`;
      const pos = this.editor.state.selection.main.head;
      this.editor.dispatch({
        changes: { from: pos, insert: joinClause }
      });
      this.editor.focus();
    },

    applySuggestion(warning) {
      if (warning.suggestion && this.editor && this.mode === 'explore') {
        console.log('Apply suggestion:', warning.suggestion);
        // In a full implementation, this would find and replace the column
      }
    },

    // ==========================================================================
    // Query Execution
    // ==========================================================================
    async runQuery() {
      if (this.mode !== 'explore') return;

      // Simulate query execution
      this.queryResults = null;
      this.queryExecutionTime = null;

      const startTime = performance.now();

      // Simulate network delay
      await new Promise(resolve => setTimeout(resolve, 200 + Math.random() * 300));

      // Generate mock results based on query
      const queryLower = this.currentQuery.toLowerCase();

      if (queryLower.includes('customer')) {
        this.queryResults = {
          columns: ['segment', 'customer_count', 'total_value'],
          rows: [
            ['Enterprise', '124', '$2,450,000'],
            ['SMB', '456', '$890,000'],
            ['Startup', '892', '$340,000']
          ]
        };
      } else if (queryLower.includes('subscription')) {
        this.queryResults = {
          columns: ['plan_name', 'count', 'total_mrr'],
          rows: [
            ['Enterprise', '124', '$248,000'],
            ['Pro', '456', '$91,200'],
            ['Free', '2,340', '$0']
          ]
        };
      } else {
        this.queryResults = {
          columns: ['id', 'value', 'status'],
          rows: [
            ['1', 'Sample 1', 'active'],
            ['2', 'Sample 2', 'active'],
            ['3', 'Sample 3', 'inactive']
          ]
        };
      }

      this.queryExecutionTime = Math.round(performance.now() - startTime);
    },

    // ==========================================================================
    // Disambiguation
    // ==========================================================================
    applyInterpretation() {
      console.log('Applied interpretation:', this.selectedInterpretation);
      this.showDisambiguation = false;
    },

    // ==========================================================================
    // Helpers
    // ==========================================================================
    getConfidenceColor(confidence) {
      if (confidence >= 90) return 'text-green-400';
      if (confidence >= 70) return 'text-cyan-400';
      if (confidence >= 50) return 'text-amber-400';
      return 'text-gray-400';
    },

    getConfidenceBarColor(confidence) {
      if (confidence >= 90) return 'from-green-400 to-cyan-400';
      if (confidence >= 70) return 'from-cyan-400 to-blue-400';
      if (confidence >= 50) return 'from-yellow-400 to-amber-400';
      return 'from-gray-400 to-gray-500';
    },

    getWarningIcon(type) {
      if (type === 'pii') {
        return `<svg class="w-5 h-5 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/>
        </svg>`;
      }
      return `<svg class="w-5 h-5 text-amber-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
      </svg>`;
    }
  };
}

// Make available globally for Alpine
window.sqlAssistantWalkthroughApp = sqlAssistantWalkthroughApp;
