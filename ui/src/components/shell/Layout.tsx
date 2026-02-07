import { Outlet } from 'react-router-dom';
import WorkspaceRail from './WorkspaceRail.tsx';
import CommandPalette from './CommandPalette.tsx';
import EntityDetailPanel from '../shared/EntityDetailPanel.tsx';

export default function Layout() {
  return (
    <div className="flex h-screen overflow-hidden">
      <WorkspaceRail />
      <main className="flex-1 overflow-y-auto">
        <Outlet />
      </main>
      <EntityDetailPanel />
      <CommandPalette />
    </div>
  );
}
