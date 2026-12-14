// src/pages/TrainingSimulatorPage.tsx
import { useState } from 'react';
import { CheckCircle2, Sparkles, User } from 'lucide-react';
import type { SimulatorQuestion } from '../api/client';

interface TrainingSimulatorPageProps {
  scenarioTitle: string;
  questions: SimulatorQuestion[];
  status: string;
  onSubmitAnswer: (questionId: string, answer: string) => Promise<void> | void;
  submitting?: boolean;
}

export function TrainingSimulatorPage({
  scenarioTitle,
  questions,
  status,
  onSubmitAnswer,
  submitting,
}: TrainingSimulatorPageProps) {
  const [idx, setIdx] = useState(0);
  const [draftAnswer, setDraftAnswer] = useState('');

  if (questions.length === 0) {
    return (
      <div className="space-y-5">
        <h1 className="text-[28px] font-bold tracking-tight text-[#1C1B18]">Training Simulator</h1>
        <p className="text-[15px] text-[#57534A]">
          No active scenario selected. Pick one from Home to begin.
        </p>
      </div>
    );
  }

  const safeIdx = Math.min(idx, questions.length - 1);
  const q = questions[safeIdx];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-[28px] font-bold tracking-tight text-[#1C1B18]">Training Simulator</h1>
        <p className="text-[15px] text-[#57534A] mt-1">
          Practice roleplay scenarios for reflective coaching grounded in official regulations.
        </p>
      </div>

      {/* Scenario Progress Header Card */}
      <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-base font-bold text-[#1C1B18]">{scenarioTitle}</h2>
            <p className="text-xs text-[#6E6A61] mt-1 tabular-nums">
              {questions.length} Questions • Grounded in the official knowledge base
            </p>
          </div>
          {status === 'completed' && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#E3F3EC] text-[#1E5E45]">
              <CheckCircle2 className="w-3.5 h-3.5" />
              Completed
            </span>
          )}
        </div>

        {/* Segmented Progress Bar */}
        <div className="mt-4 flex items-center gap-3">
          <span className="text-xs font-semibold text-[#3D3A34] shrink-0 tabular-nums">
            Question {q.index} of {q.total}
          </span>
          <div className="flex-1 grid gap-2" style={{ gridTemplateColumns: `repeat(${q.total}, minmax(0, 1fr))` }}>
            {Array.from({ length: q.total }).map((_, i) => (
              <div
                key={i}
                className={`h-1.5 rounded-full ${i < q.index ? 'bg-[#A69E8E]' : 'bg-[#EFECE6]'}`}
              />
            ))}
          </div>
        </div>
      </div>

      {/* Scenario & Question Card */}
      <div className="bg-white border border-[#E5E2DC] rounded-xl p-6 shadow-[0_1px_3px_rgba(28,27,24,0.04)] space-y-3">
        <p className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#6E6A61]">
          Scenario &amp; Question {q.index}
        </p>
        <p className="text-[15px] text-[#1C1B18] leading-relaxed">{q.prompt}</p>
        {q.regulationRef && (
          <div className="pt-1">
            <span className="inline-block px-2.5 py-1 rounded-md bg-[#F4F2ED] border border-[#E2DDD3] text-xs font-medium text-[#57534A]">
              Regulation Reference: {q.regulationRef}
            </span>
          </div>
        )}
      </div>

      {/* Trainee Answer Card */}
      <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
        <div className="flex items-center gap-2 text-xs font-bold text-[#1C1B18] mb-2">
          <User className="w-3.5 h-3.5 text-[#6E6A61]" />
          <span>Your Answer</span>
        </div>
        {q.userAnswer ? (
          <p className="text-sm italic text-[#3D3A34] leading-relaxed">{q.userAnswer}</p>
        ) : (
          <div className="space-y-3">
            <textarea
              rows={3}
              value={draftAnswer}
              onChange={(e) => setDraftAnswer(e.target.value)}
              placeholder="Write your response referencing the applicable regulation..."
              className="w-full rounded-lg border border-[#E5E2DC] bg-[#F8F7F4] p-3 text-sm focus:outline-none focus:border-[#D95338]"
            />
            <button
              disabled={!draftAnswer.trim() || submitting}
              onClick={async () => {
                await onSubmitAnswer(q.id, draftAnswer);
                setDraftAnswer('');
              }}
              className="px-4 py-2 rounded-lg bg-[#D95338] text-white text-xs font-semibold disabled:opacity-50"
            >
              {submitting ? 'Checking against the knowledge base...' : 'Submit for Grounded Review'}
            </button>
          </div>
        )}
      </div>

      {/* Grounded Coaching Feedback Card */}
      {q.feedback && (
        <div className="bg-[#F2F8F5] border border-[#B7DEC9] border-l-4 border-l-[#2B7A5B] rounded-xl p-6 space-y-2.5">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2 text-sm font-bold text-[#1E5E45]">
              <CheckCircle2 className="w-4 h-4" />
              <span>Grounded Coaching Feedback</span>
            </div>
            <div className="flex items-center gap-1.5 text-xs text-[#2B7A5B] font-medium">
              <Sparkles className="w-3.5 h-3.5" />
              <span>AI Coach • Grounded on the official corpus</span>
            </div>
          </div>

          <p className="text-sm text-[#1C1B18] leading-relaxed">{q.feedback.body}</p>
          <p className="text-xs text-[#2E6F52] pt-1">{q.feedback.citation}</p>
        </div>
      )}

      {/* Bottom Stepper Bar */}
      <div className="flex items-center justify-between pt-2">
        <button
          disabled={safeIdx === 0}
          onClick={() => setIdx((v) => Math.max(0, v - 1))}
          className="px-4 py-2 rounded-lg border border-[#E5E2DC] bg-white text-xs font-semibold text-[#1C1B18] disabled:opacity-40"
        >
          Previous Question
        </button>
        <button
          disabled={safeIdx === questions.length - 1}
          onClick={() => setIdx((v) => Math.min(questions.length - 1, v + 1))}
          className="px-4 py-2 rounded-lg bg-[#D95338] hover:bg-[#C2452C] text-white text-xs font-semibold disabled:opacity-40 tabular-nums"
        >
          Next Question ({Math.min(q.index + 1, q.total)} of {q.total})
        </button>
      </div>
    </div>
  );
}
