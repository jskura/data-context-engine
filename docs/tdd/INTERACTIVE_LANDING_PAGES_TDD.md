# Interactive Landing Pages - Technical Design Document

**Component**: Browser UI Demo Pages
**Author**: Knowledge Extraction Team
**Date**: 2025-01-10
**Status**: Design Phase
**Version**: 1.0

---

## 1. Executive Summary

This document specifies the design and implementation of interactive demo pages that showcase the Knowledge Graph platform's capabilities. The pages will serve as both a visual showcase and functional demonstrations of core features: NL2SQL query generation, entity similarity discovery, lineage exploration, and layer navigation.

### Key Deliverables

1. **Enhanced Landing Page** (`/index.html`) - Hero with animated graph, live stats, demo teasers
2. **NL2SQL Demo** (`/demo-nl2sql.html`) - Interactive natural language to SQL demonstration
3. **Similarity Demo** (`/demo-similarity.html`) - Entity similarity exploration with visual comparisons
4. **Lineage Demo** (`/demo-lineage.html`) - Impact analysis with ripple animations
5. **Layer Navigator** (`/demo-layers.html`) - Four-layer architecture visualization

### Value Proposition

- **Showcase Platform Capabilities**: Visual demonstrations for stakeholders
- **Developer Onboarding**: Interactive way to understand the platform
- **Sales Tool**: Impressive demos for potential users
- **Documentation**: Living examples of API usage

---

## 2. Design Philosophy

### 2.1 Single-File HTML Approach

Each page is a self-contained HTML file with no build tools required.

**Benefits**:
- Zero build configuration
- Instant deployment (copy file to server)
- Easy customization (edit one file)
- Works offline with cached CDN resources
- Simple version control (one file per feature)

**Trade-offs**:
- Larger file sizes (acceptable for demo pages)
- Some code duplication (mitigated by shared patterns)
- No tree-shaking (CDN versions are pre-optimized)

### 2.2 Glassmorphism Design System

A cohesive dark-mode design with blur effects, gradients, and translucency.

**Core Design Tokens**:

```css
/* Color Palette */
--bg-primary: #0f0f1a;
--bg-secondary: #1a1a2e;
--glass-bg: rgba(255, 255, 255, 0.03);
--glass-bg-strong: rgba(255, 255, 255, 0.06);
--glass-border: rgba(255, 255, 255, 0.08);

/* Gradient Colors */
--gradient-start: #667eea;    /* Indigo */
--gradient-mid: #764ba2;       /* Purple */
--gradient-end: #f093fb;       /* Pink */

/* Entity Type Colors */
--color-bigquery: #4285f4;
--color-dbt: #ff694b;
--color-dataplex: #34a853;
--color-glossary: #fbbc04;
--color-dataform: #ea4335;

/* Text Colors */
--text-primary: #ffffff;
--text-secondary: #9ca3af;
--text-muted: #6b7280;
```

**Glass Effect Classes**:

```css
.glass {
    background: rgba(255, 255, 255, 0.03);
    backdrop-filter: blur(20px);
    border: 1px solid rgba(255, 255, 255, 0.08);
}

.glass-strong {
    background: rgba(255, 255, 255, 0.06);
    backdrop-filter: blur(30px);
    border: 1px solid rgba(255, 255, 255, 0.1);
}

.gradient-text {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 50%, #f093fb 100%);
    background-size: 200% 200%;
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    animation: gradient 8s ease infinite;
}
```

### 2.3 Animation Principles

**Performance Guidelines**:
- Use CSS transforms and opacity (GPU-accelerated)
- Avoid animating layout properties (width, height, margin)
- Use `will-change` sparingly for complex animations
- Prefer CSS animations over JavaScript when possible
- Use GSAP for complex sequenced animations

**Animation Timing**:
- Micro-interactions: 150-300ms
- Page transitions: 400-600ms
- Reveal animations: 600-800ms
- Graph animations: 1000-2000ms

### 2.4 Mobile-First Responsive Design

All pages are designed mobile-first and scale up to desktop.

**Breakpoints**:
- Mobile: < 768px (default styles)
- Tablet: 768px - 1199px
- Desktop: 1200px+

---

## 3. Technology Stack

### 3.1 Core Technologies

| Technology | Version | Purpose | CDN URL |
|------------|---------|---------|---------|
| Tailwind CSS | 3.x | Utility-first styling | `https://cdn.tailwindcss.com` |
| Alpine.js | 3.x | Reactive interactivity | `https://unpkg.com/alpinejs@3.x.x/dist/cdn.min.js` |
| Vis.js | 9.x | Graph visualization | `https://unpkg.com/vis-network@9.1.6/standalone/umd/vis-network.min.js` |
| GSAP | 3.x | Advanced animations | `https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.2/gsap.min.js` |

### 3.2 Supporting Libraries

| Library | Purpose | CDN URL |
|---------|---------|---------|
| Prism.js | SQL syntax highlighting | `https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/` |
| Inter Font | Typography | Google Fonts |
| JetBrains Mono | Code typography | Google Fonts |

### 3.3 HTML Template Structure

```html
<!DOCTYPE html>
<html lang="en" class="scroll-smooth">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>[Page Title] - Knowledge Graph Explorer</title>

    <!-- Tailwind CSS -->
    <script src="https://cdn.tailwindcss.com"></script>

    <!-- Alpine.js -->
    <script defer src="https://unpkg.com/alpinejs@3.x.x/dist/cdn.min.js"></script>

    <!-- Vis.js (for graph pages) -->
    <script src="https://unpkg.com/vis-network@9.1.6/standalone/umd/vis-network.min.js"></script>

    <!-- GSAP -->
    <script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.2/gsap.min.js"></script>

    <!-- Prism.js (for SQL highlighting) -->
    <link href="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/themes/prism-tomorrow.min.css" rel="stylesheet">
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/prism.min.js"></script>
    <script src="https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0/components/prism-sql.min.js"></script>

    <!-- Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">

    <!-- Tailwind Config -->
    <script>
        tailwind.config = {
            theme: {
                extend: {
                    fontFamily: {
                        sans: ['Inter', 'sans-serif'],
                        mono: ['JetBrains Mono', 'monospace'],
                    },
                    // Custom animations defined here
                }
            }
        }
    </script>

    <!-- Page-specific styles -->
    <style>
        /* Base styles, glass effects, animations */
    </style>
</head>
<body class="font-sans text-white antialiased" x-data="pageApp()" x-init="init()">
    <!-- Navigation -->
    <!-- Page Content -->
    <!-- Footer -->

    <script>
        function pageApp() {
            return {
                // Alpine.js data and methods
            }
        }
    </script>
</body>
</html>
```

---

## 4. Page Specifications

### 4.1 Main Landing Page (`/index.html`)

#### Overview

Enhanced version of the existing landing page with animated graph background, feature showcase, and demo teasers.

#### HTML Structure

```html
<!-- Hero Section with Animated Graph Background -->
<section class="relative min-h-screen">
    <!-- Animated Graph Canvas (behind content) -->
    <div id="hero-graph" class="absolute inset-0 opacity-30"></div>

    <!-- Hero Content -->
    <div class="relative z-10 max-w-7xl mx-auto px-6 py-32">
        <div class="text-center space-y-8">
            <!-- Animated Badge -->
            <div class="inline-flex items-center space-x-2 px-4 py-2 rounded-full glass">
                <span class="w-2 h-2 bg-green-400 rounded-full animate-pulse"></span>
                <span>Powered by Neo4j + FastAPI</span>
            </div>

            <!-- Main Title with Typing Effect -->
            <h1 class="text-6xl md:text-8xl font-black">
                <span class="text-white">Explore Your</span><br>
                <span class="gradient-text" id="typing-text"></span>
            </h1>

            <!-- Animated Stats Counter -->
            <div class="flex justify-center gap-12" x-data="statsCounter()">
                <div class="text-center">
                    <div class="text-5xl font-bold gradient-text" x-text="animatedEntities">0</div>
                    <div class="text-gray-500">Entities</div>
                </div>
                <!-- More stats... -->
            </div>

            <!-- CTA Buttons -->
            <div class="flex justify-center gap-4">
                <a href="#demos" class="px-8 py-4 bg-gradient-to-r from-indigo-600 to-purple-600 rounded-xl">
                    Explore Demos
                </a>
            </div>
        </div>
    </div>
</section>

<!-- Feature Showcase Cards -->
<section id="features" class="py-32">
    <div class="max-w-7xl mx-auto px-6">
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            <!-- Feature Card Template -->
            <div class="glass-strong rounded-2xl p-6 card-hover group">
                <div class="w-14 h-14 rounded-xl bg-indigo-500/20 flex items-center justify-center mb-4">
                    <svg class="w-7 h-7 text-indigo-400"><!-- Icon --></svg>
                </div>
                <h3 class="text-xl font-semibold mb-2">NL2SQL</h3>
                <p class="text-gray-400 mb-4">Natural language to SQL query generation</p>
                <a href="/demo-nl2sql.html" class="text-indigo-400 group-hover:text-indigo-300">
                    Try Demo &rarr;
                </a>
            </div>
            <!-- More feature cards... -->
        </div>
    </div>
</section>

<!-- Demo Teasers -->
<section id="demos" class="py-32 bg-gradient-to-b from-transparent via-indigo-950/20 to-transparent">
    <div class="max-w-7xl mx-auto px-6">
        <!-- Demo preview cards with animated screenshots -->
    </div>
</section>

<!-- Live Statistics Dashboard -->
<section class="py-32">
    <div class="max-w-7xl mx-auto px-6">
        <div class="glass-strong rounded-2xl p-8">
            <!-- Real-time stats from API -->
        </div>
    </div>
</section>
```

