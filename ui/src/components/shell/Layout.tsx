import { Outlet } from 'react-router-dom';
import { AlertTriangle } from 'lucide-react';
import WorkspaceRail from './WorkspaceRail.tsx';
import CommandPalette from './CommandPalette.tsx';
import EntityDetailPanel from '../shared/EntityDetailPanel.tsx';

export default function Layout() {
  return (
    <div className="flex h-screen overflow-hidden">
      <WorkspaceRail />
      <main className="flex-1 overflow-y-auto">
        <div className="flex items-center justify-center gap-2 px-4 py-1.5 bg-amber-500/15 border-b border-amber-500/30 text-amber-400 text-xs font-medium">
          <AlertTriangle size={14} />
          Demo tool, not for production use
        </div>
        <Outlet />
      </main>
      <EntityDetailPanel />
      <CommandPalette />
    </div>
  );
}
