import * as vscode from 'vscode';
import * as path from 'node:path';
import { Artifact, DEFAULT_MAX_RETRIES, isValidatorName, parsePlan, WORKER_NAME_PATTERN } from './protocol.js';
import { Capacity, PreparedJob, runStage } from './scheduler.js';
import { EvidenceStore, StageStore, contains, hash, resolvePath } from './store.js';
import * as fs from 'node:fs/promises';

const PREFIX = 'reviewDispatcher';
const settings = () => vscode.workspace.getConfiguration(PREFIX);

function subagentTool(): vscode.LanguageModelToolInformation {
  const tool = vscode.lm.tools.find(candidate => candidate.name === 'runSubagent');
  if (!tool) throw new Error('Local runSubagent is unavailable. Select VS Code Local and enable the installed named workers.');
  const schema = tool.inputSchema as { properties?: Record<string, unknown> };
  if (!schema.properties?.agentName || !schema.properties.model) throw new Error('This runSubagent schema cannot select a named worker and explicit model. Update or verify the Local harness.');
  return tool;
}

async function environment(): Promise<unknown> {
  const tool = vscode.lm.tools.find(candidate => candidate.name === 'runSubagent');
  const models = await vscode.lm.selectChatModels({});
  return {
    vscodeVersion: vscode.version, extensionHost: vscode.env.remoteName ?? 'local',
    runSubagent: tool ? { name: tool.name, inputSchema: tool.inputSchema } : null,
    workerNamePattern: WORKER_NAME_PATTERN.source,
    settings: { maxConcurrency: settings().get('maxConcurrency', 0), maxRetries: settings().get('maxRetries', DEFAULT_MAX_RETRIES), launchIntervalSeconds: settings().get('launchIntervalSeconds', 0), model: settings().get('model', '') },
    models: models.map(model => ({ id: model.id, name: model.name, vendor: model.vendor, subagentModel: `${model.name} (${model.vendor})` })),
    note: 'No worker was invoked. Verify named-worker discovery and reviewer model preferences in Chat Diagnostics. Inspection workers use their agent-file model configuration; only validator jobs require an explicit plan/settings model. The public tool API does not expose the Chat picker selection or the resolved worker model.',
  };
}