#### Alpine.js Data Model

```javascript
function landingApp() {
    return {
        // Connection state
        connected: false,
        apiBase: 'http://localhost:8000/api/v1',

        // Statistics
        stats: {
            entities: 0,
            relationships: 0,
            sources: 0,
            lastUpdate: null
        },

        // Animated counters
        animatedEntities: 0,
        animatedRelationships: 0,

        // Hero graph
        heroNetwork: null,

        // Typing effect
        typingWords: ['Knowledge Graph', 'Data Lineage', 'Entity Mesh', 'Metadata Lake'],
        currentWordIndex: 0,

        async init() {
            await this.checkConnection();
            this.initHeroGraph();
            this.startTypingEffect();
            this.animateCounters();
        },

        async checkConnection() {
            try {
                const response = await fetch(`${this.apiBase}/health/`);
                this.connected = response.ok;
                if (this.connected) {
                    await this.loadStats();
                }
            } catch (e) {
                this.connected = false;
                this.loadDemoStats();
            }
        },

        async loadStats() {
            const response = await fetch(`${this.apiBase}/statistics/`);
            const data = await response.json();
            this.stats = {
                entities: data.total_entities || 0,
                relationships: data.total_relationships || 0,
                sources: Object.keys(data.source_system_counts || {}).length
            };
        },

        initHeroGraph() {
            // Create animated background graph with vis.js
            const container = document.getElementById('hero-graph');
            // Generate random nodes and edges for visual effect
        },

        animateCounters() {
            // GSAP counter animation
            gsap.to(this, {
                animatedEntities: this.stats.entities,
                duration: 2,
                ease: 'power2.out',
                snap: { animatedEntities: 1 }
            });
        },

        startTypingEffect() {
            // Cycle through words with typing animation
        }
    };
}
```

#### API Calls

| Endpoint | Purpose | Fallback |
|----------|---------|----------|
| `GET /health/` | Check API connectivity | Demo mode |
| `GET /statistics/` | Load graph stats | Hardcoded demo data |
| `GET /statistics/graph?limit=50` | Hero graph data | Generated random nodes |

#### Animation Sequences

1. **Page Load**:
   - Fade in navigation (0-300ms)
   - Slide up hero content (200-600ms)
   - Counter animation (400-2400ms)
   - Hero graph fade in (600-1200ms)

2. **Scroll Reveal**:
   - Feature cards stagger in
   - Demo teasers slide up
   - Stats dashboard fade in

---

### 4.2 NL2SQL Demo (`/demo-nl2sql.html`)

#### Overview

Interactive demonstration of natural language to SQL query generation with step-by-step graph traversal visualization.

#### HTML Structure

```html
<!-- Question Input Section -->
<section class="py-16">
    <div class="max-w-4xl mx-auto px-6">
        <div class="glass-strong rounded-2xl p-8">
            <!-- Question Input -->
            <div class="relative mb-6">
                <input type="text"
                       x-model="question"
                       @keyup.enter="processQuestion()"
                       placeholder="Ask a question about your data..."
                       class="w-full px-6 py-4 bg-black/30 border border-white/10 rounded-xl text-lg">
                <button @click="processQuestion()"
                        class="absolute right-2 top-2 px-6 py-2 bg-indigo-600 rounded-lg">
                    Generate SQL
                </button>
            </div>

            <!-- Suggested Questions -->
            <div class="flex flex-wrap gap-2">
                <template x-for="suggestion in suggestions">
                    <button @click="selectSuggestion(suggestion)"
                            class="px-4 py-2 glass rounded-lg text-sm hover:bg-white/10">
                        <span x-text="suggestion"></span>
                    </button>
                </template>
            </div>
        </div>
    </div>
</section>

<!-- Graph Traversal Visualization -->
<section class="py-16">
    <div class="max-w-7xl mx-auto px-6">
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <!-- Graph Canvas -->
            <div class="glass-strong rounded-2xl p-6">
                <h3 class="text-xl font-semibold mb-4">Graph Traversal</h3>
                <div id="traversal-graph" class="h-96 bg-black/30 rounded-xl"></div>

                <!-- Step Indicator -->
                <div class="flex justify-between mt-4">
                    <template x-for="(step, index) in traversalSteps">
                        <div class="flex items-center">
                            <div class="w-8 h-8 rounded-full flex items-center justify-center"
                                 :class="currentStep >= index ? 'bg-indigo-600' : 'bg-gray-700'">
                                <span x-text="index + 1"></span>
                            </div>
                            <span class="ml-2 text-sm text-gray-400" x-text="step.label"></span>
                        </div>
                    </template>
                </div>
            </div>

            <!-- Generated SQL -->
            <div class="glass-strong rounded-2xl p-6">
                <h3 class="text-xl font-semibold mb-4">Generated SQL</h3>
                <div class="bg-black/50 rounded-xl p-4 overflow-auto max-h-96">
                    <pre><code class="language-sql" x-html="highlightedSQL"></code></pre>
                </div>

                <!-- SQL Actions -->
                <div class="flex gap-2 mt-4">
                    <button @click="copySQL()" class="px-4 py-2 glass rounded-lg">
                        Copy SQL
                    </button>
                    <button @click="explainSQL()" class="px-4 py-2 glass rounded-lg">
                        Explain
                    </button>
                </div>
            </div>
        </div>
    </div>
</section>

<!-- Context Package Viewer -->
<section class="py-16">
    <div class="max-w-7xl mx-auto px-6">
        <div class="glass-strong rounded-2xl p-6">
            <h3 class="text-xl font-semibold mb-4">Context Package</h3>

            <!-- Tabs -->
            <div class="flex gap-2 mb-4">
                <button @click="contextTab = 'schema'"
                        :class="contextTab === 'schema' ? 'bg-indigo-600' : 'bg-black/30'"
                        class="px-4 py-2 rounded-lg">Schema</button>
                <button @click="contextTab = 'semantic'"
                        :class="contextTab === 'semantic' ? 'bg-indigo-600' : 'bg-black/30'"
                        class="px-4 py-2 rounded-lg">Semantic Layer</button>
                <button @click="contextTab = 'samples'"
                        :class="contextTab === 'samples' ? 'bg-indigo-600' : 'bg-black/30'"
                        class="px-4 py-2 rounded-lg">Sample Queries</button>
            </div>

            <!-- Tab Content -->
            <div class="bg-black/30 rounded-xl p-4 max-h-64 overflow-auto">
                <pre class="font-mono text-sm" x-text="contextContent"></pre>
            </div>
        </div>
    </div>
</section>
```

#### Alpine.js Data Model

```javascript
function nl2sqlApp() {
    return {
        apiBase: 'http://localhost:8000/api/v1',

        // Question input
        question: '',
        suggestions: [
            'What are the top 10 customers by revenue?',
            'Show me orders from last month',
            'Which products have the lowest inventory?',
            'Calculate average order value by region'
        ],

        // Processing state
        processing: false,
        currentStep: -1,
        traversalSteps: [
            { label: 'Parse Question', duration: 500 },
            { label: 'Find Tables', duration: 800 },
            { label: 'Resolve Joins', duration: 600 },
            { label: 'Generate SQL', duration: 400 }
        ],

        // Graph visualization
        traversalNetwork: null,
        traversalNodes: [],
        traversalEdges: [],

        // Generated SQL
        generatedSQL: '',
        highlightedSQL: '',

        // Context package
        contextTab: 'schema',
        contextPackage: {
            schema: {},
            semantic: {},
            samples: []
        },

        async init() {
            this.initTraversalGraph();
        },

        async processQuestion() {
            if (!this.question) return;

            this.processing = true;
            this.currentStep = 0;

            // Animate through steps
            for (let i = 0; i < this.traversalSteps.length; i++) {
                this.currentStep = i;
                await this.animateStep(i);
                await this.delay(this.traversalSteps[i].duration);
            }

            // Generate SQL (demo or API)
            await this.generateSQL();

            this.processing = false;
        },

        async animateStep(stepIndex) {
            // Highlight relevant nodes in graph
            // Add traversal edges with animation
        },

        async generateSQL() {
            // In demo mode, use template SQL
            // In connected mode, call API
            this.generatedSQL = this.generateDemoSQL();
            this.highlightedSQL = Prism.highlight(
                this.generatedSQL,
                Prism.languages.sql,
                'sql'
            );
        },

        generateDemoSQL() {
            // Template-based SQL generation for demo
            const templates = {
                'revenue': `SELECT
    c.customer_name,
    SUM(o.total_amount) as total_revenue
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
GROUP BY c.customer_id, c.customer_name
ORDER BY total_revenue DESC
LIMIT 10;`,
                // More templates...
            };

            // Match question to template
            for (const [keyword, sql] of Object.entries(templates)) {
                if (this.question.toLowerCase().includes(keyword)) {
                    return sql;
                }
            }

            return '-- Unable to generate SQL for this question';
        },

        selectSuggestion(suggestion) {
            this.question = suggestion;
            this.processQuestion();
        },

        copySQL() {
            navigator.clipboard.writeText(this.generatedSQL);
        },

        get contextContent() {
            return JSON.stringify(this.contextPackage[this.contextTab], null, 2);
        },

        delay(ms) {
            return new Promise(resolve => setTimeout(resolve, ms));
        }
    };
}
```

