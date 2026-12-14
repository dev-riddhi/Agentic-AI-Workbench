import { apiClient } from './client';

export interface ChatMessage {
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp?: string;
  latency_ms?: number;
  interrupted?: boolean;
  turn_id?: string;
  status?: 'pending' | 'completed' | 'interrupted' | 'failed' | 'unconfirmed';
}

export interface ConversationResponse {
  id: string;
  user_id: string;
  model_id: string | null;
  model_name?: string | null;
  agent_id?: string | null;
  title: string | null;
  messages: ChatMessage[];
  revision: number;
  active_turn_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationSummary {
  id: string;
  model_id: string | null;
  model_name?: string | null;
  title: string | null;
  message_count: number;
  last_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatCreatePayload {
  model_id: string;
  title?: string;
  initial_message?: string;
  system_prompt?: string;
}

export interface SendMessagePayload {
  turn_id: string;
  expected_revision: number;
  message: string;
  system_prompt?: string;
  temperature?: number;
  max_tokens?: number;
}

export interface StreamMessageOptions {
  conversationId: string;
  payload: SendMessagePayload;
  onToken: (token: string) => void;
  signal?: AbortSignal;
}

export const chatApi = {
  listConversations: async (modelId?: string): Promise<ConversationSummary[]> => {
    const response = await apiClient.get<ConversationSummary[]>('/chat/', {
      params: modelId ? { model_id: modelId } : undefined,
    });
    return response.data;
  },

  createConversation: async (payload: ChatCreatePayload): Promise<ConversationResponse> => {
    const response = await apiClient.post<ConversationResponse>('/chat/', payload);
    return response.data;
  },

  getConversation: async (id: string, signal?: AbortSignal): Promise<ConversationResponse> => {
    const response = await apiClient.get<ConversationResponse>(`/chat/${id}`, { signal, timeout: 8000 });
    return response.data;
  },

  deleteConversation: async (id: string): Promise<{ success: boolean; id: string }> => {
    const response = await apiClient.delete<{ success: boolean; id: string }>(`/chat/${id}`);
    return response.data;
  },

  sendMessage: async (conversationId: string, payload: SendMessagePayload): Promise<ConversationResponse> => {
    const response = await apiClient.post<ConversationResponse>(`/chat/${conversationId}/messages`, payload);
    return response.data;
  },

  streamMessage: async ({
    conversationId,
    payload,
    onToken,
    signal,
  }: StreamMessageOptions): Promise<ConversationResponse> => {
    const origin = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
    const token = localStorage.getItem('access_token');
    const response = await fetch(`${origin}/chat/${conversationId}/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
      signal,
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(typeof body?.detail === 'string' ? body.detail : `Message failed (${response.status})`);
    }
    if (!response.body) throw new Error('Chat stream unavailable.');
    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8', { fatal: true });
    let buffer = '';
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) throw new Error('Chat disconnected before the reply was confirmed.');
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';
        for (const line of lines) {
          if (!line.startsWith('data:')) continue;
          const data = line.slice(5).trim();
          if (data === '[DONE]') throw new Error('Missing saved reply.');
          const event = JSON.parse(data);
          if (event.turn_id !== payload.turn_id) throw new Error('Unexpected reply ID.');
          if (event.error) throw new Error(event.error);
          if (event.token) onToken(event.token);
          if (event.done && event.conversation?.id === conversationId &&
              event.conversation.messages.some((m: ChatMessage) =>
                m.turn_id === payload.turn_id && m.role === 'assistant')) return event.conversation;
        }
      }
    } finally {
      await reader.cancel().catch(() => {});
    }
  },
};
