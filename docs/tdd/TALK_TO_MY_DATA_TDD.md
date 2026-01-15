# Talk to My Data - Technical Design Document

**Status**: Requirements Complete - Ready for Implementation
**Created**: 2026-01-13
**Updated**: 2026-01-15
**Priority**: Strategic Feature
**Estimated Effort**: 80-100 hours (see Phase breakdown)
**Dependencies**: NL2SQL Microservice, Knowledge Graph, LLM Integration

---

## 0. Requirements Interview Results (2026-01-15)

### Key Decisions Made

| # | Decision Area | Choice | Rationale |
|---|---------------|--------|-----------|
| 1 | **Uncertainty Handling** | Ask clarifying question first | Don't show uncertain (<60%) answers, get clarity |
| 2 | **User vs Org Conflict** | User preference wins | Personal context overrides org standards |
| 3 | **Failure Mode** | Admit failure directly | Be honest: "I can't answer this because X" |
| 4 | **Proactivity** | End of response only | Add "I noticed X" after answering, never interrupt |
| 5 | **Learning Scope** | Learn for similar roles | Corrections apply to users with same role/department |
| 6 | **SQL Transparency** | Always visible | Show query alongside results for trust/debugging |
| 7 | **Memory Persistence** | Full history | Remember everything, user can resume any past conversation |
| 8 | **Collaboration** | Fork and continue | Colleagues can branch off and continue exploring |
| 9 | **Boundaries** | No write operations | Answer anything but never modify/delete data |
| 10 | **Latency UX** | Stream partial results | Show data as it arrives, build up the answer |
| 11 | **Data Freshness** | Ignore | Just show data, don't worry about staleness warnings |
| 12 | **Response Format** | Text-first | Natural language paragraphs, charts only when essential |
| 13 | **Vague Questions** | Show role-based defaults | Finance sees financials, Sales sees pipeline |
| 14 | **Voice Support** | Text + voice input, text output | Can speak questions, answers are text |
| 15 | **LLM Provider** | Google Gemini | Consistent with existing NL2SQL integration |
| 16 | **Context Conflicts** | Explicit reset | User must say "start over" to clear context |
| 17 | **Cost Budget** | Soft limit with warning | Alert user when approaching budget, let them continue |
| 18 | **Source Attribution** | Always show sources | Every answer lists data sources used |

### Design Principles (Derived from Decisions)

1. **Honesty over polish**: Admit uncertainty, show SQL, cite sources
2. **User sovereignty**: Personal preferences win, full conversation history
3. **Non-intrusive intelligence**: Insights after answers, never interrupt
4. **Role-aware defaults**: Adapt to user's role without asking
5. **Collaborative by design**: Fork conversations, learn across similar roles
6. **Read-only safety**: Never modify data, always safe to explore

---

## 1. Executive Summary

### 1.1 Vision Statement

"Talk to My Data" is a conversational AI interface that enables business users to explore, analyze, and understand their data through natural dialogue. Unlike traditional NL2SQL which converts a single question to SQL, this system maintains context across conversations, remembers user preferences, proactively suggests insights, and can explain data relationships.

### 1.2 Key Differentiators from NL2SQL

| Aspect | NL2SQL (Current) | Talk to My Data |
|--------|------------------|-----------------|
| **Interaction** | Single question → SQL | Multi-turn conversation |
| **Memory** | Session-only | Persistent user profile |
| **Context** | Question context | Business context + history |
| **Output** | SQL query | Insights, visualizations, explanations |
| **Initiative** | Reactive only | Proactive suggestions |
| **Learning** | None | Learns from interactions |
| **Audience** | Technical users | Business users |

### 1.3 Target User Personas

**Primary: Business Analyst (Sarah)**
- Needs to answer ad-hoc business questions
- Comfortable with data but not SQL
- Wants to explore without knowing exact questions
- Values speed and accuracy

**Secondary: Executive (Michael)**
- Needs high-level metrics and trends
- Asks broad questions ("How are we doing?")
- Wants proactive alerts on anomalies
- Time-constrained, needs quick answers