#### Animation Sequences

1. **Question Processing**:
   - Input field glow effect
   - Step indicators light up sequentially
   - Graph nodes highlight as they're visited
   - Edges draw with animated dash pattern

2. **Graph Traversal**:
   ```javascript
   async animateTraversal() {
       const tl = gsap.timeline();

       // Step 1: Highlight question keywords
       tl.to('.keyword', { color: '#667eea', duration: 0.3, stagger: 0.1 });

       // Step 2: Pulse matching table nodes
       tl.to('.table-node', { scale: 1.2, duration: 0.3 }, '+=0.5');
       tl.to('.table-node', { scale: 1, duration: 0.2 });

       // Step 3: Draw join edges
       tl.fromTo('.join-edge',
           { strokeDashoffset: 100 },
           { strokeDashoffset: 0, duration: 0.8 }
       );

       // Step 4: Reveal SQL
       tl.fromTo('#sql-output',
           { opacity: 0, y: 20 },
           { opacity: 1, y: 0, duration: 0.5 }
       );
   }
   ```

3. **SQL Reveal**:
   - Line-by-line typewriter effect
   - Syntax highlighting fades in
   - Copy button pulse

---

### 4.3 Similarity Demo (`/demo-similarity.html`)

#### Overview

Interactive entity similarity exploration showing related entities with confidence scores and visual comparisons.

#### HTML Structure

```html
<!-- Entity Selector -->
<section class="py-16">
    <div class="max-w-4xl mx-auto px-6">
        <div class="glass-strong rounded-2xl p-8">
            <h2 class="text-2xl font-bold mb-6">Select an Entity</h2>

            <!-- Search Input -->
            <div class="relative mb-6">
                <input type="text"
                       x-model="searchQuery"
                       @input.debounce.300ms="searchEntities()"
                       placeholder="Search for a table, column, or model..."
                       class="w-full px-6 py-4 bg-black/30 border border-white/10 rounded-xl">
            </div>

            <!-- Entity Type Filters -->
            <div class="flex gap-2 mb-6">
                <template x-for="type in entityTypes">
                    <button @click="toggleTypeFilter(type)"
                            :class="activeTypes.includes(type.id) ? 'bg-opacity-30' : 'bg-opacity-10'"
                            :style="`background-color: ${type.color}`"
                            class="px-4 py-2 rounded-lg flex items-center gap-2">
                        <span class="w-3 h-3 rounded-full" :style="`background-color: ${type.color}`"></span>
                        <span x-text="type.label"></span>
                    </button>
                </template>
            </div>

            <!-- Search Results -->
            <div class="space-y-2" x-show="searchResults.length > 0">
                <template x-for="entity in searchResults">
                    <div @click="selectEntity(entity)"
                         class="p-4 bg-black/20 rounded-xl hover:bg-black/30 cursor-pointer flex items-center gap-4">
                        <div class="w-10 h-10 rounded-lg flex items-center justify-center"
                             :style="`background-color: ${getEntityColor(entity.type)}20`">
                            <span :style="`color: ${getEntityColor(entity.type)}`" x-text="getEntityIcon(entity.type)"></span>
                        </div>
                        <div>
                            <div class="font-medium" x-text="entity.name"></div>
                            <div class="text-sm text-gray-500" x-text="entity.type"></div>
                        </div>
                    </div>
                </template>
            </div>
        </div>
    </div>
</section>

<!-- Similar Entities Grid -->
<section class="py-16" x-show="selectedEntity">
    <div class="max-w-7xl mx-auto px-6">
        <h2 class="text-2xl font-bold mb-8">
            Similar to <span class="gradient-text" x-text="selectedEntity?.name"></span>
        </h2>

        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            <template x-for="similar in similarEntities">
                <div class="glass-strong rounded-2xl p-6 card-hover"
                     @click="showComparison(similar)">
                    <!-- Similarity Score Ring -->
                    <div class="flex items-center justify-between mb-4">
                        <div class="w-16 h-16 relative">
                            <svg class="w-full h-full transform -rotate-90">
                                <circle cx="32" cy="32" r="28"
                                        stroke="rgba(255,255,255,0.1)" stroke-width="4" fill="none"/>
                                <circle cx="32" cy="32" r="28"
                                        :stroke="getSimilarityColor(similar.score)"
                                        stroke-width="4" fill="none"
                                        :stroke-dasharray="`${similar.score * 175.9} 175.9`"
                                        stroke-linecap="round"/>
                            </svg>
                            <div class="absolute inset-0 flex items-center justify-center">
                                <span class="text-lg font-bold" x-text="Math.round(similar.score * 100) + '%'"></span>
                            </div>
                        </div>
                        <span class="px-3 py-1 rounded-full text-sm"
                              :style="`background-color: ${getEntityColor(similar.entity.type)}20; color: ${getEntityColor(similar.entity.type)}`"
                              x-text="similar.entity.type"></span>
                    </div>

                    <h3 class="text-lg font-semibold mb-2" x-text="similar.entity.name"></h3>
                    <p class="text-sm text-gray-400 mb-4" x-text="similar.reason"></p>

                    <!-- Matching Attributes Preview -->
                    <div class="flex flex-wrap gap-1">
                        <template x-for="attr in similar.matchingAttributes.slice(0, 3)">
                            <span class="px-2 py-1 bg-black/20 rounded text-xs" x-text="attr"></span>
                        </template>
                        <span x-show="similar.matchingAttributes.length > 3"
                              class="px-2 py-1 bg-black/20 rounded text-xs"
                              x-text="`+${similar.matchingAttributes.length - 3} more`"></span>
                    </div>
                </div>
            </template>
        </div>
    </div>
</section>

<!-- Column Comparison Matrix -->
<section class="py-16" x-show="comparisonEntity">
    <div class="max-w-7xl mx-auto px-6">
        <div class="glass-strong rounded-2xl p-6">
            <h3 class="text-xl font-semibold mb-6">Column Comparison</h3>

            <!-- Comparison Table -->
            <div class="overflow-x-auto">
                <table class="w-full">
                    <thead>
                        <tr class="text-left border-b border-white/10">
                            <th class="p-4" x-text="selectedEntity?.name"></th>
                            <th class="p-4 text-center">Match</th>
                            <th class="p-4" x-text="comparisonEntity?.entity.name"></th>
                        </tr>
                    </thead>
                    <tbody>
                        <template x-for="comparison in columnComparisons">
                            <tr class="border-b border-white/5 hover:bg-white/5">
                                <td class="p-4">
                                    <span class="font-mono" x-text="comparison.sourceColumn"></span>
                                    <span class="text-gray-500 text-sm ml-2" x-text="comparison.sourceType"></span>
                                </td>
                                <td class="p-4 text-center">
                                    <div class="w-8 h-8 mx-auto rounded-full flex items-center justify-center"
                                         :class="comparison.match ? 'bg-green-500/20 text-green-400' : 'bg-gray-500/20 text-gray-400'">
                                        <span x-text="comparison.match ? '=' : '-'"></span>
                                    </div>
                                </td>
                                <td class="p-4">
                                    <span class="font-mono" x-text="comparison.targetColumn || '-'"></span>
                                    <span class="text-gray-500 text-sm ml-2" x-text="comparison.targetType"></span>
                                </td>
                            </tr>
                        </template>
                    </tbody>
                </table>
            </div>
        </div>
    </div>
</section>

<!-- Animated Connection Lines -->
<div id="connection-canvas" class="fixed inset-0 pointer-events-none z-10">
    <!-- SVG lines connecting similar entities -->
</div>
```

#### Alpine.js Data Model

```javascript
function similarityApp() {
    return {
        apiBase: 'http://localhost:8000/api/v1',

        // Search
        searchQuery: '',
        searchResults: [],

        // Entity types
        entityTypes: [
            { id: 'table', label: 'Tables', color: '#4285f4' },
            { id: 'column', label: 'Columns', color: '#34a853' },
            { id: 'model', label: 'Models', color: '#ff694b' }
        ],
        activeTypes: ['table', 'column', 'model'],

        // Selected entity
        selectedEntity: null,

        // Similar entities
        similarEntities: [],

        // Comparison
        comparisonEntity: null,
        columnComparisons: [],

        async init() {
            // Load initial entity suggestions
        },

        async searchEntities() {
            if (!this.searchQuery) {
                this.searchResults = [];
                return;
            }

            try {
                const types = this.activeTypes.join(',');
                const response = await fetch(
                    `${this.apiBase}/search/?q=${encodeURIComponent(this.searchQuery)}&entity_types=${types}&limit=10`
                );
                const data = await response.json();
                this.searchResults = data.results.map(r => r.entity);
            } catch (e) {
                this.loadDemoSearchResults();
            }
        },

        async selectEntity(entity) {
            this.selectedEntity = entity;
            this.searchResults = [];
            this.searchQuery = '';

            await this.loadSimilarEntities();
            this.animateConnectionLines();
        },

        async loadSimilarEntities() {
            // API call or demo data
            this.similarEntities = [
                {
                    entity: { id: 'table:customers_v2', name: 'customers_v2', type: 'table' },
                    score: 0.92,
                    reason: 'Same columns, similar naming pattern',
                    matchingAttributes: ['customer_id', 'email', 'created_at', 'status']
                },
                // More similar entities...
            ];

            // Stagger animation
            await this.$nextTick();
            gsap.fromTo('.card-hover',
                { opacity: 0, y: 20 },
                { opacity: 1, y: 0, duration: 0.4, stagger: 0.1 }
            );
        },

        showComparison(similar) {
            this.comparisonEntity = similar;
            this.loadColumnComparisons();
        },

        loadColumnComparisons() {
            // Generate column-level comparison
            this.columnComparisons = [
                { sourceColumn: 'customer_id', sourceType: 'INT64', targetColumn: 'cust_id', targetType: 'INT64', match: true },
                { sourceColumn: 'email', sourceType: 'STRING', targetColumn: 'email', targetType: 'STRING', match: true },
                { sourceColumn: 'phone', sourceType: 'STRING', targetColumn: null, targetType: null, match: false },
                // More comparisons...
            ];
        },

        getSimilarityColor(score) {
            if (score >= 0.8) return '#22c55e'; // green
            if (score >= 0.6) return '#eab308'; // yellow
            return '#ef4444'; // red
        },

        animateConnectionLines() {
            // Draw animated SVG lines between selected entity and similar entities
            const canvas = document.getElementById('connection-canvas');
            // Calculate positions and draw bezier curves
        }
    };
}
```

