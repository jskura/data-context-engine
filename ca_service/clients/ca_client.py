"""
Conversational Analytics API client wrapper.

Wraps the google-cloud-geminidataanalytics Python SDK (v1beta)
for agent management and chat operations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import AsyncIterator, Optional

logger = logging.getLogger(__name__)

# Lazy-import the SDK to allow the service to start even if the package
# is not installed (graceful degradation for development/testing).
_sdk_available = False
try:
    from google.cloud import geminidataanalytics  # type: ignore[import-untyped]
    _sdk_available = True
except ImportError:
    geminidataanalytics = None  # type: ignore[assignment]


def sdk_available() -> bool:
    return _sdk_available


# ------------------------------------------------------------------
# Data classes for typed responses
# ------------------------------------------------------------------

@dataclass
class ChatEvent:
    """A single event from the CA API chat stream."""
    event_type: str  # thought, text, sql, data, schema, chart, done, error
    text: Optional[str] = None
    sql: Optional[str] = None
    data: Optional[dict] = None
    chart_base64: Optional[str] = None
    raw: Optional[dict] = None


@dataclass
class AgentInfo:
    """Metadata about a managed CA API agent."""
    agent_id: str
    resource_name: str
    display_name: str = ""
    description: str = ""
    project: str = ""
    location: str = "global"


# ------------------------------------------------------------------
# Client
# ------------------------------------------------------------------

class CAClient:
    """
    Wrapper around the Conversational Analytics Python SDK.

    Provides typed methods for agent CRUD and chat operations.
    """

    def __init__(self, project: str, location: str = "global", timeout: int = 300):
        self.project = project
        self.location = location
        self.timeout = timeout
        self._agent_client = None
        self._chat_client = None

    def initialize(self):
        if not _sdk_available:
            logger.warning(
                "google-cloud-geminidataanalytics not installed. "
                "CA API operations will fail."
            )
            return
        self._agent_client = geminidataanalytics.DataAgentServiceClient()
        self._chat_client = geminidataanalytics.DataChatServiceClient()

    @property
    def parent(self) -> str:
        return f"projects/{self.project}/locations/{self.location}"

    def agent_path(self, agent_id: str) -> str:
        return f"{self.parent}/dataAgents/{agent_id}"

    def conversation_path(self, conversation_id: str) -> str:
        return f"{self.parent}/conversations/{conversation_id}"

    # ------------------------------------------------------------------
    # Agent CRUD
    # ------------------------------------------------------------------

    def create_agent(
        self,
        agent_id: str,
        context,  # geminidataanalytics.Context
        description: str = "",
    ) -> AgentInfo:
        """Create a data agent with the given context."""
        if not _sdk_available or self._agent_client is None:
            raise RuntimeError("CA API SDK not available")

        data_agent = geminidataanalytics.DataAgent(
            description=description,
            data_analytics_agent=geminidataanalytics.DataAnalyticsAgent(
                published_context=context,
            ),
        )
        request = geminidataanalytics.CreateDataAgentRequest(
            parent=self.parent,
            data_agent_id=agent_id,
            data_agent=data_agent,
        )
        try:
            self._agent_client.create_data_agent_sync(request=request)
        except Exception:
            # Fallback to async create
            self._agent_client.create_data_agent(request=request)

        return AgentInfo(
            agent_id=agent_id,
            resource_name=self.agent_path(agent_id),
            display_name=agent_id,
            description=description,
            project=self.project,
            location=self.location,
        )

    def get_agent(self, agent_id: str) -> Optional[dict]:
        if not _sdk_available or self._agent_client is None:
            return None
        try:
            request = geminidataanalytics.GetDataAgentRequest(
                name=self.agent_path(agent_id)
            )
            resp = self._agent_client.get_data_agent(request=request)
            return {"name": resp.name, "description": getattr(resp, "description", "")}
        except Exception as e:
            logger.warning("Failed to get agent %s: %s", agent_id, e)
            return None

    def list_agents(self) -> list[dict]:
        if not _sdk_available or self._agent_client is None:
            return []
        try:
            request = geminidataanalytics.ListDataAgentsRequest(parent=self.parent)
            results = []
            for agent in self._agent_client.list_data_agents(request=request):
                results.append({
                    "name": agent.name,
                    "description": getattr(agent, "description", ""),
                })
            return results
        except Exception as e:
            logger.warning("Failed to list agents: %s", e)
            return []

    def update_agent(self, agent_id: str, context, description: str = "") -> bool:
        if not _sdk_available or self._agent_client is None:
            return False
        try:
            from google.protobuf import field_mask_pb2

            data_agent = geminidataanalytics.DataAgent(
                name=self.agent_path(agent_id),
                description=description,
                data_analytics_agent=geminidataanalytics.DataAnalyticsAgent(
                    published_context=context,
                ),
            )
            update_mask = field_mask_pb2.FieldMask(
                paths=["description", "data_analytics_agent.published_context"]
            )
            request = geminidataanalytics.UpdateDataAgentRequest(
                data_agent=data_agent, update_mask=update_mask
            )
            try:
                self._agent_client.update_data_agent_sync(request=request)
            except Exception:
                self._agent_client.patch(request=request)
            return True
        except Exception as e:
            logger.error("Failed to update agent %s: %s", agent_id, e)
            return False

    def delete_agent(self, agent_id: str) -> bool:
        if not _sdk_available or self._agent_client is None:
            return False
        try:
            request = geminidataanalytics.DeleteDataAgentRequest(
                name=self.agent_path(agent_id)
            )
            try:
                self._agent_client.delete_data_agent_sync(request=request)
            except Exception:
                self._agent_client.delete_data_agent(request=request)
            return True
        except Exception as e:
            logger.error("Failed to delete agent %s: %s", agent_id, e)
            return False

    # ------------------------------------------------------------------
    # Conversations
    # ------------------------------------------------------------------

    def create_conversation(self, conversation_id: str, agent_id: str) -> str:
        if not _sdk_available or self._chat_client is None:
            raise RuntimeError("CA API SDK not available")
        conversation = geminidataanalytics.Conversation(
            agents=[self.agent_path(agent_id)],
        )
        request = geminidataanalytics.CreateConversationRequest(
            parent=self.parent,
            conversation_id=conversation_id,
            conversation=conversation,
        )
        resp = self._chat_client.create_conversation(request=request)
        return resp.name

    def get_conversation(self, conversation_id: str) -> Optional[dict]:
        if not _sdk_available or self._chat_client is None:
            return None
        try:
            request = geminidataanalytics.GetConversationRequest(
                name=self.conversation_path(conversation_id)
            )
            resp = self._chat_client.get_conversation(request=request)
            return {"name": resp.name}
        except Exception:
            return None

    def delete_conversation(self, conversation_id: str) -> bool:
        if not _sdk_available or self._chat_client is None:
            return False
        try:
            request = geminidataanalytics.DeleteConversationRequest(
                name=self.conversation_path(conversation_id)
            )
            self._chat_client.delete_conversation(request=request)
            return True
        except Exception:
            return False

    def list_conversations(self) -> list[dict]:
        if not _sdk_available or self._chat_client is None:
            return []
        try:
            request = geminidataanalytics.ListConversationsRequest(
                parent=self.parent
            )
            results = []
            for c in self._chat_client.list_conversations(request=request):
                results.append({"name": c.name})
            return results
        except Exception:
            return []

    def list_messages(self, conversation_id: str) -> list[dict]:
        if not _sdk_available or self._chat_client is None:
            return []
        try:
            request = geminidataanalytics.ListMessagesRequest(
                parent=self.conversation_path(conversation_id)
            )
            results = []
            for m in self._chat_client.list_messages(request=request):
                results.append({"message": str(m)})
            return results
        except Exception:
            return []

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------

    def chat_stream(
        self,
        question: str,
        agent_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        inline_context=None,  # Optional geminidataanalytics.Context
    ):
        """
        Send a chat request and return the streaming iterator.

        Supports three modes:
        1. Agent-based: agent_id provided, optional inline_context override
        2. Agent-less: no agent_id, inline_context required
        3. Stateful: conversation_id + agent_id

        Returns an iterator of geminidataanalytics.Message objects.
        """
        if not _sdk_available or self._chat_client is None:
            raise RuntimeError("CA API SDK not available")

        if not agent_id and inline_context is None:
            raise ValueError("Either agent_id or inline_context must be provided")

        messages = [
            geminidataanalytics.Message(
                user_message=geminidataanalytics.UserMessage(text=question)
            )
        ]

        if conversation_id and agent_id:
            # Stateful: use conversation reference
            conversation_reference = geminidataanalytics.ConversationReference(
                conversation=self.conversation_path(conversation_id),
                data_agent_context=geminidataanalytics.DataAgentContext(
                    data_agent=self.agent_path(agent_id),
                ),
            )
            request = geminidataanalytics.ChatRequest(
                parent=self.parent,
                messages=messages,
                conversation_reference=conversation_reference,
            )
        elif inline_context is not None:
            # Stateless with inline context (agent-less or agent + override)
            request = geminidataanalytics.ChatRequest(
                parent=self.parent,
                messages=messages,
                inline_context=inline_context,
            )
        else:
            # Stateless with agent reference only
            data_agent_context = geminidataanalytics.DataAgentContext(
                data_agent=self.agent_path(agent_id),
            )
            request = geminidataanalytics.ChatRequest(
                parent=self.parent,
                messages=messages,
                data_agent_context=data_agent_context,
            )

        return self._chat_client.chat(request=request, timeout=self.timeout)

    def parse_stream(self, stream) -> list[ChatEvent]:
        """Parse the CA API response stream into ChatEvent objects."""
        events: list[ChatEvent] = []
        for msg in stream:
            sm = msg.system_message if hasattr(msg, "system_message") else None
            if sm is None:
                continue

            if hasattr(sm, "text") and sm.text:
                text_obj = sm.text
                parts = list(getattr(text_obj, "parts", []))
                full_text = "".join(str(p) for p in parts)
                text_type = getattr(text_obj, "text_type", None)
                text_type_str = str(text_type) if text_type else ""

                if "THOUGHT" in text_type_str:
                    events.append(ChatEvent(event_type="thought", text=full_text))
                elif "PROGRESS" in text_type_str:
                    events.append(ChatEvent(event_type="progress", text=full_text))
                else:
                    events.append(ChatEvent(event_type="text", text=full_text))

            if hasattr(sm, "data") and sm.data:
                data_obj = sm.data
                # Extract SQL if present
                query = getattr(data_obj, "query", None)
                if query:
                    bq_query = getattr(query, "bq", None) or getattr(query, "bigquery", None)
                    if bq_query:
                        events.append(ChatEvent(
                            event_type="sql",
                            sql=str(bq_query),
                        ))

                # Extract result data
                result = getattr(data_obj, "result", None)
                if result:
                    schema = getattr(result, "schema", None)
                    data_rows = getattr(result, "data", None)
                    columns = []
                    if schema and hasattr(schema, "fields"):
                        columns = [f.name for f in schema.fields]
                    rows = []
                    if data_rows:
                        for row in data_rows:
                            row_dict = {col: row.get(col) for col in columns} if columns else dict(row)
                            rows.append(row_dict)
                    if rows:
                        events.append(ChatEvent(
                            event_type="data",
                            data={"columns": columns, "rows": rows},
                        ))

            if hasattr(sm, "visualization") and sm.visualization:
                events.append(ChatEvent(
                    event_type="chart",
                    chart_base64=str(sm.visualization),
                ))

        events.append(ChatEvent(event_type="done"))
        return events