**Tertiary: Product Manager (Alex)**
- Explores user behavior data
- Asks follow-up questions iteratively
- Needs to understand data lineage
- Exports data for presentations

---

## 2. Core Capabilities

### 2.1 Conversational Interaction Model

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         TALK TO MY DATA                                      │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  User: "How are we doing this quarter?"                                      │
│                                                                              │
│  System: "Here's your Q1 2026 performance summary:                           │
│                                                                              │
│           Revenue: $4.2M (+12% QoQ)                                          │
│           Active Customers: 2,847 (+5%)                                      │
│           Churn Rate: 2.3% (down from 2.8%)                                  │
│                                                                              │
│           Notable trends:                                                    │
│           - Enterprise segment grew 18%                                      │
│           - APAC region showing strong momentum                              │
│                                                                              │
│           Would you like me to dig deeper into any of these?"                │
│                                                                              │
│  User: "Yes, tell me more about APAC"                                        │
│                                                                              │
│  System: "APAC performance breakdown:                                        │
│           [Detailed APAC analysis with charts...]                            │
│                                                                              │
│           I notice your APAC deals have 40% higher average contract          │
│           value than other regions. Should I analyze why?"                   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 Capability Categories

#### 2.2.1 Data Exploration
- Answer natural language questions about data
- Navigate between related topics seamlessly
- Drill down into details on request
- Compare entities, time periods, segments

#### 2.2.2 Data Understanding
- Explain what metrics mean
- Show how data is calculated
- Describe data quality and freshness
- Reveal data lineage and sources

#### 2.2.3 Insight Generation
- Proactively surface anomalies
- Highlight significant changes
- Suggest follow-up questions
- Identify patterns and correlations

#### 2.2.4 Data Actions
- Generate reports/exports
- Create saved queries
- Set up alerts for metrics
- Share insights with colleagues

---

## 3. System Architecture

### 3.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                            Talk to My Data Service                               │
├─────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌────────────┐ │
│  │ Conversation │     │   Context    │     │   Response   │     │   Action   │ │
│  │   Manager    │────▶│   Builder    │────▶│  Generator   │────▶│  Executor  │ │
│  └──────────────┘     └──────────────┘     └──────────────┘     └────────────┘ │
│         │                    │                    │                    │        │
│         │                    │                    │                    │        │
│         ▼                    ▼                    ▼                    ▼        │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌────────────┐ │
│  │   Memory     │     │  Knowledge   │     │     LLM      │     │   Data     │ │
│  │   Store      │     │    Graph     │     │   Service    │     │  Executor  │ │
│  └──────────────┘     └──────────────┘     └──────────────┘     └────────────┘ │
│                                                                                  │
├─────────────────────────────────────────────────────────────────────────────────┤
│                              Supporting Services                                 │
│                                                                                  │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌───────────┐ │
│  │   User     │  │ Preference │  │  Anomaly   │  │Visualization│  │ Export    │ │
│  │  Profile   │  │   Engine   │  │  Detector  │  │  Generator  │  │ Service   │ │
│  └────────────┘  └────────────┘  └────────────┘  └────────────┘  └───────────┘ │
│                                                                                  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Core Components

#### 3.2.1 Conversation Manager
**Responsibility**: Orchestrate multi-turn dialogue

```python
class ConversationManager:
    """Manages multi-turn conversations about data."""

    async def process_message(
        self,
        user_id: str,
        session_id: str,
        message: str,
        attachments: Optional[List[Attachment]] = None
    ) -> ConversationResponse:
        """
        Process a user message in context of the conversation.

        1. Load conversation history
        2. Understand user intent
        3. Build relevant context
        4. Generate response
        5. Execute any actions
        6. Update conversation state
        """
        pass

    async def get_conversation_state(
        self,
        session_id: str
    ) -> ConversationState:
        """Get current conversation state including context."""
        pass

    async def suggest_followups(
        self,
        session_id: str
    ) -> List[SuggestedQuestion]:
        """Generate contextual follow-up suggestions."""
        pass
```