#### Animation Sequences

1. **Entity Selection**:
   - Selected entity pulses and elevates
   - Similar entities cards fly in with stagger
   - Connection lines draw from center

2. **Similarity Score Animation**:
   ```javascript
   animateScoreRing(element, score) {
       gsap.fromTo(element.querySelector('.score-circle'),
           { strokeDasharray: '0 175.9' },
           { strokeDasharray: `${score * 175.9} 175.9`, duration: 1, ease: 'power2.out' }
       );
   }
   ```

3. **Connection Lines**:
   - Bezier curves animate from source to targets
   - Line thickness indicates similarity strength
   - Hover highlights specific connection

---

### 4.4 Lineage Demo (`/demo-lineage.html`)

#### Overview

Interactive lineage exploration with ripple animations showing upstream and downstream impact.

#### HTML Structure

```html
<!-- Entity/Column Selector -->
<section class="py-16">
    <div class="max-w-4xl mx-auto px-6">
        <div class="glass-strong rounded-2xl p-8">
            <h2 class="text-2xl font-bold mb-6">Select an Entity to Analyze Impact</h2>

            <!-- Entity Search -->
            <div class="relative mb-6">
                <input type="text"
                       x-model="entityQuery"
                       @input.debounce.300ms="searchForLineage()"
                       placeholder="Search for a table or column..."
                       class="w-full px-6 py-4 bg-black/30 border border-white/10 rounded-xl">
            </div>

            <!-- Quick Select Recent -->
            <div class="mb-6">
                <span class="text-sm text-gray-500 mb-2 block">Recent:</span>
                <div class="flex flex-wrap gap-2">
                    <template x-for="entity in recentEntities">
                        <button @click="selectForLineage(entity)"
                                class="px-4 py-2 glass rounded-lg text-sm hover:bg-white/10">
                            <span x-text="entity.name"></span>
                        </button>
                    </template>
                </div>
            </div>

            <!-- Direction Toggle -->
            <div class="flex gap-4">
                <button @click="direction = 'upstream'"
                        :class="direction === 'upstream' ? 'bg-blue-600' : 'bg-black/30'"
                        class="flex-1 py-4 rounded-xl flex items-center justify-center gap-2">
                    <svg class="w-5 h-5"><!-- Up arrow --></svg>
                    <span>Upstream (Sources)</span>
                </button>
                <button @click="direction = 'downstream'"
                        :class="direction === 'downstream' ? 'bg-purple-600' : 'bg-black/30'"
                        class="flex-1 py-4 rounded-xl flex items-center justify-center gap-2">
                    <svg class="w-5 h-5"><!-- Down arrow --></svg>
                    <span>Downstream (Impact)</span>
                </button>
            </div>
        </div>
    </div>
</section>

<!-- Lineage Visualization -->
<section class="py-16" x-show="selectedEntity">
    <div class="max-w-7xl mx-auto px-6">
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <!-- Lineage Graph -->
            <div class="lg:col-span-2 glass-strong rounded-2xl p-6">
                <div class="flex items-center justify-between mb-4">
                    <h3 class="text-xl font-semibold">
                        <span x-text="direction === 'upstream' ? 'Upstream Lineage' : 'Downstream Impact'"></span>
                    </h3>
                    <div class="flex gap-2">
                        <button @click="decreaseDepth()" class="p-2 glass rounded-lg" :disabled="depth <= 1">-</button>
                        <span class="px-4 py-2 bg-black/30 rounded-lg">Depth: <span x-text="depth"></span></span>
                        <button @click="increaseDepth()" class="p-2 glass rounded-lg" :disabled="depth >= 5">+</button>
                    </div>
                </div>

                <div id="lineage-graph" class="h-[500px] bg-black/30 rounded-xl relative">
                    <!-- Ripple Effect Overlay -->
                    <div id="ripple-overlay" class="absolute inset-0 pointer-events-none"></div>
                </div>

                <!-- Legend -->
                <div class="flex gap-4 mt-4 text-sm text-gray-400">
                    <div class="flex items-center gap-2">
                        <div class="w-3 h-3 rounded-full bg-green-500"></div>
                        <span>Direct</span>
                    </div>
                    <div class="flex items-center gap-2">
                        <div class="w-3 h-3 rounded-full bg-yellow-500"></div>
                        <span>Indirect</span>
                    </div>
                    <div class="flex items-center gap-2">
                        <div class="w-3 h-3 rounded-full bg-red-500"></div>
                        <span>High Impact</span>
                    </div>
                </div>
            </div>

            <!-- Impact Summary Panel -->
            <div class="glass-strong rounded-2xl p-6">
                <h3 class="text-xl font-semibold mb-6">Impact Summary</h3>

                <!-- Impact Stats -->
                <div class="space-y-4 mb-8">
                    <div class="flex justify-between items-center p-4 bg-black/20 rounded-xl">
                        <span class="text-gray-400">Affected Tables</span>
                        <span class="text-2xl font-bold" x-text="impactSummary.tables"></span>
                    </div>
                    <div class="flex justify-between items-center p-4 bg-black/20 rounded-xl">
                        <span class="text-gray-400">Affected Columns</span>
                        <span class="text-2xl font-bold" x-text="impactSummary.columns"></span>
                    </div>
                    <div class="flex justify-between items-center p-4 bg-black/20 rounded-xl">
                        <span class="text-gray-400">Affected Reports</span>
                        <span class="text-2xl font-bold" x-text="impactSummary.reports"></span>
                    </div>
                </div>

                <!-- Risk Assessment -->
                <div class="mb-8">
                    <h4 class="text-sm font-medium text-gray-400 mb-3">Risk Assessment</h4>
                    <div class="flex items-center gap-4">
                        <div class="flex-1 h-3 bg-black/30 rounded-full overflow-hidden">
                            <div class="h-full rounded-full"
                                 :class="getRiskColorClass()"
                                 :style="`width: ${riskLevel}%`"></div>
                        </div>
                        <span class="font-bold" :class="getRiskTextClass()" x-text="getRiskLabel()"></span>
                    </div>
                </div>

                <!-- Affected Entities List -->
                <div>
                    <h4 class="text-sm font-medium text-gray-400 mb-3">Top Affected Entities</h4>
                    <div class="space-y-2 max-h-64 overflow-auto">
                        <template x-for="entity in topAffectedEntities">
                            <div class="flex items-center gap-3 p-3 bg-black/20 rounded-lg hover:bg-black/30 cursor-pointer"
                                 @click="focusOnEntity(entity)">
                                <div class="w-2 h-2 rounded-full" :class="getImpactDotClass(entity.impact)"></div>
                                <div class="flex-1 min-w-0">
                                    <div class="font-medium truncate" x-text="entity.name"></div>
                                    <div class="text-xs text-gray-500" x-text="entity.type"></div>
                                </div>
                                <span class="text-sm text-gray-400" x-text="`Depth ${entity.depth}`"></span>
                            </div>
                        </template>
                    </div>
                </div>
            </div>
        </div>
    </div>
</section>
```

#### Alpine.js Data Model

