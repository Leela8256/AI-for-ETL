export type LogEvent = {
  type: 'log';
  tag: 'INIT' | 'FETCH' | 'CLEAN' | 'GEN' | 'TEST' | 'DONE' | string;
  text: string;
  sub?: string;
  run_id?: string;
};

export type DoneEvent = {
  type: 'done';
  run_id: string;
  table?: string;
  meta?: Record<string, any>;
};

export type ErrorEvent = {
  type: 'error';
  message: string;
  run_id?: string;
};

export type PipelineEvent = LogEvent | DoneEvent | ErrorEvent;

export type RunRequest = {
  prompt: string;
  scenario: string;
  warehouse: string;
};

export type Artifacts = {
  run_id: string;
  files: string[];
  contents: Record<string, string>;
};

export type Preview = {
  run_id: string;
  table?: string;
  count?: number;
  rows?: unknown[][];
  error?: string;
};
