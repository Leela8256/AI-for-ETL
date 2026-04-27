import { create } from 'zustand';
import type { PipelineEvent, LogEvent } from './types';
import { runPipeline, fetchArtifacts, fetchPreview } from './sse';

export type Screen = 'input' | 'running' | 'artifacts';

type StoreState = {
  screen: Screen;
  prompt: string;
  scenario: string;
  warehouse: string;
  events: LogEvent[];
  runId: string | null;
  table: string | null;
  meta: Record<string, any>;
  error: string | null;
  artifacts: Record<string, string> | null;
  preview: any | null;
  running: boolean;

  setPrompt: (p: string) => void;
  setScenario: (s: string) => void;
  setWarehouse: (w: string) => void;
  go: (s: Screen) => void;
  reset: () => void;

  start: () => Promise<void>;
  loadArtifacts: () => Promise<void>;
};

export const useStore = create<StoreState>((set, get) => ({
  screen: 'input',
  prompt: 'Scrape YC companies and stage them in Ghost',
  scenario: 'yc',
  warehouse: 'ghost',
  events: [],
  runId: null,
  table: null,
  meta: {},
  error: null,
  artifacts: null,
  preview: null,
  running: false,

  setPrompt: (prompt) => set({ prompt }),
  setScenario: (scenario) => set({ scenario }),
  setWarehouse: (warehouse) => set({ warehouse }),
  go: (screen) => set({ screen }),

  reset: () =>
    set({
      screen: 'input',
      events: [],
      runId: null,
      table: null,
      meta: {},
      error: null,
      artifacts: null,
      preview: null,
      running: false,
    }),

  start: async () => {
    const { prompt, scenario, warehouse } = get();
    set({ events: [], error: null, running: true, screen: 'running', artifacts: null, preview: null });

    try {
      await runPipeline(
        { prompt, scenario, warehouse },
        (ev: PipelineEvent) => {
          if (ev.type === 'log') {
            set((s) => ({ events: [...s.events, ev as LogEvent] }));
          } else if (ev.type === 'done') {
            set({ runId: ev.run_id, table: ev.table ?? null, meta: ev.meta ?? {}, running: false });
            setTimeout(() => {
              get().loadArtifacts();
              set({ screen: 'artifacts' });
            }, 400);
          } else if (ev.type === 'error') {
            set({ error: ev.message, running: false });
          }
        },
      );
    } catch (e: any) {
      set({ error: e?.message ?? 'Unknown error', running: false });
    }
  },

  loadArtifacts: async () => {
    const { runId } = get();
    if (!runId) return;
    try {
      const [a, p] = await Promise.all([fetchArtifacts(runId), fetchPreview(runId, 20)]);
      set({ artifacts: a.contents ?? {}, preview: p });
    } catch (e: any) {
      set({ error: e?.message ?? 'Failed to load artifacts' });
    }
  },
}));