export function activate(context: vscode.ExtensionContext): void {
  const output = vscode.window.createOutputChannel('Review Dispatcher');
  context.subscriptions.push(output);
  const capacity = new Capacity(settings().get<number>('maxConcurrency', 0));
  let activeStages = 0;

  context.subscriptions.push(vscode.commands.registerCommand(`${PREFIX}.diagnostics`, async () => {
    output.appendLine(JSON.stringify(await environment(), null, 2)); output.show(true);
  }));

  context.subscriptions.push(vscode.lm.registerTool('reviewDispatcher_environment', {
    async invoke() {
      return new vscode.LanguageModelToolResult([new vscode.LanguageModelTextPart(JSON.stringify(await environment()))]);
    },
  }));

  context.subscriptions.push(vscode.lm.registerTool<{ planPath: string }>('reviewDispatcher_runStage', {
    prepareInvocation() {
      return { invocationMessage: 'Running the complete review stage; results will be saved to the external evidence store.' };
    },
    async invoke(options, token) {
      if (!vscode.workspace.isTrusted) throw new Error('A trusted workspace is required');
      if (!options.toolInvocationToken) throw new Error('Run this tool from an active Local Chat request');
      const tool = subagentTool();
      const original = await fs.readFile(options.input.planPath);
      const plan = parsePlan(new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(original));
      const evidence = await EvidenceStore.open(plan.repoPath, plan.storePath);
      const folders = await Promise.all((vscode.workspace.workspaceFolders ?? [])
        .filter(folder => folder.uri.scheme === 'file' || (vscode.env.remoteName && folder.uri.scheme === 'vscode-remote'))
        .map(folder => fs.realpath(folder.uri.fsPath)));
      if (!folders.some(folder => contains(folder, evidence.repo) || contains(evidence.repo, folder))) throw new Error('Reviewed repository must belong to the active trusted workspace');
      const planPath = await resolvePath(options.input.planPath);
      await evidence.checked(planPath);
      // Leave inspection model selection to the named agent's frontmatter. An explicit
      // runSubagent model takes precedence over that configuration, so never send one
      // for reviewers, even when this stage also contains validators.
      const hasValidators = plan.jobs.some(job => isValidatorName(job.agentName));
      const model = hasValidators ? plan.model ?? settings().get<string>('model', '') : undefined;
      if (hasValidators) {
        const models = await vscode.lm.selectChatModels({});
        if (!model || !models.some(candidate => `${candidate.name} (${candidate.vendor})` === model)) {
          throw new Error('Set plan.model or reviewDispatcher.model to the exact intended validator Model Name (vendor) from the environment tool. No model fallback was used.');
        }
      }
      const jobModel = (job: typeof plan.jobs[number]) => isValidatorName(job.agentName) ? model : undefined;
      // Freeze every packet before any worker launch. A changed or inaccessible packet is a preflight blocker.
      const prompts = await Promise.all(plan.jobs.map(async job => {
        const bytes = await evidence.read(job.promptPath);
        if (hash(bytes) !== job.promptSha256) throw new Error(`Prompt hash mismatch: ${job.id}`);
        const prompt = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes);
        await evidence.put(bytes);
        return prompt;
      }));
      const limit = settings().get<number>('maxConcurrency', 0);
      const maxRetries = settings().get<number>('maxRetries', DEFAULT_MAX_RETRIES);
      const launchIntervalSeconds = settings().get<number>('launchIntervalSeconds', 0);
      if (!Number.isFinite(launchIntervalSeconds * 1000) || launchIntervalSeconds < 0) throw new Error('Invalid launchIntervalSeconds setting');
      if (!Number.isInteger(limit) || limit < 0 || !Number.isSafeInteger(maxRetries) || maxRetries < 0 || maxRetries >= Number.MAX_SAFE_INTEGER) throw new Error('Invalid dispatcher concurrency or retry settings');
      if (activeStages === 0 && !capacity.unsafe) capacity.limit = limit;
      if (capacity.unsafe) throw new Error('A previous invocation did not settle. Resolve it before dispatching more work.');
      const stage = await StageStore.create(evidence, plan, original, {
        toolName: tool.name, model, modelPolicy: 'agent-configured-reviewers-explicit-validators', maxConcurrency: capacity.limit, maxRetries, launchIntervalSeconds, vscodeVersion: vscode.version,
      });
      const prepared: PreparedJob[] = [];
      const controller = new AbortController();
      const cancellation = token.onCancellationRequested(() => controller.abort());
      if (token.isCancellationRequested) controller.abort();
      activeStages++;
      let schedulerStarted = false;
      try {
        for (let i = 0; i < plan.jobs.length; i++) {
          const job = plan.jobs[i]!;
          prepared.push({ job, prompt: prompts[i]!, journal: await stage.journal(job) });
        }
        schedulerStarted = true;
        const results = await runStage(prepared, (job, prompt) => {
          const source = new vscode.CancellationTokenSource();
          const selectedModel = jobModel(job);
          const result = Promise.resolve().then(() => vscode.lm.invokeTool(tool.name, {
            toolInvocationToken: options.toolInvocationToken,
            input: { agentName: job.agentName, description: job.description, prompt, ...(selectedModel ? { model: selectedModel } : {}) },
          }, source.token)).then(value => {
            const parts: string[] = [];
            for (const part of value.content) {
              if (!(part instanceof vscode.LanguageModelTextPart)) throw new Error('Subagent returned a non-text result; it cannot be faithfully normalized as a review response');
              parts.push(part.value);
            }
            return parts.join('');
          }).finally(() => source.dispose());
          return { result, cancel: () => source.cancel() };
        }, evidence, {
          signal: controller.signal, capacity, maxRetries, launchIntervalMs: launchIntervalSeconds * 1000, model: jobModel,
          progress: message => output.appendLine(`[${plan.runId}/${plan.stageId}] ${message}`),
        });
        const interrupted = results.some(result => result.status === 'unknown' || result.status === 'cancelled');
        if (results.some(result => result.status === 'unknown')) capacity.unsafe = true;
        const manifest = await stage.finish(results, interrupted ? 'interrupted' : 'settled');
        // Never return worker text or an unbounded jobs array through the Chat tool result.
        return response(manifest, plan.runId, plan.stageId, interrupted ? 'interrupted' : 'settled');
      } catch (error) {
        // Preflight/journal failures must not leave earlier reservations looking like live jobs.
        for (const item of schedulerStarted ? [] : prepared) {
          try { await item.journal.release(false); } catch { /* Preserve the original failure. */ }
        }
        await evidence.writeJson(path.join(stage.directory, 'interruption.json'), { state: 'interrupted', error: error instanceof Error ? error.message : String(error) });
        throw new Error(`Stage interrupted; inspect ${stage.directory}. ${error instanceof Error ? error.message : String(error)}`);
      } finally { cancellation.dispose(); activeStages--; }
    },
  }));
}

function response(manifest: Artifact, runId: string, stageId: string, state: string): vscode.LanguageModelToolResult {
  return new vscode.LanguageModelToolResult([new vscode.LanguageModelTextPart(JSON.stringify({
    runId, stageId, state, manifest,
    next: 'Read the manifest file, then its referenced per-job results and raw/normalized artifacts in bounded chunks. Include failed jobs. Do not replay this stage or infer approval from returned status.',
  }))]);
}