```javascript
function lineageApp() {
    return {
        apiBase: 'http://localhost:8000/api/v1',

        // Search
        entityQuery: '',
        searchResults: [],
        recentEntities: [],

        // Selection
        selectedEntity: null,
        direction: 'downstream',
        depth: 3,

        // Lineage data
        lineageNodes: [],
        lineageEdges: [],
        lineageNetwork: null,

        // Impact summary
        impactSummary: {
            tables: 0,
            columns: 0,
            reports: 0
        },
        riskLevel: 0,
        topAffectedEntities: [],

        async init() {
            this.loadRecentEntities();
        },

        async selectForLineage(entity) {
            this.selectedEntity = entity;
            await this.loadLineage();
            this.animateRipple();
        },

        async loadLineage() {
            const entityId = encodeURIComponent(this.selectedEntity.id);
            const endpoint = this.direction === 'upstream' ? 'upstream' : 'downstream';

            try {
                const response = await fetch(
                    `${this.apiBase}/lineage/${entityId}/${endpoint}?depth=${this.depth}`
                );
                const data = await response.json();

                this.lineageNodes = data.nodes;
                this.lineageEdges = data.relationships;
                this.calculateImpact(data);
                this.renderLineageGraph();
            } catch (e) {
                this.loadDemoLineage();
            }
        },

        calculateImpact(data) {
            // Count affected entities by type
            const byType = { table: 0, column: 0, report: 0 };
            data.nodes.forEach(node => {
                const type = node.entity.entity_type.toLowerCase();
                if (type.includes('table')) byType.table++;
                else if (type.includes('column')) byType.column++;
                else if (type.includes('report') || type.includes('dashboard')) byType.report++;
            });

            this.impactSummary = {
                tables: byType.table,
                columns: byType.column,
                reports: byType.report
            };

            // Calculate risk level
            const totalAffected = Object.values(byType).reduce((a, b) => a + b, 0);
            this.riskLevel = Math.min(100, totalAffected * 5);

            // Get top affected entities
            this.topAffectedEntities = data.nodes
                .sort((a, b) => a.depth - b.depth)
                .slice(0, 10)
                .map(n => ({
                    id: n.entity.canonical_id,
                    name: n.entity.name,
                    type: n.entity.entity_type,
                    depth: n.depth,
                    impact: n.depth <= 1 ? 'high' : n.depth <= 2 ? 'medium' : 'low'
                }));
        },

        renderLineageGraph() {
            const container = document.getElementById('lineage-graph');

            // Transform to vis.js format
            const nodes = new vis.DataSet(
                this.lineageNodes.map((n, i) => ({
                    id: i,
                    label: n.entity.name,
                    color: this.getNodeColor(n.depth),
                    size: 20 - (n.depth * 3),
                    level: n.depth
                }))
            );

            const edges = new vis.DataSet(
                this.lineageEdges.map((e, i) => ({
                    id: i,
                    from: this.findNodeIndex(e.source_id),
                    to: this.findNodeIndex(e.target_id),
                    arrows: 'to',
                    color: { color: '#ffffff30' }
                }))
            );

            const options = {
                layout: {
                    hierarchical: {
                        direction: this.direction === 'downstream' ? 'UD' : 'DU',
                        sortMethod: 'directed',
                        levelSeparation: 100
                    }
                },
                physics: false,
                nodes: {
                    shape: 'dot',
                    font: { color: '#ffffff', size: 12 }
                }
            };

            this.lineageNetwork = new vis.Network(container, { nodes, edges }, options);
        },

        animateRipple() {
            const overlay = document.getElementById('ripple-overlay');

            // Create ripple circles
            const ripple = document.createElement('div');
            ripple.className = 'absolute rounded-full border-2 border-indigo-500/50';
            ripple.style.left = '50%';
            ripple.style.top = this.direction === 'downstream' ? '10%' : '90%';
            ripple.style.transform = 'translate(-50%, -50%)';
            overlay.appendChild(ripple);

            // Animate ripple expanding
            gsap.fromTo(ripple,
                { width: 0, height: 0, opacity: 1 },
                {
                    width: 800,
                    height: 800,
                    opacity: 0,
                    duration: 2,
                    ease: 'power2.out',
                    onComplete: () => ripple.remove()
                }
            );

            // Repeat for multiple waves
            setTimeout(() => this.animateRipple(), 500);
        },

        getNodeColor(depth) {
            const colors = ['#22c55e', '#84cc16', '#eab308', '#f97316', '#ef4444'];
            return colors[Math.min(depth, colors.length - 1)];
        },

        getRiskLabel() {
            if (this.riskLevel >= 80) return 'Critical';
            if (this.riskLevel >= 60) return 'High';
            if (this.riskLevel >= 40) return 'Medium';
            return 'Low';
        },

        getRiskColorClass() {
            if (this.riskLevel >= 80) return 'bg-red-500';
            if (this.riskLevel >= 60) return 'bg-orange-500';
            if (this.riskLevel >= 40) return 'bg-yellow-500';
            return 'bg-green-500';
        }
    };
}
```

#### Animation Sequences

1. **Ripple Effect**:
   ```javascript
   createRipple(origin, direction) {
       const tl = gsap.timeline();

       // Create multiple expanding rings
       for (let i = 0; i < 5; i++) {
           tl.add(() => {
               const ring = this.createRing(origin);
               gsap.to(ring, {
                   scale: 10,
                   opacity: 0,
                   duration: 2,
                   ease: 'power1.out'
               });
           }, i * 0.3);
       }

       // Highlight nodes as ripple reaches them
       tl.to('.lineage-node', {
           backgroundColor: '#667eea',
           duration: 0.3,
           stagger: {
               each: 0.1,
               from: direction === 'downstream' ? 'start' : 'end'
           }
       });
   }
   ```

2. **Node Highlighting**:
   - Nodes pulse when ripple reaches them
   - Color intensity based on impact level
   - Edges glow as they're traversed

---

### 4.5 Layer Navigator (`/demo-layers.html`)

#### Overview

Visual representation of the four-layer architecture with click-through navigation and cross-layer animations.

#### HTML Structure

```html
<!-- Four-Layer Visualization -->
<section class="py-16">
    <div class="max-w-7xl mx-auto px-6">
        <div class="relative">
            <!-- Layer Stack -->
            <div class="space-y-8">
                <!-- Layer 4: Business Layer -->
                <div class="layer-card"
                     :class="activeLayer === 4 ? 'layer-active' : 'layer-inactive'"
                     @click="selectLayer(4)">
                    <div class="glass-strong rounded-2xl p-6 border-l-4 border-yellow-500">
                        <div class="flex items-center justify-between mb-4">
                            <div class="flex items-center gap-4">
                                <div class="w-12 h-12 rounded-xl bg-yellow-500/20 flex items-center justify-center">
                                    <span class="text-2xl">📊</span>
                                </div>
                                <div>
                                    <h3 class="text-xl font-semibold">Business Layer</h3>
                                    <p class="text-gray-400">Dashboards, Reports, KPIs</p>
                                </div>
                            </div>
                            <div class="text-right">
                                <div class="text-2xl font-bold text-yellow-400" x-text="layerStats[4].count"></div>
                                <div class="text-sm text-gray-500">entities</div>
                            </div>
                        </div>

                        <!-- Entity Preview -->
                        <div class="flex gap-2 overflow-x-auto pb-2" x-show="activeLayer === 4">
                            <template x-for="entity in layerEntities[4]">
                                <div class="flex-shrink-0 px-4 py-2 bg-black/30 rounded-lg">
                                    <span x-text="entity.name"></span>
                                </div>
                            </template>
                        </div>
                    </div>
                </div>

                <!-- Connection Lines -->
                <div class="layer-connection" :class="activeLayer >= 3 ? 'connection-active' : ''">
                    <svg class="w-full h-12">
                        <line x1="50%" y1="0" x2="50%" y2="100%"
                              stroke="url(#gradient-line)" stroke-width="2" stroke-dasharray="5,5"/>
                    </svg>
                </div>

                <!-- Layer 3: Semantic Layer -->
                <div class="layer-card"
                     :class="activeLayer === 3 ? 'layer-active' : 'layer-inactive'"
                     @click="selectLayer(3)">
                    <div class="glass-strong rounded-2xl p-6 border-l-4 border-purple-500">
                        <!-- Similar structure to Layer 4 -->
                        <div class="flex items-center gap-4">
                            <div class="w-12 h-12 rounded-xl bg-purple-500/20 flex items-center justify-center">
                                <span class="text-2xl">🔷</span>
                            </div>
                            <div>
                                <h3 class="text-xl font-semibold">Semantic Layer</h3>
                                <p class="text-gray-400">dbt Models, Metrics, Definitions</p>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Connection Lines -->
                <div class="layer-connection"><!-- ... --></div>

                <!-- Layer 2: Catalog Layer -->
                <div class="layer-card"
                     :class="activeLayer === 2 ? 'layer-active' : 'layer-inactive'"
                     @click="selectLayer(2)">
                    <div class="glass-strong rounded-2xl p-6 border-l-4 border-green-500">
                        <div class="flex items-center gap-4">
                            <div class="w-12 h-12 rounded-xl bg-green-500/20 flex items-center justify-center">
                                <span class="text-2xl">📁</span>
                            </div>
                            <div>
                                <h3 class="text-xl font-semibold">Catalog Layer</h3>
                                <p class="text-gray-400">Dataplex Entries, Tags, Aspects</p>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Connection Lines -->
                <div class="layer-connection"><!-- ... --></div>

                <!-- Layer 1: Physical Layer -->
                <div class="layer-card"
                     :class="activeLayer === 1 ? 'layer-active' : 'layer-inactive'"
                     @click="selectLayer(1)">
                    <div class="glass-strong rounded-2xl p-6 border-l-4 border-blue-500">
                        <div class="flex items-center gap-4">
                            <div class="w-12 h-12 rounded-xl bg-blue-500/20 flex items-center justify-center">
                                <span class="text-2xl">🗄️</span>
                            </div>
                            <div>
                                <h3 class="text-xl font-semibold">Physical Layer</h3>
                                <p class="text-gray-400">BigQuery Tables, Views, Columns</p>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Cross-Layer Animation Canvas -->
            <div id="cross-layer-canvas" class="absolute inset-0 pointer-events-none">
                <!-- Animated particles flowing between layers -->
            </div>
        </div>
    </div>
</section>

<!-- Layer Detail View -->
<section class="py-16" x-show="activeLayer">
    <div class="max-w-7xl mx-auto px-6">
        <div class="glass-strong rounded-2xl p-8">
            <h3 class="text-2xl font-bold mb-6" x-text="getLayerName(activeLayer)"></h3>

            <!-- Health Metrics -->
            <div class="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
                <div class="p-4 bg-black/20 rounded-xl">
                    <div class="text-3xl font-bold text-green-400" x-text="layerHealth.coverage + '%'"></div>
                    <div class="text-sm text-gray-500">Documentation Coverage</div>
                </div>
                <div class="p-4 bg-black/20 rounded-xl">
                    <div class="text-3xl font-bold text-blue-400" x-text="layerHealth.connections"></div>
                    <div class="text-sm text-gray-500">Cross-Layer Connections</div>
                </div>
                <div class="p-4 bg-black/20 rounded-xl">
                    <div class="text-3xl font-bold text-purple-400" x-text="layerHealth.freshness"></div>
                    <div class="text-sm text-gray-500">Last Updated</div>
                </div>
                <div class="p-4 bg-black/20 rounded-xl">
                    <div class="text-3xl font-bold text-yellow-400" x-text="layerHealth.quality + '%'"></div>
                    <div class="text-sm text-gray-500">Quality Score</div>
                </div>
            </div>

            <!-- Entity Grid -->
            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                <template x-for="entity in layerEntities[activeLayer]">
                    <div class="p-4 bg-black/20 rounded-xl hover:bg-black/30 cursor-pointer"
                         @click="showEntityConnections(entity)">
                        <div class="flex items-center gap-3">
                            <div class="w-10 h-10 rounded-lg flex items-center justify-center"
                                 :style="`background-color: ${getLayerColor(activeLayer)}20`">
                                <span x-text="getEntityIcon(entity.type)"></span>
                            </div>
                            <div class="flex-1 min-w-0">
                                <div class="font-medium truncate" x-text="entity.name"></div>
                                <div class="text-sm text-gray-500" x-text="entity.type"></div>
                            </div>
                        </div>
                    </div>
                </template>
            </div>
        </div>
    </div>
</section>
```

