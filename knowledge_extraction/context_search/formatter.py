"""Formatter Agent — Agent 2 in the two-agent pipeline.

Has output_schema (ContextSearchResultSchema), no tools.
Takes the Search Agent's text output and formats it into structured JSON.
Always uses gemini-2.5-flash regardless of Search Agent's model.
"""

from google.adk.agents import Agent
from google.genai import types as genai_types

from .output_schema import ContextSearchResultSchema

FORMATTER_INSTRUCTION = """\
You are a JSON formatter. You receive a detailed text summary of a knowledge
graph search and must extract ALL information into the structured JSON schema.

Rules:
- Extract EVERY table, column, join, concept, example query mentioned in the text
- Preserve entity IDs, confidence scores, and reasoning exactly as stated
- If a field is not mentioned, use appropriate defaults (empty list, 0.0, "")
- Do NOT invent information not present in the input text
- Do NOT omit information that IS present in the input text
"""


def create_formatter_agent() -> Agent:
    """Create Agent 2 (Formatter) — no tools, has output_schema.

    Always uses gemini-2.5-flash regardless of search agent model.
    """
    return Agent(
        name="context_search_formatter",
        model="gemini-2.5-flash",
        instruction=FORMATTER_INSTRUCTION,
        output_schema=ContextSearchResultSchema,
        generate_content_config=genai_types.GenerateContentConfig(
            temperature=0.0,
        ),
    )
