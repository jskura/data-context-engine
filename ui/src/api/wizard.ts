import client from './client.ts';
import { createApiClient } from './client.ts';
import type {
  BatchGenerationRequest,
  GenerationRequest,
  WizardJob,
  DraftVersion,
  DraftSummary,
  DraftStatus,
  EditRequest,
  RegenerateRequest,
  RejectRequest,
  PublishRequest,
  PublishResult,
  WizardStats,
  DatasetCoverage,
  WizardActivity,
  ContextBreakdown,
  DraftStatusMap,
} from './types.ts';

// Publish can take a while (BQ + Dataplex writes + embedding regeneration)
const publishClient = createApiClient(120_000);

export async function startGeneration(req: GenerationRequest): Promise<WizardJob> {
  const { data } = await client.post<WizardJob>('/wizard/generate', req);
  return data;
}

export async function startBatchGeneration(req: BatchGenerationRequest): Promise<WizardJob> {
  const { data } = await client.post<WizardJob>('/wizard/generate/batch', req);
  return data;
}

export async function getJobStatus(jobId: string): Promise<WizardJob> {
  const { data } = await client.get<WizardJob>(`/wizard/jobs/${encodeURIComponent(jobId)}`);
  return data;
}

export async function listJobs(limit = 20): Promise<WizardJob[]> {
  const { data } = await client.get<WizardJob[]>('/wizard/jobs', { params: { limit } });
  return data;
}

export async function listDrafts(params: {
  status?: DraftStatus;
  entity_type?: string;
  limit?: number;
  offset?: number;
}): Promise<DraftSummary[]> {
  const { data } = await client.get<DraftSummary[]>('/wizard/drafts', { params });
  return data;
}

export async function getDraft(entityId: string): Promise<DraftVersion> {
  const { data } = await client.get<DraftVersion>(`/wizard/drafts/${encodeURIComponent(entityId)}`);
  return data;
}

export async function getDraftHistory(entityId: string): Promise<DraftVersion[]> {
  const { data } = await client.get<DraftVersion[]>(`/wizard/drafts/${encodeURIComponent(entityId)}/history`);
  return data;
}

export async function acceptDraft(versionId: string): Promise<DraftVersion> {
  const { data } = await client.post<DraftVersion>(`/wizard/drafts/${encodeURIComponent(versionId)}/accept`);
  return data;
}

export async function editDraft(versionId: string, req: EditRequest): Promise<DraftVersion> {
  const { data } = await client.post<DraftVersion>(`/wizard/drafts/${encodeURIComponent(versionId)}/edit`, req);
  return data;
}

export async function regenerateDraft(entityId: string, req: RegenerateRequest): Promise<WizardJob> {
  const { data } = await client.post<WizardJob>(`/wizard/drafts/${encodeURIComponent(entityId)}/regenerate`, req);
  return data;
}

export async function rejectDraft(versionId: string, req?: RejectRequest): Promise<DraftVersion> {
  const { data } = await client.post<DraftVersion>(`/wizard/drafts/${encodeURIComponent(versionId)}/reject`, req ?? {});
  return data;
}

export async function publishDrafts(req: PublishRequest): Promise<PublishResult> {
  const { data } = await publishClient.post<PublishResult>('/wizard/publish', req);
  return data;
}

export async function getWizardStats(): Promise<WizardStats> {
  const { data } = await client.get<WizardStats>('/wizard/stats');
  return data;
}

export async function getDatasetCoverage(dataset: string): Promise<DatasetCoverage> {
  const { data } = await client.get<DatasetCoverage>(`/wizard/coverage/${encodeURIComponent(dataset)}`);
  return data;
}

export async function getWizardActivity(): Promise<WizardActivity> {
  const { data } = await client.get<WizardActivity>('/wizard/activity');
  return data;
}

export async function getContextBreakdown(entityId: string): Promise<ContextBreakdown> {
  const { data } = await client.get<ContextBreakdown>(
    `/wizard/activity/context/${encodeURIComponent(entityId)}`
  );
  return data;
}

export async function getDraftStatusMap(): Promise<DraftStatusMap> {
  const { data } = await client.get<DraftStatusMap>('/wizard/drafts/status-map');
  return data;
}