#### 3.2.2 Context Builder
**Responsibility**: Assemble comprehensive context for responses

```python
class ContextBuilder:
    """Build rich context from multiple sources."""

    async def build_context(
        self,
        intent: UserIntent,
        conversation_history: List[Turn],
        user_profile: UserProfile
    ) -> ConversationContext:
        """
        Assemble context from:
        - Knowledge graph (schema, relationships)
        - User profile (preferences, history)
        - Conversation history (prior questions, answers)
        - Business context (current period, user's domain)
        - Data context (freshness, quality)
        """
        pass
```

#### 3.2.3 Response Generator
**Responsibility**: Generate natural, helpful responses

```python
class ResponseGenerator:
    """Generate conversational responses about data."""

    async def generate_response(
        self,
        intent: UserIntent,
        context: ConversationContext,
        data_result: Optional[DataResult] = None
    ) -> ConversationResponse:
        """
        Generate response that includes:
        - Natural language answer
        - Supporting data/visualizations
        - Confidence indicators
        - Follow-up suggestions
        - Proactive insights
        """
        pass
```

### 3.3 Data Flow

```
User Message
     │
     ▼
┌─────────────────────┐
│ Intent Recognition  │─────────────────────────────┐
│ - Query Data        │                             │
│ - Ask Clarification │                             │
│ - Request Action    │                             │
│ - General Chat      │                             │
└─────────────────────┘                             │
     │                                              │
     ▼                                              ▼
┌─────────────────────┐                    ┌───────────────────┐
│ Context Assembly    │                    │ User Profile      │
│ - Prior turns       │◀──────────────────▶│ - Preferences     │
│ - User context      │                    │ - History         │
│ - Data context      │                    │ - Permissions     │
└─────────────────────┘                    └───────────────────┘
     │
     ▼
┌─────────────────────┐
│ Route by Intent     │
├─────────────────────┤
│ Query → NL2SQL      │
│ Explain → KB Lookup │
│ Compare → Analysis  │
│ Action → Executor   │
└─────────────────────┘
     │
     ▼
┌─────────────────────┐
│ Execute & Format    │
│ - Run queries       │
│ - Generate visuals  │
│ - Format response   │
└─────────────────────┘
     │
     ▼
┌─────────────────────┐
│ Enhance Response    │
│ - Add suggestions   │
│ - Surface insights  │
│ - Update memory     │
└─────────────────────┘
     │
     ▼
Response to User
```

---

## 4. Conversation Types

### 4.1 Data Query Conversations

**Pattern**: Question → Answer → Drill-down → Related

```
User: "What's our revenue this month?"
System: "$1.2M, up 8% from last month. [chart]"

User: "Break that down by region"
System: "NA: $650K | EMEA: $350K | APAC: $200K [chart]"

User: "Why is EMEA lower?"
System: "EMEA is down 12% due to 3 churned enterprise accounts..."
```

### 4.2 Exploration Conversations

**Pattern**: Broad question → Guided exploration

```
User: "Tell me about our customers"
System: "Here's your customer overview:
         - Total: 2,847 active customers
         - Breakdown: 15% Enterprise, 45% SMB, 40% Startup
         - Growth: +5% this quarter

         What would you like to explore?
         • Customer health and churn risk
         • Revenue by segment
         • Geographic distribution
         • Recent customer activity"

User: "Customer health"
System: "Customer health analysis: [detailed breakdown]..."
```

### 4.3 Explanation Conversations

**Pattern**: "What/Why/How" questions about data

```
User: "What does 'net revenue' mean?"
System: "Net Revenue is your gross revenue minus:
         - Returns ($45K this month)
         - Discounts ($23K)
         - Credits ($12K)

         Formula: Gross Revenue - Returns - Discounts - Credits

         Your current net revenue is $1.12M (93% of gross)."

User: "Where does this data come from?"
System: "Net revenue is calculated in our dbt model 'fct_net_revenue',
         which sources from:
         - Stripe invoice data (payments)
         - Internal refund system (returns)
         - Salesforce (discounts)

         Last updated: 2 hours ago
         Data quality score: 98%"
```