#### Alpine.js Data Model

```javascript
function layerApp() {
    return {
        apiBase: 'http://localhost:8000/api/v1',

        // Layer state
        activeLayer: null,

        // Layer statistics
        layerStats: {
            1: { count: 0, label: 'Physical' },
            2: { count: 0, label: 'Catalog' },
            3: { count: 0, label: 'Semantic' },
            4: { count: 0, label: 'Business' }
        },

        // Layer entities
        layerEntities: {
            1: [],
            2: [],
            3: [],
            4: []
        },

        // Layer health metrics
        layerHealth: {
            coverage: 0,
            connections: 0,
            freshness: '-',
            quality: 0
        },

        // Layer mapping (entity types to layers)
        layerMapping: {
            1: ['BIGQUERY_TABLE', 'BIGQUERY_VIEW', 'BIGQUERY_COLUMN'],
            2: ['DATAPLEX_ENTRY', 'DATAPLEX_ASPECT', 'DATAPLEX_TAG'],
            3: ['DBT_MODEL', 'DBT_SOURCE', 'GLOSSARY_TERM'],
            4: ['DASHBOARD', 'REPORT', 'METRIC']
        },

        async init() {
            await this.loadLayerStats();
            this.startCrossLayerAnimation();
        },

        async loadLayerStats() {
            try {
                const response = await fetch(`${this.apiBase}/statistics/`);
                const data = await response.json();

                // Map entity counts to layers
                for (const [layer, types] of Object.entries(this.layerMapping)) {
                    let count = 0;
                    types.forEach(type => {
                        count += data.entity_counts[type] || 0;
                    });
                    this.layerStats[layer].count = count;
                }
            } catch (e) {
                this.loadDemoLayerStats();
            }
        },

        async selectLayer(layer) {
            if (this.activeLayer === layer) {
                this.activeLayer = null;
                return;
            }

            this.activeLayer = layer;
            await this.loadLayerEntities(layer);
            this.loadLayerHealth(layer);
            this.animateLayerTransition(layer);
        },

        async loadLayerEntities(layer) {
            const types = this.layerMapping[layer];

            try {
                const response = await fetch(
                    `${this.apiBase}/entities/?entity_type=${types.join(',')}&limit=20`
                );
                const data = await response.json();
                this.layerEntities[layer] = data.entities;
            } catch (e) {
                this.loadDemoLayerEntities(layer);
            }
        },

        loadLayerHealth(layer) {
            // Calculate health metrics for selected layer
            this.layerHealth = {
                coverage: Math.floor(70 + Math.random() * 25),
                connections: Math.floor(50 + Math.random() * 100),
                freshness: this.getRandomFreshness(),
                quality: Math.floor(75 + Math.random() * 20)
            };
        },

        animateLayerTransition(layer) {
            // Expand selected layer, compress others
            gsap.to('.layer-card', {
                height: 'auto',
                opacity: 0.5,
                duration: 0.3
            });

            gsap.to(`.layer-card:nth-child(${layer})`, {
                opacity: 1,
                scale: 1.02,
                duration: 0.3
            });
        },

        startCrossLayerAnimation() {
            // Create flowing particles between layers
            const canvas = document.getElementById('cross-layer-canvas');

            setInterval(() => {
                const particle = document.createElement('div');
                particle.className = 'absolute w-2 h-2 rounded-full bg-indigo-500';
                particle.style.left = '50%';
                particle.style.top = '100%';
                canvas.appendChild(particle);

                gsap.to(particle, {
                    y: -canvas.offsetHeight,
                    opacity: 0,
                    duration: 3,
                    ease: 'none',
                    onComplete: () => particle.remove()
                });
            }, 200);
        },

        getLayerName(layer) {
            const names = {
                1: 'Physical Layer - BigQuery',
                2: 'Catalog Layer - Dataplex',
                3: 'Semantic Layer - dbt & Glossary',
                4: 'Business Layer - Dashboards & Reports'
            };
            return names[layer];
        },

        getLayerColor(layer) {
            const colors = {
                1: '#4285f4',
                2: '#34a853',
                3: '#764ba2',
                4: '#fbbc04'
            };
            return colors[layer];
        }
    };
}
```

#### Animation Sequences

1. **Layer Selection**:
   - Selected layer expands smoothly
   - Other layers fade and compress
   - Connection lines highlight

2. **Cross-Layer Flow**:
   ```javascript
   animateCrossLayerFlow(fromLayer, toLayer) {
       const tl = gsap.timeline();

       // Create flowing particles
       for (let i = 0; i < 10; i++) {
           const particle = this.createParticle(fromLayer);

           tl.to(particle, {
               y: this.getLayerPosition(toLayer),
               opacity: [0, 1, 1, 0],
               duration: 1.5,
               ease: 'power2.inOut'
           }, i * 0.1);
       }

       // Highlight destination layer
       tl.to(`.layer-${toLayer}`, {
           boxShadow: '0 0 30px rgba(99, 102, 241, 0.5)',
           duration: 0.3
       });
   }
   ```

3. **Entity Connections**:
   - When hovering entity, show connections to other layers
   - Draw animated bezier curves
   - Pulse connected entities

---

## 5. Component Specifications

### 5.1 Shared Navigation Component

```html
<!-- Navigation (shared across all pages) -->
<nav class="fixed top-0 left-0 right-0 z-50 glass">
    <div class="max-w-7xl mx-auto px-6 py-4">
        <div class="flex items-center justify-between">
            <!-- Logo -->
            <a href="/" class="flex items-center space-x-3">
                <div class="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center animate-glow">
                    <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
                    </svg>
                </div>
                <span class="text-xl font-bold gradient-text">Knowledge Graph</span>
            </a>

            <!-- Navigation Links -->
            <div class="hidden md:flex items-center space-x-8">
                <a href="/" class="nav-link">Home</a>
                <a href="/demo-nl2sql.html" class="nav-link">NL2SQL</a>
                <a href="/demo-similarity.html" class="nav-link">Similarity</a>
                <a href="/demo-lineage.html" class="nav-link">Lineage</a>
                <a href="/demo-layers.html" class="nav-link">Layers</a>
            </div>

            <!-- Connection Status -->
            <div class="flex items-center space-x-4">
                <div class="flex items-center space-x-2 px-3 py-1.5 rounded-full glass text-sm"
                     :class="connected ? 'text-green-400' : 'text-red-400'">
                    <span class="w-2 h-2 rounded-full animate-pulse"
                          :class="connected ? 'bg-green-400' : 'bg-red-400'"></span>
                    <span x-text="connected ? 'Connected' : 'Demo Mode'"></span>
                </div>
            </div>

            <!-- Mobile Menu Button -->
            <button class="md:hidden" @click="mobileMenuOpen = !mobileMenuOpen">
                <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path x-show="!mobileMenuOpen" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16"/>
                    <path x-show="mobileMenuOpen" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
                </svg>
            </button>
        </div>

        <!-- Mobile Menu -->
        <div x-show="mobileMenuOpen" class="md:hidden mt-4 space-y-2">
            <a href="/" class="block py-2 text-gray-400 hover:text-white">Home</a>
            <a href="/demo-nl2sql.html" class="block py-2 text-gray-400 hover:text-white">NL2SQL</a>
            <a href="/demo-similarity.html" class="block py-2 text-gray-400 hover:text-white">Similarity</a>
            <a href="/demo-lineage.html" class="block py-2 text-gray-400 hover:text-white">Lineage</a>
            <a href="/demo-layers.html" class="block py-2 text-gray-400 hover:text-white">Layers</a>
        </div>
    </div>
</nav>
```

