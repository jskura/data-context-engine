# SQL Assistant Walkthrough

Interactive walkthrough that teaches users how to use the SQL Assistant. This demo guides users through each feature of the SQL Query Assistant using pre-filled examples and highlight overlays.

## Duration

Approximately 5 minutes for the guided tour (10 steps).

## Files

| File | Purpose |
|------|---------|
| `walkthrough-steps.js` | 10 step definitions with content, editor state, and assistant state |
| `walkthrough-controller.js` | Alpine.js controller for step navigation and state management |

## Story Flow

The walkthrough builds a complete query step-by-step:

| Step | Feature | SQL State | Key Learning |
|------|---------|-----------|--------------|
| 1 | Business Question | `-- What's our revenue by segment?` | Understanding the problem |
| 2 | Role Selection | Same | Role affects "revenue" interpretation |
| 3 | Table Suggestions | `SELECT * FROM` | Graph suggests tables (subscriptions 95%, customers 92%) |
| 4 | Missing Column | `SELECT SUM(arr), segment FROM subscriptions` | `segment` not in subscriptions |
| 5 | Join Path | `SELECT ... FROM subscriptions s JOIN customers c` | Graph discovers customer_id join (99%) |
| 6 | Disambiguation | Same | "Revenue" → ARR (Sales) vs GAAP (Finance) |
| 7 | GROUP BY | `SELECT ... GROUP BY c.segment` | Adding aggregation |
| 8 | PII Warning | `SELECT ..., email` | Email column flagged |
| 9 | Fix PII | `SELECT ... (without email)` | Remove sensitive column |
| 10 | Results | Complete query | Execute and see results |

## Modes

- **Guided** - Pre-filled SQL with step-by-step explanations (read-only editor)
- **Explore** - Full editing capability to try features freely

## Keyboard Navigation

| Key | Action |
|-----|--------|
| `→` or `Space` | Next step |
| `←` | Previous step |
| Click step dots | Jump to any step |

## Data Assumptions

This demo uses `../shared/mock-data.js` and assumes:

### Tables Used
| Table | Confidence | Reason |
|-------|------------|--------|
| subscriptions | 95% | Contains ARR/MRR for Sales role |
| customers | 92% | Contains segment column |

### Join Relationship
- `subscriptions.customer_id → customers.customer_id` (99% confidence)

### Disambiguation
| Term | Sales Default | Finance Default |
|------|---------------|-----------------|
| revenue | ARR | Recognized Revenue |

### Warnings
| Type | Trigger | Suggestion |
|------|---------|------------|
| PII | `email` column | Remove or hash |
| Performance | `user_activity` table | Add WHERE clause |

## Dependencies

| Library | Source | Purpose |
|---------|--------|---------|
| Tailwind CSS | cdn.tailwindcss.com | Styling |
| Alpine.js | unpkg.com | Reactivity |
| CodeMirror 6 | esm.sh | SQL editor |
| @codemirror/lang-sql | esm.sh | PostgreSQL dialect |
| @codemirror/theme-one-dark | esm.sh | Editor theme |
| GSAP | cdnjs.cloudflare.com | Highlight animations |
| Inter + JetBrains Mono | Google Fonts | Typography |

## Step State Structure

Each step defines:
```javascript
{
  id: 'step-id',
  title: 'Step Title',
  featureLabel: 'Feature Name',
  content: 'HTML content for tour panel',
  editorState: {
    sql: 'SQL to inject',
    readOnly: true
  },
  assistantState: {
    role: 'SALES',
    suggestedTables: [...],
    joinPaths: [...],
    warnings: [...]
  },
  highlights: ['#role-selector', '.table-suggestions'],
  showDisambiguation: false,
  mockResults: null
}
```

## Related Files

- `../demo-sql-assistant-walkthrough.html` - Main HTML page
- `../demo-sql-assistant.html` - Full SQL Assistant demo (interactive)
- `../shared/mock-data.js` - Mock data source
- `../DEMO_INDEX.md` - Consolidated demo documentation
- `../ASSUMPTIONS.md` - Data model assumptions