### 4.4 Action Conversations

**Pattern**: Request → Confirm → Execute → Confirm

```
User: "Send me a weekly revenue report"
System: "I'll set up a weekly revenue report for you.
         - Frequency: Every Monday 9am
         - Metrics: Revenue, MRR, Churn
         - Format: Email with PDF attachment

         Should I proceed?"

User: "Yes, also include customer count"
System: "Done! I've created the report:
         'Weekly Revenue & Customer Summary'

         First report will arrive Monday Jan 20.
         You can modify this anytime by saying 'edit my reports'."
```

---

## 5. Memory & Personalization

### 5.1 Memory Layers

```
┌─────────────────────────────────────────────────────────────────┐
│                      MEMORY ARCHITECTURE                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  SESSION MEMORY (ephemeral)                                      │
│  ├── Current conversation turns                                  │
│  ├── Active filters/context                                      │
│  ├── Referenced entities                                         │
│  └── Pending clarifications                                      │
│                                                                  │
│  USER MEMORY (persistent)                                        │
│  ├── Preferred metrics and tables                                │
│  ├── Default time periods (fiscal vs calendar)                   │
│  ├── Disambiguation preferences                                  │
│  ├── Frequently asked questions                                  │
│  ├── Saved queries and reports                                   │
│  └── Alert subscriptions                                         │
│                                                                  │
│  ORGANIZATIONAL MEMORY (shared)                                  │
│  ├── Common business terms                                       │
│  ├── Standard metrics definitions                                │
│  ├── Popular queries across org                                  │
│  ├── Data quality issues/warnings                                │
│  └── Recent changes to data model                                │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 5.2 User Profile Schema

```python
@dataclass
class UserProfile:
    """Persistent user preferences and history."""

    user_id: str
    name: str
    role: str  # "analyst", "executive", "pm", etc.
    department: str

    # Preferences
    default_time_period: str  # "calendar", "fiscal", "trailing"
    preferred_metrics: List[str]  # ["revenue", "mrr", "churn"]
    default_segments: List[str]  # ["region", "segment"]
    visualization_preference: str  # "charts", "tables", "both"

    # Context defaults
    default_filters: Dict[str, Any]  # Always apply these
    excluded_segments: List[str]  # Never include (e.g., "test accounts")

    # Disambiguation memory
    term_preferences: Dict[str, str]  # {"revenue": "net_revenue"}
    recent_clarifications: List[Clarification]

    # Usage patterns
    frequently_asked: List[QueryPattern]
    last_10_queries: List[QueryRecord]
    created_reports: List[Report]
    active_alerts: List[Alert]

    # Learning
    feedback_history: List[Feedback]  # thumbs up/down on answers
    correction_history: List[Correction]  # "actually I meant..."
```

### 5.3 Personalization Examples

**Scenario: User always means "net revenue"**
```
# First interaction
User: "What's our revenue?"
System: "Which type of revenue? [clarification options]"
User: "Net revenue"
System: "Your net revenue is $1.12M..."

# After learning
User: "What's our revenue?"
System: "Your net revenue is $1.15M..."  # No clarification needed
        (Note: Using your preferred definition: Net Revenue)
```

**Scenario: User is Sales VP, always wants regional breakdown**
```
User: "Show me this quarter's performance"
System: "Q1 2026 Performance by Region:  # Auto-segmented
         NA: $2.1M (+15%)
         EMEA: $1.2M (+8%)
         APAC: $0.9M (+22%)

         [Uses regional breakdown because user is Sales VP]"
```

---

## 6. Proactive Intelligence

### 6.1 Anomaly Detection & Alerts

```python
class AnomalyDetector:
    """Detect and surface data anomalies proactively."""

    async def detect_anomalies(
        self,
        user_id: str,
        metrics: List[str]
    ) -> List[Anomaly]:
        """
        Detect anomalies in user's relevant metrics:
        - Statistical outliers (>2 std dev)
        - Trend breaks
        - Missing data
        - Unusual patterns
        """
        pass

    async def generate_alert(
        self,
        anomaly: Anomaly,
        user_context: UserProfile
    ) -> Alert:
        """Generate natural language alert for anomaly."""
        pass
