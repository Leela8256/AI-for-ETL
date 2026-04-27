import React, { useEffect, useState } from 'react';
import { fetchHealth } from '../../sse';

type Sponsor = { name: string; role: string; color: string };

// Only show sponsors actually wired into the pipeline
export const SPONSORS: Sponsor[] = [
  { name: 'TinyFish', role: 'Web scraping agent',  color: '#e3b341' },
  { name: 'Ghost',    role: 'Agent database',       color: '#3fb950' },
  { name: 'Redis',    role: 'Semantic cache',        color: '#ff6b6b' },
];

export function PoweredByPanel() {
  const [health, setHealth] = useState<any>(null);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      const h = await fetchHealth();
      if (alive) setHealth(h);
    };
    load();
    const id = setInterval(load, 5000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const statusFor = (name: string): 'up' | 'down' | 'warn' => {
    if (!health) return 'warn';
    if (name === 'TinyFish') return health.tinyfish ? 'up' : 'down';
    if (name === 'Ghost')    return health.ghost    ? 'up' : 'down';
    if (name === 'Redis')    return health.redis    ? 'up' : 'warn';
    return 'warn';
  };

  const upCount = SPONSORS.filter(s => statusFor(s.name) === 'up').length;

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
        <h2 style={{ margin: 0 }}>Powered by</h2>
        <span style={{
          fontSize: 11, fontWeight: 600,
          color: upCount === SPONSORS.length ? 'var(--green)' : 'var(--amber)',
          background: upCount === SPONSORS.length ? 'rgba(63,185,80,0.12)' : 'rgba(227,179,65,0.12)',
          border: `1px solid ${upCount === SPONSORS.length ? 'var(--green)' : 'var(--amber)'}`,
          borderRadius: 4, padding: '2px 8px',
        }}>
          {upCount}/{SPONSORS.length} live
        </span>
      </div>

      <div className="sponsors">
        {SPONSORS.map((s) => {
          const status = statusFor(s.name);
          return (
            <div className="sponsor" key={s.name}>
              <div>
                <div className="name" style={{ color: s.color }}>{s.name}</div>
                <div className="role">{s.role}</div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                {status === 'up' && (
                  <span style={{ fontSize: 10, color: 'var(--green)' }}>live</span>
                )}
                <span className={`health-dot health-${status}`} title={status} />
              </div>
            </div>
          );
        })}
      </div>

      {/* Pipeline flow diagram */}
      <div style={{
        marginTop: 16,
        padding: '10px 12px',
        background: 'var(--panel-hi)',
        borderRadius: 6,
        border: '1px solid var(--line)',
        fontSize: 11,
        fontFamily: 'monospace',
        color: 'var(--muted)',
        lineHeight: 1.8,
      }}>
        <div style={{ color: 'var(--accent)', marginBottom: 4, fontSize: 10, letterSpacing: 1 }}>PIPELINE FLOW</div>
        <div><span style={{ color: '#e3b341' }}>TinyFish</span> → FETCH</div>
        <div style={{ marginLeft: 8 }}>↓ clean + normalize</div>
        <div style={{ marginLeft: 8 }}>↓ GPT-4o → SQL + dbt</div>
        <div><span style={{ color: '#3fb950' }}>Ghost DB</span> → raw + stg + mart</div>
        <div><span style={{ color: '#ff6b6b' }}>Redis</span> → cache hits</div>
      </div>

      <div className="small muted mt" style={{ fontSize: 11 }}>
        green = reachable · pipeline uses 3 sponsors
      </div>
    </div>
  );
}
