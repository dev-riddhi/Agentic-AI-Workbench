"use client";

import React, { useState, useEffect, use } from 'react';
import Link from 'next/link';
import { useTools } from '@/lib/use-tools';
import { useRuntime } from '@/context/runtime-context';
import { useSearchParams } from 'next/navigation';
import {
  Bot,
  ArrowLeft,
  Square,
  Wrench,
  FileText,
  Settings,
  AlertCircle,
  Play,
  Copy,
  Check,
  ChevronDown,
  ChevronRight,
  Terminal,
  ExternalLink,
  Activity,
  CheckCircle2,
  RotateCw,
  FolderDown,
  Download,
  FileSpreadsheet,
  FileCode2,
  Presentation,
  Save,
} from 'lucide-react';
import { ExecutionCheck, pendingExecution, useExecutionCheck } from '@/components/execution-check';
import { RunSummary } from '@/components/run-context';
import { Agent, AIModelResponse, DocumentResponse, AgentTrigger, AgentActionRecord, AgentOutput } from '@/lib/api/types';
import { agentsApi } from '@/lib/api/agents';
import { modelsApi } from '@/lib/api/models';
import { documentsApi } from '@/lib/api/documents';
import { outputsApi } from '@/lib/api/outputs';
import { parseUTCDate } from '@/lib/utils/date';
import { useToast } from '@/context/toast-context';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';


interface ChatMessage {
  id: string;
  role: 'user' | 'agent' | 'system';
  content: string;
  timestamp: string;
  toolCalls?: Array<{ name?: string; arguments?: Record<string, unknown>; result?: unknown; status?: string }>;
  status?: string;
  latencyMs?: number;
}

const STEP_STAGES = [
  { key: 'started', label: 'Agent Started' },
  { key: 'reasoning', label: 'Model Reasoning' },
  { key: 'tool', label: 'Executing Tool' },
  { key: 'done', label: 'Execution Finished' },
];

