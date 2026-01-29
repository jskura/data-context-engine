# SQL Assistant Walkthrough

Interactive walkthrough that teaches users how to use the SQL Assistant. This demo guides users through each feature of the SQL Query Assistant using pre-filled examples and highlight overlays.

## Files

| File | Purpose |
|------|---------|
| `walkthrough-steps.js` | 10 step definitions with content, editor state, and assistant state |
| `walkthrough-controller.js` | Alpine.js controller for step navigation and state management |

## Features Demonstrated

1. **Welcome** - Overview of the split layout and Context Assistant
2. **Role Selection** - How role affects suggestions (Finance vs Sales)
3. **Sample Questions** - Starting points for query building
4. **Table Suggestions** - Graph-powered table recommendations with confidence
5. **Confidence Scoring** - Understanding what affects confidence
6. **Join Path Discovery** - Graph-discovered joins between tables
7. **Disambiguation** - Handling ambiguous business terms
8. **PII Warnings** - Automatic detection of sensitive data
9. **Performance Warnings** - Large table scan alerts
10. **Running Queries** - Execution and results

## Duration

Approximately 5 minutes for the guided tour.

## Modes

- **Guided** - Pre-filled SQL with step-by-step explanations (read-only editor)
- **Explore** - Full editing capability to try features freely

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
- `../demo-sql-assistant.html` - Full SQL Assistant demo
- `../shared/mock-data.js` - Mock data source with walkthrough scenarios
