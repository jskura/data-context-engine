/**
 * SQL Assistant Main Controller
 *
 * Alpine.js app that orchestrates the SQL query assistant experience.
 * Features:
 * - Smart autocomplete based on graph context
 * - Disambiguation dialogs for ambiguous terms
 * - Join path recommendations
 * - PII and performance warnings
 * - Role-based defaults
 */

function sqlAssistantApp() {
  return {
    // ==========================================================================
    // State
    // ==========================================================================

    // Editor state
    editor: null,
    currentQuery: '',

    // Mode
    useMockData: true,
    apiConnected: false,

    // Role
    currentRole: 'SALES',
    roles: {
      FINANCE: { name: 'Finance', color: '#22d3ee' },
      SALES: { name: 'Sales', color: '#a78bfa' },
      PRODUCT: { name: 'Product', color: '#34d399' },
      OPERATIONS: { name: 'Operations', color: '#f472b6' }
    },

    // Context assistance
    suggestedTables: [],
    joinPaths: [],
    warnings: [],

    // Query results
    queryResults: null,
    queryError: null,
    queryExecutionTime: null,

    // Disambiguation
    showDisambiguation: false,
    disambiguationTerm: '',
    disambiguationQuestion: '',
    disambiguationOptions: [],
    selectedInterpretation: null,

    // Sample questions
    sampleQuestions: [
      "What's our revenue?",
      "Top customers by segment",
      "Show active subscriptions",
      "Customer churn rate",
      "Orders with PII"
    ],

    // Detected tables in query
    detectedTables: [],

    // ==========================================================================
    // Initialization
    // ==========================================================================

    async init() {
      // Wait for CodeMirror to load
      await this.waitForCodeMirror();

      // Initialize editor
      this.initEditor();

      // Check API connection
      this.checkApiConnection();

      // Set up query analysis debounce
      this.setupQueryAnalysis();

      console.log('SQL Assistant initialized');
    },

    async waitForCodeMirror() {
      while (!window.CodeMirror?.EditorView) {
        await new Promise(resolve => setTimeout(resolve, 50));
      }
    },

    initEditor() {
      const container = document.getElementById('sql-editor');
      if (!container) return;

      const { EditorView, basicSetup, sql, PostgreSQL, oneDark } = window.CodeMirror;

      // Create editor with SQL support
      this.editor = new EditorView({
        doc: '-- Write your SQL query here\nSELECT \n  *\nFROM \n  ',
        extensions: [
          basicSetup,
          sql({ dialect: PostgreSQL }),
          oneDark,
          EditorView.updateListener.of((update) => {
            if (update.docChanged) {
              this.currentQuery = update.state.doc.toString();
              this.onQueryChange();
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
          })
        ],
        parent: container
      });
    },

    async checkApiConnection() {
      try {
        const response = await fetch('http://localhost:8000/api/v1/health', {
          method: 'GET',
          signal: AbortSignal.timeout(2000)
        });
        this.apiConnected = response.ok;
      } catch {
        this.apiConnected = false;
      }
    },

    setupQueryAnalysis() {
      // Debounced analysis
      let timeout = null;
      this.$watch('currentQuery', () => {
        clearTimeout(timeout);
        timeout = setTimeout(() => this.analyzeQuery(), 300);
      });
    },

    // ==========================================================================
    // Query Analysis
    // ==========================================================================

    onQueryChange() {
      // Clear previous state
      this.queryError = null;

      // Detect tables in query
      this.detectTables();

      // Check for ambiguous terms
      this.checkForAmbiguousTerms();
    },

    analyzeQuery() {
      if (!this.currentQuery || this.currentQuery.length < 5) {
        this.suggestedTables = [];
        this.joinPaths = [];
        this.warnings = [];
        return;
      }

      // Update suggestions
      this.updateTableSuggestions();
      this.updateJoinPaths();
      this.updateWarnings();
    },

    detectTables() {
      // Simple regex to find table names after FROM or JOIN
      const query = this.currentQuery.toLowerCase();
      const tablePattern = /(?:from|join)\s+(\w+)/gi;
      const matches = [...query.matchAll(tablePattern)];

      this.detectedTables = matches.map(m => m[1]);
    },

    checkForAmbiguousTerms() {
      if (!window.GLOSSARY_TERMS) return;

      const queryLower = this.currentQuery.toLowerCase();

      // Check each glossary term
      for (const [term, data] of Object.entries(window.GLOSSARY_TERMS)) {
        if (data.disambiguationRequired && queryLower.includes(term)) {
          // Found an ambiguous term - show disambiguation dialog
          this.showDisambiguationDialog(term, data);
          break; // Only show one at a time
        }
      }
    },

    // ==========================================================================
    // Table Suggestions
    // ==========================================================================

    updateTableSuggestions() {
      if (!window.TABLES) {
        this.suggestedTables = [];
        return;
      }

      const queryLower = this.currentQuery.toLowerCase();

      // Score each table based on relevance
      const scored = window.TABLES.map(table => {
        let score = 50; // Base score

        // Boost if table name appears in query
        if (queryLower.includes(table.name.toLowerCase())) {
          score += 40;
        }

        // Boost based on column name matches
        const columnMatches = table.columns.filter(col =>
          queryLower.includes(col.name.toLowerCase())
        ).length;
        score += columnMatches * 10;

        // Boost based on query frequency
        score += Math.min(table.queryCountWeek / 100, 10);

        // Boost if already detected in query
        if (this.detectedTables.includes(table.name.toLowerCase())) {
          score += 30;
        }

        // Boost based on role preferences
        const roleConfig = window.ROLE_DEFAULTS[this.currentRole];
        if (roleConfig) {
          const preferredTables = this.getPreferredTablesForRole(roleConfig);
          if (preferredTables.includes(table.id)) {
            score += 15;
          }
        }

        return {
          ...table,
          confidence: Math.min(Math.round(score), 99)
        };
      });

      // Sort by confidence and take top 5
      this.suggestedTables = scored
        .sort((a, b) => b.confidence - a.confidence)
        .slice(0, 5);
    },

    getPreferredTablesForRole(roleConfig) {
      // Map role defaults to tables
      const preferredTables = [];

      for (const [term, interpretationId] of Object.entries(roleConfig.defaultInterpretations || {})) {
        const glossaryTerm = window.GLOSSARY_TERMS[term];
        if (glossaryTerm) {
          const interpretation = glossaryTerm.interpretations.find(i => i.id === interpretationId);
          if (interpretation?.table) {
            preferredTables.push(interpretation.table);
          }
        }
      }

      return preferredTables;
    },

    // ==========================================================================
    // Join Paths
    // ==========================================================================

    updateJoinPaths() {
      if (!window.FOREIGN_KEYS || this.detectedTables.length < 2) {
        this.joinPaths = [];
        return;
      }

      const joins = [];

      // Find foreign keys between detected tables
      for (const fk of window.FOREIGN_KEYS) {
        const [fromTable, fromCol] = fk.from.split('.');
        const [toTable, toCol] = fk.to.split('.');

        // Check if both tables are in the query
        if (this.detectedTables.includes(fromTable.toLowerCase()) ||
            this.detectedTables.includes(toTable.toLowerCase())) {
          joins.push({
            id: `${fromTable}-${toTable}`,
            from: fromTable,
            to: toTable,
            condition: `${fromTable}.${fromCol} = ${toTable}.${toCol}`,
            confidence: Math.round(fk.confidence * 100),
            joinType: fk.joinType
          });
        }
      }

      this.joinPaths = joins;
    },

    // ==========================================================================
    // Warnings
    // ==========================================================================

    updateWarnings() {
      const newWarnings = [];

      // Check for PII columns
      for (const tableName of this.detectedTables) {
        const table = window.TABLES?.find(t => t.name.toLowerCase() === tableName.toLowerCase());
        if (table) {
          const piiCols = table.columns.filter(c => c.isPII);
          for (const col of piiCols) {
            if (this.currentQuery.toLowerCase().includes(col.name.toLowerCase())) {
              newWarnings.push({
                id: `pii-${table.name}-${col.name}`,
                type: 'pii',
                title: `PII Column: ${col.name}`,
                message: `The column "${col.name}" contains personally identifiable information. Consider masking or excluding.`,
                suggestion: `HASH(${col.name}) AS ${col.name}_masked`
              });
            }
          }
        }
      }

      // Check for large table scans without filters
      for (const tableName of this.detectedTables) {
        const table = window.TABLES?.find(t => t.name.toLowerCase() === tableName.toLowerCase());
        if (table && table.rows > 100000) {
          const hasWhere = this.currentQuery.toLowerCase().includes('where');
          if (!hasWhere) {
            newWarnings.push({
              id: `perf-${table.name}`,
              type: 'performance',
              title: 'Large Table Scan',
              message: `Table "${table.name}" has ${table.rows.toLocaleString()} rows. Consider adding a WHERE clause to filter results.`,
              suggestion: null
            });
          }
        }
      }

      // Check for missing date filter
      const hasDateColumn = this.detectedTables.some(tableName => {
        const table = window.TABLES?.find(t => t.name.toLowerCase() === tableName.toLowerCase());
        return table?.columns.some(c =>
          c.name.includes('date') || c.name.includes('timestamp') || c.type === 'DATE' || c.type === 'TIMESTAMP'
        );
      });

      if (hasDateColumn && !this.currentQuery.toLowerCase().match(/where.*date|where.*timestamp/)) {
        newWarnings.push({
          id: 'perf-date',
          type: 'performance',
          title: 'Consider Date Filter',
          message: 'Tables contain date columns. Adding a date filter can significantly improve performance.',
          suggestion: null
        });
      }

      this.warnings = newWarnings;
    },

    // ==========================================================================
    // Disambiguation
    // ==========================================================================

    showDisambiguationDialog(term, data) {
      // Don't show if already showing
      if (this.showDisambiguation && this.disambiguationTerm === term) return;

      const roleDefault = window.getRoleDefault(term, this.currentRole);

      this.disambiguationTerm = term;
      this.disambiguationQuestion = data.disambiguationQuestion;
      this.disambiguationOptions = data.interpretations.map(interp => ({
        ...interp,
        isRoleDefault: roleDefault?.id === interp.id
      }));
      this.selectedInterpretation = roleDefault?.id || data.interpretations[0]?.id;
      this.showDisambiguation = true;
    },

    getRoleDefaultLabel() {
      const option = this.disambiguationOptions.find(o => o.isRoleDefault);
      return option?.label || 'None set';
    },

    applyInterpretation() {
      const selected = this.disambiguationOptions.find(o => o.id === this.selectedInterpretation);
      if (!selected) return;

      // For now, just close the dialog
      // In a real implementation, we would modify the query
      console.log('Applied interpretation:', selected);
      this.showDisambiguation = false;

      // Add a suggestion if there's a table
      if (selected.table && !this.detectedTables.includes(selected.table.toLowerCase())) {
        // Could auto-insert the table here
      }
    },

    // ==========================================================================
    // Editor Actions
    // ==========================================================================

    setQuestion(question) {
      // Convert natural language to SQL stub
      const sqlStub = this.questionToSqlStub(question);

      // Update editor
      if (this.editor) {
        this.editor.dispatch({
          changes: {
            from: 0,
            to: this.editor.state.doc.length,
            insert: sqlStub
          }
        });
      }
    },

    questionToSqlStub(question) {
      const q = question.toLowerCase();

      if (q.includes('revenue')) {
        return `-- ${question}\nSELECT \n  SUM(net_amount) AS revenue\nFROM \n  orders\nWHERE \n  status = 'completed'`;
      }

      if (q.includes('top customers')) {
        return `-- ${question}\nSELECT \n  c.segment,\n  COUNT(DISTINCT c.customer_id) AS customer_count,\n  SUM(o.net_amount) AS total_revenue\nFROM \n  customers c\n  JOIN orders o ON c.customer_id = o.customer_id\nGROUP BY \n  c.segment\nORDER BY \n  total_revenue DESC\nLIMIT 10`;
      }

      if (q.includes('subscriptions')) {
        return `-- ${question}\nSELECT \n  plan_name,\n  COUNT(*) AS count,\n  SUM(mrr) AS total_mrr\nFROM \n  subscriptions\nWHERE \n  status = 'active'\nGROUP BY \n  plan_name`;
      }

      if (q.includes('churn')) {
        return `-- ${question}\nSELECT \n  DATE_TRUNC('month', end_date) AS churn_month,\n  COUNT(*) AS churned_count\nFROM \n  subscriptions\nWHERE \n  status = 'churned'\nGROUP BY \n  churn_month\nORDER BY \n  churn_month DESC`;
      }

      if (q.includes('pii')) {
        return `-- ${question}\n-- Warning: This query includes PII columns\nSELECT \n  o.order_id,\n  c.email,  -- PII\n  c.name,   -- PII\n  o.net_amount\nFROM \n  orders o\n  JOIN customers c ON o.customer_id = c.customer_id\nLIMIT 10`;
      }

      return `-- ${question}\nSELECT \n  *\nFROM \n  `;
    },

    insertTable(tableName) {
      // Insert table name at cursor or end
      if (this.editor) {
        const pos = this.editor.state.selection.main.head;
        this.editor.dispatch({
          changes: { from: pos, insert: tableName }
        });
        this.editor.focus();
      }
    },

    insertJoin(join) {
      // Insert JOIN clause
      if (this.editor) {
        const joinClause = `\n  ${join.joinType || 'INNER'} JOIN ${join.to} ON ${join.condition}`;
        const pos = this.editor.state.selection.main.head;
        this.editor.dispatch({
          changes: { from: pos, insert: joinClause }
        });
        this.editor.focus();
      }
    },

    applySuggestion(warning) {
      if (warning.suggestion && this.editor) {
        // Find and replace the column reference
        // This is a simplified implementation
        console.log('Apply suggestion:', warning.suggestion);
      }
    },

    formatQuery() {
      // Simple formatting - in real implementation use sql-formatter
      if (this.editor) {
        const formatted = this.currentQuery
          .replace(/\s+/g, ' ')
          .replace(/\s*,\s*/g, ',\n  ')
          .replace(/\bSELECT\b/gi, 'SELECT\n ')
          .replace(/\bFROM\b/gi, '\nFROM\n ')
          .replace(/\bWHERE\b/gi, '\nWHERE\n ')
          .replace(/\bGROUP BY\b/gi, '\nGROUP BY\n ')
          .replace(/\bORDER BY\b/gi, '\nORDER BY\n ')
          .replace(/\bJOIN\b/gi, '\n JOIN')
          .replace(/\bLIMIT\b/gi, '\nLIMIT');

        this.editor.dispatch({
          changes: { from: 0, to: this.editor.state.doc.length, insert: formatted }
        });
      }
    },

    clearQuery() {
      if (this.editor) {
        this.editor.dispatch({
          changes: { from: 0, to: this.editor.state.doc.length, insert: '' }
        });
      }
      this.queryResults = null;
      this.queryError = null;
    },

    // ==========================================================================
    // Query Execution
    // ==========================================================================

    async runQuery() {
      if (!this.currentQuery.trim()) {
        this.queryError = 'Please enter a query';
        return;
      }

      const startTime = performance.now();

      if (this.useMockData) {
        // Simulate query execution with mock data
        await this.runMockQuery();
      } else {
        // Call real API
        await this.runApiQuery();
      }

      this.queryExecutionTime = Math.round(performance.now() - startTime);
    },

    async runMockQuery() {
      // Simulate network delay
      await new Promise(resolve => setTimeout(resolve, 200 + Math.random() * 300));

      // Parse query to determine mock results
      const queryLower = this.currentQuery.toLowerCase();

      if (queryLower.includes('error') || queryLower.includes('syntax')) {
        this.queryError = 'Syntax error near "error"';
        this.queryResults = null;
        return;
      }

      // Generate mock results based on query
      if (queryLower.includes('revenue') || queryLower.includes('sum')) {
        this.queryResults = {
          columns: ['segment', 'revenue'],
          rows: [
            ['Enterprise', '$2,450,000'],
            ['SMB', '$890,000'],
            ['Startup', '$340,000']
          ]
        };
      } else if (queryLower.includes('customer')) {
        this.queryResults = {
          columns: ['customer_id', 'name', 'segment', 'lifetime_value'],
          rows: [
            ['C001', 'Acme Corp', 'Enterprise', '$125,000'],
            ['C002', 'Tech Startup', 'Startup', '$45,000'],
            ['C003', 'Big Retail', 'Enterprise', '$210,000'],
            ['C004', 'Small Biz', 'SMB', '$18,000'],
            ['C005', 'Growth Co', 'SMB', '$67,000']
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
          columns: ['id', 'value'],
          rows: [
            ['1', 'Sample result 1'],
            ['2', 'Sample result 2'],
            ['3', 'Sample result 3']
          ]
        };
      }

      this.queryError = null;
    },

    async runApiQuery() {
      try {
        const response = await fetch('http://localhost:8000/api/v1/query', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ query: this.currentQuery }),
          signal: AbortSignal.timeout(30000)
        });

        if (!response.ok) {
          throw new Error(`API error: ${response.status}`);
        }

        const data = await response.json();
        this.queryResults = data;
        this.queryError = null;
      } catch (error) {
        this.queryError = error.message;
        this.queryResults = null;
      }
    }
  };
}

// Make available globally for Alpine
window.sqlAssistantApp = sqlAssistantApp;
