import { useNavigate } from 'react-router-dom';
import { useWizardActivity } from '../../context/WizardActivityContext.tsx';

interface WizardActivityTickerProps {
  className?: string;
}

export default function WizardActivityTicker({ className }: WizardActivityTickerProps) {
  const { activity } = useWizardActivity();
  const navigate = useNavigate();

  if (!activity || activity.active_jobs.length === 0) return null;

  const totalJobs = activity.active_jobs.length;
  const batchJob = activity.active_jobs.find((j) => j.progress);
  const progressText = batchJob?.progress
    ? `${batchJob.progress.completed}/${batchJob.progress.total} tables`
    : `${totalJobs} job${totalJobs > 1 ? 's' : ''}`;

  return (
    <div
      className={`flex items-center gap-2 px-3 py-1.5 bg-teal-500/10
        border border-teal-500/20 rounded-md text-sm cursor-pointer
        hover:bg-teal-500/20 transition-colors ${className ?? ''}`}
      onClick={() => navigate('/wizard')}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => e.key === 'Enter' && navigate('/wizard')}
    >
      <span className="relative flex h-2 w-2">
        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-teal-400 opacity-75" />
        <span className="relative inline-flex rounded-full h-2 w-2 bg-teal-500" />
      </span>
      <span className="text-teal-300">
        Wizard: Generating {progressText}...
      </span>
    </div>
  );
}
