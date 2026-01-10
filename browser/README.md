# Knowledge Graph Browser

A stunning, modern web interface for exploring your knowledge graph.

## Features

- **Hero Section** - Animated landing with live stats
- **Graph Visualization** - Interactive vis.js network graph
- **Entity Explorer** - Browse all entities with filtering
- **Lineage Explorer** - Trace upstream/downstream dependencies
- **Powerful Search** - Full-text search with instant results
- **API Playground** - Test endpoints directly in-browser

## Quick Start

### Option 1: Full Stack (Recommended)

Start both the API and browser together:

```bash
cd C:\Projects\ContextEngine
python browser/serve.py
```

This will:
1. Start the FastAPI backend on port 8000
2. Start the browser server on port 3000
3. Open your browser automatically

### Option 2: Manual Start

1. **Start the API:**
   ```bash
   cd C:\Projects\ContextEngine
   python -m uvicorn knowledge_extraction.api.main:app --host 0.0.0.0 --port 8000
   ```

2. **Serve the browser:**
   ```bash
   cd C:\Projects\ContextEngine\browser
   python -m http.server 3000
   ```

3. Open http://localhost:3000

## Tech Stack

- **Frontend**: Tailwind CSS, Alpine.js, Vis.js
- **Backend**: FastAPI, Neo4j
- **Design**: Glassmorphism, Dark mode, Smooth animations

## Screenshots

```
+--------------------------------------------------+
|  🚀 Knowledge Graph                    [Connected] |
+--------------------------------------------------+
|                                                  |
|        Explore Your Knowledge Graph              |
|                                                  |
|    [764 Entities]  [470 Relationships]  [4 Sources] |
|                                                  |
|    [Start Exploring]    [API Docs]               |
|                                                  |
+--------------------------------------------------+
```

## API Endpoints Used

| Endpoint | Description |
|----------|-------------|
| GET /health | Connection status |
| GET /statistics | Graph counts |
| GET /entities | List entities |
| GET /search | Full-text search |
| GET /lineage/upstream | Trace upstream |
| GET /lineage/downstream | Trace downstream |

## Demo Mode

If the API is not available, the browser falls back to demo mode with sample data.
