import { useState, useEffect, useCallback } from 'react';
import { Upload } from 'lucide-react';
import WizardStatsComponent from '../components/wizard/WizardStats.tsx';
import WizardTableSelector from '../components/wizard/WizardTableSelector.tsx';
import DraftReviewPanel from '../components/wizard/DraftReviewPanel.tsx';
import ColumnDraftList from '../components/wizard/ColumnDraftList.tsx';
import GenerationConfig from '../components/wizard/GenerationConfig.tsx';
import PublishDialog from '../components/wizard/PublishDialog.tsx';
import {
  getWizardStats,
  listDrafts,
  getDraft,
  getDraftHistory,
  acceptDraft,
  editDraft,
  regenerateDraft,
  rejectDraft,
  startGeneration,
  getJobStatus,
  publishDrafts,
} from '../api/wizard.ts';
import type {
  WizardStats,
  DraftVersion,
  DraftSummary,
  DatasetCoverage,
  DraftStatus,
  GenerationStrategy,
  PublishTarget,
  PublishResult,
} from '../api/types.ts';

interface DatasetGroup {
  datasetId: string;
  tables: {
    entity_id: string;
    name: string;
    has_description: boolean;
    draft_status: DraftStatus | null;
  }[];
  coverage: DatasetCoverage | null;
}

