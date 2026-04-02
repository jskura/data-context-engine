import type { UserRole } from '../api/types.ts';

export const ROLES: { value: UserRole; label: string }[] = [
  { value: 'data', label: 'Data' },
  { value: 'engineering', label: 'Engineering' },
  { value: 'finance', label: 'Finance' },
  { value: 'marketing', label: 'Marketing' },
  { value: 'sales', label: 'Sales' },
  { value: 'executive', label: 'Executive' },
];

export interface NavItem {
  path: string;
  label: string;
  icon: string;
  shortcut: string;
  enabled: boolean;
}

export interface NavGroup {
  group: string;
  items: NavItem[];
}

export const NAV_ITEMS: NavGroup[] = [
  { group: 'Explore', items: [
    { path: '/',         label: 'Overview',   icon: 'LayoutDashboard', shortcut: '1', enabled: true },
    { path: '/explore',  label: 'Explore',    icon: 'Search',          shortcut: '2', enabled: true },
    { path: '/graph',    label: 'Graph',      icon: 'Network',         shortcut: '3', enabled: true },
    { path: '/lineage',  label: 'Lineage',    icon: 'GitBranch',       shortcut: '4', enabled: true },
    { path: '/glossary', label: 'Glossary',   icon: 'BookOpen',        shortcut: '5', enabled: true },
  ]},
  { group: 'Intelligence', items: [
    { path: '/paths',      label: 'Paths',           icon: 'Route',       shortcut: '6', enabled: true },
    { path: '/governance', label: 'Governance',      icon: 'Shield',       shortcut: '7', enabled: true },
    { path: '/patterns',   label: 'Patterns',        icon: 'Layers',      shortcut: '8', enabled: true },
    { path: '/health',     label: 'Health',          icon: 'HeartPulse',   shortcut: '9', enabled: true },
    { path: '/mcp',        label: 'MCP Playground',  icon: 'Plug',         shortcut: '',  enabled: true },
  ]},
  { group: 'Search', items: [
    { path: '/context',    label: 'Super Search', icon: 'Brain',     shortcut: '0', enabled: true },
    { path: '/benchmarks', label: 'Benchmarks', icon: 'BarChart3', shortcut: '',  enabled: true },
  ]},
  { group: 'Demo Clients', items: [
    { path: '/chat',               label: 'BQ Agent',      icon: 'BotMessageSquare', shortcut: '', enabled: true },
    { path: '/demo/nl2sql',        label: 'NL2SQL',        icon: 'MessageSquare',    shortcut: '', enabled: true },
    { path: '/demo/sql-assistant', label: 'SQL Assistant',  icon: 'Code',            shortcut: '', enabled: true },
    { path: '/demo/nl2metadata',   label: 'NL2 Metadata',  icon: 'Database',        shortcut: '', enabled: true },
    { path: '/wizard',             label: 'Wizard',         icon: 'Wand2',           shortcut: '', enabled: true },
  ]},
  { group: 'System', items: [
    { path: '/admin',  label: 'Admin',  icon: 'Settings', shortcut: '', enabled: true },
  ]},
];
