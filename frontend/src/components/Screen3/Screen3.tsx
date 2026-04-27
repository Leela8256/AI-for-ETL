import React, { useState } from 'react';
import { useStore } from '../../store';

const ARTIFACT_TABS = [
  { id: 'extraction.sql', label: 'extraction.sql' },
  { id: 'models/staging', label: 'staging model', match: /models\/staging\/.+\.sql$/ },
  { id: 'models/marts',   label: 'mart model',    match: /models\/marts\/.+\.sql$/ },
  { id: 'models/schema.yml', label: 'schema.yml' },
  { id: 'run_manifest.json', label: 'run manifest' },
  { id: 'preview', label: 'data preview' },
] as const;

// Friendly column label mapper
const LABEL_MAP: Record<string, string> = {
  story_id: 'Story ID', title: 'Title', author: 'Author',
  score: '⬆ Score', comments: '💬 Comments', domain: 'Domain',
  posted_at: 'Posted At', company_name: 'Company', batch: 'Batch',
  description: 'Description', industry: 'Industry', name: 'Name',
  tagline: 'Tagline', upvotes: '⬆ Upvotes', tags: 'Tags',
  rank: '#', posted_ago: 'Posted', team_size: 'Team Size',
  location: 'Location', url: 'URL',
};

function friendlyLabel(col: string): string {
  if (LABEL_MAP[col]) return LABEL_MAP[col];
  return col.split('_').map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
}

// Preset questions per scenario
const PRESET_QUESTIONS: Record<string, string[]> = {
  hn_bulk: [
    'What are the top 10 stories by score?',
    'Which domains have the most stories?',
    'What is the average score across all stories?',
  ],
  hackernews: [
    'What are the top 5 stories by score?',
    'Which domains appear most frequently?',
    'Who are the top authors by total score?',
  ],
  yc: [
    'Which industries have the most YC companies?',
    'How many companies are in each batch?',
    'Show me all Fintech companies sorted by batch',
  ],
  producthunt: [
    'What are the top 5 products by upvotes?',
    'Which tags appear most often?',
    'Show products with more than 500 upvotes',
  ],
};

