import client from './client.ts';
import type { FeedbackStats } from './types.ts';

export async function getFeedbackStats(days = 30): Promise<FeedbackStats> {
  const { data } = await client.get('/feedback/stats', { params: { days } });
  return data;
}
