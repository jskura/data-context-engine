# ADR-006: NL2SQL Walkthrough Demo Design

## Status
Accepted

## Date
2026-01-29

## Context
The project needed an interactive demo to showcase how natural language questions get disambiguated and transformed into SQL through role-based context. This demo should:
1. Explain the NL2SQL pipeline stages
2. Show how the same question yields different SQL for different roles (Finance vs Sales)
3. Demonstrate graph traversal for context resolution
4. Allow users to explore different question patterns

## Options Considered

### Option 1: Extend existing walkthrough demo
- Pros: Code reuse, consistent patterns
- Cons: Different focus (concept explanation vs. pipeline demonstration), would make the existing demo too long

### Option 2: Create new standalone demo with shared patterns
- Pros: Focused narrative, can reuse patterns without coupling, independent development
- Cons: Some code duplication in shared utilities

### Option 3: Build as a modal/overlay on top of SQL assistant
- Pros: Contextual learning
- Cons: Interrupts workflow, harder to navigate

## Decision
Option 2 - Create a new standalone demo that reuses design patterns from the existing walkthrough but has its own focused narrative.

## Implementation Details

### Architecture
- **Main HTML**: `demo-nl2sql-walkthrough.html` - page structure, pipeline visualization, role comparison layout
- **Step Definitions**: `nl2sql-walkthrough/nl2sql-steps.js` - 12 narrative steps with content and state
- **Controller**: `nl2sql-walkthrough/nl2sql-walkthrough.js` - Alpine.js orchestration
- **Data**: Added `NL2SQL_EXAMPLES` to `shared/mock-data.js`

### Key Design Decisions

1. **Horizontal Pipeline Visualization**
   - Shows 5 stages: Question → Parse → Disambiguate → Traverse → SQL
   - Each stage has pending/active/complete states
   - Visual feedback with colors and checkmarks

2. **Side-by-Side Role Comparison**
   - Finance (cyan) and Sales (purple) columns
   - Progressive reveal: interpretation → table path → SQL
   - Highlights differences in generated SQL

3. **Guided Tour + Explore Mode**
   - 12-step narrative for new users
   - Explore mode allows trying different questions
   - Keyboard navigation (arrow keys, space)

4. **NL2SQL Examples Data Structure**
   - Each example has: question, parsedConcepts, interpretations per role, allInterpretations
   - Role interpretations include: interpretation name, description, table, column, SQL, graph path
   - Examples: revenue, churn, topCustomers, growth, activeUsers, margin

### Reused Patterns from Concept Walkthrough
- Glass morphism styling
- Mesh gradient background
- Tour panel layout and navigation
- Step dots indicator
- Mode toggle UI
- GSAP animations for transitions

### New Components
- Pipeline stage visualization (CSS-based, not Cytoscape)
- Role comparison two-column layout
- SQL syntax highlighting with Prism.js
- Question selector cards for explore mode

## Consequences

### Positive
- Clear separation from concept walkthrough allows focused narrative
- Reusable data structure (`NL2SQL_EXAMPLES`) can be used by other components
- Explore mode encourages experimentation
- Side-by-side comparison makes role differences immediately obvious

### Negative
- Some CSS duplication with main walkthrough (acceptable for maintainability)
- No live Cytoscape graph (simpler path visualization used instead)

### Risks
- Users may confuse this demo with the concept walkthrough - mitigated by clear titles and descriptions

## Related Documents
- Technical Design Document for NL2SQL Walkthrough Demo
- `demo-walkthrough.html` - related concept walkthrough
- `shared/mock-data.js` - data source for glossary terms and NL2SQL examples
