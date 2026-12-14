import { runAgentStream } from './agent-stream';
import { apiClient } from './client';
import {
  Agent,
  AgentCreatePayload,
  AgentUpdatePayload,
  AgentRunResponse,
  AgentStopResponse,
  AvailableToolResponse,
  DocumentResponse,
  AgentActionRecord,
} from './types';

export const agentsApi = {
  getAgents: async (skip = 0, limit = 100): Promise<Agent[]> => {
    const response = await apiClient.get<Agent[]>('/agents/', {
      params: { skip, limit },
    });
    return response.data;
  },

  getAgent: async (id: string): Promise<Agent> => {
    const response = await apiClient.get<Agent>(`/agents/${id}`);
    return response.data;
  },

  createAgent: async (payload: AgentCreatePayload): Promise<Agent> => {
    const response = await apiClient.post<Agent>('/agents/', payload);
    return response.data;
  },

  updateAgent: async (id: string, payload: AgentUpdatePayload): Promise<Agent> => {
    const response = await apiClient.patch<Agent>(`/agents/${id}`, payload);
    return response.data;
  },

  deleteAgent: async (id: string): Promise<void> => {
    await apiClient.delete(`/agents/${id}`);
  },

  getTools: async (): Promise<AvailableToolResponse[]> => {
    const response = await apiClient.get<AvailableToolResponse[]>('/agents/tools');
    return response.data;
  },

  runAgent: async (
    id: string,
    prompt?: string | null,
    conversation_id?: string | null,
    auto_restart = true
  ): Promise<AgentRunResponse> => {
    const response = await apiClient.post<AgentRunResponse>(`/agents/${id}/run`, {
      prompt: prompt ? prompt.trim() : null,
      conversation_id: conversation_id || null,
      auto_restart,
    });
    return response.data;
  },

  runAgentStream,

  getExecution: async (id: string, executionId: string, signal: AbortSignal) => {
    const response = await apiClient.get<{ execution_id: string; status: string; action_id: string | null }>(
      `/agents/${id}/executions/${encodeURIComponent(executionId)}`, { signal, timeout: 8000 },
    );
    return response.data;
  },

  stopAgent: async (id: string, execution_id: string): Promise<AgentStopResponse> => {
    const response = await apiClient.post<AgentStopResponse>(`/agents/${id}/stop`, { execution_id });
    return response.data;
  },

  getRunningAgents: async (): Promise<Agent[]> => {
    const response = await apiClient.get<Agent[]>('/agents/running');
    return response.data;
  },

  getAgentDocuments: async (id: string): Promise<DocumentResponse[]> => {
    const response = await apiClient.get<DocumentResponse[]>(`/agents/${id}/documents`);
    return response.data;
  },

  getAgentThreadStatus: async (id: string): Promise<{
    agent_id: string;
    is_running: boolean;
    is_alive: boolean;
    execution_id?: string;
    status: string;
    thread_name?: string | null;
    started_at?: string | null;
    task_prompt?: string | null;
  }> => {
    const response = await apiClient.get(`/agents/${id}/thread-status`);
    return response.data;
  },

  getAgentActions: async (id: string, limit: number = 50, action_id?: string): Promise<AgentActionRecord[]> => {
    const response = await apiClient.get<AgentActionRecord[]>(`/agents/${id}/actions`, {
      params: { limit, action_id },
    });
    return response.data;
  },

  getLatestActions: async (limit: number = 50): Promise<AgentActionRecord[]> => {
    const response = await apiClient.get<AgentActionRecord[]>('/agents/actions/latest', {
      params: { limit },
    });
    return response.data;
  },
};

