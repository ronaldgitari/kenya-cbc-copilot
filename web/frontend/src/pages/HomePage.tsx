// src/pages/HomePage.tsx
import { Compass, BookOpen, FileSearch, ArrowRight } from 'lucide-react';
import type { NavRoute } from '../components/AppShell';
import type { SessionUser, TrainingScenarioSummary } from '../api/client';

interface HomePageProps {
  user: SessionUser;
  scenarios: TrainingScenarioSummary[];
  onNavigate: (route: NavRoute) => void;
  onSelectScenario: (scenarioId: string) => void;
}

export function HomePage({ user, scenarios, onNavigate, onSelectScenario }: HomePageProps) {
  const firstName = user.name.split(' ')[0];

  const nextScenario =
    scenarios.find((s) => s.status === 'in_progress') ?? scenarios.find((s) => s.status === 'not_started');

  function openSimulator(scenarioId?: string) {
    if (scenarioId) onSelectScenario(scenarioId);
    onNavigate('simulator');
  }

  return (
    <div className="space-y-8">
      {/* Greeting Header */}
      <div>
        <h1 className="text-[28px] font-bold tracking-tight text-[#1C1B18]">
          Welcome back, {firstName}
        </h1>
        <p className="text-[15px] text-[#57534A] mt-1">
          Your everyday teaching companion — planning CBC lessons, practicing classroom scenarios, and navigating official TIMEC &amp; CUE guidelines.
        </p>
      </div>

      {/* 3 Quick-Action Launch Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {/* Card 1: Terracotta */}
        <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 flex flex-col justify-between shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <div>
            <div className="w-10 h-10 rounded-lg bg-[#D95338] text-white flex items-center justify-center mb-4">
              <Compass className="w-5 h-5" />
            </div>
            <h2 className="text-base font-bold text-[#1C1B18]">Practice a Scenario</h2>
            <p className="text-sm text-[#57534A] mt-1.5 leading-relaxed">
              Work through active simulation cases, roleplay classroom scenarios, and receive grounded Socratic feedback.
            </p>
          </div>
          <button
            onClick={() => openSimulator(nextScenario?.id)}
            className="mt-5 w-full py-2.5 px-4 rounded-lg bg-[#D95338] hover:bg-[#C2452C] text-white text-sm font-semibold flex items-center justify-center gap-2 transition-colors"
          >
            <span>Start practice</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>

        {/* Card 2: Forest Emerald */}
        <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 flex flex-col justify-between shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <div>
            <div className="w-10 h-10 rounded-lg bg-[#1F5E3B] text-white flex items-center justify-center mb-4">
              <BookOpen className="w-5 h-5" />
            </div>
            <h2 className="text-base font-bold text-[#1C1B18]">Open Practicum Logbook</h2>
            <p className="text-sm text-[#57534A] mt-1.5 leading-relaxed">
              Record classroom observations, submit lesson-plan reviews, and track mentor feedback.
            </p>
          </div>
          <button
            onClick={() => onNavigate('logbook')}
            className="mt-5 w-full py-2.5 px-4 rounded-lg bg-[#1F5E3B] hover:bg-[#174A2E] text-white text-sm font-semibold flex items-center justify-center gap-2 transition-colors"
          >
            <span>View my logbook</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>

        {/* Card 3: Deep Slate Navy */}
        <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 flex flex-col justify-between shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <div>
            <div className="w-10 h-10 rounded-lg bg-[#1E3A5F] text-white flex items-center justify-center mb-4">
              <FileSearch className="w-5 h-5" />
            </div>
            <h2 className="text-base font-bold text-[#1C1B18]">Check TIMEC &amp; CUE Rules</h2>
            <p className="text-sm text-[#57534A] mt-1.5 leading-relaxed">
              Search grounded regulations, TSC Code of Conduct, and CUE university guidelines.
            </p>
          </div>
          <button
            onClick={() => onNavigate('timec')}
            className="mt-5 w-full py-2.5 px-4 rounded-lg bg-[#1E3A5F] hover:bg-[#162C49] text-white text-sm font-semibold flex items-center justify-center gap-2 transition-colors"
          >
            <span>Ask a question</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Bottom 2-Column Activity + Summary Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Left 2 Columns: Active Scenarios */}
        <div className="lg:col-span-2 bg-white border border-[#E5E2DC] rounded-xl p-6 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <div className="flex items-center justify-between pb-4 border-b border-[#EFECE6]">
            <div>
              <h3 className="text-base font-bold text-[#1C1B18]">Recent Active Scenarios &amp; Practice</h3>
              <p className="text-xs text-[#6E6A61] mt-0.5">Current training activities</p>
            </div>
            <span className="px-2.5 py-1 text-xs font-medium rounded-lg border border-[#E5E2DC] bg-[#F8F7F4] text-[#3D3A34]">
              Filter: Active
            </span>
          </div>

          <div className="divide-y divide-[#EFECE6]">
            {scenarios.length === 0 && (
              <p className="py-4 text-xs text-[#6E6A61]">No training activity yet.</p>
            )}
            {scenarios.map((item) => (
              <div key={item.id} className="py-4 first:pt-4 last:pb-0">
                <div className="flex items-start justify-between gap-4">
                  <div className="space-y-1 flex-1">
                    <div className="flex items-center gap-2.5 flex-wrap">
                      <span className="font-semibold text-sm text-[#1C1B18]">{item.title}</span>
                      {item.status === 'in_progress' && (
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#FEF3DC] text-[#8F5B0A] tabular-nums">
                          In Progress (Question {item.currentQuestion} of {item.totalQuestions})
                        </span>
                      )}
                      {item.status === 'completed' && (
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#E3F3EC] text-[#1E5E45]">
                          Completed
                        </span>
                      )}
                      {item.status === 'not_started' && (
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#EFECE6] text-[#4A4740]">
                          Not Started
                        </span>
                      )}
                    </div>

                    <p className="text-xs text-[#57534A]">{item.mentorFeedback ?? item.description}</p>

                    <div className="text-xs text-[#6E6A61] tabular-nums pt-0.5">
                      Due {item.dueDate}
                      {item.daysLeft !== undefined && (
                        <span className="text-[#D95338] font-semibold"> • {item.daysLeft} days left</span>
                      )}
                    </div>

                    {item.status === 'in_progress' && item.currentQuestion && (
                      <div className="w-full max-w-md h-1.5 bg-[#EFECE6] rounded-full overflow-hidden mt-2">
                        <div
                          className="h-full bg-[#D95338] rounded-full"
                          style={{ width: `${(item.currentQuestion / item.totalQuestions) * 100}%` }}
                        />
                      </div>
                    )}
                  </div>

                  {item.status === 'in_progress' && (
                    <button
                      onClick={() => openSimulator(item.id)}
                      className="px-3.5 py-1.5 rounded-lg border border-[#E5E2DC] bg-white hover:bg-[#F8F7F4] text-xs font-semibold text-[#1C1B18]"
                    >
                      Resume
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right Column: Practicum Summary + Blocker Status */}
        <div className="space-y-5">
          <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
            <h3 className="text-base font-bold text-[#1C1B18] mb-3">My Practicum Summary</h3>
            <div className="grid grid-cols-3 gap-2.5">
              <div className="bg-[#F8F7F4] border border-[#EAE6DD] rounded-lg p-3">
                <p className="text-[11px] text-[#6E6A61]">Completed Sim Cases</p>
                <p className="text-xl font-bold text-[#1C1B18] mt-1 tabular-nums">4</p>
              </div>
              <div className="bg-[#F8F7F4] border border-[#EAE6DD] rounded-lg p-3">
                <p className="text-[11px] text-[#6E6A61]">Logbook Entries</p>
                <p className="text-xl font-bold text-[#1C1B18] mt-1 tabular-nums">12</p>
              </div>
              <div className="bg-[#F8F7F4] border border-[#EAE6DD] rounded-lg p-3">
                <p className="text-[11px] text-[#6E6A61]">Mentor Reviews</p>
                <p className="text-xl font-bold text-[#1C1B18] mt-1 tabular-nums">8</p>
              </div>
            </div>
          </div>

          <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
            <h3 className="text-base font-bold text-[#1C1B18]">Reported Blockers</h3>
            <p className="text-xs text-[#6E6A61] mt-0.5">Recent Blockers (Holton/CIPP)</p>
            <p className="text-xs text-[#3D3A34] mt-3 leading-relaxed">
              2 active items reported: Scheduling / Class Size workload on mid-term review.
            </p>
            <div className="mt-3 flex items-center justify-between">
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#FEF3DC] text-[#8F5B0A]">
                Status: Under Review
              </span>
              <button
                onClick={() => onNavigate('blockers')}
                className="text-xs font-semibold text-[#D95338] hover:underline"
              >
                View insights →
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
