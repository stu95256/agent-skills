import type { CopilotClient, SessionConfig } from '@github/copilot-sdk' with { 'resolution-mode': 'import' };
import { realpath } from 'node:fs/promises';
import { contains } from './store.js';
import { Job } from './protocol.js';

const workers: Record<string, string> = require('./workers.json');
const tools = ['view', 'grep', 'glob'];

export async function connectSdk() {
  const runtime = require('@github/copilot-sdk') as { CopilotClient: typeof CopilotClient };
  const client = new runtime.CopilotClient();
  try {
    await client.start();
    if (!(await client.getAuthStatus()).isAuthenticated) {
      throw new Error('Copilot SDK requires Copilot CLI authentication on the extension host. Run copilot login there.');
    }
    const catalog = await client.listModels();
    const efforts = Object.fromEntries(catalog.map(model => [
      model.id, model.capabilities.supports.reasoningEffort ? [...new Set(model.supportedReasoningEfforts ?? [])] : [],
    ]));
    return { client, models: catalog.map(model => model.id), efforts };
  } catch (error) {
    await client.forceStop();
    throw error;
  }
}

export function sdkWorkers() {
  return Object.keys(workers);
}

export function sdkModel(job: Job, selection: string | undefined, aliases: Record<string, string>, models: string[]) {
  if (!Object.hasOwn(workers, job.agentName)) throw new Error(`Missing SDK worker: ${job.agentName}`);
  const key = selection ?? job.agentName;
  const id = Object.hasOwn(aliases, key) ? aliases[key] : selection;
  if (!id || !models.includes(id)) {
    throw new Error(`Set reviewDispatcher.sdkModels["${key}"] to an available Copilot SDK model ID. Available: ${models.join(', ')}`);
  }
  return id;
}

export function launchSdk(client: CopilotClient, repo: string, store: string, job: Job, prompt: string, model: string, effort?: string) {
  const name = job.agentName.toLowerCase().replaceAll(' ', '-');
  const reasoning = effort ? { reasoningEffort: effort } : {};
  const config: SessionConfig = {
    workingDirectory: repo,
    model,
    agent: name,
    ...reasoning,
    customAgents: [{ name, displayName: job.agentName, prompt: workers[job.agentName]!, tools, model, ...reasoning }],
    availableTools: tools,
    skipCustomInstructions: true,
    infiniteSessions: { enabled: false },
    onPermissionRequest: async request => {
      if (request.kind === 'read' && !request.managedApprovalRequired) {
        const target = await realpath(request.path).catch(() => undefined);
        if (target && (contains(repo, target) || contains(store, target))) return { kind: 'approve-once' };
      }
      return { kind: 'reject' };
    },
  };
  let cancelled = false;
  const session = client.createSession(config);
  const result = session.then(async worker => {
    try {
      if (cancelled) throw new Error('Cancelled');
      const current = await worker.rpc.agent.getCurrent();
      if (current.agent?.name !== name) throw new Error(`SDK failed to select ${job.agentName}`);
      if (cancelled) throw new Error('Cancelled');
      const response = await worker.sendAndWait({ prompt }, 60 * 60 * 1000);
      if (!response?.data.content) throw new Error('Copilot SDK worker returned no text');
      return response.data.content;
    } finally {
      await worker.disconnect();
    }
  });
  return {
    result,
    cancel: () => {
      cancelled = true;
      void session.then(worker => worker.abort()).catch(() => {});
    },
  };
}