### 5.2 Shared Footer Component

```html
<!-- Footer (shared across all pages) -->
<footer class="relative py-16 border-t border-white/5">
    <div class="max-w-7xl mx-auto px-6">
        <div class="grid grid-cols-1 md:grid-cols-4 gap-8">
            <!-- Brand -->
            <div>
                <div class="flex items-center space-x-3 mb-4">
                    <div class="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center">
                        <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
                        </svg>
                    </div>
                    <span class="text-xl font-bold">Knowledge Graph</span>
                </div>
                <p class="text-gray-500">Explore, understand, and leverage your data ecosystem.</p>
            </div>

            <!-- Demos -->
            <div>
                <h4 class="font-semibold mb-4">Demos</h4>
                <ul class="space-y-2 text-gray-400">
                    <li><a href="/demo-nl2sql.html" class="hover:text-white">NL2SQL</a></li>
                    <li><a href="/demo-similarity.html" class="hover:text-white">Similarity</a></li>
                    <li><a href="/demo-lineage.html" class="hover:text-white">Lineage</a></li>
                    <li><a href="/demo-layers.html" class="hover:text-white">Layers</a></li>
                </ul>
            </div>

            <!-- API -->
            <div>
                <h4 class="font-semibold mb-4">API</h4>
                <ul class="space-y-2 text-gray-400">
                    <li><a href="/api/docs" class="hover:text-white">Documentation</a></li>
                    <li><a href="/api/redoc" class="hover:text-white">ReDoc</a></li>
                    <li><a href="/api/openapi.json" class="hover:text-white">OpenAPI Spec</a></li>
                </ul>
            </div>

            <!-- Tech Stack -->
            <div>
                <h4 class="font-semibold mb-4">Built With</h4>
                <ul class="space-y-2 text-gray-400">
                    <li>FastAPI + Neo4j</li>
                    <li>Tailwind CSS</li>
                    <li>Alpine.js</li>
                    <li>Vis.js + GSAP</li>
                </ul>
            </div>
        </div>

        <div class="mt-12 pt-8 border-t border-white/5 text-center text-gray-500">
            <p>Knowledge Graph Explorer - Built for data professionals</p>
        </div>
    </div>
</footer>
```

---

## 6. Animation Specifications

### 6.1 CSS Keyframe Animations

```css
/* Float Animation */
@keyframes float {
    0%, 100% { transform: translateY(0px); }
    50% { transform: translateY(-20px); }
}

/* Gradient Animation */
@keyframes gradient {
    0%, 100% { background-position: 0% 50%; }
    50% { background-position: 100% 50%; }
}

/* Glow Animation */
@keyframes glow {
    0% { box-shadow: 0 0 20px rgba(99, 102, 241, 0.3); }
    100% { box-shadow: 0 0 40px rgba(99, 102, 241, 0.6); }
}

/* Pulse Ring */
@keyframes pulse-ring {
    0% { transform: scale(0.8); opacity: 1; }
    100% { transform: scale(2); opacity: 0; }
}

/* Slide Up */
@keyframes slideUp {
    0% { transform: translateY(20px); opacity: 0; }
    100% { transform: translateY(0); opacity: 1; }
}

/* Fade In */
@keyframes fadeIn {
    0% { opacity: 0; }
    100% { opacity: 1; }
}

/* Scale In */
@keyframes scaleIn {
    0% { transform: scale(0.9); opacity: 0; }
    100% { transform: scale(1); opacity: 1; }
}

/* Typing Cursor */
@keyframes blink-caret {
    from, to { border-color: transparent; }
    50% { border-color: #667eea; }
}

/* Ripple */
@keyframes ripple {
    0% { transform: scale(0); opacity: 1; }
    100% { transform: scale(4); opacity: 0; }
}

/* Draw Line */
@keyframes drawLine {
    0% { stroke-dashoffset: 100; }
    100% { stroke-dashoffset: 0; }
}
```

### 6.2 Tailwind Animation Classes

```javascript
tailwind.config = {
    theme: {
        extend: {
            animation: {
                'float': 'float 6s ease-in-out infinite',
                'float-delayed': 'float 6s ease-in-out 2s infinite',
                'float-slow': 'float 8s ease-in-out 1s infinite',
                'pulse-slow': 'pulse 4s cubic-bezier(0.4, 0, 0.6, 1) infinite',
                'gradient': 'gradient 8s ease infinite',
                'slide-up': 'slideUp 0.5s ease-out',
                'fade-in': 'fadeIn 0.8s ease-out',
                'scale-in': 'scaleIn 0.5s ease-out',
                'glow': 'glow 2s ease-in-out infinite alternate',
                'ripple': 'ripple 1.5s ease-out forwards',
                'draw': 'drawLine 1s ease-out forwards',
            },
            keyframes: {
                float: {
                    '0%, 100%': { transform: 'translateY(0px)' },
                    '50%': { transform: 'translateY(-20px)' },
                },
                gradient: {
                    '0%, 100%': { backgroundPosition: '0% 50%' },
                    '50%': { backgroundPosition: '100% 50%' },
                },
                // ... other keyframes
            },
        },
    },
}
```

### 6.3 GSAP Animation Utilities

```javascript
// Reusable GSAP animations
const animations = {
    // Staggered card reveal
    revealCards(selector, options = {}) {
        return gsap.fromTo(selector,
            { opacity: 0, y: 30 },
            {
                opacity: 1,
                y: 0,
                duration: options.duration || 0.5,
                stagger: options.stagger || 0.1,
                ease: 'power2.out'
            }
        );
    },

    // Counter animation
    animateCounter(target, value, options = {}) {
        return gsap.to(target, {
            innerText: value,
            duration: options.duration || 2,
            ease: 'power2.out',
            snap: { innerText: 1 },
            onUpdate: function() {
                target.innerText = Math.round(this.targets()[0].innerText).toLocaleString();
            }
        });
    },

    // Graph node pulse
    pulseNode(node) {
        return gsap.timeline()
            .to(node, { scale: 1.3, duration: 0.2 })
            .to(node, { scale: 1, duration: 0.3 });
    },

    // Draw edge animation
    drawEdge(edge) {
        return gsap.fromTo(edge,
            { strokeDashoffset: edge.getTotalLength() },
            { strokeDashoffset: 0, duration: 1, ease: 'power2.out' }
        );
    },

    // Ripple effect
    createRipple(origin, container) {
        const ripple = document.createElement('div');
        ripple.className = 'absolute rounded-full border-2 border-indigo-500/50 pointer-events-none';
        ripple.style.left = `${origin.x}px`;
        ripple.style.top = `${origin.y}px`;
        container.appendChild(ripple);

        gsap.fromTo(ripple,
            { width: 0, height: 0, x: '-50%', y: '-50%', opacity: 1 },
            {
                width: 500,
                height: 500,
                opacity: 0,
                duration: 1.5,
                ease: 'power2.out',
                onComplete: () => ripple.remove()
            }
        );
    },

    // Page transition
    pageTransition(incoming, outgoing) {
        const tl = gsap.timeline();

        tl.to(outgoing, { opacity: 0, x: -50, duration: 0.3 })
          .fromTo(incoming,
              { opacity: 0, x: 50 },
              { opacity: 1, x: 0, duration: 0.3 }
          );

        return tl;
    }
};
```

---

## 7. Responsive Design Specifications

### 7.1 Breakpoint Strategy

```css
/* Mobile First - Default styles are for mobile */

/* Tablet */
@media (min-width: 768px) {
    /* Two-column layouts */
    /* Larger typography */
    /* Show desktop navigation */
}

/* Desktop */
@media (min-width: 1200px) {
    /* Three/four-column layouts */
    /* Full feature set */
    /* Expanded visualizations */
}
```

### 7.2 Component Responsive Behavior

| Component | Mobile (<768px) | Tablet (768-1199px) | Desktop (1200px+) |
|-----------|-----------------|---------------------|-------------------|
| Navigation | Hamburger menu | Inline links | Full nav with status |
| Hero | Single column, smaller text | Larger text | Full size with graph bg |
| Feature Cards | Stack vertically | 2 columns | 4 columns |
| Graph Visualizations | 300px height, simplified | 400px height | 500px+ height, full detail |
| Demo Panels | Stack vertically | Side-by-side | Side-by-side with extras |
| Layer Stack | Compact cards | Standard cards | Expanded with previews |
| Similarity Grid | 1 column | 2 columns | 3 columns |
| SQL Output | Horizontal scroll | Full width | Full width with line numbers |

### 7.3 Touch Interactions

```javascript
// Mobile touch enhancements
function initTouchSupport() {
    // Swipe navigation between demo pages
    let touchStartX = 0;

    document.addEventListener('touchstart', (e) => {
        touchStartX = e.touches[0].clientX;
    });

    document.addEventListener('touchend', (e) => {
        const touchEndX = e.changedTouches[0].clientX;
        const diff = touchStartX - touchEndX;

        if (Math.abs(diff) > 100) {
            if (diff > 0) {
                // Swipe left - next demo
                navigateToNextDemo();
            } else {
                // Swipe right - previous demo
                navigateToPreviousDemo();
            }
        }
    });

    // Long press for entity details
    let longPressTimer;

    document.querySelectorAll('.entity-card').forEach(card => {
        card.addEventListener('touchstart', () => {
            longPressTimer = setTimeout(() => {
                showEntityDetail(card.dataset.entityId);
            }, 500);
        });

        card.addEventListener('touchend', () => {
            clearTimeout(longPressTimer);
        });
    });
}
```