```

**Alert Examples:**

```
"Heads up! Your EMEA revenue dropped 23% yesterday compared to
the same day last week. This is primarily driven by 2 enterprise
renewals that didn't close. Would you like details?"
```

```
"Good news! APAC just crossed $1M MRR for the first time.
This is 2 months ahead of your target. Should I break down
what's driving this growth?"
```

### 6.2 Insight Suggestions

```python
class InsightSuggester:
    """Generate proactive insight suggestions."""

    async def suggest_insights(
        self,
        conversation_context: ConversationContext,
        user_profile: UserProfile
    ) -> List[InsightSuggestion]:
        """
        Suggest insights based on:
        - Current conversation topic
        - User's role and interests
        - Recent data changes
        - Popular queries in organization
        - Correlated metrics
        """
        pass
```

**Suggestion Examples:**

After answering "What's our churn rate?":
```
"I noticed something interesting: Customers who opened support
tickets in the last 30 days have 3x higher churn risk. Would you
like me to identify at-risk customers?"
```

After showing revenue by region:
```
"Your APAC revenue has grown 40% this quarter, but support tickets
from that region are up 60%. Should I look into whether this is
causing satisfaction issues?"
```

---

## 7. Interface Designs

### 7.1 Chat Interface

```
┌─────────────────────────────────────────────────────────────────┐
│  Talk to My Data                                    [Sarah ▼]   │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ You: How are we doing this quarter?                         ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ 📊 Q1 2026 Performance Summary                              ││
│  │                                                              ││
│  │ ╔══════════════╦══════════════╦══════════════╗              ││
│  │ ║   Revenue    ║  Customers   ║    Churn     ║              ││
│  │ ║   $4.2M      ║    2,847     ║    2.3%      ║              ││
│  │ ║   +12% QoQ   ║    +5%       ║   ↓ from 2.8%║              ││
│  │ ╚══════════════╩══════════════╩══════════════╝              ││
│  │                                                              ││
│  │ Key highlights:                                              ││
│  │ • Enterprise segment grew 18%                                ││
│  │ • APAC showing strong momentum (+22%)                        ││
│  │ • Support tickets down 15%                                   ││
│  │                                                              ││
│  │ [Dig into Revenue] [Customer Details] [View by Region]       ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ 💡 Suggested: "Your Enterprise close rate improved 25% this ││
│  │    quarter. Want to understand what changed?"               ││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │ Ask anything about your data...                     [Send →]││
│  └─────────────────────────────────────────────────────────────┘│
│                                                                  │
│  Try: "Compare to last quarter" | "Show by segment" | "Export"  │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 7.2 Response Types

#### Data Summary Response
```json
{
  "type": "data_summary",
  "headline": "Q1 2026 Performance",
  "metrics": [
    {"name": "Revenue", "value": "$4.2M", "change": "+12%", "trend": "up"},
    {"name": "Customers", "value": "2,847", "change": "+5%", "trend": "up"},
    {"name": "Churn", "value": "2.3%", "change": "-0.5%", "trend": "down_good"}
  ],
  "insights": ["Enterprise grew 18%", "APAC strong momentum"],
  "visualization": {"type": "metrics_grid", "data": "..."},
  "actions": ["dig_into_revenue", "customer_details", "view_by_region"],
  "suggested_followup": "Enterprise close rate improved..."
}
```

#### Chart Response
```json
{
  "type": "visualization",
  "headline": "Revenue Trend - Last 12 Months",
  "chart": {
    "type": "line",
    "x_axis": "month",
    "y_axis": "revenue",
    "series": [
      {"name": "2026", "data": [...]},
      {"name": "2025", "data": [...]}
    ]
  },
  "summary": "Revenue grew 35% YoY with consistent monthly growth",
  "annotations": [
    {"point": "2025-11", "label": "Enterprise deal closed"}
  ]
}
```

