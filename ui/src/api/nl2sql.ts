import client, { createApiClient } from './client.ts';
import type {
  ParseResponse,
  GenerateResponse,
  ContextSearchResultData,
} from './types.ts';

// LLM-backed endpoints (generate, context search) can take 30-90s — use a
// dedicated client with a longer timeout so the browser doesn't abort.
const slowClient = createApiClient(120000);

export async function parsQuestion(
  question: string,
  role?: string,
): Promise<ParseResponse> {
  const { data } = await client.post('/nl2sql/parse', {
    question,
    user_role: role,
  });
  return data;
}

/**
 * Call the Context Search (Super Search) agent to find relevant tables,
 * joins, columns, and concepts for the given question.
 */
export async function contextSearch(
  question: string,
  role?: string,
  maxTables?: number,
): Promise<ContextSearchResultData> {
  const { data } = await slowClient.post('/deep/context-search', {
    question,
    user_role: role,
    max_tables: maxTables ?? 10,
    timeout: 60,
  });
  // The endpoint returns { success, result, processing_time_ms, error }
  if (!data.success) {
    throw new Error(data.error || 'Context Search failed');
  }
  return data.result as ContextSearchResultData;
}

export async function generateSql(
  requestId: string,
  question: string,
  contextResult: ContextSearchResultData,
): Promise<GenerateResponse> {
  // Build prompt_context from the Context Search result for the generate endpoint
  const { data } = await slowClient.post('/nl2sql/generate', {
    request_id: requestId,
    question,
    context_package: { prompt_context: buildPromptContext(question, contextResult) },
  });
  return data;
}

/**
 * Build a text prompt context from Context Search results for Gemini.
 */
function buildPromptContext(question: string, result: ContextSearchResultData): string {
  const sections: string[] = [];

  sections.push(`## Question\n${question}`);

  if (result.reasoning) {
    sections.push(`## Search Reasoning\n${result.reasoning}`);
  }

  if (result.concepts?.length) {
    const lines = result.concepts.map(c => {
      let line = `- **${c.concept}** → ${c.resolved_name || c.concept}`;
      if (c.definition) line += `: ${c.definition}`;
      return line;
    });
    sections.push('## Business Concepts\n' + lines.join('\n'));
  }

  if (result.tables?.length) {
    const tableBlocks = result.tables.map(t => {
      const fqn = t.dataset ? `${t.dataset}.${t.name}` : t.name;
      let block = `### \`${fqn}\``;
      if (t.description) block += `\n${t.description}`;
      if (t.relevance_reasoning) block += `\n_Relevance: ${t.relevance_reasoning}_`;
      if (t.columns?.length) {
        const colLines = t.columns.map(c => {
          let s = `  - \`${c.name}\` (${c.data_type || 'STRING'})`;
          if (c.description) s += ` — ${c.description}`;
          if (c.is_key) s += ' [KEY]';
          return s;
        });
        block += '\n' + colLines.join('\n');
      }
      return block;
    });
    sections.push('## Tables\n' + tableBlocks.join('\n\n'));
  }

  if (result.joins?.length) {
    const lines = result.joins.map(j =>
      `- \`${j.from_table}\` ↔ \`${j.to_table}\`: \`${j.join_condition}\``
    );
    sections.push('## Join Paths\n' + lines.join('\n'));
  }

  if (result.sql_guidance && Object.keys(result.sql_guidance).length) {
    const lines = Object.entries(result.sql_guidance).map(([k, v]) => `- ${k}: ${v}`);
    sections.push('## SQL Guidance\n' + lines.join('\n'));
  }

  if (result.example_queries?.length) {
    const eqLines = result.example_queries.slice(0, 3).map(eq =>
      `**Q:** ${eq.natural_language}\n\`\`\`sql\n${eq.sql}\n\`\`\``
    );
    sections.push('## Example Queries\n' + eqLines.join('\n\n'));
  }

  return sections.join('\n\n');
}
