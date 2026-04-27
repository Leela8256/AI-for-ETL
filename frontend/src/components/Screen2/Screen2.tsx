import React, { useEffect, useRef } from 'react';
import { useStore } from '../../store';

export function Screen2() {
  const { events, running, error, reset } = useStore();
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, [events.length]);

  const tagOrder: Record<string, number> = { INIT: 0, FETCH: 1, CLEAN: 2, GEN: 3, TEST: 4, DONE: 5 };
  const stages = ['FETCH', 'CLEAN', 'GEN', 'TEST', 'DONE'];
  const reached = events.reduce((acc, ev) => Math.max(acc, tagOrder[ev.tag] ?? -1), -1);

  return (
    <div className="main">
      <div className="card">
        <h2>Pipeline running</h2>
        <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
          {stages.map((s) => {
            const ord = tagOrder[s];
            const on = reached >= ord;
            return (
              <span key={s} className={`log-tag tag-${s}`} style={{ opacity: on ? 1 : 0.35 }}>
                {s}
              </span>
            );
          })}
          {running ? (
            <span className="small muted" style={{ marginLeft: 10 }}>streaming…</span>
          ) : (
            <span className="small muted" style={{ marginLeft: 10 }}>complete</span>
          )}
        </div>

        <div className="mt" />
        <div className="log" ref={scrollRef}>
          {events.map((e, i) => (
            <div className="log-line" key={i}>
              <span className={`log-tag tag-${e.tag}`}>{e.tag}</span>
              <span className="log-text">
                {e.text}
                {e.sub ? <span className="log-sub"> — {e.sub}</span> : null}
              </span>
            </div>
          ))}
          {!events.length && <div className="muted small">waiting for events…</div>}
        </div>

        {error && (
          <div className="mt small" style={{ color: 'var(--red)' }}>
            error: {error}
          </div>
        )}

        <hr className="hr" />
        <div className="row right">
          <button className="ghost" onClick={reset}>
            ← New run
          </button>
        </div>
      </div>
    </div>
  );
}
