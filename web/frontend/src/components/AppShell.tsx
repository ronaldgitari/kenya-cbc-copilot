// src/components/AppShell.tsx
import React, { useState } from 'react';
import {
  Home,
  Compass,
  BookOpen,
  Scale,
  Award,
  PlusCircle,
  Inbox,
  BarChart2,
  FileUp,
  HelpCircle,
  Settings,
  ChevronsLeft,
  ChevronsRight,
  Search,
  Bell,
} from 'lucide-react';
import { BaptistaLeaf } from './BaptistaLeaf';
import type { Language, SessionUser, UserRole } from '../api/client';

export type NavRoute =
  | 'home'
  | 'simulator'
  | 'logbook'
  | 'timec'
  | 'cue'
  | 'create_scenario'
  | 'unassigned'
  | 'blockers'
  | 'intake';

interface AppShellProps {
  activeRoute: NavRoute;
  onNavigate: (route: NavRoute) => void;
  user: SessionUser;
  onUpdateUser: (patch: Partial<SessionUser>) => void;
  children: React.ReactNode;
}

const ROLE_DISPLAY: Record<UserRole, string> = {
  ttc_trainee: 'TTC Trainee',
  mentor: 'Mentor / Lecturer',
  trainer: 'Trainer / Admin',
};

export function AppShell({ activeRoute, onNavigate, user, onUpdateUser, children }: AppShellProps) {
  const [collapsed, setCollapsed] = useState(false);

  const learnItems: { id: NavRoute; label: string; icon: React.ReactNode }[] = [
    { id: 'home', label: 'Home', icon: <Home className="w-4 h-4" /> },
    { id: 'simulator', label: 'Training Simulator', icon: <Compass className="w-4 h-4" /> },
    { id: 'logbook', label: 'Practicum Logbook', icon: <BookOpen className="w-4 h-4" /> },
    { id: 'timec', label: 'Ask TIMEC Rules', icon: <Scale className="w-4 h-4" /> },
    { id: 'cue', label: 'Ask CUE Guidelines', icon: <Award className="w-4 h-4" /> },
  ];

  const manageItems: { id: NavRoute; label: string; icon: React.ReactNode }[] = [
    { id: 'create_scenario', label: 'Create Training Scenario', icon: <PlusCircle className="w-4 h-4" /> },
    { id: 'unassigned', label: 'Unassigned Submissions', icon: <Inbox className="w-4 h-4" /> },
    { id: 'blockers', label: 'Blockers & Insights', icon: <BarChart2 className="w-4 h-4" /> },
    { id: 'intake', label: 'Document Intake', icon: <FileUp className="w-4 h-4" /> },
  ];

  const initials = user.name
    .split(' ')
    .map((n) => n[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="min-h-screen flex bg-[#F8F7F4] text-[#1C1B18]">
      {/* Left Sidebar */}
      <aside
        className={`${
          collapsed ? 'w-20' : 'w-64'
        } shrink-0 bg-[#F3F1EC] border-r border-[#E5E2DC] flex flex-col justify-between transition-all duration-200`}
      >
        <div className="p-4">
          {/* Brand Row */}
          <div className="flex items-center justify-between px-1.5 mb-4">
            <button
              onClick={() => onNavigate('home')}
              className="flex items-center gap-2.5 text-left focus:outline-none"
            >
              <BaptistaLeaf size={26} color="#D95338" />
              {!collapsed && (
                <span className="text-xl font-bold tracking-tight text-[#1C1B18]">Baptista</span>
              )}
            </button>
            <button
              onClick={() => setCollapsed(!collapsed)}
              className="p-1.5 rounded-lg text-[#6E6A61] hover:bg-[#EAE6DD] hover:text-[#1C1B18]"
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              {collapsed ? <ChevronsRight className="w-4 h-4" /> : <ChevronsLeft className="w-4 h-4" />}
            </button>
          </div>

          {/* Persistent Session & Language Card */}
          {!collapsed && (
            <div className="bg-white border border-[#E5E2DC] rounded-xl p-3 mb-5 shadow-[0_1px_2px_rgba(28,27,24,0.04)]">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="w-8 h-8 rounded-full bg-[#EFECE6] text-[#3D3A34] font-semibold text-xs flex items-center justify-center shrink-0">
                    {initials}
                  </div>
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-[#1C1B18] truncate">{user.name}</p>
                    <p className="text-[11px] text-[#6E6A61] truncate">{user.institution}</p>
                  </div>
                </div>

                {/* EN | SW Switcher */}
                <div className="inline-flex rounded-md border border-[#E5E2DC] bg-[#F8F7F4] p-0.5 text-[11px] font-semibold shrink-0">
                  {(['EN', 'SW'] as Language[]).map((lang) => (
                    <button
                      key={lang}
                      onClick={() => onUpdateUser({ language: lang })}
                      className={`px-1.5 py-0.5 rounded transition-colors ${
                        user.language === lang
                          ? 'bg-[#FBEAE6] text-[#B83D24]'
                          : 'text-[#6E6A61] hover:text-[#1C1B18]'
                      }`}
                    >
                      {lang}
                    </button>
                  ))}
                </div>
              </div>

              {/* Role Switcher */}
              <div className="mt-2.5 pt-2 border-t border-[#F0EDE6] flex items-center justify-between">
                <span className="text-[11px] text-[#6E6A61]">Active role</span>
                <select
                  value={user.role}
                  onChange={(e) => onUpdateUser({ role: e.target.value as UserRole })}
                  className="text-xs font-semibold text-[#1C1B18] bg-transparent focus:outline-none cursor-pointer"
                >
                  {Object.entries(ROLE_DISPLAY).map(([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          {/* Grouped Navigation */}
          <nav className="space-y-5">
            <div>
              {!collapsed && (
                <p className="px-2.5 mb-1.5 text-[11px] font-bold uppercase tracking-[0.06em] text-[#6E6A61]">
                  Learn &amp; Practice
                </p>
              )}
              <ul className="space-y-1">
                {learnItems.map((item) => {
                  const active = activeRoute === item.id;
                  return (
                    <li key={item.id}>
                      <button
                        onClick={() => onNavigate(item.id)}
                        className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sm transition-colors ${
                          active
                            ? 'bg-[#FBEAE6] text-[#B83D24] border border-[#F3C6BC] font-semibold'
                            : 'text-[#3D3A34] border border-transparent font-medium hover:bg-[#EAE6DD] hover:text-[#1C1B18]'
                        }`}
                      >
                        <span className={active ? 'text-[#D95338]' : 'text-[#6E6A61]'}>{item.icon}</span>
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>

            <div>
              {!collapsed && (
                <p className="px-2.5 mb-1.5 text-[11px] font-bold uppercase tracking-[0.06em] text-[#6E6A61]">
                  Facilitate &amp; Manage
                </p>
              )}
              <ul className="space-y-1">
                {manageItems.map((item) => {
                  const active = activeRoute === item.id;
                  return (
                    <li key={item.id}>
                      <button
                        onClick={() => onNavigate(item.id)}
                        className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sm transition-colors ${
                          active
                            ? 'bg-[#FBEAE6] text-[#B83D24] border border-[#F3C6BC] font-semibold'
                            : 'text-[#3D3A34] border border-transparent font-medium hover:bg-[#EAE6DD] hover:text-[#1C1B18]'
                        }`}
                      >
                        <span className={active ? 'text-[#D95338]' : 'text-[#6E6A61]'}>{item.icon}</span>
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          </nav>
        </div>

        {/* Footer Utility Links */}
        {!collapsed && (
          <div className="p-4 border-t border-[#E5E2DC] space-y-1 text-xs text-[#57534A]">
            <button className="w-full flex items-center gap-2 px-2 py-1.5 rounded-lg hover:bg-[#EAE6DD]">
              <HelpCircle className="w-3.5 h-3.5 text-[#6E6A61]" />
              <span>Help &amp; Documentation</span>
            </button>
            <button className="w-full flex items-center gap-2 px-2 py-1.5 rounded-lg hover:bg-[#EAE6DD]">
              <Settings className="w-3.5 h-3.5 text-[#6E6A61]" />
              <span>Workspace Settings</span>
            </button>
            <div className="pt-2 px-2 flex items-center justify-between text-[11px] text-[#6E6A61] tabular-nums">
              <span>Grounded Corpus</span>
              <span>v1.2.0</span>
            </div>
          </div>
        )}
      </aside>

      {/* Right Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Utility Header */}
        <header className="h-14 border-b border-[#E5E2DC] bg-[#F8F7F4]/90 backdrop-blur-xs px-8 flex items-center justify-between sticky top-0 z-10">
          <div className="text-xs text-[#6E6A61] flex items-center gap-1.5">
            <span>Dashboard</span>
            <span>/</span>
            <span className="font-semibold text-[#1C1B18] capitalize">
              {activeRoute.replace('_', ' ')}
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-[#6E6A61] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search training, logbooks, rules..."
                className="w-64 pl-8 pr-3 py-1.5 text-xs bg-white border border-[#E5E2DC] rounded-lg placeholder:text-[#8A857C] focus:outline-none focus:border-[#D95338]"
              />
            </div>
            <button className="p-2 rounded-lg bg-white border border-[#E5E2DC] text-[#57534A] hover:text-[#1C1B18]">
              <Bell className="w-3.5 h-3.5" />
            </button>
          </div>
        </header>

        {/* Main Workspace Canvas */}
        <main className="flex-1 max-w-[1120px] w-full mx-auto px-8 py-8">{children}</main>
      </div>
    </div>
  );
}
