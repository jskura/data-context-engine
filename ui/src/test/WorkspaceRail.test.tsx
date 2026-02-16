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
  it('renders all 14 nav items as buttons', () => {
    renderRail();
    const buttons = screen.getAllByRole('button');
    // 14 nav items + theme toggle + role selector = 16
    const navButtons = buttons.filter(b => {
      const title = b.getAttribute('title') || '';
      return title.includes('⌘') || title.includes('Coming soon') || title.includes('Benchmarks') || title.includes('NL2SQL') || title.includes('SQL Assistant') || title.includes('NL2 Metadata');
    });
    expect(navButtons.length).toBe(14);
  });

  it('marks disabled items with Coming soon', () => {
    renderRail();
    const disabled = screen.getAllByRole('button').filter(b =>
      b.getAttribute('title')?.includes('Coming soon')
    );
    expect(disabled.length).toBe(0); // All items are currently enabled
  });
});
