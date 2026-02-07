import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { RoleProvider } from '../context/RoleContext.tsx';
import { EntityDetailProvider } from '../context/EntityDetailContext.tsx';
import CommandPalette from '../components/shell/CommandPalette.tsx';

function renderPalette() {
  return render(
    <BrowserRouter>
      <RoleProvider>
        <EntityDetailProvider>
          <CommandPalette />
        </EntityDetailProvider>
      </RoleProvider>
    </BrowserRouter>
  );
}

describe('CommandPalette', () => {
  it('opens on Cmd+K', () => {
    renderPalette();
    // Initially not visible
    expect(screen.queryByPlaceholderText(/search entities/i)).toBeNull();

    // Trigger Cmd+K
    fireEvent.keyDown(window, { key: 'k', metaKey: true });

    // Now visible
    expect(screen.getByPlaceholderText(/search entities/i)).toBeInTheDocument();
  });

  it('toggles closed on second Cmd+K', () => {
    renderPalette();
    // Open
    fireEvent.keyDown(window, { key: 'k', metaKey: true });
    expect(screen.getByPlaceholderText(/search entities/i)).toBeInTheDocument();

    // Toggle closed
    fireEvent.keyDown(window, { key: 'k', metaKey: true });
    expect(screen.queryByPlaceholderText(/search entities/i)).toBeNull();
  });
});
