import type { PipelineEvent, RunRequest } from './types';

const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

/** Stream SSE events from POST /run. EventSource only supports GET, so we parse manually. */
export async function runPipeline(
  req: RunRequest,
  onEvent: (ev: PipelineEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API}/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
    signal,
  });

  if (!response.ok || !response.body) {
    throw new Error(`run failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // ── FIX: sse-starlette sends \r\n\r\n but the original parser
    //         only checked for \n\n, so events were never parsed
    //         in the browser. Normalize first.
    buffer = buffer.replace(/\r\n/g, '\n');

    // Process complete SSE messages (separated by blank line).
    let idx;
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const chunk = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const dataLine = chunk
        .split('\n')
        .filter((l) => l.startsWith('data:'))
        .map((l) => l.slice(5).trimStart())
        .join('\n');
      if (!dataLine) continue;
      try {
        onEvent(JSON.parse(dataLine) as PipelineEvent);
      } catch {
        // Ignore heartbeats and malformed chunks.
      }
    }
  }
}

export async function fetchArtifacts(runId: string) {
  const r = await fetch(`${API}/runs/${runId}/artifacts`);
  if (!r.ok) throw new Error(`artifacts ${r.status}`);
  return r.json();
}

export async function fetchPreview(runId: string, limit = 20) {
  const r = await fetch(`${API}/runs/${runId}/preview?limit=${limit}`);
  if (!r.ok) throw new Error(`preview ${r.status}`);
  return r.json();
}

export async function fetchHealth() {
  try {
    const r = await fetch(`${API}/health`);
    return await r.json();
  } catch {
    return { status: 'down' };
  }
}
