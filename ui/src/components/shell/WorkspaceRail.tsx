import { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  LayoutDashboard, Search, Network, GitBranch, BookOpen,
  Route, Shield, Layers, HeartPulse, Brain,
  MessageSquare, Code, Database,
  Sun, Moon,
  BarChart3,
  Wand2,
  Plug,
  BotMessageSquare,
  Settings,
} from 'lucide-react';
import { NAV_ITEMS } from '../../lib/constants.ts';
import RoleSelector from './RoleSelector.tsx';

const ICON_MAP: Record<string, React.ComponentType<{ size?: number }>> = {
  LayoutDashboard, Search, Network, GitBranch, BookOpen,
  Route, Shield, Layers, HeartPulse, Brain,
  MessageSquare, Code, Database,
  BarChart3,
  Wand2,
  Plug,
  BotMessageSquare,
  Settings,
};

export default function WorkspaceRail() {
  const navigate = useNavigate();
  const location = useLocation();
  const [expanded, setExpanded] = useState(false);
  const [darkMode, setDarkMode] = useState(() => {
    const stored = localStorage.getItem('theme');
    return stored ? stored === 'dark' : true;
  });
  const hoverTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
    localStorage.setItem('theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  // Keyboard shortcuts: Cmd/Ctrl + 1-0
  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      if (!(e.metaKey || e.ctrlKey)) return;
      const allItems = NAV_ITEMS.flatMap(g => g.items);
      const item = allItems.find(i => i.shortcut === e.key);
      if (item?.enabled) {
        e.preventDefault();
        navigate(item.path);
      }
    }
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [navigate]);

  const handleMouseEnter = () => {
    hoverTimer.current = setTimeout(() => setExpanded(true), 200);
  };

  const handleMouseLeave = () => {
    if (hoverTimer.current) clearTimeout(hoverTimer.current);
    setExpanded(false);
  };

  return (
    <nav
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      className={`flex flex-col h-screen border-r border-[var(--border)] bg-[var(--bg-surface)] transition-all duration-200 ${
        expanded ? 'w-60' : 'w-12'
      }`}
    >
      {/* Logo */}
      <div className={`flex items-center border-b border-[var(--border)] transition-all duration-200 ${
        expanded ? 'px-3 py-3 gap-3' : 'px-1.5 py-2 justify-center'
      }`}>
        <img
          src={darkMode ? '/logo-dark.png' : '/logo-light.png'}
          alt="Logo"
          className={`transition-all duration-200 ${expanded ? 'h-8 w-8' : 'h-7 w-7'}`}
        />
        {expanded && (
          <span className="text-sm font-semibold text-[var(--text-primary)] truncate">
            Supergraph
          </span>
        )}
      </div>

      <div className="flex-1 py-2 overflow-y-auto overflow-x-hidden">
        {NAV_ITEMS.map((group, gi) => (
          <div key={group.group}>
            {gi > 0 && <div className="mx-2 my-1 border-t border-[var(--border)]" />}
            <div
              className={`transition-opacity duration-200 ${
                expanded ? 'opacity-100' : 'opacity-0'
              }`}
            >
              <div className="px-3 py-1 text-[10px] uppercase tracking-wider text-[var(--text-muted)] whitespace-nowrap">
                {group.group}
              </div>
            </div>
            {group.items.map(item => {
              const Icon = ICON_MAP[item.icon];
              const active = item.path === '/'
                ? location.pathname === '/'
                : location.pathname.startsWith(item.path);
              return (
                <button
                  key={item.path}
                  onClick={() => item.enabled && navigate(item.path)}
                  disabled={!item.enabled}
                  title={item.enabled ? `${item.label} (⌘${item.shortcut})` : `${item.label} — Coming soon`}
                  className={`relative flex items-center gap-3 w-full px-3 h-9 text-sm transition-colors ${
                    active
                      ? 'bg-blue-500/10 text-blue-500'
                      : item.enabled
                        ? 'text-[var(--text-secondary)] hover:bg-[var(--bg-card)] hover:text-[var(--text-primary)]'
                        : 'text-[var(--text-muted)] cursor-not-allowed opacity-50'
                  }`}
                >
                  {active && (
                    <div className="absolute left-0 top-1 bottom-1 w-0.5 rounded-r bg-blue-500" />
                  )}
                  {Icon && <Icon size={18} />}
                  {expanded && <span className="truncate">{item.label}</span>}
                </button>
              );
            })}
          </div>
        ))}
      </div>

      <div className="border-t border-[var(--border)] py-2 px-1 space-y-1">
        <button
          onClick={() => setDarkMode(!darkMode)}
          className="flex items-center gap-2 w-full px-3 py-2 rounded-lg hover:bg-[var(--bg-card)] transition-colors text-[var(--text-secondary)]"
          title={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
        >
          {darkMode ? <Sun size={18} /> : <Moon size={18} />}
          {expanded && <span className="text-sm">{darkMode ? 'Light Mode' : 'Dark Mode'}</span>}
        </button>
        <RoleSelector expanded={expanded} />
      </div>
    </nav>
  );
}
