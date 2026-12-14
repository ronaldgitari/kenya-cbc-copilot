// src/pages/BlockersInsightsPage.tsx
import { useMemo, useState } from 'react';
import { Download, Filter, Calendar, Search, TrendingUp } from 'lucide-react';
import type { BlockerEntry } from '../api/client';

const TAG_STYLES: Record<string, string> = {
  'Scheduling / Time': 'bg-[#E7F0FC] text-[#245299]',
  Workload: 'bg-[#FBEAE6] text-[#B83D24]',
  'Class Size': 'bg-[#E3F3EC] text-[#1E5E45]',
  'Missing Resources': 'bg-[#FEF3DC] text-[#8F5B0A]',
};

const BAR_COLORS = ['#2B7A5B', '#D95338', '#3B72C4', '#D99B26', '#8E6FB0', '#4A7A8C'];

export function BlockersInsightsPage({ entries }: { entries: BlockerEntry[] }) {
  const [query, setQuery] = useState('');

  const filtered = entries.filter((e) =>
    `${e.traineeName} ${e.description} ${e.categories.join(' ')}`
      .toLowerCase()
      .includes(query.toLowerCase())
  );

  const categoryBars = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const e of entries) {
      for (const c of e.categories.length ? e.categories : ['Uncategorized']) {
        counts[c] = (counts[c] ?? 0) + 1;
      }
    }
    return Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .map(([label, count], i) => ({ label, count, color: BAR_COLORS[i % BAR_COLORS.length] }));
  }, [entries]);

  const maxCount = Math.max(1, ...categoryBars.map((b) => b.count));
  const uniqueTrainees = new Set(entries.map((e) => e.traineeName)).size;
  const topTheme = categoryBars[0]?.label ?? '--';

  return (
    <div className="space-y-6">
      {/* Header + Action Buttons */}
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-[28px] font-bold tracking-tight text-[#1C1B18]">Blockers &amp; Insights</h1>
          <p className="text-[15px] text-[#57534A] mt-1">
            Holton/CIPP Process signals — environmental blockers reported by trainees (class size, missing resources, workload, scheduling).
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-[#E5E2DC] text-xs font-semibold text-[#1C1B18] hover:bg-[#F8F7F4]">
            <Download className="w-3.5 h-3.5" />
            <span>Export Report</span>
          </button>
          <div className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-[#E5E2DC] text-xs font-semibold text-[#1C1B18]">
            <Filter className="w-3.5 h-3.5 text-[#6E6A61]" />
            <span>Filter</span>
            <span className="text-[#E5E2DC]">|</span>
            <Calendar className="w-3.5 h-3.5 text-[#6E6A61]" />
            <span>All time</span>
          </div>
        </div>
      </div>

      {/* 3-Card KPI Strip */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <p className="text-xs font-semibold text-[#57534A]">Total Blockers</p>
          <p className="text-3xl font-bold text-[#1C1B18] mt-2 tabular-nums">{entries.length}</p>
          <p className="inline-flex items-center gap-1 text-xs font-semibold text-[#2B7A5B] mt-2">
            <TrendingUp className="w-3.5 h-3.5" />
            <span>Live from the knowledge base</span>
          </p>
        </div>

        <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <p className="text-xs font-semibold text-[#57534A]">Trainees Reporting</p>
          <p className="text-3xl font-bold text-[#1C1B18] mt-2 tabular-nums">{uniqueTrainees}</p>
          <p className="text-xs text-[#6E6A61] mt-2">Active trainees with blockers</p>
        </div>

        <div className="bg-white border border-[#E5E2DC] rounded-xl p-5 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <p className="text-xs font-semibold text-[#57534A]">Top Theme</p>
          <p className="text-2xl font-bold text-[#1C1B18] mt-2">{topTheme}</p>
          {categoryBars[0] && (
            <span className="inline-block mt-2 px-2.5 py-0.5 rounded-md bg-[#F4F2ED] text-xs font-medium text-[#57534A] tabular-nums">
              {categoryBars[0].count} reports
            </span>
          )}
        </div>
      </div>

      {/* Bottom 2-Column Split: Horizontal Bar Chart + Searchable Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left 7 Cols: Blockers by Category */}
        <div className="lg:col-span-7 bg-white border border-[#E5E2DC] rounded-xl p-6 flex flex-col justify-between shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <div>
            <h2 className="text-base font-bold text-[#1C1B18]">Blockers by Category</h2>
            <p className="text-xs text-[#6E6A61] mt-0.5">
              Reports across key environmental categories (can overlap)
            </p>

            <div className="mt-6 space-y-5">
              {categoryBars.length === 0 && (
                <p className="text-xs text-[#6E6A61]">No blockers reported yet.</p>
              )}
              {categoryBars.map((bar) => (
                <div key={bar.label} className="grid grid-cols-12 items-center gap-3">
                  <span className="col-span-4 text-xs font-medium text-[#3D3A34] text-right pr-2">
                    {bar.label}
                  </span>
                  <div className="col-span-8 flex items-center gap-3">
                    <div
                      className="h-8 rounded-r-md transition-all"
                      style={{
                        width: `${(bar.count / maxCount) * 100}%`,
                        backgroundColor: bar.color,
                      }}
                    />
                    <span className="text-xs font-bold text-[#1C1B18] shrink-0 tabular-nums">
                      {bar.count} {bar.count === 1 ? 'report' : 'reports'}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right 5 Cols: Reported Blockers Feed */}
        <div className="lg:col-span-5 bg-white border border-[#E5E2DC] rounded-xl p-6 shadow-[0_1px_3px_rgba(28,27,24,0.04)]">
          <div className="flex items-center justify-between gap-2 pb-4 border-b border-[#EFECE6]">
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold text-[#1C1B18]">Reported Blockers</h2>
              <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[#F4F2ED] text-[#57534A] tabular-nums">
                {entries.length} Total
              </span>
            </div>
            <div className="relative w-36">
              <Search className="w-3.5 h-3.5 text-[#6E6A61] absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search"
                className="w-full pl-8 pr-2.5 py-1 text-xs rounded-lg border border-[#E5E2DC] bg-[#F8F7F4] focus:outline-none focus:border-[#D95338]"
              />
            </div>
          </div>

          <div className="divide-y divide-[#EFECE6] max-h-[380px] overflow-y-auto">
            {filtered.length === 0 && (
              <p className="py-4 text-xs text-[#6E6A61]">No blockers match this search.</p>
            )}
            {filtered.map((item) => (
              <div key={item.id} className="py-3.5 last:pb-0 space-y-1.5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-xs font-bold text-[#1C1B18]">
                      {item.traineeName} ({item.role})
                    </span>
                    {item.categories.map((cat) => (
                      <span
                        key={cat}
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                          TAG_STYLES[cat] ?? 'bg-[#EFECE6] text-[#4A4740]'
                        }`}
                      >
                        {cat}
                      </span>
                    ))}
                  </div>
                  <span className="text-[11px] text-[#6E6A61] tabular-nums">{item.timestamp}</span>
                </div>
                <p className="text-xs text-[#3D3A34] leading-relaxed">{item.description}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
