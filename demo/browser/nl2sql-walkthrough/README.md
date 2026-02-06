# NL2SQL Walkthrough Demo

Interactive demonstration of how natural language questions get disambiguated and transformed into SQL through the Context Engine's knowledge graph.

## Overview

This demo provides a guided walkthrough showing:
1. How business questions contain ambiguous terms
2. How user role context affects interpretation
3. How the graph is traversed to find the right data
4. How SQL is generated based on context

## Duration

~5 minutes (12 steps)

## Features

- **Horizontal Pipeline Visualization**: Shows the transformation stages (Question → Parse → Disambiguate → Traverse → SQL)
- **Role-Based Comparison**: Side-by-side view of Finance vs Sales interpretations
- **Graph Path Visualization**: Shows traversal through the 4-layer knowledge graph
- **Progressive SQL Reveal**: Step-by-step SQL construction with syntax highlighting
- **Guided Tour + Explore Mode**: Structured narrative with option to try different questions

## File Structure

```
nl2sql-walkthrough/
├── README.md                    # This file
├── nl2sql-walkthrough.js        # Alpine.js main controller
├── nl2sql-steps.js              # 12 step definitions with content and state
├── nl2sql-pipeline.js           # Pipeline visualization component
└── nl2sql-graph.js              # Graph path visualization (extends walkthrough-graph.js)
```

## Usage

The demo is accessible at `demo-nl2sql-walkthrough.html` and linked from the main demos page.

### Modes

1. **Guided Tour**: Step-by-step narrative explaining each stage of NL2SQL processing
2. **Explore Mode**: Try different pre-built questions to see various disambiguation patterns

## Example Questions (Explore Mode)

| Question | Ambiguous Terms | Key Disambiguation |
|----------|-----------------|-------------------|
| "What's our revenue?" | revenue | Finance=Recognized, Sales=ARR |
| "What's our churn rate?" | churn | Finance=Revenue Churn, Sales=Logo Churn |
| "Show me top customers" | top, customers | Multiple disambiguation |
| "What's our growth?" | growth | Revenue vs Customer vs ARR |
| "How many active users?" | active, users | Product vs Sales definitions |

## Technical Details

- Built with Alpine.js for reactivity
- Uses Cytoscape.js for graph visualization (reuses walkthrough-graph.js patterns)
- GSAP for pipeline and content animations
- Prism.js for SQL syntax highlighting
- Tailwind CSS for styling with glassmorphism effects

## Related Components

- `../shared/mock-data.js`: Contains glossary terms, role defaults, and NL2SQL examples
- `../walkthrough/walkthrough-graph.js`: Base graph visualization (reused patterns)
- `../demo-walkthrough.html`: Related concept walkthrough demo