function highlight(code: string, filename: string): React.ReactNode {
  if (!code) return null;
  if (filename.endsWith('.sql')) {
    return code.split('\n').map((line, i) => {
      const h = line
        .replace(/\b(SELECT|FROM|WHERE|WITH|AS|JOIN|LEFT|RIGHT|INNER|ON|GROUP BY|ORDER BY|LIMIT|INSERT|INTO|VALUES|CREATE|TABLE|IF NOT EXISTS|TRUNCATE|ALTER|ADD COLUMN|TEXT|INTEGER|NUMERIC|COUNT|DISTINCT|NOT NULL|NULL|AND|OR|IN|CASE|WHEN|THEN|ELSE|END|ref|source)\b/gi,
          '<span style="color:var(--accent)">$1</span>')
        .replace(/(--[^\n]*)/g, '<span style="color:var(--muted)">$1</span>')
        .replace(/('.*?')/g, '<span style="color:var(--green)">$1</span>')
        .replace(/(\{\{.*?\}\})/g, '<span style="color:var(--amber)">$1</span>');
      return <div key={i} dangerouslySetInnerHTML={{ __html: h || '&nbsp;' }} />;
    });
  }
  if (filename.endsWith('.yml') || filename.endsWith('.yaml')) {
    return code.split('\n').map((line, i) => {
      const h = line
        .replace(/^(\s*-?\s*)([\w_]+)(:)/gm, '$1<span style="color:var(--accent)">$2</span>$3')
        .replace(/(#[^\n]*)/g, '<span style="color:var(--muted)">$1</span>')
        .replace(/:\s*([^#\n]+)/g, ': <span style="color:var(--green)">$1</span>');
      return <div key={i} dangerouslySetInnerHTML={{ __html: h || '&nbsp;' }} />;
    });
  }
  if (filename.endsWith('.json')) {
    return code.split('\n').map((line, i) => {
      const h = line
        .replace(/"([^"]+)":/g, '<span style="color:var(--accent)">"$1"</span>:')
        .replace(/:\s*"([^"]*)"/g, ': <span style="color:var(--green)">"$1"</span>')
        .replace(/:\s*(\d+)/g, ': <span style="color:var(--amber)">$1</span>')
        .replace(/:\s*(true|false|null)/g, ': <span style="color:var(--purple)">$1</span>');
      return <div key={i} dangerouslySetInnerHTML={{ __html: h || '&nbsp;' }} />;
    });
  }
  return <>{code}</>;
}

export function Screen3() {
  const { artifacts, preview, runId, table, meta, reset, events } = useStore();
  const [tab, setTab] = useState<string>('preview');

  const findArtifactFile = (tabId: string): string | null => {
    if (!artifacts) return null;
    const def = ARTIFACT_TABS.find((t) => t.id === tabId);
    if (def && 'match' in def && def.match) {
      const f = Object.keys(artifacts).find((k) => def.match!.test(k));
      return f ?? null;
    }
    return Object.keys(artifacts).find((k) => k === tabId) ?? null;
  };

  const selectedFile = findArtifactFile(tab);
  const body = selectedFile && artifacts ? artifacts[selectedFile] : null;
  const testEvents = events.filter((e) => e.tag === 'TEST');
  const passCount = testEvents.filter((e) => e.text.includes('PASS')).length;
  const failCount = testEvents.filter((e) => e.text.includes('FAIL')).length;
  const scenario = (preview as any)?.scenario || '';

  return (
    <div className="main">
      <div className="card">

        {/* Header */}
        <div className="row" style={{ justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <div>
            <h2 style={{ margin: 0 }}>Artifacts</h2>
            <div className="small muted mt">
              run_id: <code>{runId}</code> · table: <code>{table}</code> ·{' '}
              <strong style={{ color: 'var(--green)' }}>{meta?.rows_loaded ?? '?'} rows</strong>
              {' '}in {meta?.validation_seconds ?? '?'}s
            </div>
            {/* Source link — shows unstructured data origin */}
            {(preview as any)?.source_url && (
              <div className="small mt" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <span className="muted">scraped from</span>
                <a
                  href={(preview as any).source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  style={{
                    color: 'var(--accent)',
                    textDecoration: 'none',
                    borderBottom: '1px dashed var(--accent)',
                    fontSize: 12,
                    fontFamily: 'monospace',
                  }}
                >
                  {(preview as any).source_url}
                </a>
                <span style={{
                  fontSize: 10,
                  background: 'rgba(88,166,255,0.1)',
                  color: 'var(--accent)',
                  border: '1px solid rgba(88,166,255,0.3)',
                  borderRadius: 4,
                  padding: '1px 6px',
                }}>LIVE</span>
              </div>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {testEvents.length > 0 && (
              <span style={{
                fontSize: 13, fontWeight: 600,
                color: failCount === 0 ? 'var(--green)' : 'var(--red)',
                background: failCount === 0 ? 'rgba(63,185,80,0.12)' : 'rgba(255,107,107,0.12)',
                border: `1px solid ${failCount === 0 ? 'var(--green)' : 'var(--red)'}`,
                borderRadius: 6, padding: '4px 10px',
              }}>
                {failCount === 0 ? `✓ ${passCount}/${testEvents.length} PASS` : `✗ ${failCount} FAIL`}
              </span>
            )}
            <button className="ghost" onClick={reset}>← New run</button>
          </div>
        </div>

        <div className="mtlg" />

        {/* Tabs */}
        <div className="tabs">
          {ARTIFACT_TABS.map((t) => (
            <button
              key={t.id}
              className={`tab ${tab === t.id ? 'active' : ''}`}
              onClick={() => setTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Tab content */}
        {tab === 'preview' ? (
          <PreviewTable preview={preview} />
        ) : (
          <div className="code-viewer" style={{ fontFamily: 'monospace', fontSize: 13, lineHeight: 1.6 }}>
            {body
              ? highlight(body, selectedFile ?? '')
              : <span className="muted">{selectedFile ? 'empty artifact' : 'no artifact for this tab'}</span>
            }
          </div>
        )}

        {/* Ask your data */}
        <hr className="hr" />
        <AskPanel runId={runId} scenario={scenario} />

        {/* Validation summary */}
        <hr className="hr" />
        <h2>Validation summary</h2>
        <div>
          {testEvents.map((e, i) => {
            const cls = e.text.includes('FAIL') ? 'badge-fail' : e.text.includes('WARN') ? 'badge-warn' : 'badge-pass';
            return (
              <div className="log-line" key={i}>
                <span className="log-tag tag-TEST">TEST</span>
                <span className="log-text">
                  <span className={cls}>{e.text}</span>
                  {e.sub && <span className="log-sub"> — {e.sub}</span>}
                </span>
              </div>
            );
          })}
          {!testEvents.length && <div className="muted small">no tests ran</div>}
        </div>
      </div>
    </div>
  );
}

// ── Ask Your Data Panel ───────────────────────────────────────────────────────
function AskPanel({ runId, scenario }: { runId: string | null; scenario: string }) {
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);

  const presets = PRESET_QUESTIONS[scenario] || PRESET_QUESTIONS['hackernews'];

  const ask = async (q: string) => {
    if (!runId || !q.trim()) return;
    setLoading(true);
    setResult(null);
    setQuestion(q);
    try {
      const res = await fetch(`http://localhost:8000/runs/${runId}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q }),
      });
      const data = await res.json();
      setResult(data);
    } catch (e: any) {
      setResult({ error: e.message });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      {/* Section header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
        <h2 style={{ margin: 0 }}>Ask your data</h2>
        <span style={{
          fontSize: 11, fontWeight: 600, letterSpacing: 1,
          background: 'rgba(188,140,255,0.15)',
          color: 'var(--purple)',
          border: '1px solid rgba(188,140,255,0.3)',
          borderRadius: 4, padding: '2px 8px',
        }}>AI · GPT-4o</span>
      </div>

      {/* Preset question chips */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
        {presets.map((q) => (
          <button
            key={q}
            onClick={() => ask(q)}
            disabled={loading}
            style={{
              fontSize: 12,
              padding: '5px 12px',
              background: 'var(--panel-hi)',
              border: '1px solid var(--line)',
              borderRadius: 20,
              color: 'var(--text)',
              cursor: 'pointer',
              transition: 'all 0.15s',
            }}
            onMouseOver={(e) => (e.currentTarget.style.borderColor = 'var(--accent)')}
            onMouseOut={(e) => (e.currentTarget.style.borderColor = 'var(--line)')}
          >
            {q}
          </button>
        ))}
      </div>

      {/* Custom question input */}
      <div style={{ display: 'flex', gap: 8 }}>
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && ask(question)}
          placeholder="Ask anything about this data…"
          disabled={loading}
          style={{
            flex: 1,
            background: 'var(--panel-hi)',
            border: '1px solid var(--line)',
            borderRadius: 6,
            color: 'var(--text)',
            padding: '8px 12px',
            fontSize: 13,
            outline: 'none',
          }}
          onFocus={(e) => (e.target.style.borderColor = 'var(--accent)')}
          onBlur={(e) => (e.target.style.borderColor = 'var(--line)')}
        />
        <button
          onClick={() => ask(question)}
          disabled={loading || !question.trim()}
          style={{ minWidth: 80 }}
        >
          {loading ? 'Thinking…' : 'Ask →'}
        </button>
      </div>

      {/* Result */}
      {result && (
        <div style={{ marginTop: 16 }}>
          {result.error ? (
            <div className="small" style={{ color: 'var(--red)' }}>Error: {result.error}</div>
          ) : (
            <>
              {/* Generated SQL */}
              <div style={{
                background: 'var(--panel-hi)',
                border: '1px solid var(--line)',
                borderRadius: 6,
                padding: '8px 12px',
                marginBottom: 12,
                fontSize: 12,
                fontFamily: 'monospace',
                color: 'var(--muted)',
              }}>
                <span style={{ color: 'var(--accent)', marginRight: 8 }}>SQL</span>
                {result.sql}
              </div>

              {/* Result table */}
              {result.rows?.length > 0 ? (
                <div style={{ overflowX: 'auto' }}>
                  <div className="small muted" style={{ marginBottom: 6 }}>
                    {result.row_count} row{result.row_count !== 1 ? 's' : ''} returned
                  </div>
                  <table className="table-preview">
                    <thead>
                      <tr>
                        {result.columns.map((c: string) => (
                          <th key={c}>{friendlyLabel(c)}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {result.rows.map((row: any[], i: number) => (
                        <tr key={i} style={{ background: i % 2 === 0 ? 'transparent' : 'rgba(255,255,255,0.02)' }}>
                          {row.map((cell: any, j: number) => (
                            <td key={j}>{String(cell ?? '')}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="small muted">No rows returned.</div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

// ── Data Preview Table ────────────────────────────────────────────────────────
function PreviewTable({ preview }: { preview: any }) {
  if (!preview) return <div className="muted small">loading preview…</div>;
  if (preview.error) return <div className="small" style={{ color: 'var(--red)' }}>{preview.error}</div>;

  const rows: any[][] = preview.rows ?? [];
  if (!rows.length) return <div className="muted small">no rows</div>;

  const rawColumns: string[] = preview.columns?.length > 0
    ? preview.columns
    : Array.from({ length: rows[0]?.length ?? 0 }, (_, i) => `col_${i + 1}`);

  return (
    <div className="code-viewer" style={{ padding: 0 }}>
      <div style={{ padding: '8px 12px', borderBottom: '1px solid var(--line)' }} className="small muted">
        <strong style={{ color: 'var(--text)' }}>{preview.count?.toLocaleString()}</strong> rows in{' '}
        <code>{preview.table}</code> · showing {rows.length} ·{' '}
        <span style={{ color: 'var(--accent)' }}>{rawColumns.length} columns detected</span>
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table className="table-preview">
          <thead>
            <tr>
              {rawColumns.map((col) => (
                <th key={col} title={col}>{friendlyLabel(col)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} style={{ background: i % 2 === 0 ? 'transparent' : 'rgba(255,255,255,0.02)' }}>
                {r.map((c: any, j: number) => (
                  <td key={j} title={String(c ?? '')}>{String(c ?? '')}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
