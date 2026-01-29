# SQL Assistant Module

Interactive SQL query editor with graph-powered context assistance.

## Overview

This module provides a BigQuery-style SQL editor with real-time assistance:
- Smart table suggestions based on query context
- Join path recommendations with confidence scores
- PII and performance warnings
- Role-based default interpretations
- Disambiguation dialogs for ambiguous business terms

## Files

| File | Purpose |
|------|---------|
| `assistant.js` | Alpine.js main controller with all logic |

## Features

### Table Suggestions
- Tables scored by relevance to current query
- Boost based on column name matches
- Boost based on query frequency
- Boost based on role preferences
- Click to insert into query

### Join Paths
- Automatically detects tables in query
- Shows available foreign key paths
- Displays join confidence scores
- Click to insert JOIN clause

### Warnings
- **PII Detection**: Alerts when query uses PII columns (email, name, etc.)
- **Performance**: Warns about large table scans without WHERE clauses
- **Date Filters**: Suggests adding date filters for timestamped tables

### Disambiguation
- Detects ambiguous business terms in queries
- Shows interpretation options with role defaults
- Allows selection of specific interpretation
- Applies role-based defaults automatically

## Usage

The assistant is accessed via `/demo-sql-assistant.html`.

### Mode Toggle
- **Mock**: Uses client-side mock data for all operations
- **API**: Connects to real backend API (requires server running)

### Role Selector
- **Finance**: Prefers recognized revenue, billing accounts
- **Sales**: Prefers ARR, organizations
- **Product**: Prefers users, engagement metrics
- **Operations**: Prefers tickets, CSAT scores

### Keyboard Shortcuts
- `Ctrl/Cmd + Enter`: Run query
- Standard CodeMirror shortcuts for editing

## Mock Data Integration

The assistant uses data from `/shared/mock-data.js`:
- `TABLES`: Schema definitions with columns
- `FOREIGN_KEYS`: Join relationships
- `GLOSSARY_TERMS`: Ambiguous terms with interpretations
- `ROLE_DEFAULTS`: Role-specific default interpretations

## Query Analysis Flow

1. **On Query Change**:
   - Detect tables from FROM/JOIN clauses
   - Check for ambiguous terms
   - Update suggestions (debounced 300ms)

2. **Table Scoring**:
   - Base score: 50
   - +40 if table name in query
   - +10 per column name match
   - +10 for high query frequency
   - +30 if already in query
   - +15 for role-preferred tables

3. **Warning Generation**:
   - Scan for PII columns
   - Check table sizes without filters
   - Detect missing date filters

## Dependencies

- CodeMirror 6 (loaded from esm.sh)
- @codemirror/basic-setup
- @codemirror/lang-sql
- @codemirror/theme-one-dark
- Alpine.js
- Tailwind CSS

## Customization

To add new features:
1. Add state variables in `sqlAssistantApp()`
2. Add analysis logic in `analyzeQuery()`
3. Update the UI in `demo-sql-assistant.html`

## Related Files

- `/shared/mock-data.js` - Data definitions
- `/demo-sql-assistant.html` - Main HTML page
