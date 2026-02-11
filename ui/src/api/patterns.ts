import client from './client.ts';
import type { PatternTemplate, PatternExecutionResponse, PatternSuggestions } from './types.ts';

export async function getPatternTemplates(): Promise<PatternTemplate[]> {
  const { data } = await client.get('/patterns/templates');
  return data.templates ?? data;
}

export async function getPatternSuggestions(): Promise<PatternSuggestions> {
  const { data } = await client.get('/patterns/suggestions');
  return data;
}

export async function executePattern(
  templateId: string,
  parameters: Record<string, unknown>,
  limit = 50
): Promise<PatternExecutionResponse> {
  const { data } = await client.post('/patterns/execute', {
    template_id: templateId,
    parameters,
    limit,
  });
  return data;
}