#### Explanation Response
```json
{
  "type": "explanation",
  "term": "Net Revenue",
  "definition": "Gross revenue minus returns, discounts, and credits",
  "formula": "Gross Revenue - Returns - Discounts - Credits",
  "current_value": "$1.12M",
  "breakdown": {
    "gross_revenue": "$1.2M",
    "returns": "$45K",
    "discounts": "$23K",
    "credits": "$12K"
  },
  "source": {
    "model": "fct_net_revenue",
    "last_updated": "2 hours ago",
    "quality_score": 0.98
  }
}
```

---

## 8. API Specification

### 8.1 Endpoints

#### Start Conversation
```
POST /api/v1/talk/conversations
```
```json
{
  "user_id": "user_123",
  "initial_context": {
    "department": "sales",
    "time_period": "Q1 2026"
  }
}
```

Response:
```json
{
  "conversation_id": "conv_abc",
  "welcome_message": "Hi Sarah! What would you like to know about your data today?",
  "suggested_questions": [
    "How are we doing this quarter?",
    "Show me the revenue trend",
    "Which customers are at risk?"
  ]
}
```

#### Send Message
```
POST /api/v1/talk/conversations/{id}/messages
```
```json
{
  "message": "What's our revenue this quarter?",
  "attachments": []
}
```

Response:
```json
{
  "response": {
    "type": "data_summary",
    "content": {...}
  },
  "conversation_state": {
    "active_context": ["revenue", "Q1_2026"],
    "referenced_tables": ["fct_revenue"],
    "pending_clarifications": []
  },
  "suggested_followups": [
    "Break down by region",
    "Compare to last quarter",
    "Show monthly trend"
  ]
}
```

#### Get Suggestions
```
GET /api/v1/talk/conversations/{id}/suggestions
```

Response:
```json
{
  "suggestions": [
    {
      "type": "insight",
      "priority": "high",
      "text": "APAC revenue grew 40% but support tickets up 60%",
      "action": "investigate_correlation"
    },
    {
      "type": "followup",
      "text": "Would you like to see this by customer segment?",
      "action": "segment_breakdown"
    }
  ]
}
```

### 8.2 WebSocket for Real-time

```
WS /api/v1/talk/conversations/{id}/stream
```

Messages:
```json
// Client → Server
{"type": "message", "content": "What's trending?"}

// Server → Client (streaming)
{"type": "thinking", "content": "Analyzing your data..."}
{"type": "partial", "content": "Looking at revenue trends..."}
{"type": "complete", "response": {...}}
{"type": "suggestion", "content": "I noticed something interesting..."}
```

---

## 9. Questions for Requirements Interview

### 9.1 Scope & Priorities

1. **Target Users**: Who is the primary audience?
   - Technical analysts who know SQL?
   - Business users who never write queries?
   - Executives who want dashboards?

2. **Core Use Case**: What's the #1 thing users want to do?
   - Answer specific data questions?
   - Explore data without knowing what to ask?
   - Get proactive alerts and insights?

3. **Data vs. Insights**: What balance?
   - Raw data with SQL transparency?
   - Interpreted insights with recommendations?
   - Both with user preference?

### 9.2 Interaction Model

4. **Conversation Depth**: How deep should conversations go?
   - Single question → answer?
   - Multi-turn exploration?
   - Full research sessions?

5. **Proactivity Level**: How proactive should the system be?
   - Only answer when asked?
   - Suggest follow-ups after answers?
   - Push alerts and insights proactively?

6. **Action Capabilities**: What actions beyond querying?
   - Create reports/exports?
   - Set up alerts?
   - Modify data (write-back)?

### 9.3 Memory & Learning

7. **Personalization Depth**:
   - Remember preferences across sessions?
   - Learn from corrections/feedback?
   - Share learnings across users?

8. **Context Scope**:
   - Just conversation context?
   - User's role and department?
   - Full business context (goals, KPIs)?

### 9.4 Output Format