---

## 8. Implementation Plan

### 8.1 Phase 1: Foundation (Week 1)

**Priority: Critical**

| Task | Effort | Dependencies |
|------|--------|--------------|
| Set up shared CSS variables and base styles | 4h | None |
| Create shared navigation component | 2h | Base styles |
| Create shared footer component | 1h | Base styles |
| Implement connection status indicator | 2h | API availability |
| Set up GSAP animation utilities | 3h | None |
| Create demo mode fallback data | 4h | None |

**Deliverable**: Base template with navigation, footer, and demo mode support

### 8.2 Phase 2: Enhanced Landing Page (Week 1-2)

**Priority: High**

| Task | Effort | Dependencies |
|------|--------|--------------|
| Enhance hero with animated graph background | 4h | vis.js setup |
| Implement typing effect for hero text | 2h | GSAP |
| Create animated stats counters | 3h | GSAP |
| Build feature showcase cards | 3h | Base styles |
| Create demo teaser section | 4h | Card component |
| Add scroll reveal animations | 2h | GSAP |
| Responsive testing and fixes | 3h | All components |

**Deliverable**: Polished landing page with animations

### 8.3 Phase 3: NL2SQL Demo (Week 2)

**Priority: High**

| Task | Effort | Dependencies |
|------|--------|--------------|
| Build question input with suggestions | 3h | Alpine.js |
| Create graph traversal visualization | 6h | vis.js |
| Implement step-by-step animation | 4h | GSAP |
| Add SQL syntax highlighting | 2h | Prism.js |
| Build context package viewer | 3h | Alpine.js |
| Create demo SQL templates | 2h | None |
| Responsive testing | 2h | All components |

**Deliverable**: Interactive NL2SQL demo page

### 8.4 Phase 4: Similarity Demo (Week 3)

**Priority: Medium**

| Task | Effort | Dependencies |
|------|--------|--------------|
| Build entity selector with search | 4h | Alpine.js, API |
| Create similarity score visualization | 3h | SVG, GSAP |
| Build similar entities grid | 3h | Alpine.js |
| Implement column comparison matrix | 4h | Alpine.js |
| Add animated connection lines | 3h | SVG, GSAP |
| Demo mode data | 2h | None |
| Responsive testing | 2h | All components |

**Deliverable**: Interactive similarity demo page

### 8.5 Phase 5: Lineage Demo (Week 3-4)

**Priority: Medium**

| Task | Effort | Dependencies |
|------|--------|--------------|
| Build entity selector with history | 3h | Alpine.js |
| Create hierarchical lineage graph | 5h | vis.js |
| Implement ripple animation | 4h | GSAP, SVG |
| Build impact summary panel | 3h | Alpine.js |
| Add risk assessment visualization | 2h | SVG |
| Demo mode data | 2h | None |
| Responsive testing | 2h | All components |

**Deliverable**: Interactive lineage demo page

### 8.6 Phase 6: Layer Navigator (Week 4)

**Priority: Medium**

| Task | Effort | Dependencies |
|------|--------|--------------|
| Build four-layer stack visualization | 4h | Alpine.js |
| Create layer expansion animations | 3h | GSAP |
| Implement cross-layer flow animation | 4h | GSAP, Canvas |
| Build layer detail view | 3h | Alpine.js |
| Add health metrics display | 2h | Alpine.js |
| Demo mode data | 2h | None |
| Responsive testing | 2h | All components |

**Deliverable**: Interactive layer navigator page

### 8.7 Phase 7: Polish and Integration (Week 4-5)

**Priority: High**

| Task | Effort | Dependencies |
|------|--------|--------------|
| Cross-page navigation consistency | 2h | All pages |
| Performance optimization | 4h | All pages |
| Accessibility improvements | 3h | All pages |
| Mobile testing on devices | 4h | All pages |
| Documentation and README | 2h | None |
| Final bug fixes | 4h | Testing |

**Deliverable**: Production-ready demo pages

### 8.8 Summary Timeline

| Week | Focus | Key Deliverables |
|------|-------|------------------|
| 1 | Foundation + Landing | Base template, enhanced landing page |
| 2 | Landing + NL2SQL | Complete landing, NL2SQL demo |
| 3 | Similarity + Lineage | Similarity demo, lineage demo |
| 4 | Layers + Polish | Layer navigator, integration |
| 5 | Testing + Launch | Bug fixes, documentation |

**Total Estimated Effort**: 120-140 hours

---

## 9. Success Criteria

### 9.1 Functional Requirements

- [ ] All five pages load without errors
- [ ] Navigation works across all pages
- [ ] Demo mode works when API is unavailable
- [ ] API integration works when available
- [ ] All animations play smoothly (60fps)
- [ ] All interactive elements respond to user input

### 9.2 Performance Targets

| Metric | Target |
|--------|--------|
| First Contentful Paint | < 1.5s |
| Time to Interactive | < 3s |
| Animation Frame Rate | 60fps |
| Total Page Size (gzipped) | < 500KB |
| Lighthouse Performance | > 85 |

### 9.3 Compatibility

| Browser | Version |
|---------|---------|
| Chrome | 90+ |
| Firefox | 88+ |
| Safari | 14+ |
| Edge | 90+ |
| Mobile Safari | iOS 14+ |
| Chrome Mobile | Android 10+ |

### 9.4 Accessibility

- [ ] Keyboard navigation works
- [ ] Color contrast meets WCAG AA
- [ ] Screen reader compatible
- [ ] Reduced motion preference respected
- [ ] Focus indicators visible

---

## 10. File Structure

```
browser/
├── index.html                    # Enhanced landing page
├── demo-nl2sql.html             # NL2SQL demo
├── demo-similarity.html          # Similarity demo
├── demo-lineage.html            # Lineage demo
├── demo-layers.html             # Layer navigator
├── serve.py                     # Development server
└── README.md                    # Documentation

docs/tdd/
└── INTERACTIVE_LANDING_PAGES_TDD.md  # This document
```

---

## 11. Appendix

### 11.1 Demo Data Samples

```javascript
// Demo statistics
const demoStats = {
    entities: 764,
    relationships: 470,
    sources: 4,
    lastUpdate: '2025-01-10T10:00:00Z'
};

// Demo entities for NL2SQL
const demoTables = [
    { id: 'customers', name: 'customers', columns: ['id', 'name', 'email', 'created_at'] },
    { id: 'orders', name: 'orders', columns: ['id', 'customer_id', 'total', 'created_at'] },
    { id: 'products', name: 'products', columns: ['id', 'name', 'price', 'category'] },
    { id: 'order_items', name: 'order_items', columns: ['order_id', 'product_id', 'quantity'] }
];

// Demo SQL templates
const demoSQLTemplates = {
    'top customers': `SELECT c.name, SUM(o.total) as revenue
FROM customers c
JOIN orders o ON c.id = o.customer_id
GROUP BY c.id, c.name
ORDER BY revenue DESC
LIMIT 10;`,
    // ... more templates
};

// Demo lineage data
const demoLineage = {
    nodes: [
        { id: 'raw_orders', type: 'table', depth: 2 },
        { id: 'stg_orders', type: 'model', depth: 1 },
        { id: 'fct_orders', type: 'model', depth: 0 },
        { id: 'orders_dashboard', type: 'dashboard', depth: -1 }
    ],
    edges: [
        { from: 'raw_orders', to: 'stg_orders', type: 'SOURCES' },
        { from: 'stg_orders', to: 'fct_orders', type: 'DEPENDS_ON' },
        { from: 'fct_orders', to: 'orders_dashboard', type: 'USED_BY' }
    ]
};
```

### 11.2 API Endpoints Reference

| Endpoint | Demo Page | Purpose |
|----------|-----------|---------|
| `GET /health/` | All | Connection status |
| `GET /statistics/` | Landing, Layers | Graph counts |
| `GET /statistics/graph?limit=N` | Landing | Hero graph data |
| `GET /entities/?type=X&limit=N` | All | Entity listing |
| `GET /search/?q=X` | NL2SQL, Similarity | Entity search |
| `GET /lineage/{id}/upstream` | Lineage | Upstream lineage |
| `GET /lineage/{id}/downstream` | Lineage | Downstream lineage |

### 11.3 Color Reference

| Purpose | Hex | Tailwind |
|---------|-----|----------|
| Background Primary | #0f0f1a | custom |
| Background Secondary | #1a1a2e | custom |
| Gradient Start | #667eea | indigo-500 |
| Gradient Mid | #764ba2 | purple-600 |
| Gradient End | #f093fb | pink-400 |
| BigQuery | #4285f4 | blue-500 |
| dbt | #ff694b | orange-500 |
| Dataplex | #34a853 | green-500 |
| Glossary | #fbbc04 | yellow-500 |
| Dataform | #ea4335 | red-500 |
| Success | #22c55e | green-500 |
| Warning | #eab308 | yellow-500 |
| Error | #ef4444 | red-500 |

---

**Document Version**: 1.0
**Last Updated**: 2025-01-10
**Status**: Ready for Implementation
**Estimated Total Effort**: 120-140 hours
