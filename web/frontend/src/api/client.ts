// src/api/client.ts
export type UserRole = 'ttc_trainee' | 'mentor' | 'trainer';
export type Language = 'EN' | 'SW';

export interface SessionUser {
  id: string;
  name: string;
  role: UserRole;
  institution: string;
  language: Language;
}

export interface TrainingScenarioSummary {
  id: string;
  title: string;
  description: string;
  dueDate: string;
  daysLeft?: number;
  status: 'in_progress' | 'completed' | 'not_started';
  currentQuestion?: number;
  totalQuestions: number;
  mentorFeedback?: string;
}

export interface SimulatorQuestion {
  id: string;
  index: number;
  total: number;
  objective: string;
  prompt: string;
  regulationRef: string;
  userAnswer?: string;
  feedback?: {
    verdict: 'correct' | 'partly_correct' | 'needs_revision';
    body: string;
    citation: string;
  };
}

export interface BlockerEntry {
  id: string;
  traineeName: string;
  role: UserRole;
  categories: string[];
  timestamp: string;
  description: string;
}

const API_BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1';

export async function createSession(name: string, role: UserRole): Promise<SessionUser> {
  const res = await fetch(`${API_BASE}/session`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, role }),
  });
  if (!res.ok) throw new Error('Failed to create session');
  const data = await res.json();
  return { ...data, institution: data.institution ?? '', language: 'EN' };
}

export async function fetchDashboard(userId: string): Promise<{
  scenarios: TrainingScenarioSummary[];
  practicumEntryCount: number;
  blockerCount: number;
}> {
  const res = await fetch(`${API_BASE}/dashboard?user=${encodeURIComponent(userId)}`);
  if (!res.ok) throw new Error('Failed to load dashboard');
  return res.json();
}

export async function fetchScenario(scenarioId: string): Promise<{
  assignmentId: string;
  title: string;
  description: string;
  status: string;
  questions: SimulatorQuestion[];
}> {
  const res = await fetch(`${API_BASE}/scenarios/${scenarioId}`);
  if (!res.ok) throw new Error('Failed to load scenario');
  return res.json();
}

export async function submitScenarioAnswer(scenarioId: string, questionId: string, answer: string) {
  const res = await fetch(`${API_BASE}/scenarios/${scenarioId}/questions/${questionId}/answer`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ answer }),
  });
  if (!res.ok) throw new Error('Failed to submit answer');
  return res.json();
}

export async function fetchBlockers(search = ''): Promise<BlockerEntry[]> {
  const res = await fetch(`${API_BASE}/blockers?q=${encodeURIComponent(search)}`);
  if (!res.ok) throw new Error('Failed to load blockers');
  return res.json();
}
