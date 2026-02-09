import client from './client.ts';
import type {
  ParseResponse,
  TraverseResponse,
  NL2SQLContextResponse,
  GenerateResponse,
  ValidateResponse,
} from './types.ts';

export async function parsQuestion(question: string, role?: string): Promise<ParseResponse> {
  const { data } = await client.post('/nl2sql/parse', { question, user_role: role });
  return data;
}

export async function traverseGraph(
  question: string,
  concepts: ParseResponse['concepts'],
  role?: string,
): Promise<TraverseResponse> {
  const { data } = await client.post('/nl2sql/traverse', { question, concepts, user_role: role });
  return data;
}

export async function assembleContext(
  question: string,
  traversal: TraverseResponse,
  role?: string,
): Promise<NL2SQLContextResponse> {
  const { data } = await client.post('/nl2sql/context', { question, traversal, user_role: role });
  return data;
}

export async function generateSql(
  question: string,
  context: NL2SQLContextResponse,
  role?: string,
): Promise<GenerateResponse> {
  const { data } = await client.post('/nl2sql/generate', { question, context, user_role: role });
  return data;
}

export async function validateSql(
  sql: string,
  tables_used: string[],
): Promise<ValidateResponse> {
  const { data } = await client.post('/nl2sql/validate', { sql, tables_used });
  return data;
}