9. **Response Style**:
   - Chat-like text responses?
   - Structured cards with data?
   - Full dashboard experiences?

10. **Visualization Needs**:
    - Simple inline charts?
    - Interactive dashboards?
    - Export to BI tools?

### 9.5 Technical Integration

11. **LLM Control**:
    - Which LLM? (Gemini, Claude, GPT-4)?
    - Self-hosted or API?
    - Cost constraints?

12. **Data Access**:
    - Real-time queries?
    - Pre-computed aggregates?
    - Cached recent data?

13. **Security Model**:
    - Row-level security?
    - PII masking?
    - Audit logging?

---

## 10. Technical Decisions (Confirmed)

### 10.1 Architecture

| Component | Decision | Rationale |
|-----------|----------|-----------|
| LLM | Google Gemini | Consistent with NL2SQL, already integrated |
| Memory Store | Neo4j | Full history persistence, graph relationships |
| Streaming | WebSocket | Stream partial results as they arrive |
| Response Format | Text-first + SQL | Natural language with always-visible SQL |
| Frontend | Alpine.js + Tailwind | Matches existing demos, single-file SPA |
| Voice | Web Speech API | Text + voice input, text output |

### 10.2 Implementation Phases

**Phase 17.1: Foundation (20 hours)**
- Chat interface (Alpine.js single-file SPA)
- Single-turn Q&A via existing NL2SQL pipeline
- SQL always visible alongside response
- Source attribution on every answer
- Basic role detection from user profile

**Phase 17.2: Conversation Memory (25 hours)**
- Multi-turn context management
- Full conversation history in Neo4j
- Explicit reset command ("start over")
- Follow-up suggestions (end of response only)
- Streaming partial results via WebSocket

**Phase 17.3: Learning & Personalization (20 hours)**
- User preference persistence
- Role-based learning (corrections apply to similar roles)
- User preferences win over org standards
- Role-based defaults for vague questions
- Soft token budget with warnings

**Phase 17.4: Collaboration & Voice (15 hours)**
- Fork conversation feature
- Shareable conversation links
- Voice input via Web Speech API
- Conversation branching/resumption

**Phase 17.5: Polish & Integration (10 hours)**
- Error handling (admit failure directly)
- Clarification flow for low confidence
- Proactive insights (end of response)
- Performance optimization

---

## 11. Success Metrics

| Metric | Target |
|--------|--------|
| Question understanding accuracy | >90% |
| User satisfaction (thumbs up) | >80% |
| Average conversation depth | 4+ turns |
| Time to answer | <5 seconds |
| Insight acceptance rate | >30% |
| Daily active users | TBD |
| Questions per session | 5+ |

---

## 12. Resolved Questions

| Question | Resolution |
|----------|------------|
| Standalone or embedded? | Standalone demo page initially, can embed later |
| PII handling? | Respect existing graph permissions, no special handling |
| Cost budget? | Soft limit with warning, let user continue |
| Voice support? | Text + voice input, text output only |
| Conflicting preferences? | User preference wins over org standards |
| Mobile experience? | Responsive web, no native app |
| Real-time vs cached? | Ignore freshness, just show data |
| Audit requirements? | Full conversation history in Neo4j serves as audit |

## 13. Remaining Open Questions

1. What's the specific token budget threshold for warnings?
2. How long to retain conversation history? (Forever? 1 year?)
3. Should role-based learning require admin approval?
4. Rate limiting for voice input?

---

## 14. Next Steps

1. ~~**Requirements Interview**~~ ✅ Complete (2026-01-15)
2. **Phase 17.1**: Build chat interface with NL2SQL integration
3. **Phase 17.2**: Add conversation memory and streaming
4. **Phase 17.3**: Implement learning and personalization
5. **Phase 17.4**: Add collaboration and voice features
6. **Phase 17.5**: Polish and integrate

---

**Document Status**: Requirements Complete - Ready for Implementation
**Author**: Claude
**Created**: 2026-01-13
**Interview Completed**: 2026-01-15
**Estimated Effort**: 80-100 hours across 5 phases
