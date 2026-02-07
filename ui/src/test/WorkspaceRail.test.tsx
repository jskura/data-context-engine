import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { RoleProvider } from '../context/RoleContext.tsx';
import WorkspaceRail from '../components/shell/WorkspaceRail.tsx';

function renderRail() {
  return render(
    <BrowserRouter>
      <RoleProvider>
        <WorkspaceRail />
      </RoleProvider>
    </BrowserRouter>
  );
}

describe('WorkspaceRail', () => {
  it('renders all 10 nav items as buttons', () => {
    renderRail();
    const buttons = screen.getAllByRole('button');
    // 10 nav items + theme toggle + role selector = 12
    const navButtons = buttons.filter(b => {
      const title = b.getAttribute('title') || '';
      return title.includes('⌘') || title.includes('Coming soon');
    });
    expect(navButtons.length).toBe(10);
  });

  it('marks disabled items with Coming soon', () => {
    renderRail();
    const disabled = screen.getAllByRole('button').filter(b =>
      b.getAttribute('title')?.includes('Coming soon')
    );
    expect(disabled.length).toBe(8); // 10 total - 2 enabled (Overview, Explore)
  });
});
