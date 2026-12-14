export interface User {
  is_admin: boolean;
  id: string;
  name: string;
  email: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  session_marker: string;
  token_type: string;
  expires_in: number;
}

export interface ToolResponse {
  id: string;
  name: string;
  description?: string | null;
  handler?: string | null;
  parameters?: Record<string, unknown>;
}

export interface AvailableToolResponse {
  id: string;
  name: string;
  description?: string | null;
  parameters: Record<string, unknown>;
}

export interface DocumentResponse {
  id: string;
  name: string;
  filename: string;
  file_path: string;
  mime_type?: string | null;
  size_bytes: number | null;
  status: string;
  file_type?: string;
  created_at: string;
}

export interface AIModelResponse {
  id: string;
  name: string;
  repo_id: string;
  filename: string;
  file_path: string;
  format: string;
  size_bytes?: number | null;
  quantization?: string | null;
  context_window?: number;
  status: string;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface LlamaServerStatusResponse {
  installed: boolean;
  message: string;
  server_path?: string | null;
  models: AIModelResponse[];
}

export interface ModelRuntimeStatus {
  running: boolean;
  ready: boolean;
  pid?: number | null;
  model_path?: string | null;
  model_name?: string | null;
  host: string;
  port: number;
  ctx_size: number;
  n_gpu_layers: number;
  threads?: number | null;
  n_cpu_moe?: number | null;
  mmap?: boolean | null;
  mlock?: boolean | null;
  cache_type_k?: string | null;
  cache_type_v?: string | null;
  base_url: string;
  health_url: string;
  uptime_seconds?: number | null;
}

export interface ActiveAgentRuntimeItem {
  id: string;
  agent_id: string;
  agent_name: string;
  agent_model?: string | null;
  status: string;
  thread_name?: string | null;
  started_at: string;
  last_heartbeat: string;
}

export interface AgentRuntimeStatus {
  capacity: number;
  running: boolean;
  scheduler_alive: boolean;
  loop_interval_seconds: number;
  active_agents_count: number;
  active_agents: ActiveAgentRuntimeItem[];
}

export interface RuntimeStatusResponse {
  network_mode: 'connected' | 'local-only';
  provider: 'llama.cpp' | 'gemini';
  model_runtime: ModelRuntimeStatus;
  agent_runtime: AgentRuntimeStatus;
}

export interface RuntimeOverviewResponse {
  llama_installed: boolean;
  llama_server_path?: string | null;
  model_runtime: ModelRuntimeStatus;
  agent_runtime?: AgentRuntimeStatus | null;
  active_agents_count: number;
  active_agents: ActiveAgentRuntimeItem[];
}

export interface ModelTestResponse {
  success: boolean;
  response: string;
  latency_ms: number;
  model?: string | null;
  usage?: Record<string, unknown>;
}

export interface RunningAgentResponse {
  id: string;
  agent_id: string;
  status: string;
  auto_restart: boolean;
  started_at: string;
  last_heartbeat: string;
  configuration?: string | null;
}

export type AgentTrigger = 'manual' | 'schedule' | 'onetime';

export interface Agent {
  id: string;
  owner_id: string;
  name: string;
  description?: string | null;
  instructions: string;
  model_id: string;
  model?: string | null;
  ai_model?: AIModelResponse | null;
  trigger: AgentTrigger;
  schedule?: string | null;
  next_run_at?: string | null;
  max_execution_time: number;
  max_tool_calls: number;
  concurrency: number;
  retries: number;
  is_running: boolean;
  created_at: string;
  updated_at: string;
  tools: ToolResponse[];
  documents: DocumentResponse[];
}

export interface AgentCreatePayload {
  name: string;
  description?: string;
  instructions: string;
  model_id: string;
  trigger?: AgentTrigger;
  schedule?: string | null;
  max_execution_time?: number;
  max_tool_calls?: number;
  concurrency?: number;
  retries?: number;
  tools?: string[];
  document_ids?: string[];
}

export interface AgentUpdatePayload {
  name?: string;
  description?: string | null;
  instructions?: string;
  model_id?: string | null;
  trigger?: AgentTrigger;
  schedule?: string | null;
  max_execution_time?: number;
  max_tool_calls?: number;
  concurrency?: number;
  retries?: number;
  tools?: string[];
  document_ids?: string[];
}

export interface AgentRunRequest {
  prompt?: string | null;
  conversation_id?: string | null;
  auto_restart?: boolean;
}

export interface RunContext {
  provider: "llama.cpp" | "gemini" | "custom";
  requested_model: string | null;
  models: string[];
  trigger: AgentTrigger;
  scheduled_for: string | null;
  instruction_revision: string;
  execution_status: string;
}

export interface AgentRunResponse {
  run_context: RunContext | null;
  error?: string | null;
  execution_id: string;
  agent_id: string;
  status: string;
  response: string;
  tool_calls: Array<{
    name?: string;
    arguments?: Record<string, unknown>;
    result?: unknown;
    status?: string;
  }>;
  completed_at: string;
}

export interface AgentStopResponse {
  execution_id?: string | null;
  agent_id: string;
  status: string;
  message: string;
  stopped_at: string;
}

export interface AgentStreamEvent {
  action_id?: string | null;
  skipped_events?: number;
  truncated?: boolean;
  details_omitted?: boolean;
  run_context?: RunContext;
  execution_id?: string;
  type:
    | 'agent_started'
    | 'reasoning_step'
    | 'model_output'
    | 'tool_call'
    | 'tool_result'
    | 'agent_done_signal'
    | 'completed'
    | 'error'
    | 'ping';
  step?: number;
  agent_id?: string;
  agent_name?: string;
  provider?: string;
  tools?: string[];
  prompt?: string;
  content?: string;
  tool?: string;
  arguments?: Record<string, unknown>;
  call_index?: number;
  result?: unknown;
  status?: string;
  message?: string;
  response?: string;
  tool_calls?: Array<{
    name?: string;
    arguments?: Record<string, unknown>;
    result?: unknown;
    status?: string;
  }>;
  tool_call_count?: number;
  step_count?: number;
  elapsed_seconds?: number;
  error?: string;
  timestamp?: string;
  [key: string]: unknown;
}

export interface SettingsData {
  company_name: string;
  max_concurrent_agent_limit: number;
  api_url: string;
  environment: string;
  default_timeout_seconds: number;
  maintenance_mode: boolean;
  is_testing: boolean;
  extra_values?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface SettingsResponse {
  id: string;
  key: string;
  data: SettingsData;
  created_at: string;
  updated_at: string;
}

export interface SettingsUpdatePayload {
  company_name?: string;
  max_concurrent_agent_limit?: number;
  api_url?: string;
  environment?: string;
  default_timeout_seconds?: number;
  maintenance_mode?: boolean;
  is_testing?: boolean;
  extra_values?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface AgentActionRecord {
  run_context: RunContext | null;
  id: string;
  agent_id?: string | null;
  agent_name?: string | null;
  execution_id?: string | null;
  prompt?: string | null;
  final_output: string;
  status: string;
  tool_calls_count: number;
  tool_calls?: Array<{
    name?: string;
    arguments?: Record<string, unknown>;
    result?: unknown;
    status?: string;
  }> | null;
  execution_time_seconds?: number | null;
  created_at: string;
}

export interface AgentOutput {
  id: string;
  agent_id?: string | null;
  agent_name?: string | null;
  execution_id?: string | null;
  action_id?: string | null;
  title: string;
  output_type: string;
  file_path?: string | null;
  file_size?: number | null;
  mime_type?: string | null;
  content_preview?: string | null;
  created_at: string;
}

export interface AgentOutputPreview {
  id: string;
  title: string;
  output_type: string;
  file_path?: string | null;
  file_size?: number | null;
  mime_type?: string | null;
  content?: string | null;
  is_binary: boolean;
}