export default function MetadataWizard() {
  // Stats
  const [stats, setStats] = useState<WizardStats | null>(null);
  const [statsLoading, setStatsLoading] = useState(true);

  // Table selector
  const [datasets, setDatasets] = useState<DatasetGroup[]>([]);
  const [datasetsLoading, setDatasetsLoading] = useState(true);
  const [selectedEntityId, setSelectedEntityId] = useState<string | null>(null);
  const [selectedTableName, setSelectedTableName] = useState<string | null>(null);

  // Draft review
  const [currentDraft, setCurrentDraft] = useState<DraftVersion | null>(null);
  const [versionHistory, setVersionHistory] = useState<DraftVersion[]>([]);
  const [columnDrafts, setColumnDrafts] = useState<DraftSummary[]>([]);
  const [draftLoading, setDraftLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);

  // Generation config modal
  const [genConfigOpen, setGenConfigOpen] = useState(false);
  const [genEntityId, setGenEntityId] = useState('');
  const [genEntityName, setGenEntityName] = useState('');
  const [generating, setGenerating] = useState(false);

  // Publish dialog
  const [publishOpen, setPublishOpen] = useState(false);

  // Load stats and dataset list on mount
  useEffect(() => {
    loadStats();
    loadDatasets();
  }, []);

  const loadStats = async () => {
    setStatsLoading(true);
    try {
      const data = await getWizardStats();
      setStats(data);
    } catch {
      // Stats load failed, continue without stats
    } finally {
      setStatsLoading(false);
    }
  };

  const loadDatasets = async () => {
    setDatasetsLoading(true);
    try {
      // Fetch all drafts to build dataset structure
      const drafts = await listDrafts({ limit: 500 });

      // Group by dataset (extract dataset from entity_id: "bigquery:proj.dataset.table")
      const datasetMap = new Map<string, DatasetGroup>();

      for (const draft of drafts) {
        // Parse entity_id to find dataset
        const parts = draft.entity_id.replace(/^bigquery:/, '').split('.');
        if (parts.length < 3) continue;
        if (draft.entity_type !== 'table' && draft.entity_type !== 'view' && draft.entity_type !== 'dbt_model') continue;

        const dsKey = `${parts[0]}.${parts[1]}`;
        if (!datasetMap.has(dsKey)) {
          datasetMap.set(dsKey, {
            datasetId: dsKey,
            tables: [],
            coverage: null,
          });
        }

        const group = datasetMap.get(dsKey)!;
        // Avoid duplicates
        if (!group.tables.find(t => t.entity_id === draft.entity_id)) {
          group.tables.push({
            entity_id: draft.entity_id,
            name: draft.entity_name,
            has_description: !!draft.current_description,
            draft_status: draft.status,
          });
        }
      }

      // If no drafts, create a placeholder group prompting user to generate
      const groups = Array.from(datasetMap.values());
      setDatasets(groups);
    } catch {
      // If API fails, set empty datasets
      setDatasets([]);
    } finally {
      setDatasetsLoading(false);
    }
  };

  // Load draft for selected table
  const loadDraftForEntity = useCallback(async (entityId: string) => {
    setDraftLoading(true);
    setCurrentDraft(null);
    setColumnDrafts([]);
    setVersionHistory([]);

    try {
      const [draft, history, allDrafts] = await Promise.allSettled([
        getDraft(entityId),
        getDraftHistory(entityId),
        listDrafts({ entity_type: 'column', limit: 200 }),
      ]);

      if (draft.status === 'fulfilled') {
        setCurrentDraft(draft.value);
      }

      if (history.status === 'fulfilled') {
        setVersionHistory(history.value);
      }

      if (allDrafts.status === 'fulfilled') {
        // Filter column drafts that belong to this table
        // Column entity_ids are like "bigquery:proj.ds.table.column"
        const cols = allDrafts.value.filter(d =>
          d.entity_id.startsWith(entityId + '.') && d.is_current
        );
        setColumnDrafts(cols);
      }
    } catch {
      // Failed to load drafts
    } finally {
      setDraftLoading(false);
    }
  }, []);

  // Select a table
  const handleSelectTable = (entityId: string, tableName: string) => {
    setSelectedEntityId(entityId);
    setSelectedTableName(tableName);
    loadDraftForEntity(entityId);
  };

  // Select a column draft to review
  const handleSelectColumn = (draft: DraftSummary) => {
    // Load full draft details
    getDraft(draft.entity_id)
      .then(fullDraft => {
        setCurrentDraft(fullDraft);
        return getDraftHistory(draft.entity_id);
      })
      .then(history => {
        setVersionHistory(history);
      })
      .catch(() => {
        // Use summary data if full draft load fails
        setCurrentDraft({
          ...draft,
          instructions: null,
          reviewed_at: null,
          reviewer_notes: null,
          context_snapshot: {},
        });
      });
  };

  // Select a version from history
  const handleSelectVersion = (version: DraftVersion) => {
    setCurrentDraft(version);
  };

  // Accept draft
  const handleAccept = async (versionId: string) => {
    setActionLoading(true);
    try {
      const updated = await acceptDraft(versionId);
      setCurrentDraft(updated);
      // Refresh column drafts and stats
      if (selectedEntityId) loadDraftForEntity(selectedEntityId);
      loadStats();
    } catch {
      // Accept failed
    } finally {
      setActionLoading(false);
    }
  };

  // Edit draft
  const handleEdit = async (versionId: string, description: string, notes?: string) => {
    setActionLoading(true);
    try {
      const updated = await editDraft(versionId, { description, notes });
      setCurrentDraft(updated);
      if (selectedEntityId) loadDraftForEntity(selectedEntityId);
      loadStats();
    } catch {
      // Edit failed
    } finally {
      setActionLoading(false);
    }
  };

  // Regenerate draft
  const handleRegenerate = async (entityId: string, instructions: string) => {
    setActionLoading(true);
    try {
      const job = await regenerateDraft(entityId, { instructions });
      // Poll for completion
      pollJob(job.job_id);
    } catch {
      setActionLoading(false);
    }
  };

  // Reject draft
  const handleReject = async (versionId: string, reason?: string) => {
    setActionLoading(true);
    try {
      const updated = await rejectDraft(versionId, reason ? { reason } : undefined);
      setCurrentDraft(updated);
      if (selectedEntityId) loadDraftForEntity(selectedEntityId);
      loadStats();
    } catch {
      // Reject failed
    } finally {
      setActionLoading(false);
    }
  };

  // Bulk accept all pending column drafts
  const handleBulkAccept = async () => {
    setActionLoading(true);
    try {
      const pending = columnDrafts.filter(c => c.status === 'pending');
      await Promise.allSettled(pending.map(c => acceptDraft(c.version_id)));
      if (selectedEntityId) loadDraftForEntity(selectedEntityId);
      loadStats();
    } catch {
      // Bulk accept failed
    } finally {
      setActionLoading(false);
    }
  };

  // Bulk reject all pending column drafts
  const handleBulkReject = async () => {
    setActionLoading(true);
    try {
      const pending = columnDrafts.filter(c => c.status === 'pending');
      await Promise.allSettled(pending.map(c => rejectDraft(c.version_id)));
      if (selectedEntityId) loadDraftForEntity(selectedEntityId);
      loadStats();
    } catch {
      // Bulk reject failed
    } finally {
      setActionLoading(false);
    }
  };

  // Open generation config
  const handleGenerateClick = (entityId: string, tableName: string) => {
    setGenEntityId(entityId);
    setGenEntityName(tableName);
    setGenConfigOpen(true);
  };

  // Start generation
  const handleGenerate = async (config: {
    strategy: GenerationStrategy;
    context_depth: number;
    model: string;
    instructions: string;
    include_documented: boolean;
  }) => {
    setGenerating(true);
    try {
      const job = await startGeneration({
        entity_id: genEntityId,
        strategy: config.strategy,
        context_depth: config.context_depth,
        model: config.model || undefined,
        instructions: config.instructions || undefined,
        include_documented: config.include_documented,
      });
      setGenConfigOpen(false);
      // Poll for job completion
      pollJob(job.job_id);
    } catch {
      // Generation start failed
    } finally {
      setGenerating(false);
    }
  };

  // Poll job status
  const pollJob = async (jobId: string) => {
    const poll = async () => {
      try {
        const job = await getJobStatus(jobId);
        if (job.status === 'completed') {
          // Refresh everything
          if (selectedEntityId) loadDraftForEntity(selectedEntityId);
          loadDatasets();
          loadStats();
          setActionLoading(false);
          return;
        }
        if (job.status === 'failed') {
          setActionLoading(false);
          return;
        }
        // Still running, poll again
        setTimeout(poll, 2000);
      } catch {
        setActionLoading(false);
      }
    };
    poll();
  };

  // Publish
  const handlePublish = async (targets: PublishTarget, dryRun: boolean): Promise<PublishResult> => {
    const accepted = columnDrafts
      .filter(c => c.status === 'accepted' || c.status === 'edited')
      .map(c => c.entity_id);

    // Also include table draft if accepted
    if (currentDraft && (currentDraft.status === 'accepted' || currentDraft.status === 'edited')) {
      accepted.unshift(currentDraft.entity_id);
    }

    const result = await publishDrafts({
      entity_ids: accepted,
      targets,
      dry_run: dryRun,
    });

    if (!dryRun && result.published.length > 0) {
      // Refresh after publish
      if (selectedEntityId) loadDraftForEntity(selectedEntityId);
      loadStats();
      loadDatasets();
    }

    return result;
  };

  // Count accepted drafts for publish button
  const acceptedDrafts = columnDrafts.filter(c => c.status === 'accepted' || c.status === 'edited');
  const totalAccepted = acceptedDrafts.length +
    (currentDraft && (currentDraft.status === 'accepted' || currentDraft.status === 'edited') ? 1 : 0);
  const acceptedEntityIds = [
    ...(currentDraft && (currentDraft.status === 'accepted' || currentDraft.status === 'edited')
      ? [currentDraft.entity_id] : []),
    ...acceptedDrafts.map(c => c.entity_id),
  ];

  return (
    <div className="flex flex-col h-full">
      {/* Top bar */}
      <div className="p-4 border-b border-[var(--border)]">
        <div className="flex items-center justify-between mb-3">
          <h1 className="text-2xl font-bold text-[var(--text-primary)]">Metadata Wizard</h1>
          {totalAccepted > 0 && (
            <button
              onClick={() => setPublishOpen(true)}
              className="flex items-center gap-2 px-4 py-2 text-sm rounded-lg bg-blue-600 text-white hover:bg-blue-700 transition-colors"
            >
              <Upload size={16} />
              Publish Accepted ({totalAccepted})
            </button>
          )}
        </div>
        <WizardStatsComponent stats={stats} loading={statsLoading} />
      </div>

      {/* Three-panel layout */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left panel: Table selector */}
        <div className="w-72 flex-shrink-0">
          <WizardTableSelector
            datasets={datasets}
            selectedEntityId={selectedEntityId}
            onSelectTable={handleSelectTable}
            onGenerateClick={handleGenerateClick}
            loading={datasetsLoading}
          />
        </div>

        {/* Right panel: Review + Columns */}
        <div className="flex-1 flex flex-col overflow-hidden p-4 gap-4">
          {/* Draft review panel */}
          <DraftReviewPanel
            draft={currentDraft}
            versionHistory={versionHistory}
            loading={draftLoading}
            onAccept={handleAccept}
            onEdit={handleEdit}
            onRegenerate={handleRegenerate}
            onReject={handleReject}
            onSelectVersion={handleSelectVersion}
            actionLoading={actionLoading}
          />

          {/* Column draft list */}
          {selectedEntityId && (
            <ColumnDraftList
              columns={columnDrafts}
              selectedVersionId={currentDraft?.version_id ?? null}
              onSelectColumn={handleSelectColumn}
              onBulkAccept={handleBulkAccept}
              onBulkReject={handleBulkReject}
              loading={draftLoading}
              actionLoading={actionLoading}
            />
          )}
        </div>
      </div>

      {/* Generation config modal */}
      <GenerationConfig
        entityId={genEntityId}
        entityName={genEntityName}
        open={genConfigOpen}
        onClose={() => setGenConfigOpen(false)}
        onGenerate={handleGenerate}
        generating={generating}
      />

      {/* Publish dialog */}
      <PublishDialog
        open={publishOpen}
        acceptedCount={totalAccepted}
        acceptedEntityIds={acceptedEntityIds}
        onClose={() => setPublishOpen(false)}
        onPublish={handlePublish}
      />
    </div>
  );
}