export default function AgentWorkspacePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const { tools: availableTools, categories, loadingTools } = useTools();
  const { status: runtime } = useRuntime();
  const { toast, confirm } = useToast();
  const searchParams = useSearchParams();
  const initialTab = searchParams.get('tab');

  const [activeTab, setActiveTab] = useState<'chat' | 'config' | 'tools' | 'knowledge' | 'actions' | 'outputs'>(
    initialTab === 'config' || initialTab === 'tools' || initialTab === 'knowledge' || initialTab === 'actions' || initialTab === 'outputs'
      ? initialTab
      : 'chat'
  );

  const [actions, setActions] = useState<AgentActionRecord[]>([]);
  const [isLoadingActions, setIsLoadingActions] = useState(true);

  const [agentOutputs, setAgentOutputs] = useState<AgentOutput[]>([]);
  const [isLoadingOutputs, setIsLoadingOutputs] = useState(true);
  const [downloadingOutputId, setDownloadingOutputId] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    if (activeTab === 'actions') {
      agentsApi.getAgentActions(id)
        .then(data => { if (active) setActions(data); })
        .catch(() => { if (active) toast.error("Could not load run history."); })
        .finally(() => { if (active) setIsLoadingActions(false); });
    }
    return () => { active = false; };
  }, [id, activeTab, reload, toast]);

  useEffect(() => {
    let active = true;
    outputsApi.getOutputs({ agent_id: id })
      .then(data => { if (active) setAgentOutputs(data); })
      .catch(() => { if (active) toast.error("Could not load outputs."); })
      .finally(() => { if (active) setIsLoadingOutputs(false); });
    return () => { active = false; };
  }, [id, reload, toast]);

  const handleDownloadOutput = async (out: AgentOutput) => {
    setDownloadingOutputId(out.id);
    try {
      let targetName = out.title;
      if (out.file_path) {
        const parts = out.file_path.replace(/\\/g, '/').split('/');
        const realFileName = parts[parts.length - 1];
        if (realFileName && realFileName.includes('.')) {
          targetName = out.title?.includes('.') ? out.title : realFileName;
        }
      }
      await outputsApi.downloadOutput(out.id, targetName, out.output_type);
      toast.success(`Download started for ${targetName || out.title}`);
    } catch {
      toast.error('Download failed. The file may no longer be available on the server.');
    } finally {
      setDownloadingOutputId(null);
    }
  };


  const [agent, setAgent] = useState<Agent | null>(null);
  const [models, setModels] = useState<AIModelResponse[]>([]);
  const [allDocs, setAllDocs] = useState<DocumentResponse[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);

  // Chat & Execution States
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'm-welcome',
      role: 'agent',
      content: 'Enter a task to start a run. Check the current provider and enabled tools before submitting.',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    },
  ]);
  const [prompt, setPrompt] = useState('');
  const [streaming, setStreaming] = useState(false);
  const { check, setCheck, watching } = useExecutionCheck(id, setReload);
  const isExecuting = streaming || !!watching;
  const [stopId, setStopId] = useState<string | null>(null);
  const [currentStep, setCurrentStep] = useState<string>('idle');
  const [activeExecutionId, setActiveExecutionId] = useState<string | null>(null);
  const targetId = activeExecutionId || watching;
  const stopping = !!targetId && (targetId === stopId || check?.status === 'cancelling');
  const [liveStatusDetail, setLiveStatusDetail] = useState<string>('');
  const [lastHeartbeat, setLastHeartbeat] = useState<string | null>(null);
  const abortControllerRef = React.useRef<AbortController | null>(null);
  const [expandedToolCalls, setExpandedToolCalls] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Inline Configuration Form State
  const [configName, setConfigName] = useState('');
  const [configDesc, setConfigDesc] = useState('');
  const [configInstructions, setConfigInstructions] = useState('');
  const [configModelId, setConfigModelId] = useState('');
  const [configTools, setConfigTools] = useState<string[]>([]);
  const [configTrigger, setConfigTrigger] = useState<AgentTrigger>('manual');
  const [configSchedule, setConfigSchedule] = useState('');
  const [configMaxExecutionTime, setConfigMaxExecutionTime] = useState(15);
  const [configMaxToolCalls, setConfigMaxToolCalls] = useState(40);
  const [configConcurrency, setConfigConcurrency] = useState(1);
  const [configRetries, setConfigRetries] = useState(3);
  const [configSaveSuccess, setConfigSaveSuccess] = useState(false);
  const [isSavingConfig, setIsSavingConfig] = useState(false);
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [savedAtTimestamp, setSavedAtTimestamp] = useState<string | null>(null);
  const [headerUpdatedFlash, setHeaderUpdatedFlash] = useState(false);

  // Active Tool Category Filter for Tools Tab
  const [activeToolCategory, setActiveToolCategory] = useState<string>('all');

  useEffect(() => {
    let active = true;

    Promise.allSettled([
      agentsApi.getAgent(id),
      modelsApi.getModels(),
      documentsApi.getDocuments(),
    ]).then(([agentRes, modelsRes, docsRes]) => {
      if (!active) return;

      let loadedAgent: Agent | null = null;
      if (agentRes.status === 'fulfilled' && agentRes.value) {
        loadedAgent = agentRes.value;
        setAgent(loadedAgent);
        setConfigName(loadedAgent.name);
        setConfigDesc(loadedAgent.description || '');
        setConfigInstructions(loadedAgent.instructions);
        setConfigModelId(loadedAgent.model_id || '');
        setConfigTools(loadedAgent.tools?.map((t) => t.name) || []);
        setConfigTrigger(loadedAgent.trigger || 'manual');
        setConfigSchedule(loadedAgent.schedule || '');
        setConfigMaxExecutionTime(loadedAgent.max_execution_time ?? 15);
        setConfigMaxToolCalls(loadedAgent.max_tool_calls ?? 40);
        setConfigConcurrency(loadedAgent.concurrency ?? 1);
        setConfigRetries(loadedAgent.retries ?? 3);
      } else {
        setNotFound(true);
      }

      if (modelsRes.status === 'fulfilled') {
        const availableModels = modelsRes.value || [];
        setModels(availableModels);
        if (availableModels.length > 0) {
          if (!loadedAgent || !availableModels.some((m) => m.id === loadedAgent?.model_id)) {
            setConfigModelId(availableModels[0].id);
          }
        }
      }
      if (docsRes.status === 'fulfilled') {
        setAllDocs(docsRes.value || []);
      }


      // Resume by exact identity. Never replay a POST on reload.
      const pending = pendingExecution(id);
      if (pending) {
        setCheck({ id: pending, status: 'checking' });
      } else if (loadedAgent) {
        agentsApi.getAgentThreadStatus(id).then(status => {
          if (!active || abortControllerRef.current) return;
          if (status.is_running && status.execution_id) {
            setCheck({ id: status.execution_id, status: status.status });
          }
        }).catch(() => {});
      }

      setIsLoading(false);
    });

    return () => {
      active = false;
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
    };
  }, [id, setCheck]);


  const toggleToolCallAccordion = (key: string) => {
    setExpandedToolCalls((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const copyToClipboard = (text: string, msgId: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(msgId);
    toast.info('Message content copied to clipboard.', 'Copied');
    setTimeout(() => setCopiedId(null), 2000);
  };

  // Execute Agent Prompt via Real-time Server-Sent Events (SSE) stream with Keep-Alive
  const handleSendPrompt = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (isExecuting || abortControllerRef.current) return;
    setCheck(null);
    setStopId(null);
    setLastHeartbeat(null);
    let executionId: string | undefined;

    const userText = prompt.trim();
    setPrompt('');

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: userText || 'Manual Run (Default Agent Instructions)',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    const agentMsgId = `ag-${Date.now()}`;
    const initialAgentMsg: ChatMessage = {
      id: agentMsgId,
      role: 'agent',
      content: 'Connecting to agent runtime event stream...',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      toolCalls: [],
      status: 'running',
    };

    setMessages((prev) => [...prev, userMsg, initialAgentMsg]);
    setStreaming(true);
    setCurrentStep('started');
    setLiveStatusDetail('Connecting to runtime...');

    const startTime = performance.now();
    const abortController = new AbortController();
    abortControllerRef.current = abortController;

    const liveToolCalls: Array<{ name?: string; arguments?: Record<string, unknown>; result?: unknown; status?: string }> = [];

    try {
      await agentsApi.runAgentStream({
        id,
        prompt: userText || null,
        signal: abortController.signal,
        onEvent: (event) => {
          if (abortController.signal.aborted) return;
          if (event.type === 'ping') {
            setLastHeartbeat(new Date().toLocaleTimeString());
            return;
          }

          if (event.type === 'agent_started') {
            executionId = event.execution_id;
            if (executionId) pendingExecution(id, executionId);
            setActiveExecutionId(executionId ?? null);
            setCurrentStep('started');
            setLiveStatusDetail(`Agent started on ${event.provider || 'local model'}`);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === agentMsgId
                  ? { ...m, content: `Agent '${event.agent_name || 'Agent'}' initialized. Executing instructions...` }
                  : m
              )
            );
          } else if (event.type === 'reasoning_step') {
            setCurrentStep('reasoning');
            setLiveStatusDetail(`Turn #${event.step || 1}: Querying model turn...`);
          } else if (event.type === 'model_output') {
            if (event.content && !event.content.includes('"action": "call_tool"')) {
              setMessages((prev) =>
                prev.map((m) => (m.id === agentMsgId ? { ...m, content: event.content || '' } : m))
              );
            }
          } else if (event.type === 'tool_call') {
            setCurrentStep('tool');
            setLiveStatusDetail(`Invoking tool: ${event.tool}`);
            liveToolCalls.push({
              name: event.tool,
              arguments: event.arguments,
              status: 'invoking',
            });
            setMessages((prev) =>
              prev.map((m) => (m.id === agentMsgId ? { ...m, toolCalls: [...liveToolCalls] } : m))
            );
          } else if (event.type === 'tool_result') {
            setCurrentStep('tool');
            setLiveStatusDetail(`Tool finished: ${event.tool} (${event.status || 'success'})`);
            const idx = liveToolCalls.findIndex(
              (tc) => tc.name === event.tool && tc.status === 'invoking'
            );
            if (idx !== -1) {
              liveToolCalls[idx] = {
                ...liveToolCalls[idx],
                result: event.result,
                status: event.status || 'success',
              };
            } else {
              liveToolCalls.push({
                name: event.tool,
                result: event.result,
                status: event.status || 'success',
              });
            }
            setMessages((prev) =>
              prev.map((m) => (m.id === agentMsgId ? { ...m, toolCalls: [...liveToolCalls] } : m))
            );
          } else if (event.type === 'error' || event.type === 'completed') {
            const elapsed = Math.round(performance.now() - startTime);
            const success = event.type === 'completed';
            const savedId = event.execution_id || executionId;
            const warnings = [
              event.skipped_events ? 'Some live updates were skipped.' : '',
              event.details_omitted ? 'Large details omitted from the live view.' : '',
              event.truncated ? 'Only part of the answer is available here.' : '',
            ].filter(Boolean);
            if (savedId && event.action_id) {
              pendingExecution(id, null);
              setCheck({ id: savedId, status: event.status || event.type, actionId: event.action_id });
            } else if (savedId) {
              setCheck({ id: savedId, status: 'checking' });
            }
            setCurrentStep(success ? 'done' : 'idle');
            setLiveStatusDetail(success ? 'Completed' : event.status === 'cancelled' ? 'Cancelled' : 'Run ended');
            const content = Array.from(new Set([event.error, event.response, ...warnings].filter(Boolean))).join('\n\n');
            setMessages(prev => prev.map(message => message.id === agentMsgId ? {
              ...message, status: success ? 'completed' : 'failed', latencyMs: elapsed,
              content: content || (success ? 'Run completed.' : 'Run failed.'),
              toolCalls: event.tool_calls || [],
            } : message));
            setReload(v => v + 1);
          }
        },
      });
    } catch (err: unknown) {
      if (!abortController.signal.aborted) {
        if (executionId) setCheck({ id: executionId, status: 'checking' });
        setCurrentStep('idle');
        setLiveStatusDetail('Stream disconnected');
        const detail = err instanceof Error ? err.message : 'Stream unavailable.';
        const content = executionId ? 'Live updates stopped. Use the run status above to check the outcome.'
          : detail + ' Check run history before submitting again.';
        setMessages(prev => prev.map(message => message.id === agentMsgId
          ? { ...message, content, status: 'disconnected', toolCalls: [] } : message));
      }
    } finally {
      if (abortControllerRef.current === abortController) {
        setStreaming(false);
        abortControllerRef.current = null;
        setActiveExecutionId(null);
        setLastHeartbeat(null);
      }
    }
  };

  // Keyboard shortcut Ctrl + Enter to dispatch
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      handleSendPrompt();
    }
  };

  // Keep reading until the server confirms the outcome. A stale stop must never target a newer run.
  const handleStopExecution = async () => {
    if (!targetId || stopping) return;
    setStopId(targetId);
    try {
      await agentsApi.stopAgent(id, targetId);
    } catch {
      setStopId(previous => previous === targetId ? null : previous);
      toast.error('Stop could not be confirmed. Check the run status.');
    }
  };

  // Save Inline Configuration
  const handleSaveConfig = async (e?: React.FormEvent) => {
    if (e) {
      e.preventDefault();
    }

    if (!configName.trim()) {
      toast.error('Agent designation (name) cannot be empty.', 'Validation Error');
      return;
    }
    if (!configInstructions.trim()) {
      toast.error('System instructions and reasoning directives cannot be empty.', 'Validation Error');
      return;
    }

    setIsSavingConfig(true);
    setSaveStatus('saving');

    const targetModelId =
      configModelId ||
      (models.length > 0 ? models[0].id : agent?.model_id) ||
      undefined;

    const payload = {
      name: configName.trim(),
      description: configDesc.trim() || null,
      instructions: configInstructions.trim(),
      model_id: targetModelId,
      tools: configTools,
      trigger: configTrigger,
      schedule: (configTrigger === 'schedule' || configTrigger === 'onetime')
        ? (configSchedule.trim() || null)
        : null,
      max_execution_time: Number(configMaxExecutionTime) || 15,
      max_tool_calls: Number(configMaxToolCalls) || 40,
      concurrency: Number(configConcurrency) || 1,
      retries: Number(configRetries) || 0,
    };

    try {
      const updated = await agentsApi.updateAgent(id, payload);
      setAgent(updated);

      // Synchronize local form inputs with updated backend agent
      setConfigName(updated.name);
      setConfigDesc(updated.description || '');
      setConfigInstructions(updated.instructions);
      setConfigModelId(updated.model_id || '');
      setConfigTools(updated.tools?.map((t) => t.name) || []);
      setConfigTrigger(updated.trigger || 'manual');
      setConfigSchedule(updated.schedule || '');
      setConfigMaxExecutionTime(updated.max_execution_time ?? 15);
      setConfigMaxToolCalls(updated.max_tool_calls ?? 40);
      setConfigConcurrency(updated.concurrency ?? 1);
      setConfigRetries(updated.retries ?? 3);

      const timestamp = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
      setSavedAtTimestamp(timestamp);
      setSaveStatus('saved');
      setConfigSaveSuccess(true);
      setHeaderUpdatedFlash(true);

      toast.success(`Agent "${updated.name}" parameters saved and persisted.`, 'Agent Details Saved');

      setTimeout(() => {
        setHeaderUpdatedFlash(false);
      }, 3500);

      setTimeout(() => {
        setSaveStatus('idle');
        setConfigSaveSuccess(false);
      }, 4000);
    } catch (err: unknown) {
      setSaveStatus('error');
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Failed to update configuration in database.';
      toast.error(typeof detail === 'string' ? detail : JSON.stringify(detail), 'Update Failed');
      setTimeout(() => setSaveStatus('idle'), 3500);
    } finally {
      setIsSavingConfig(false);
    }
  };

  // Toggle Tool in Tools Tab
  const [savingTool, setSavingTool] = useState(false);
  const handleToggleTool = async (toolName: string) => {
    if (savingTool) return;
    setSavingTool(true);
    const nextTools = configTools.includes(toolName)
      ? configTools.filter((t) => t !== toolName)
      : [...configTools, toolName];

    try {
      const updated = await agentsApi.updateAgent(id, { tools: nextTools });
      setAgent(updated);
      setConfigTools(nextTools);
      toast.info(`Tool "${toolName}" ${nextTools.includes(toolName) ? 'granted' : 'revoked'}.`, 'Permissions Updated');
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Failed to update tool permissions';
      toast.error(detail, 'Update Failed');
    } finally {
      setSavingTool(false);
    }
  };

  // Unlink Document
  const handleUnlinkDoc = async (docId: string, docName?: string) => {
    if (!agent) return;
    const ok = await confirm({
      title: 'Unlink Document',
      message: `Unlink "${docName || 'document'}" from this agent? The document remains safely stored in Documents.`,
      confirmText: 'Yes, Unlink',
      cancelText: 'Cancel',
      danger: true,
    });
    if (!ok) return;

    const nextDocIds = (agent.documents || [])
      .filter((d) => d.id !== docId)
      .map((d) => d.id);
    try {
      const updated = await agentsApi.updateAgent(id, { document_ids: nextDocIds });
      setAgent(updated);
      toast.success('Document unlinked from agent context.', 'Unlinked');
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Failed to unlink document.';
      toast.error(detail, 'Error');
    }
  };

  // Link Document
  const handleLinkDoc = async (doc: DocumentResponse) => {
    if (!agent) return;
    const nextDocIds = [...(agent.documents || []).map((d) => d.id), doc.id];
    try {
      const updated = await agentsApi.updateAgent(id, { document_ids: nextDocIds });
      setAgent(updated);
      toast.success(`Attached "${doc.name}" to agent context.`, 'Knowledge Attached');
    } catch (err: unknown) {
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
        'Failed to attach document.';
      toast.error(detail, 'Error');
    }
  };

  if (isLoading) {
    return (
      <div className="h-96 flex flex-col items-center justify-center gap-3">
        <div className="w-8 h-8 border-2 border-cyan-500 border-t-transparent rounded-full animate-spin" />
        <span className="text-xs font-mono text-zinc-500">Connecting to Mission Console...</span>
      </div>
    );
  }

  if (notFound || !agent) {
    return (
      <div className="p-12 text-center rounded-2xl glass-card space-y-4 max-w-lg mx-auto mt-12">
        <AlertCircle className="w-12 h-12 text-rose-400 mx-auto" />
        <h3 className="text-base font-bold text-zinc-900 dark:text-zinc-100">Agent Not Found in Database</h3>
        <p className="text-xs text-zinc-600 dark:text-zinc-400 leading-relaxed">
          This agent is unavailable. Check your access and connection.
        </p>
        <Link href="/agents">
          <Button variant="secondary" size="sm" className="gap-2">
            <ArrowLeft className="w-4 h-4" />
            <span>All agents</span>
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-5 pb-12">
      {/* Top Breadcrumb & Mission Header Card */}
      <div className="glass-card p-5 space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-start sm:items-center gap-3">
            <Link
              href="/agents"
              className="p-2.5 rounded-xl bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-100 hover:border-zinc-300 dark:hover:border-zinc-700 transition-colors shrink-0 shadow-xs"
            >
              <ArrowLeft className="w-4 h-4" />
            </Link>

            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-lg sm:text-xl font-bold text-zinc-900 dark:text-zinc-100">{agent.name}</h1>
                <Badge variant={isExecuting ? 'active' : 'offline'}>
                  {isExecuting ? 'Worker Active' : 'Standby'}
                </Badge>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-50 dark:bg-cyan-500/10 text-cyan-700 dark:text-cyan-400 border border-cyan-200 dark:border-cyan-500/25">
                  {agent.model || agent.ai_model?.name || 'Local GGUF'}
                </span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-zinc-100 dark:bg-zinc-800/80 text-zinc-700 dark:text-zinc-300 border border-zinc-200 dark:border-zinc-700/80 capitalize">
                  {agent.trigger === 'onetime' ? 'one-time' : (agent.trigger || 'manual')}
                </span>
                {agent.schedule && (
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/25 hidden sm:inline">
                    {agent.schedule}
                  </span>
                )}
                {headerUpdatedFlash && (
                  <span className="text-[10px] font-mono px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-700 dark:text-emerald-300 border border-emerald-500/40 animate-pulse flex items-center gap-1 font-semibold">
                    <Check className="w-3 h-3 stroke-[3]" /> Details Updated Just Now
                  </span>
                )}
              </div>
              <p className="text-xs text-zinc-600 dark:text-zinc-400 mt-1 line-clamp-1 max-w-2xl">
                {agent.description || 'Autonomous agent connected to local runtime.'}
              </p>
            </div>
          </div>

          {/* Header Quick Controls */}
          <div className="flex items-center gap-2 shrink-0">
            {isExecuting ? (
              <Button
                variant="danger"
                size="sm"
                onClick={handleStopExecution}
                disabled={!targetId || stopping}
                className="gap-2 shadow-lg shadow-rose-500/10"
              >
                <Square className="w-3.5 h-3.5 fill-current" />
                <span>{stopping ? 'Stopping…' : 'Stop run'}</span>
              </Button>
            ) : (
              <Button
                variant="emerald"
                size="sm"
                onClick={() => {
                  setActiveTab('chat');
                  handleSendPrompt();
                }}
                disabled={isExecuting}
                className="gap-2 shadow-lg shadow-emerald-500/10"
              >
                <Play className="w-3.5 h-3.5 fill-current" />
                <span>Run Agent Now</span>
              </Button>
            )}
          </div>
        </div>

        {/* Tab Switcher Bar */}
        <div className="flex items-center justify-between border-t border-zinc-200 dark:border-zinc-800/80 pt-3">
          <div className="flex items-center gap-1.5 overflow-x-auto max-w-full">
            <button
              type="button"
              onClick={() => setActiveTab('chat')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                activeTab === 'chat'
                  ? 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/30 font-semibold'
                  : 'text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800/60'
              }`}
            >
              <Play className="w-3.5 h-3.5 fill-current" />
              <span>Run Agent</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('config')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                activeTab === 'config'
                  ? 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/30 font-semibold'
                  : 'text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800/60'
              }`}
            >
              <Settings className="w-3.5 h-3.5" />
              <span>Agent Details</span>
            </button>


            <button
              type="button"
              onClick={() => setActiveTab('tools')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                activeTab === 'tools'
                  ? 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/30 font-semibold'
                  : 'text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800/60'
              }`}
            >
              <Wrench className="w-3.5 h-3.5" />
              <span>Tools ({configTools.length})</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('knowledge')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                activeTab === 'knowledge'
                  ? 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/30 font-semibold'
                  : 'text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800/60'
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              <span>Knowledge ({agent.documents?.length || 0})</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('outputs')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                activeTab === 'outputs'
                  ? 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/30 font-semibold'
                  : 'text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800/60'
              }`}
            >
              <FolderDown className="w-3.5 h-3.5" />
              <span>Outputs ({agentOutputs.length})</span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('actions')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all cursor-pointer ${
                activeTab === 'actions'
                  ? 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/30 font-semibold'
                  : 'text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800/60'
              }`}
            >
              <Activity className="w-3.5 h-3.5" />
              <span>Action Traces</span>
            </button>
          </div>


          <div className="hidden lg:flex items-center gap-3 text-[11px] font-mono text-zinc-500">
            <span>Provider · {runtime?.provider ?? 'Unknown'}</span>
            <span>·</span>
            <span>Host: <strong className="text-zinc-700 dark:text-zinc-300">127.0.0.1:8000</strong></span>
          </div>
        </div>
      </div>

      {check && <ExecutionCheck agentId={id} check={check}
        retry={() => setCheck({ id: check.id, status: 'checking' })}/>}
      {stopping && streaming && <p role="status" className="wb-panel p-4 text-sm">
        Stop requested. Waiting for the worker to finish. An active tool may still complete.
      </p>}

      {/* TAB 1: RUN AGENT & LIVE EXECUTION MONITOR */}
      {activeTab === 'chat' && (
        <div className="space-y-6">
          {/* TOP SECTION: RUN AGENT ACTION CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-zinc-900/80 border border-zinc-200 dark:border-zinc-800 shadow-sm space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-zinc-200 dark:border-zinc-800/80 pb-3">
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-gradient-to-tr from-cyan-500/20 to-blue-500/20 border border-cyan-500/30 text-cyan-400">
                  <Play className="w-5 h-5 fill-cyan-400/30" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
                    Run Agent: {agent.name}
                    <span
                      className={`text-[10px] font-mono px-2 py-0.5 rounded-full border ${
                        isExecuting
                          ? 'bg-amber-500/10 border-amber-500/30 text-amber-300 animate-pulse'
                          : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
                      }`}
                    >
                      {stopping ? 'Stopping' : watching ? 'Checking run' : streaming ? 'Worker Running' : 'Standby'}
                    </span>
                  </h3>
                  <p className="text-xs text-zinc-600 dark:text-zinc-400">
                    Dispatch instructions to the agent runtime. Real-time events and keep-alive heartbeats stream directly below.
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2">
                {isExecuting ? (
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={handleStopExecution}
                    disabled={!targetId || stopping}
                    className="gap-2 px-4 shadow-lg shadow-rose-950/30"
                  >
                    <Square className="w-3.5 h-3.5 fill-current" />
                    <span>{stopping ? 'Stopping…' : 'Stop Execution'}</span>
                  </Button>
                ) : (
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => handleSendPrompt()}
                    disabled={isExecuting}
                    className="gap-2 px-5 shadow-lg shadow-cyan-950/30"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />
                    <span>Run Agent</span>
                  </Button>
                )}
              </div>
            </div>

            {/* Prompt input textarea */}
            <form onSubmit={handleSendPrompt} className="space-y-3">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <label className="font-semibold text-zinc-700 dark:text-zinc-300 flex items-center gap-2">
                    <span>Task Prompt</span>
                    <span className="text-[10px] font-normal px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-700 dark:text-cyan-300 border border-cyan-500/20 font-mono">
                      Optional
                    </span>
                  </label>
                  <span className="text-[11px] text-zinc-500">
                    Leave blank to execute using agent instructions
                  </span>
                </div>
                <div className="relative">
                  <textarea
                    rows={3}
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    onKeyDown={handleKeyDown}
                    disabled={isExecuting}
                    placeholder="Optional: Enter extra task instructions or prompt for this run (or press Ctrl+Enter to execute with default instructions)..."
                    className="w-full p-4 rounded-xl bg-zinc-50 dark:bg-zinc-950 border border-zinc-200 dark:border-zinc-800 text-xs sm:text-sm text-zinc-900 dark:text-zinc-100 placeholder:text-zinc-400 dark:placeholder:text-zinc-500 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 font-sans transition-colors resize-none disabled:opacity-50"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-zinc-500">
                <div className="flex items-center gap-3">
                  <span>Press <strong className="text-zinc-700 dark:text-zinc-300">Ctrl + Enter</strong> to execute</span>
                  <span>·</span>
                  <span>Model: <strong className="text-cyan-600 dark:text-cyan-400">{agent.ai_model?.name || agent.model || 'Local Model'}</strong></span>
                  <span>·</span>
                  <span>Max Tools: <strong className="text-zinc-700 dark:text-zinc-300">{agent.max_tool_calls || 40}</strong></span>
                </div>

                {prompt.trim() && !isExecuting && (
                  <button
                    type="button"
                    onClick={() => setPrompt('')}
                    className="text-[10px] text-zinc-400 hover:text-zinc-200 transition-colors cursor-pointer"
                  >
                    Clear Input
                  </button>
                )}
              </div>
            </form>
          </div>

          {/* Quick Agent Details Summary Card */}
          <div className="p-4 rounded-xl bg-white dark:bg-zinc-900/60 border border-zinc-200 dark:border-zinc-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs shadow-xs">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <span className="font-bold text-zinc-800 dark:text-zinc-200">Instructions:</span>
                <span className="text-zinc-600 dark:text-zinc-400 font-sans line-clamp-1 max-w-xl">
                  {agent.instructions || 'No custom instructions set.'}
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono text-zinc-500">
                <span>Trigger: <strong className="text-zinc-700 dark:text-zinc-300 capitalize">{agent.trigger || 'manual'}</strong></span>
                <span>·</span>
                <span>Configured model: <strong className="text-cyan-600 dark:text-cyan-400">{agent.ai_model?.name || agent.model || 'Local Model'}</strong></span>
                <span>·</span>
                <span>Tools Enabled: <strong className="text-zinc-700 dark:text-zinc-300">{configTools.length}</strong></span>
              </div>
            </div>

            <button
              type="button"
              onClick={() => setActiveTab('config')}
              className="px-3 py-1.5 rounded-lg bg-zinc-100 dark:bg-zinc-800 hover:bg-zinc-200 dark:hover:bg-zinc-700 text-zinc-700 dark:text-zinc-200 border border-zinc-200 dark:border-zinc-700 text-xs font-medium transition-colors cursor-pointer shrink-0 self-start sm:self-auto"
            >
              Edit Agent Details →
            </button>
          </div>

          <div className="p-6 rounded-2xl bg-white dark:bg-zinc-900/70 border border-zinc-200 dark:border-zinc-800 shadow-sm space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-zinc-200 dark:border-zinc-800/80 pb-3">
              <div className="flex items-center gap-2.5">
                <div className="w-2.5 h-2.5 rounded-full bg-cyan-400 animate-pulse" />
                <h3 className="text-sm font-bold text-zinc-900 dark:text-zinc-100 uppercase tracking-wide font-mono flex items-center gap-2">
                  What the Agent is Doing
                  {liveStatusDetail && !check && (

                    <span className="text-[11px] font-normal px-2.5 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/20 normal-case font-sans">
                      {liveStatusDetail}
                    </span>
                  )}
                </h3>
              </div>

              <div className="flex items-center gap-3 text-[11px] font-mono">
                {lastHeartbeat && (
                  <span className="text-zinc-400 flex items-center gap-1.5 px-2 py-0.5 rounded bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    keep-alive
                  </span>
                )}
                <span className="text-zinc-500">Real-Time Event Stream</span>
              </div>
            </div>

            {/* Pipeline Stage Tracker */}
            <div className="p-3.5 rounded-xl bg-zinc-50 dark:bg-zinc-950/80 border border-zinc-200 dark:border-zinc-800/80 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 sm:gap-3 text-xs font-mono">
                {STEP_STAGES.map((st, i) => {
                  const stepOrder: Record<string, number> = {
                    started: 0,
                    reasoning: 1,
                    tool: 2,
                    done: 3,
                  };
                  const currIdx = stepOrder[currentStep] ?? -1;
                  const isPassed = currentStep === 'done' || currIdx > i;
                  const isCurrent = currentStep === st.key;

                  return (
                    <div key={st.key} className="flex items-center gap-2">
                      <span
                        className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border transition-all ${
                          isCurrent
                            ? 'bg-cyan-500/20 border-cyan-500/40 text-cyan-300 font-bold shadow-sm shadow-cyan-500/20'
                            : isPassed
                            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                            : 'bg-zinc-100 dark:bg-zinc-900/50 border-zinc-200 dark:border-zinc-800/60 text-zinc-400 dark:text-zinc-600'
                        }`}
                      >
                        {isPassed ? '✓' : isCurrent ? '●' : '○'} {st.label}
                      </span>
                      {i < STEP_STAGES.length - 1 && <span className="text-zinc-700">→</span>}
                    </div>
                  );
                })}
              </div>

              {isExecuting && (
                <div className="flex items-center gap-2 text-xs font-mono text-cyan-400">
                  <div className="w-3.5 h-3.5 rounded-full border-2 border-cyan-400 border-t-transparent animate-spin" />
                  <span>{stopping ? 'Waiting for stop' : watching ? 'Checking status' : 'Agent working…'}</span>
                </div>
              )}
            </div>

            {/* Chronological Activity Feed */}
            <div className="min-h-[280px] max-h-[640px] overflow-y-auto space-y-4 pr-1">
              {messages.length <= 1 && currentStep === 'idle' && !check ? (
                <div className="p-12 text-center rounded-2xl bg-zinc-50 dark:bg-zinc-950/40 border border-dashed border-zinc-200 dark:border-zinc-800 space-y-2">
                  <Bot className="w-8 h-8 text-zinc-600 mx-auto" />
                  <p className="text-xs font-medium text-zinc-800 dark:text-zinc-300">Agent is currently on standby</p>
                  <p className="text-[11px] text-zinc-500 font-mono">
                    Enter instructions in the panel above and click &apos;Run Agent&apos; to watch live actions, tool invocations, and reasoning.
                  </p>
                </div>
              ) : (
                messages.map((msg) => {
                  const isUser = msg.role === 'user';
                  const isSystem = msg.role === 'system';

                  if (isSystem) {
                    return (
                      <div
                        key={msg.id}
                        className="p-2.5 rounded-xl bg-zinc-100 dark:bg-zinc-950/80 border border-zinc-200 dark:border-zinc-800 text-center text-xs text-zinc-600 dark:text-zinc-400 font-mono"
                      >
                        {msg.content}
                      </div>
                    );
                  }

                  return (
                    <div
                      key={msg.id}
                      className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
                    >
                      <div className="flex items-center gap-2 mb-1 px-1 text-[11px] font-mono text-zinc-500">
                        <span>{isUser ? 'Operator Task' : agent.name}</span>
                        <span>•</span>
                        <span>{msg.timestamp}</span>
                        {msg.latencyMs !== undefined && (
                          <span className="text-cyan-600 dark:text-cyan-400/80">({msg.latencyMs}ms)</span>
                        )}
                      </div>

                      <div
                        className={`max-w-3xl w-full p-4 rounded-2xl text-xs sm:text-sm leading-relaxed relative group ${
                          isUser
                            ? 'bg-gradient-to-r from-cyan-600 to-blue-600 text-white rounded-br-xs shadow-md shadow-cyan-950/30'
                            : 'bg-white dark:bg-zinc-950 border border-zinc-200 dark:border-zinc-800 text-zinc-800 dark:text-zinc-100 rounded-bl-xs shadow-xs'
                        }`}
                      >
                        <p className="whitespace-pre-wrap font-sans">{msg.content}</p>

                        {/* Copy Action Overlay */}
                        <button
                          type="button"
                          onClick={() => copyToClipboard(msg.content, msg.id)}
                          className="absolute top-2 right-2 p-1.5 rounded-lg bg-zinc-100 dark:bg-zinc-900 hover:bg-zinc-200 dark:hover:bg-zinc-800 text-zinc-500 dark:text-zinc-400 hover:text-zinc-800 dark:hover:text-zinc-200 opacity-0 group-hover:opacity-100 transition-opacity cursor-pointer"
                          title="Copy text"
                        >
                          {copiedId === msg.id ? (
                            <Check className="w-3 h-3 text-emerald-600 dark:text-emerald-400" />
                          ) : (
                            <Copy className="w-3 h-3" />
                          )}
                        </button>

                        {/* Step-by-Step Tool Call Inspector Accordion */}
                        {msg.toolCalls && msg.toolCalls.length > 0 && (
                          <div className="mt-3 pt-3 border-t border-zinc-200 dark:border-zinc-800/80 space-y-2">
                            <div className="text-[10px] font-mono uppercase text-cyan-700 dark:text-cyan-400 font-bold flex items-center justify-between">
                              <span className="flex items-center gap-1.5">
                                <Wrench className="w-3.5 h-3.5" />
                                Tool Execution Traces ({msg.toolCalls.length} Invocations)
                              </span>
                            </div>

                            <div className="space-y-1.5">
                              {msg.toolCalls.map((tc, idx) => {
                                const accordionKey = `${msg.id}-tc-${idx}`;
                                const isExpanded = Boolean(expandedToolCalls[accordionKey]);

                                return (
                                  <div
                                    key={idx}
                                    className="rounded-xl bg-white dark:bg-zinc-900/90 border border-zinc-200 dark:border-zinc-800/90 overflow-hidden text-xs font-mono shadow-xs"
                                  >
                                    <button
                                      type="button"
                                      onClick={() => toggleToolCallAccordion(accordionKey)}
                                      className="w-full px-3 py-2 flex items-center justify-between text-left hover:bg-zinc-50 dark:hover:bg-zinc-800/50 transition-colors cursor-pointer"
                                    >
                                      <div className="flex items-center gap-2">
                                        <Terminal className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" />
                                        <span className="text-zinc-800 dark:text-zinc-200 font-semibold">
                                          {tc.name || 'tool_invocation'}
                                        </span>
                                      </div>
                                      <div className="flex items-center gap-2">
                                        <span className="text-[10px] wb-muted capitalize px-1.5 py-0.5">
                                          {tc.status || 'Unknown'}
                                        </span>
                                        {isExpanded ? (
                                          <ChevronDown className="w-3.5 h-3.5 text-zinc-500 dark:text-zinc-400" />
                                        ) : (
                                          <ChevronRight className="w-3.5 h-3.5 text-zinc-500 dark:text-zinc-400" />
                                        )}
                                      </div>
                                    </button>

                                    {isExpanded && (
                                      <div className="p-3 border-t border-zinc-200 dark:border-zinc-800/80 space-y-2 bg-zinc-950">
                                        {tc.arguments && (
                                          <div>
                                            <span className="text-[10px] uppercase text-zinc-500 block mb-0.5">
                                              Parameters Schema:
                                            </span>
                                            <pre className="p-2 rounded-lg bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 text-zinc-800 dark:text-zinc-300 text-[11px] overflow-x-auto">
                                              {JSON.stringify(tc.arguments, null, 2)}
                                            </pre>
                                          </div>
                                        )}
                                        {Boolean(tc.result) && (
                                          <div>
                                            <span className="text-[10px] uppercase text-zinc-500 block mb-0.5">
                                              Execution Output:
                                            </span>
                                            <pre className="p-2 rounded-lg bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 text-emerald-700 dark:text-emerald-300 text-[11px] overflow-x-auto whitespace-pre-wrap">
                                              {typeof tc.result === 'object'
                                                ? JSON.stringify(tc.result, null, 2)
                                                : String(tc.result)}
                                            </pre>
                                          </div>
                                        )}
                                      </div>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}


      {/* TAB 2: AGENT DETAILS & CONFIGURATION */}
      {activeTab === 'config' && (
        <form onSubmit={handleSaveConfig} className="glass-card p-6 space-y-6">
          <div className="flex items-center justify-between border-b border-zinc-200 dark:border-zinc-800 pb-3">
            <div>
              <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
                <Settings className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
                <span>Agent Details & Configuration</span>
              </h2>
              <p className="text-xs text-zinc-600 dark:text-zinc-400 mt-0.5">
                View and edit agent designation, mission description, system directives, active model, and safety limits.
              </p>
            </div>
            {saveStatus === 'saved' ? (
              <span className="text-xs font-mono text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5 font-bold animate-in fade-in duration-200">
                <CheckCircle2 className="w-4 h-4 stroke-[2.5]" /> Agent Details Saved
              </span>
            ) : saveStatus === 'saving' ? (
              <span className="text-xs font-mono text-cyan-600 dark:text-cyan-400 flex items-center gap-1.5 font-medium animate-pulse">
                <RotateCw className="w-3.5 h-3.5 animate-spin" /> Saving Changes...
              </span>
            ) : null}
          </div>

          {/* Prominent Animated Success / Done Action Banner */}
          {(saveStatus === 'saved' || configSaveSuccess) && (
            <div className="flex items-center justify-between p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-500/40 text-emerald-900 dark:text-emerald-100 shadow-sm animate-in fade-in slide-in-from-top-2 duration-300">
              <div className="flex items-center gap-3">
                <div className="w-8 h-8 rounded-full bg-emerald-500 text-zinc-950 flex items-center justify-center font-bold shadow-md shadow-emerald-500/30 shrink-0">
                  <Check className="w-4 h-4 stroke-[3]" />
                </div>
                <div>
                  <div className="text-xs font-bold font-mono flex items-center gap-2">
                    <span>Agent Details Updated Successfully!</span>
                    <span className="w-2 h-2 rounded-full bg-emerald-500 animate-ping inline-block" />
                  </div>
                  <div className="text-[11px] text-emerald-700 dark:text-emerald-300/80 mt-0.5">
                    Designation, reasoning directives, active model, and execution parameters were committed to database.
                  </div>
                </div>
              </div>
              {savedAtTimestamp && (
                <div className="text-right shrink-0">
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-md bg-emerald-500/20 text-emerald-800 dark:text-emerald-200 border border-emerald-500/30 font-semibold block">
                    {savedAtTimestamp}
                  </span>
                  <span className="text-[9px] text-emerald-600 dark:text-emerald-400 font-mono">Live Synced</span>
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5 sm:col-span-2">
              <label className="block text-xs font-mono font-semibold text-zinc-700 dark:text-zinc-300 uppercase">
                Agent Designation
              </label>
              <input
                type="text"
                required
                value={configName}
                onChange={(e) => setConfigName(e.target.value)}
                placeholder="e.g. Research & Analysis Agent"
                className="w-full px-3.5 py-2.5 rounded-xl bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-xs text-zinc-900 dark:text-zinc-100 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 transition-colors"
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <label className="block text-xs font-mono font-semibold text-zinc-600 dark:text-zinc-400 uppercase">
                Mission Description
              </label>
              <input
                type="text"
                value={configDesc}
                onChange={(e) => setConfigDesc(e.target.value)}
                placeholder="Brief summary of what this agent accomplishes"
                className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-xs text-zinc-900 dark:text-zinc-100 focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 transition-colors"
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <div className="flex items-center justify-between">
                <label className="block text-xs font-mono font-semibold text-zinc-700 dark:text-zinc-300 uppercase">
                  System Instructions & Reasoning Directives
                </label>
                <span className="text-[10px] font-mono text-zinc-500">{configInstructions.length} chars</span>
              </div>
              <textarea
                rows={5}
                required
                value={configInstructions}
                onChange={(e) => setConfigInstructions(e.target.value)}
                placeholder="Core behavioral system prompt for the autonomous model..."
                className="w-full p-3.5 rounded-xl bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-xs text-zinc-900 dark:text-zinc-100 font-mono leading-relaxed focus:outline-none focus:border-cyan-500 focus:ring-1 focus:ring-cyan-500 transition-colors"
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <label className="block text-xs font-mono font-semibold text-zinc-700 dark:text-zinc-300 uppercase">
                Target GGUF Model Runtime
              </label>
              <select
                value={configModelId}
                onChange={(e) => setConfigModelId(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-xs text-zinc-900 dark:text-zinc-100 focus:outline-none focus:border-cyan-500 font-mono cursor-pointer transition-colors"
              >
                {!models.some((m) => m.id === configModelId) && agent.model_id && (
                  <option value={agent.model_id}>
                    {agent.model || 'Current Model'} (Assigned)
                  </option>
                )}
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} ({m.quantization || 'GGUF'}) — {m.filename}
                  </option>
                ))}
              </select>
            </div>

            {/* Trigger Mode */}
            <div className="space-y-1.5 sm:col-span-2 pt-2">
              <label className="block text-xs font-mono font-semibold text-zinc-700 dark:text-zinc-300 uppercase">
                Execution Trigger Mode
              </label>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                {(['manual', 'schedule', 'onetime'] as AgentTrigger[]).map((t) => (
                  <button
                    type="button"
                    key={t}
                    onClick={() => setConfigTrigger(t)}
                    className={`px-3.5 py-2.5 rounded-xl text-xs font-mono capitalize border transition-all cursor-pointer text-left ${
                      configTrigger === t
                        ? 'bg-cyan-50 dark:bg-cyan-500/15 text-cyan-800 dark:text-cyan-200 border-cyan-400 dark:border-cyan-500/50 font-bold shadow-xs'
                        : 'bg-white dark:bg-zinc-950 text-zinc-700 dark:text-zinc-400 border-zinc-200 dark:border-zinc-800 hover:border-zinc-300 dark:hover:border-zinc-700'
                    }`}
                  >
                    <div className="font-bold">{t === 'onetime' ? 'one-time' : t}</div>
                    <div className="text-[10px] text-zinc-500 mt-0.5">
                      {t === 'manual' ? 'Operator dispatch' : t === 'schedule' ? 'Periodic interval' : 'Single calendar run'}
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {(configTrigger === 'schedule' || configTrigger === 'onetime') && (
              <div className="space-y-1.5 sm:col-span-2">
                <label className="block text-xs font-mono font-semibold text-zinc-700 dark:text-zinc-300 uppercase">
                  Schedule Expression
                </label>
                <input
                  type="text"
                  value={configSchedule}
                  onChange={(e) => setConfigSchedule(e.target.value)}
                  placeholder={configTrigger === 'schedule' ? 'Every 1 day at 09:00 (UTC)' : 'Once on YYYY-MM-DD at HH:mm (UTC)'}
                  className="w-full px-3.5 py-2 rounded-xl bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-xs text-zinc-900 dark:text-zinc-100 font-mono focus:outline-none focus:border-cyan-500"
                />
              </div>
            )}
          </div>

          {/* Safety Constraints & Execution Limits */}
          <div className="pt-4 border-t border-zinc-200 dark:border-zinc-800 space-y-4">
            <h3 className="text-xs font-bold text-zinc-800 dark:text-zinc-200 font-mono uppercase">
              Safety Constraints & Resource Limits
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              <div>
                <label className="block text-[11px] font-mono text-zinc-600 dark:text-zinc-400 mb-1">
                  MAXIMUM EXECUTION TIMEOUT (MIN)
                </label>
                <input
                  type="number"
                  min={1}
                  max={120}
                  value={configMaxExecutionTime}
                  onChange={(e) => setConfigMaxExecutionTime(parseInt(e.target.value) || 15)}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-zinc-900 dark:text-zinc-100 font-mono focus:outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-mono text-zinc-600 dark:text-zinc-400 mb-1">
                  MAXIMUM TOOL CALL BUDGET
                </label>
                <input
                  type="number"
                  min={1}
                  max={200}
                  value={configMaxToolCalls}
                  onChange={(e) => setConfigMaxToolCalls(parseInt(e.target.value) || 40)}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-zinc-900 dark:text-zinc-100 font-mono focus:outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-mono text-zinc-600 dark:text-zinc-400 mb-1">
                  CONCURRENCY · PLANNED
                </label>
                <input
                  type="number"
                  min={1}
                  max={8}
                  disabled value={configConcurrency}
                  onChange={(e) => setConfigConcurrency(parseInt(e.target.value) || 1)}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-zinc-900 dark:text-zinc-100 font-mono focus:outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="block text-[11px] font-mono text-zinc-600 dark:text-zinc-400 mb-1">
                  AUTO RETRIES · PLANNED
                </label>
                <input
                  type="number"
                  min={0}
                  max={10}
                  disabled value={configRetries}
                  onChange={(e) => setConfigRetries(parseInt(e.target.value) || 0)}
                  className="w-full px-3 py-2 rounded-lg bg-white dark:bg-zinc-950 border border-zinc-300 dark:border-zinc-800 text-zinc-900 dark:text-zinc-100 font-mono focus:outline-none focus:border-cyan-500"
                />
              </div>
            </div>
          </div>

          <div className="pt-3 border-t border-zinc-200 dark:border-zinc-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="min-h-[20px]">
              {saveStatus === 'saved' && (
                <span className="text-xs font-mono text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5 font-semibold animate-in fade-in duration-150">
                  <Check className="w-4 h-4 stroke-[3]" /> All changes committed to database successfully at {savedAtTimestamp}
                </span>
              )}
              {saveStatus === 'error' && (
                <span className="text-xs font-mono text-rose-600 dark:text-rose-400 flex items-center gap-1.5 font-semibold animate-in fade-in duration-150">
                  <AlertCircle className="w-4 h-4" /> Failed to save agent details. Please check constraints.
                </span>
              )}
            </div>

            <Button
              type="submit"
              onClick={handleSaveConfig}
              disabled={isSavingConfig}
              variant={saveStatus === 'saved' ? 'emerald' : 'primary'}
              size="md"
              className={`gap-2 transition-all duration-300 cursor-pointer ${
                saveStatus === 'saved'
                  ? 'bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-bold border-emerald-400 shadow-[0_0_28px_-2px_rgba(16,185,129,0.7)] ring-2 ring-emerald-400/50 scale-[1.02]'
                  : 'shadow-lg shadow-cyan-500/20'
              }`}
            >
              {saveStatus === 'saving' ? (
                <>
                  <span className="w-4 h-4 border-2 border-zinc-950/30 border-t-zinc-950 rounded-full animate-spin" />
                  <span>Saving Configuration...</span>
                </>
              ) : saveStatus === 'saved' ? (
                <>
                  <CheckCircle2 className="w-4 h-4 stroke-[2.5]" />
                  <span>Saved Successfully!</span>
                </>
              ) : (
                <>
                  <Save className="w-4 h-4" />
                  <span>Save Configuration to Database</span>
                </>
              )}
            </Button>
          </div>
        </form>
      )}

      {/* TAB 3: TOOL PERMISSIONS */}
      {activeTab === 'tools' && (
        <div className="glass-card p-6 space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-zinc-200 dark:border-zinc-800 pb-3">
            <div>
              <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">Tool permissions</h2>
              <p className="wb-muted text-xs mt-1">Enabling any of these tools pauses access to connected sources.
                {" "}<Link className="wb-link" href="/connections">Manage connections</Link>
              </p>
              <p className="text-xs text-zinc-600 dark:text-zinc-400">
                Grant or revoke deterministic execution capabilities for this agent.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant="cyan">
                {loadingTools ? 'Checking tools…' : availableTools.length ? configTools.filter(name => availableTools.some(t => t.name === name)).length + ' of ' + availableTools.length + ' enabled' : 'Tools unavailable'}
              </Badge>
            </div>
          </div>

          {/* Category Filter Pills */}
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => setActiveToolCategory('all')}
              className={`px-3 py-1 rounded-lg text-xs font-mono transition-colors cursor-pointer ${
                activeToolCategory === 'all'
                  ? 'bg-cyan-50 dark:bg-cyan-500/20 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/40 font-semibold'
                  : 'bg-white dark:bg-zinc-900/80 text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-200 border border-zinc-200 dark:border-zinc-800'
              }`}
            >
              All Categories
            </button>
            {categories.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setActiveToolCategory(cat.id)}
                className={`px-3 py-1 rounded-lg text-xs font-mono transition-colors cursor-pointer ${
                  activeToolCategory === cat.id
                    ? 'bg-cyan-50 dark:bg-cyan-500/20 text-cyan-800 dark:text-cyan-300 border border-cyan-300 dark:border-cyan-500/40 font-semibold'
                    : 'bg-white dark:bg-zinc-900/80 text-zinc-600 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-200 border border-zinc-200 dark:border-zinc-800'
                }`}
              >
                {cat.title}
              </button>
            ))}
          </div>

          {/* Tool Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            {availableTools.filter(
              (t) => activeToolCategory === 'all' || t.category === activeToolCategory
            ).map((tool) => {
              const hasTool = configTools.includes(tool.name);
              const Icon = tool.icon;

              return (
                <button type="button" aria-pressed={hasTool}
                  key={tool.id}
                  disabled={savingTool}
                  onClick={() => handleToggleTool(tool.name)}
                  className={`p-3.5 rounded-xl border text-left cursor-pointer transition-all flex items-start gap-3 select-none ${
                    hasTool
                      ? 'bg-cyan-50/80 dark:bg-cyan-500/10 border-cyan-300 dark:border-cyan-500/40 text-cyan-950 dark:text-cyan-200 shadow-xs'
                      : 'bg-white dark:bg-zinc-950/60 border-zinc-200 dark:border-zinc-800 text-zinc-600 dark:text-zinc-400 hover:border-zinc-300 dark:hover:border-zinc-700'
                  }`}
                >
                  <span
                    className={`w-4 h-4 mt-0.5 rounded border flex items-center justify-center shrink-0 transition-colors ${
                      hasTool
                        ? 'bg-cyan-500 border-cyan-500 text-zinc-950'
                        : 'border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 text-transparent'
                    }`}
                  >
                    <Check className="w-3 h-3 stroke-[3]" />
                  </span>

                  <span className="flex-1 min-w-0">
                    <span className="flex items-center justify-between gap-1 mb-1">
                      <span className="flex items-center gap-1.5 truncate">
                        <Icon className={`w-3.5 h-3.5 shrink-0 ${hasTool ? 'text-cyan-600 dark:text-cyan-400' : 'text-zinc-500'}`} />
                        <span className="font-mono font-bold text-xs text-zinc-800 dark:text-zinc-200 truncate">
                          {tool.displayName}
                        </span>
                      </span>
                      <span
                        className={`text-[9px] font-mono px-1.5 py-0.2 rounded uppercase shrink-0 ${
                          hasTool
                            ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 font-semibold'
                            : 'bg-zinc-100 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-500'
                        }`}
                      >
                        {hasTool ? 'Granted' : 'Revoked'}
                      </span>
                    </span>
                    <span className="block text-xs text-zinc-600 dark:text-zinc-400 line-clamp-2 leading-relaxed">
                      {tool.description}
                    </span>
                    <span className="text-[10px] font-mono text-zinc-500 truncate mt-1">
                      args: {tool.parametersHint}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 4: KNOWLEDGE ATTACHMENTS */}
      {activeTab === 'knowledge' && (
        <div className="glass-card p-6 space-y-6">
          <div className="flex items-center justify-between border-b border-zinc-200 dark:border-zinc-800 pb-3">
            <div>
              <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">Attached Knowledge Documents</h2>
              <p className="text-xs text-zinc-600 dark:text-zinc-400">
                Attachments reference stored files. Grant line-level search separately under Documents → Search contents.
              </p>
            </div>
            <Link href="/documents">
              <Button variant="ghost" size="sm" className="gap-1.5 text-xs text-cyan-600 dark:text-cyan-400">
                <span>Documents</span>
                <ExternalLink className="w-3 h-3" />
              </Button>
            </Link>
          </div>

          <div className="space-y-3">
            {agent.documents && agent.documents.length > 0 ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {agent.documents.map((doc) => (
                  <div
                    key={doc.id}
                    className="flex items-center justify-between p-3.5 rounded-xl bg-white dark:bg-zinc-950 border border-zinc-200 dark:border-zinc-800 shadow-xs"
                  >
                    <div className="flex items-center gap-3 min-w-0 pr-2">
                      <div className="p-2 rounded-lg bg-cyan-50 dark:bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 shrink-0">
                        <FileText className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-zinc-800 dark:text-zinc-200 truncate">{doc.name}</div>
                        <div className="text-[10px] text-zinc-500 font-mono">
                          {doc.mime_type || 'File'}
                        </div>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => handleUnlinkDoc(doc.id, doc.name)}
                      className="px-2.5 py-1 rounded-lg text-xs font-mono text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/10 transition-colors cursor-pointer shrink-0"
                    >
                      Unlink
                    </button>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-8 text-center rounded-xl bg-zinc-50 dark:bg-zinc-950/40 border border-dashed border-zinc-200 dark:border-zinc-800 text-xs text-zinc-500 font-mono">
                No documents currently attached to this agent. Attach a stored file below.
              </div>
            )}
          </div>

          {/* Attach from Vault */}
          <div className="pt-4 border-t border-zinc-200 dark:border-zinc-800 space-y-3">
            <h3 className="text-xs font-bold font-mono text-zinc-700 dark:text-zinc-400 uppercase">
              Available in Documents
            </h3>
            {allDocs.filter((d) => !agent.documents?.some((ad) => ad.id === d.id)).length === 0 ? (
              <div className="text-xs text-zinc-500 font-mono">
                All available documents are currently attached, or no documents uploaded yet.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {allDocs
                  .filter((d) => !agent.documents?.some((ad) => ad.id === d.id))
                  .map((d) => (
                    <div
                      key={d.id}
                      className="flex items-center justify-between p-3 rounded-xl bg-white dark:bg-zinc-950/60 border border-zinc-200 dark:border-zinc-800/80 text-xs shadow-xs"
                    >
                      <div className="min-w-0 pr-2">
                        <span className="truncate text-zinc-800 dark:text-zinc-300 block font-medium">{d.name}</span>
                        <span className="text-[10px] font-mono text-zinc-500">{d.file_type || 'PDF'}</span>
                      </div>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => handleLinkDoc(d)}
                        className="text-[11px] h-7 px-2.5 shrink-0"
                      >
                        + Attach
                      </Button>
                    </div>
                  ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 5: EXECUTION AUDIT RUNS */}
      {activeTab === 'actions' && (
        <div className="p-6 max-w-5xl mx-auto space-y-6 animate-in fade-in duration-150">
          <div className="flex items-center justify-between pb-4 border-b border-zinc-200 dark:border-zinc-800">
            <div>
              <h2 className="text-base font-bold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
                <Activity className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
                <span>Agent Actions & Final Output Records</span>
              </h2>
              <p className="text-xs text-zinc-600 dark:text-zinc-400 mt-0.5">
                Persistent execution records stored in the <code className="text-cyan-700 dark:text-cyan-400 font-mono">agent_actions</code> database table.
              </p>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => { setIsLoadingActions(true); setReload(v => v + 1); }}
              disabled={isLoadingActions}
              leftIcon={<RotateCw className={`w-3.5 h-3.5 ${isLoadingActions ? 'animate-spin' : ''}`} />}
            >
              Refresh
            </Button>
          </div>

          {isLoadingActions ? (
            <div className="space-y-4">
              {[1, 2].map((k) => (
                <div key={k} className="p-5 rounded-2xl bg-white/80 dark:bg-zinc-900/50 border border-zinc-200 dark:border-zinc-800 animate-pulse space-y-3 shadow-xs">
                  <div className="h-4 bg-zinc-200 dark:bg-zinc-800 rounded w-1/4" />
                  <div className="h-16 bg-zinc-100 dark:bg-zinc-800/60 rounded" />
                </div>
              ))}
            </div>
          ) : actions.length === 0 ? (
            <div className="p-12 text-center rounded-2xl bg-white/50 dark:bg-zinc-900/30 border border-zinc-200 dark:border-zinc-800/80 space-y-3 shadow-xs">
              <Activity className="w-8 h-8 text-zinc-400 dark:text-zinc-600 mx-auto" />
              <div className="space-y-1">
                <p className="text-sm font-semibold text-zinc-800 dark:text-zinc-300">No Execution Records Yet</p>
                <p className="text-xs text-zinc-500 max-w-sm mx-auto">
                  Run this agent to generate execution actions and final output records in the database.
                </p>
              </div>
              <Button
                variant="primary"
                size="sm"
                onClick={() => setActiveTab('chat')}
                leftIcon={<Play className="w-3.5 h-3.5" />}
              >
                Run Agent Now
              </Button>
            </div>
          ) : (
            <div className="space-y-4">
              {actions.map((act) => {
                const isCompleted = act.status === 'completed';
                return (
                  <div
                    key={act.id}
                    className="p-5 rounded-2xl bg-white dark:bg-zinc-900/60 border border-zinc-200 dark:border-zinc-800/80 shadow-sm space-y-4 transition-all hover:border-zinc-300 dark:hover:border-zinc-700/80"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 dark:border-zinc-800/60 pb-3">
                      <div className="flex items-center gap-2">
                        <span
                          className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold font-mono ${
                            isCompleted
                              ? 'bg-emerald-50 dark:bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-500/30'
                              : 'bg-rose-50 dark:bg-rose-500/10 text-rose-700 dark:text-rose-400 border border-rose-200 dark:border-rose-500/30'
                          }`}
                        >
                          {isCompleted ? <CheckCircle2 className="w-3 h-3" /> : <AlertCircle className="w-3 h-3" />}
                          <span className="capitalize">{act.status === 'output_failed' ? 'Output save failed' : act.status}</span>
                        </span>
                        <span className="text-xs text-zinc-600 dark:text-zinc-400 font-mono">
                          {act.status === 'interrupted' ? 'Tool history unavailable' :
                            `${act.tool_calls_count} ${act.tool_calls_count === 1 ? 'Tool Call' : 'Tool Calls'}`}
                        </span>
                        {act.execution_time_seconds !== null && act.execution_time_seconds !== undefined && (
                          <span className="text-xs text-zinc-500 font-mono">
                            · {act.execution_time_seconds.toFixed(1)}s
                          </span>
                        )}
                      </div>
                      <span className="text-[11px] text-zinc-500 font-mono">
                        <Link className="wb-link" href={`/agents/${id}/runs/${act.id}`}>View run · {parseUTCDate(act.created_at).toLocaleString()}</Link>
                      </span>
                    </div>

                    <RunSummary context={act.run_context}/>
                    {act.prompt && (
                      <div className="space-y-1">
                        <div className="text-[10px] font-bold uppercase tracking-wider text-zinc-500 font-mono">
                          Prompt / Task
                        </div>
                        <div className="p-3 rounded-xl bg-zinc-50 dark:bg-zinc-950/60 border border-zinc-200 dark:border-zinc-800 text-xs text-zinc-800 dark:text-zinc-300 whitespace-pre-wrap leading-relaxed">
                          {act.prompt}
                        </div>
                      </div>
                    )}

                    <div className="space-y-1">
                      <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-zinc-500 font-mono">
                        <span>Final Output Record</span>
                        <button
                          type="button"
                          onClick={() => {
                            navigator.clipboard.writeText(act.final_output);
                            toast.success('Final output copied to clipboard');
                          }}
                          className="flex items-center gap-1 text-cyan-600 dark:text-cyan-400 hover:text-cyan-700 dark:hover:text-cyan-300 normal-case cursor-pointer"
                        >
                          <Copy className="w-3 h-3" />
                          <span>Copy</span>
                        </button>
                      </div>
                      <div className="p-4 rounded-xl bg-zinc-50 dark:bg-zinc-950 border border-cyan-200 dark:border-cyan-500/20 text-xs text-zinc-900 dark:text-zinc-100 whitespace-pre-wrap font-sans leading-relaxed">
                        {act.final_output}
                      </div>
                    </div>

                    {act.tool_calls && Array.isArray(act.tool_calls) && act.tool_calls.length > 0 && (
                      <details className="text-xs text-zinc-600 dark:text-zinc-400">
                        <summary className="cursor-pointer hover:text-zinc-900 dark:hover:text-zinc-200 font-mono text-[11px]">
                          View {act.tool_calls.length} Tool Execution Traces
                        </summary>
                        <div className="mt-2 p-3 rounded-xl bg-zinc-100 dark:bg-zinc-950/80 border border-zinc-200 dark:border-zinc-800/80 font-mono text-[11px] space-y-2 overflow-x-auto max-h-60 overflow-y-auto">
                          {act.tool_calls.map((tc, tcIdx) => (
                            <div key={tcIdx} className="border-b border-zinc-200 dark:border-zinc-800/60 pb-2 last:border-0 last:pb-0">
                              <span className="text-cyan-700 dark:text-cyan-400 font-semibold">{tc.name || 'tool'}</span>
                              <pre className="text-[10px] text-zinc-600 dark:text-zinc-400 mt-1 overflow-x-auto">
                                {JSON.stringify(tc.result || tc.arguments, null, 2)}
                              </pre>
                            </div>
                          ))}
                        </div>
                      </details>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 6: OUTPUTS & DELIVERABLES */}
      {activeTab === 'outputs' && (
        <div className="p-6 max-w-5xl mx-auto space-y-6 animate-in fade-in duration-150">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-zinc-200 dark:border-zinc-800">
            <div>
              <h2 className="text-base font-bold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
                <FolderDown className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
                <span>Agent Deliverables & Generated Files</span>
              </h2>
              <p className="text-xs text-zinc-600 dark:text-zinc-400 mt-0.5">
                Output files (PDFs, spreadsheets, data tables, and reports) produced by <strong className="text-zinc-800 dark:text-zinc-200 font-semibold">{agent?.name}</strong> stored in the <code className="text-cyan-700 dark:text-cyan-400 font-mono">agent_outputs</code> table.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => { setIsLoadingOutputs(true); setReload(v => v + 1); }}
                disabled={isLoadingOutputs}
                leftIcon={<RotateCw className={`w-3.5 h-3.5 ${isLoadingOutputs ? 'animate-spin' : ''}`} />}
              >
                Refresh
              </Button>
              <Link href="/outputs">
                <Button variant="outline" size="sm" className="gap-1.5 border-zinc-300 dark:border-zinc-700">
                  <ExternalLink className="w-3.5 h-3.5 text-zinc-400" />
                  <span>All Outputs Hub</span>
                </Button>
              </Link>
            </div>
          </div>

          {isLoadingOutputs ? (
            <div className="space-y-3">
              {[1, 2, 3].map((k) => (
                <div key={k} className="p-4 rounded-2xl bg-white/80 dark:bg-zinc-900/50 border border-zinc-200 dark:border-zinc-800 animate-pulse space-y-2">
                  <div className="h-4 bg-zinc-200 dark:bg-zinc-800 rounded w-1/3" />
                  <div className="h-8 bg-zinc-100 dark:bg-zinc-800/60 rounded" />
                </div>
              ))}
            </div>
          ) : agentOutputs.length === 0 ? (
            <div className="p-12 text-center rounded-2xl bg-white/50 dark:bg-zinc-900/30 border border-zinc-200 dark:border-zinc-800/80 space-y-3 shadow-xs">
              <div className="w-12 h-12 rounded-2xl bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 flex items-center justify-center mx-auto border border-cyan-500/20 shadow-[0_0_20px_-5px_rgba(6,182,212,0.3)]">
                <FolderDown className="w-6 h-6" />
              </div>
              <h3 className="text-sm font-semibold text-zinc-800 dark:text-zinc-200">
                No deliverables generated yet
              </h3>
              <p className="text-xs text-zinc-500 dark:text-zinc-400 max-w-md mx-auto">
                When this agent executes tasks that create output files (like PDF reports, Excel spreadsheets, CSV data, or research deliverables), they will be automatically cataloged here with one-click download.
              </p>
              <div className="pt-2">
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => setActiveTab('chat')}
                  className="gap-1.5"
                >
                  <Play className="w-3.5 h-3.5 fill-current" />
                  <span>Run Agent Now</span>
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-3">
              {agentOutputs.map((out) => {
                const isDownloading = downloadingOutputId === out.id;
                const outputType = (out.output_type || '').toLowerCase();
                const isPdf = outputType === 'pdf';
                const isData = ['csv', 'xlsx', 'xls', 'tsv'].includes(outputType);
                const isDoc = ['docx', 'doc', 'word'].includes(outputType);
                const isPpt = ['pptx', 'ppt', 'presentation'].includes(outputType);
                const isJson = ['json', 'xml', 'yaml'].includes(outputType);

                let badgeColor = 'bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border-cyan-500/20';
                let IconComp = FileText;

                if (isPdf) {
                  badgeColor = 'bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/20';
                  IconComp = FileText;
                } else if (isData) {
                  badgeColor = 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20';
                  IconComp = FileSpreadsheet;
                } else if (isDoc) {
                  badgeColor = 'bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-500/20';
                  IconComp = FileText;
                } else if (isPpt) {
                  badgeColor = 'bg-orange-500/10 text-orange-600 dark:text-orange-400 border-orange-500/20';
                  IconComp = Presentation;
                } else if (isJson) {
                  badgeColor = 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20';
                  IconComp = FileCode2;
                }

                const sizeStr = out.file_size
                  ? out.file_size < 1024 * 1024
                    ? `${(out.file_size / 1024).toFixed(1)} KB`
                    : `${(out.file_size / (1024 * 1024)).toFixed(1)} MB`
                  : '—';

                return (
                  <div
                    key={out.id}
                    className="p-4 rounded-2xl bg-white dark:bg-zinc-900/60 border border-zinc-200/80 dark:border-zinc-800/80 hover:border-cyan-500/40 transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-xs"
                  >
                    <div className="flex items-start gap-3 min-w-0">
                      <div className={`w-12 h-12 rounded-2xl flex items-center justify-center shrink-0 border shadow-xs ${badgeColor}`}>
                        <IconComp className="w-6 h-6" />
                      </div>
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-sm text-zinc-900 dark:text-zinc-100 truncate" title={out.title}>
                            {out.title}
                          </span>
                          <span className={`px-2 py-0.5 text-[10px] font-mono uppercase font-bold rounded-md border ${badgeColor}`}>
                            {out.output_type}
                          </span>
                        </div>
                        {out.file_path && (
                          <div className="text-[10px] text-zinc-400 font-mono truncate max-w-md">
                            {out.file_path.replace(/\\/g, '/')}
                          </div>
                        )}
                        <div className="text-[11px] text-zinc-500 flex items-center gap-2 font-mono">
                          <span>Size: {sizeStr}</span>
                          <span>•</span>
                          <span>{parseUTCDate(out.created_at).toLocaleString()}</span>
                        </div>
                        {out.content_preview && (
                          <p className="text-xs text-zinc-600 dark:text-zinc-400 line-clamp-2 pt-1 font-mono text-[11px] bg-zinc-50 dark:bg-zinc-950/60 p-2 rounded-lg border border-zinc-100 dark:border-zinc-800/60">
                            {out.content_preview}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
                      <Button
                        variant="primary"
                        size="sm"
                        disabled={isDownloading}
                        onClick={() => handleDownloadOutput(out)}
                        className="gap-1.5"
                      >
                        <Download className={`w-3.5 h-3.5 ${isDownloading ? 'animate-bounce' : ''}`} />
                        <span>Download</span>
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
