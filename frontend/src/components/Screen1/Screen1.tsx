import React from 'react';
import { useStore } from '../../store';
import { PoweredByPanel } from './PoweredByPanel';
import { WarehouseSelector } from './WarehouseSelector';

const SCENARIOS = [
  { id: 'yc',          label: 'YC Companies',   hint: 'Stripe, Airbnb, Dropbox…' },
  { id: 'hackernews',  label: 'Hacker News',     hint: 'top 20 stories (live)' },
  { id: 'producthunt', label: 'Product Hunt',    hint: "today's launches" },
  { id: 'hn_bulk',     label: '🔥 HN Top 500',  hint: '500 real stories via API' },
];

// Auto-detect scenario from prompt keywords
function detectScenario(prompt: string): string | null {
  const p = prompt.toLowerCase();
  if (p.includes('hacker news') || p.includes('hackernews') || p.includes(' hn ') || p.includes('top 500') || p.includes('500 stories')) return 'hn_bulk';
  if (p.includes('hacker') || p.includes('hn front') || p.includes('front page')) return 'hackernews';
  if (p.includes('yc') || p.includes('y combinator') || p.includes('ycombinator') || p.includes('startup')) return 'yc';
  if (p.includes('product hunt') || p.includes('producthunt') || p.includes('launches')) return 'producthunt';
  return null;
}

const SCENARIO_PROMPTS: Record<string, string> = {
  yc:          'Scrape YC companies and build a mart showing which industries have the most funded startups, grouped by batch year',
  hackernews:  'Scrape HackerNews top stories with title, score, author, domain and build a mart showing top domains by engagement',
  producthunt: 'Scrape Product Hunt top launches with name, tagline, upvotes and stage them for analysis',
  hn_bulk:     'Fetch top 500 HackerNews stories and build a mart showing which domains produce the highest average scores',
};

// Only show sponsors that are actually wired and green
const ACTIVE_SPONSORS = ['TinyFish', 'Ghost', 'Redis'];

export function Screen1() {
  const { prompt, scenario, warehouse, setPrompt, setScenario, setWarehouse, start } =
    useStore();

  const handlePromptChange = (value: string) => {
    setPrompt(value);
    // Auto-detect and switch scenario as user types
    const detected = detectScenario(value);
    if (detected && detected !== scenario) {
      setScenario(detected);
    }
  };

  const handleScenario = (id: string) => {
    setScenario(id);
    setPrompt(SCENARIO_PROMPTS[id] || '');
  };

  return (
    <div className="main">
      <div className="grid">
        <div>
          <div className="card">
            <h2>What should we build?</h2>
            <textarea
              value={prompt}
              onChange={(e) => handlePromptChange(e.target.value)}
              placeholder="e.g., Scrape YC companies and create a dbt mart grouped by industry"
            />

            <div className="mtlg" />
            <h2>Scenario</h2>
            <div className="warehouse-row">
              {SCENARIOS.map((s) => (
                <div
                  key={s.id}
                  className={`warehouse-option ${scenario === s.id ? 'active' : ''}`}
                  onClick={() => handleScenario(s.id)}
                >
                  <div className="label">{s.label}</div>
                  <div className="hint">{s.hint}</div>
                </div>
              ))}
            </div>

            <div className="mtlg" />
            <h2>Target warehouse</h2>
            <WarehouseSelector value={warehouse} onChange={setWarehouse} />

            <hr className="hr" />
            <div className="row right">
              <span className="small muted">
                Artifacts saved under backend/artifacts/&lt;run_id&gt;/
              </span>
              <button onClick={start} disabled={!prompt.trim()}>
                Run pipeline →
              </button>
            </div>
          </div>
        </div>

        <PoweredByPanel activeOnly={ACTIVE_SPONSORS} />
      </div>
    </div>
  );
}
