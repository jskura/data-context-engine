import client from './client.ts';

export interface SystemConfig {
  gcp_project_id: string | null;
  neo4j_uri: string;
  neo4j_database: string;
  neo4j_connected: boolean;
  entity_count: number;
  relationship_count: number;
  config_path: string;
  environment: string;
  plugins: string[];
}

export interface PipelineStep {
  id: string;
  name: string;
  group: string;
  description: string;
}

export interface PipelineJob {
  job_id: string;
  step: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  started_at: string | null;
  finished_at: string | null;
  duration_seconds: number | null;
  output: string[];
  error: string | null;
}

export async function getSystemConfig(): Promise<SystemConfig> {
  const { data } = await client.get('/admin/config');
  return data;
}

export async function getPipelineSteps(): Promise<PipelineStep[]> {
  const { data } = await client.get('/admin/pipeline/steps');
  return data;
}

export async function runPipelineStep(step: string, configPath = 'config/plugins.yaml'): Promise<PipelineJob> {
  const { data } = await client.post('/admin/pipeline/run', { step, config_path: configPath });
  return data;
}

export async function getJobs(): Promise<PipelineJob[]> {
  const { data } = await client.get('/admin/pipeline/jobs');
  return data;
}

export async function getJob(jobId: string): Promise<PipelineJob> {
  const { data } = await client.get(`/admin/pipeline/jobs/${jobId}`);
  return data;
}
