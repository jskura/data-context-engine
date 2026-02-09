import client from './client.ts';
import type { ContextGenerationRequest, ContextGenerationResponse } from './types.ts';

export async function generateContext(
  request: ContextGenerationRequest,
): Promise<ContextGenerationResponse> {
  const { data } = await client.post('/deep/context/generate', request, { timeout: 30000 });
  return data;
}
