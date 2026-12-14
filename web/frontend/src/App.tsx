// src/App.tsx
import { useEffect, useState } from 'react';
import { AppShell } from './components/AppShell';
import type { NavRoute } from './components/AppShell';
import { HomePage } from './pages/HomePage';
import { TrainingSimulatorPage } from './pages/TrainingSimulatorPage';
import { BlockersInsightsPage } from './pages/BlockersInsightsPage';
import {
  createSession,
  fetchBlockers,
  fetchDashboard,
  fetchScenario,
  submitScenarioAnswer,
} from './api/client';
import type {
  BlockerEntry,
  SessionUser,
  SimulatorQuestion,
  TrainingScenarioSummary,
} from './api/client';

const DEMO_NAME = 'Ronald Kinyua';
const DEMO_ROLE = 'ttc_trainee' as const;

function App() {
  const [route, setRoute] = useState<NavRoute>('home');
  const [user, setUser] = useState<SessionUser | null>(null);
  const [scenarios, setScenarios] = useState<TrainingScenarioSummary[]>([]);
  const [blockers, setBlockers] = useState<BlockerEntry[]>([]);
  const [activeScenarioId, setActiveScenarioId] = useState<string | null>(null);
  const [activeScenarioTitle, setActiveScenarioTitle] = useState('');
  const [activeScenarioStatus, setActiveScenarioStatus] = useState('not_started');
  const [questions, setQuestions] = useState<SimulatorQuestion[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Bootstrap: create (or re-use) a session, then load the dashboard.
  useEffect(() => {
    (async () => {
      try {
        const sessionUser = await createSession(DEMO_NAME, DEMO_ROLE);
        setUser(sessionUser);
        const dash = await fetchDashboard(sessionUser.id);
        setScenarios(dash.scenarios);
        const inProgress = dash.scenarios.find((s) => s.status === 'in_progress');
        if (inProgress) setActiveScenarioId(inProgress.id);
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : 'Failed to reach the API.');
      }
    })();
  }, []);

  // Load the active scenario's questions whenever it changes or the route needs them.
  useEffect(() => {
    if (!activeScenarioId || route !== 'simulator') return;
    (async () => {
      try {
        const detail = await fetchScenario(activeScenarioId);
        setActiveScenarioTitle(detail.title);
        setActiveScenarioStatus(detail.status);
        setQuestions(detail.questions);
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : 'Failed to load scenario.');
      }
    })();
  }, [activeScenarioId, route]);

  // Load blockers when that page is visited.
  useEffect(() => {
    if (route !== 'blockers') return;
    (async () => {
      try {
        setBlockers(await fetchBlockers());
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : 'Failed to load blockers.');
      }
    })();
  }, [route]);

  async function handleSubmitAnswer(questionId: string, answer: string) {
    if (!activeScenarioId) return;
    setSubmitting(true);
    try {
      await submitScenarioAnswer(activeScenarioId, questionId, answer);
      const detail = await fetchScenario(activeScenarioId);
      setActiveScenarioStatus(detail.status);
      setQuestions(detail.questions);
      if (user) {
        const dash = await fetchDashboard(user.id);
        setScenarios(dash.scenarios);
      }
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Failed to submit answer.');
    } finally {
      setSubmitting(false);
    }
  }

  function handleNavigate(next: NavRoute) {
    setRoute(next);
  }

  if (!user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F8F7F4] text-[#1C1B18] text-sm">
        {loadError ? (
          <div className="max-w-md text-center space-y-2">
            <p className="font-semibold text-[#B83D24]">Could not reach the API</p>
            <p className="text-[#57534A]">{loadError}</p>
            <p className="text-xs text-[#6E6A61]">Is the FastAPI backend running on :8000?</p>
          </div>
        ) : (
          <p className="text-[#6E6A61]">Loading Baptista...</p>
        )}
      </div>
    );
  }

  return (
    <AppShell
      activeRoute={route}
      onNavigate={handleNavigate}
      user={user}
      onUpdateUser={(patch) => setUser((prev) => (prev ? { ...prev, ...patch } : prev))}
    >
      {route === 'home' && (
        <HomePage
          user={user}
          scenarios={scenarios}
          onNavigate={handleNavigate}
          onSelectScenario={(id) => setActiveScenarioId(id)}
        />
      )}

      {route === 'simulator' && (
        <TrainingSimulatorPage
          scenarioTitle={activeScenarioTitle || 'Select a scenario from Home'}
          status={activeScenarioStatus}
          questions={questions}
          onSubmitAnswer={handleSubmitAnswer}
          submitting={submitting}
        />
      )}

      {route === 'blockers' && <BlockersInsightsPage entries={blockers} />}

      {route !== 'home' && route !== 'simulator' && route !== 'blockers' && (
        <div className="text-sm text-[#57534A]">
          This section ({route.replace('_', ' ')}) is not wired up in the React site yet — it's still
          available in the Streamlit app.
        </div>
      )}
    </AppShell>
  );
}

export default App;
