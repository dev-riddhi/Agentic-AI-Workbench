import type { AgentStreamEvent } from './types';

const idleLimit = 20_000;
const maxFrame = 1024 * 1024;

export async function runAgentStream({ id, prompt, onEvent, signal }: {
  id: string;
  prompt: string | null;
  onEvent: (event: AgentStreamEvent) => void;
  signal: AbortSignal;
}) {
  const origin = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
  const token = localStorage.getItem('access_token');
  const idle = new AbortController();
  const expire = () => idle.abort();
  let timer = setTimeout(expire, idleLimit);

  try {
    const response = await fetch(`${origin}/agents/${id}/run/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ prompt }),
      signal: AbortSignal.any([signal, idle.signal]),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(typeof body?.detail === 'string' ? body.detail : `Request failed (${response.status})`);
    }
    if (!response.body) throw new Error('Agent stream unavailable.');

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8', { fatal: true });
    let buffer = '';
    let executionId: string | undefined;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      if (buffer.length > maxFrame) throw new Error('Agent stream frame too large.');

      for (const line of lines) {
        if (line.length > maxFrame) throw new Error('Agent stream frame too large.');
        const trimmed = line.trim();
        if (!trimmed) continue;
        clearTimeout(timer);
        timer = setTimeout(expire, idleLimit);
        if (trimmed.startsWith(':')) {
          onEvent({ type: 'ping' });
          continue;
        }
        if (!trimmed.startsWith('data:')) continue;
        const payload = trimmed.slice(5).trim();
        if (payload === '[DONE]') throw new Error('Stream closed without a run outcome.');
        const event = JSON.parse(payload) as AgentStreamEvent;
        if (event.type === 'agent_started') executionId = event.execution_id;
        if (event.execution_id && executionId && executionId !== event.execution_id) {
          throw new Error('Run identity changed during the stream.');
        }
        onEvent(event);
        // The terminal event is authoritative even if the transport closes before [DONE].
        if (event.type === 'completed' || event.type === 'error') return;
      }
    }
    throw new Error('Stream closed without a run outcome.');
  } catch (error) {
    if (idle.signal.aborted) throw new Error('No stream updates for 20 seconds.');
    throw error;
  } finally {
    clearTimeout(timer);
    idle.abort();
  }
}
