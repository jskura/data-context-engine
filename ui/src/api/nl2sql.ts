import client, { createApiClient } from './client.ts';
import type {
  ParseResponse,
  TraverseResponse,
  NL2SQLContextResponse,
  GenerateResponse,
  ValidateResponse,
  Clarification,
} from './types.ts';

// LLM-backed endpoints (generate, validate) can take 30-60s — use a dedicated
// client with a longer timeout so the browser doesn't abort before Gemini responds.
const slowClient = createApiClient(90000);

export async function parsQuestion(
  question: string,
  role?: string,
  clarifications?: Clarification[],
): Promise<ParseResponse> {
  const { data } = await client.post('/nl2sql/parse', {
    question,
    user_role: role,
    clarifications: clarifications?.length ? clarifications : undefined,
  });
  return data;
}

/** Submit a clarification response via the dedicated /parse/clarify endpoint. */
export async function submitClarification(
  originalQuestion: string,
  concept: string,
  selectedValue: string,
  role?: string,
  sessionId?: string,
  userId?: string,
  previousClarifications?: Clarification[],
): Promise<ParseResponse> {
  const { data } = await client.post('/nl2sql/parse/clarify', {
    original_question: originalQuestion,
    concept,
    selected_value: selectedValue,
    session_id: sessionId,
    user_id: userId,
    user_role: role,
    previous_clarifications: previousClarifications,
  });
  return data;
}

export async function traverseGraph(
  requestId: string,
  question: string,
  concepts: ParseResponse['concepts'],
  role?: string,
  confidenceScores?: Record<string, unknown>,
): Promise<TraverseResponse> {
  const { data } = await client.post('/nl2sql/traverse', {
    request_id: requestId,
    question,
    concepts,
    user_role: role,
    confidence_scores: confidenceScores,
  });
  return data;
}

export async function assembleContext(
  requestId: string,
  traversal: TraverseResponse,
  role?: string,
): Promise<NL2SQLContextResponse> {
  const { data } = await client.post('/nl2sql/context', {
    request_id: requestId,
    tables: traversal.tables_found.map(t => ({
      id: t.id,
      name: t.name,
      relevance_score: t.relevance_score,
      columns: t.columns,
    })),
    join_paths: traversal.join_paths.map(j => ({
      tables: j.tables,
      condition: j.condition,
      type: j.type,
      confidence: j.confidence,
    })),
  });
  return data;
}

export async function generateSql(
  requestId: string,
  question: string,
  context: NL2SQLContextResponse,
  role?: string,
): Promise<GenerateResponse> {
  const { data } = await slowClient.post('/nl2sql/generate', {
    request_id: requestId,
    question,
    context_package: context.context_package,
  });
  return data;
}

export async function validateSql(
  requestId: string,
  sql: string,
): Promise<ValidateResponse> {
  const { data } = await slowClient.post('/nl2sql/validate', {
    request_id: requestId,
    sql,
  });
  return data;
}
