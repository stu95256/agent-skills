import * as vscode from 'vscode';
import * as path from 'node:path';
import { Artifact, DEFAULT_MAX_RETRIES, Job, nonempty, parsePlan, WORKER_NAME_PATTERN } from './protocol.js';
import { Capacity, PreparedJob, runStage } from './scheduler.js';
import { EvidenceStore, StageStore, contains, hash, resolvePath } from './store.js';
import * as fs from 'node:fs/promises';

import { openModelPanel } from './modelPanel.js';
import { modelKeys, withModelDropdowns } from './dropdowns.js';
import * as sdk from './sdk.js';

const PREFIX = 'reviewDispatcher';
const settings = () => vscode.workspace.getConfiguration(PREFIX);

async function buildModelDropdowns(context: vscode.ExtensionContext) {
  const labels = (await vscode.lm.selectChatModels({})).map(model => `${model.name} (${model.vendor})`);
  if (!labels.length) throw new Error('VS Code 尚未提供模型，請先啟用公司 BYOK 供應商。');
  for (const key of modelKeys) {
    const current = settings().get<string>(key, '');
    if (current) labels.push(current);
  }
  const version = context.extension.packageJSON.version;
  const filters = { 'VS Code Extension': ['vsix'] };
  const [source] = await vscode.window.showOpenDialog({
    title: `選擇評審派送器 ${version} 原始安裝檔，以加入本機模型名稱`, filters, canSelectMany: false,
  }) ?? [];
  if (!source) return;
  const destination = await vscode.window.showSaveDialog({
    defaultUri: vscode.Uri.joinPath(source, '..', 'review-dispatcher-local.vsix'), filters,
    title: '儲存含公司模型名稱的本機安裝檔',
  });
  if (!destination) return;
  if (source.toString().toLowerCase() === destination.toString().toLowerCase()) throw new Error('請另存新檔。');
  const bytes = await vscode.workspace.fs.readFile(source);
  const result = withModelDropdowns(Buffer.from(bytes), labels, version);
  await vscode.workspace.fs.writeFile(destination, result);
  await vscode.window.showInformationMessage(`已產生 ${destination.fsPath}。請使用「從 VSIX 安裝」安裝此檔案並重新載入視窗。`);
}

const effortSettings = () => settings().get<Record<string, string>>('sdkReasoningEfforts', {});

async function pickEffort(id: string, levels: string[]) {
  const current = effortSettings()[id];
  const pick = await vscode.window.showQuickPick([
    { label: '使用模型預設值', value: '', description: current ? '' : '目前使用' },
    ...levels.map(label => ({ label, value: label, description: label === current ? '目前使用' : '' })),
  ], { title: `${id} · 子代理思考程度`, placeHolder: levels.length ? '套用至所有使用此 SDK 模型的子代理' : '此模型未提供可選的思考程度' });
  if (!pick) return false;
  const updated = { ...effortSettings() };
  if (pick.value) updated[id] = pick.value;
  else delete updated[id];
  await settings().update('sdkReasoningEfforts', updated, vscode.ConfigurationTarget.Global);
  return true;
}

async function selectEffort() {
  const backend = await sdk.connectSdk();
  try {
    const current = effortSettings();
    const model = await vscode.window.showQuickPick(backend.models.map(label => ({
      label, description: current[label] ?? '使用模型預設值',
      detail: backend.efforts[label]?.join(' · ') || '未提供可選的思考程度',
    })), { title: '選擇要調整思考程度的 Copilot SDK 模型' });
    if (model) await pickEffort(model.label, backend.efforts[model.label] ?? []);
  } finally {
    await backend.client.stop();
  }
}

async function chooseModel(key: string, title: string) {
  const models = await vscode.lm.selectChatModels({});
  const labels = [...new Set(models.map(model => `${model.name} (${model.vendor})`))].sort();
  const target = vscode.ConfigurationTarget.Global;
  if (key !== 'sdkModels') {
    const current = settings().get<string>(key, '');
    const pick = await vscode.window.showQuickPick([
      ...labels.map(label => ({ label, value: label, description: label === current ? '目前使用' : '' })),
      { label: '清除設定', value: '', description: '使用預設選擇順序' },
    ], { title, placeHolder: labels.length ? '搜尋 VS Code 模型或供應商' : 'VS Code 尚未提供任何模型' });
    if (!pick) return;
    await settings().update(key, pick.value || undefined, target);
    if (settings().get(key, '') !== pick.value) {
      await vscode.window.showWarningMessage('已更新使用者設定，工作區設定優先。');
    }
    return;
  }

  const aliases = () => settings().get<Record<string, string>>('sdkModels', {});
  const keys = new Set([...labels, ...sdk.sdkWorkers(), ...Object.keys(aliases())]);
  const source = await vscode.window.showQuickPick(
    [...keys].map(label => ({ label, description: aliases()[label] ?? '' })),
    { title: '選擇 VS Code 模型或未指定模型的工作代理' },
  );
  if (!source) return;
  const backend = await sdk.connectSdk();
  try {
    const pick = await vscode.window.showQuickPick([
      ...backend.models.map(label => ({ label, value: label })),
      { label: '清除對應', value: '' },
    ], { title: `${source.label} → Copilot SDK`, placeHolder: '請確認公司允許使用此 SDK 模型' });
    if (!pick) return;
    if (pick.value && backend.efforts[pick.value]?.length &&
        !await pickEffort(pick.value, backend.efforts[pick.value]!)) return;
    const updated = { ...aliases() };
    if (pick.value) updated[source.label] = pick.value;
    else delete updated[source.label];
    await settings().update(key, updated, target);
  } finally {
    await backend.client.stop();
  }
}

function subagentTool(): vscode.LanguageModelToolInformation {
  const tool = vscode.lm.tools.find(candidate => candidate.name === 'runSubagent');
  if (!tool) throw new Error('runSubagent is unavailable. Check the active harness and enable the installed named workers.');
  const schema = tool.inputSchema as { properties?: Record<string, unknown> };
  if (!schema.properties?.agentName || !schema.properties.model) throw new Error('This runSubagent schema cannot select a named worker and explicit model. Update or verify the active harness.');
  return tool;
}

async function environment(inspectSdk = false): Promise<unknown> {
  let sdkStatus;
  if (inspectSdk) {
    try {
      const { client, models, efforts } = await sdk.connectSdk();
      sdkStatus = { models, efforts, sdkReasoningEfforts: effortSettings() };
      await client.stop();
    } catch (error) {
      sdkStatus = { error: error instanceof Error ? error.message : String(error) };
    }
  }
  const tool = vscode.lm.tools.find(candidate => candidate.name === 'runSubagent');
  const models = await vscode.lm.selectChatModels({});
  return {
    sdkStatus, sdkWorkers: sdk.sdkWorkers(), sdkModels: settings().get('sdkModels', {}),
    vscodeVersion: vscode.version, extensionHost: vscode.env.remoteName ?? 'local',
    runSubagent: tool ? { name: tool.name, inputSchema: tool.inputSchema } : null,
    workerNamePattern: WORKER_NAME_PATTERN.source,
    settings: {
      maxConcurrency: settings().get('maxConcurrency', 0),
      maxRetries: settings().get('maxRetries', DEFAULT_MAX_RETRIES),
      launchIntervalSeconds: settings().get('launchIntervalSeconds', 0),
      primaryModel: settings().get('primaryModel', ''),
      validationModel: settings().get('validationModel', ''),
      model: settings().get('model', ''),
    },
    models: models.map(model => ({ id: model.id, name: model.name, vendor: model.vendor, subagentModel: `${model.name} (${model.vendor})` })),
    note: 'Primary and validation use their respective Dispatcher model settings, then the shared model setting, then plan.model. Without a selection, reviewers use agent configuration and validators require an explicit model. Repairs select models per job. The public tool API does not expose the Chat picker selection or the resolved worker model.',
  };
}

async function validateModels(jobs: Job[], jobModel: (job: Job) => string | undefined, modelInputs: string): Promise<void> {
  const requested = new Set<string>();
  for (const job of jobs) {
    const model = jobModel(job);
    if (model !== undefined) requested.add(model);
    else if (job.resultKind === 'validator') throw new Error(`Missing validator model for job ${job.id}. Set ${modelInputs} to an exact Model Name (vendor) from the environment tool.`);
  }
  if (!requested.size) return;
  const models = await vscode.lm.selectChatModels({});
  const available = new Set(models.map(model => `${model.name} (${model.vendor})`));
  for (const model of requested) {
    if (!available.has(model)) throw new Error(`Unavailable model "${model}". Check ${modelInputs} against the exact Model Name (vendor) from the environment tool.`);
  }
}

export function activate(context: vscode.ExtensionContext): void {
  const output = vscode.window.createOutputChannel('Review Dispatcher');
  context.subscriptions.push(output);
  const capacity = new Capacity(settings().get<number>('maxConcurrency', 0));
  let activeStages = 0;

  for (const [name, command] of Object.entries({
    buildModelDropdowns: () => buildModelDropdowns(context),
    selectModel: () => openModelPanel(context),
    selectPrimary: () => chooseModel('primaryModel', '初審'),
    selectValidation: () => chooseModel('validationModel', '語意驗證'),
    selectShared: () => chooseModel('model', '共用備用模型'),
    selectMapping: () => chooseModel('sdkModels', 'Copilot SDK 模型對應'),
    selectEffort,
  })) {
    context.subscriptions.push(vscode.commands.registerCommand(`${PREFIX}.${name}`, async () => {
      try {
        await command();
      } catch (error) {
        await vscode.window.showErrorMessage(`無法設定模型：${error instanceof Error ? error.message : String(error)}`);
      }
    }));
  }

  context.subscriptions.push(vscode.commands.registerCommand(`${PREFIX}.diagnostics`, async () => {
    output.appendLine(JSON.stringify(await environment(true), null, 2)); output.show(true);
  }));

  context.subscriptions.push(vscode.lm.registerTool('reviewDispatcher_environment', {
    async invoke(options) {
      return new vscode.LanguageModelToolResult([new vscode.LanguageModelTextPart(JSON.stringify(await environment(!options.toolInvocationToken)))]);
    },
  }));

  context.subscriptions.push(vscode.lm.registerTool<{ planPath: string }>('reviewDispatcher_runStage', {
    prepareInvocation() {
      return { invocationMessage: 'Running the complete review stage; results will be saved to the external evidence store.' };
    },
    async invoke(options, token) {
      if (!vscode.workspace.isTrusted) throw new Error('A trusted workspace is required');
      const useSdk = !options.toolInvocationToken;
      const tool = useSdk ? { name: 'copilot-sdk' } : subagentTool();
      const original = await fs.readFile(options.input.planPath);
      const plan = parsePlan(new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(original));
      const evidence = await EvidenceStore.open(plan.repoPath, plan.storePath);
      const folders = await Promise.all((vscode.workspace.workspaceFolders ?? [])
        .filter(folder => folder.uri.scheme === 'file' || (vscode.env.remoteName && folder.uri.scheme === 'vscode-remote'))
        .map(folder => fs.realpath(folder.uri.fsPath)));
      if (!folders.some(folder => contains(folder, evidence.repo) || contains(evidence.repo, folder))) throw new Error('Reviewed repository must belong to the active trusted workspace');
      const planPath = await resolvePath(options.input.planPath);
      await evidence.checked(planPath);
      const sharedModel = plan.kind === 'repair' ? undefined : settings().get<string>('model', '');
      const sharedSelection = nonempty(sharedModel) ? sharedModel : undefined;
      const legacyStage = plan.kind === 'final-manifest';
      let modelInputs = 'reviewDispatcher.model or plan.model';
      let model: string | undefined;
      if (plan.kind === 'primary' || plan.kind === 'validation') {
        const key = plan.kind === 'primary' ? 'primaryModel' : 'validationModel';
        const stageModel = settings().get<string>(key, '');
        model = nonempty(stageModel) ? stageModel : sharedSelection ?? plan.model;
        modelInputs = `reviewDispatcher.${key}, reviewDispatcher.model, or plan.model`;
      } else if (legacyStage && plan.jobs.some(job => job.resultKind === 'validator')) {
        model = plan.model ?? sharedSelection;
      }
      const repairModels = new Map<string, string | undefined>();
      const jobModel = (job: Job) => {
        if (plan.kind === 'repair') return repairModels.get(job.id);
        if (legacyStage && job.resultKind !== 'validator') return undefined;
        return model;
      };
      if (!useSdk && plan.kind !== 'repair') {
        await validateModels(plan.jobs, jobModel, modelInputs);
      }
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
      const aliases = settings().get<Record<string, string>>('sdkModels', {});
      const backend = useSdk ? await sdk.connectSdk() : undefined;
      const resolved = new Map<string, string>();
      const efforts = new Map<string, string>();
      const configured = effortSettings();
      const resolveSdkModels = () => {
        if (!backend) return;
        for (const job of plan.jobs) {
          const id = sdk.sdkModel(job, jobModel(job), aliases, backend.models);
          resolved.set(job.id, id);
          if (Object.hasOwn(configured, id)) {
            const effort = configured[id]!;
            if (!backend.efforts[id]?.includes(effort)) {
              throw new Error(`${id} 不支援思考程度 ${effort}，請執行「評審派送器：選擇思考程度」重新設定。`);
            }
            efforts.set(job.id, effort);
          }
        }
      };
      try {
        if (plan.kind !== 'repair') resolveSdkModels();
        const stage = await StageStore.create(evidence, plan, original, {
          toolName: tool.name, model,
          modelPolicy: plan.kind === 'repair' ? 'repair-job-model' : legacyStage ? 'agent-configured-reviewers-explicit-validators' : 'extension-model-first',
          maxConcurrency: capacity.limit, maxRetries, launchIntervalSeconds, vscodeVersion: vscode.version,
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
            const journal = await stage.journal(job);
            prepared.push({ job, prompt: prompts[i]!, journal });
            if (plan.kind === 'repair') {
              const previous = journal.attempts.at(-1);
              // Preserve agent-configured selection when the previous attempt omitted a model.
              const inherited = previous ? previous.model : job.resultKind === 'validator' ? plan.model : undefined;
              repairModels.set(job.id, job.model ?? inherited);
            }
          }
          if (plan.kind === 'repair') {
            if (backend) resolveSdkModels();
            else await validateModels(plan.jobs, jobModel, 'jobs[].model or a recorded repair job model');
          }
          if (backend) stage.execution.sdkModels = Object.fromEntries(resolved);
          if (efforts.size) stage.execution.sdkReasoningEfforts = Object.fromEntries(efforts);
          schedulerStarted = true;
          const results = await runStage(prepared, (job, prompt) => {
            if (backend) return sdk.launchSdk(backend.client, evidence.repo, evidence.root, job, prompt, resolved.get(job.id)!, efforts.get(job.id));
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
      } finally { await backend?.client.stop(); }
    },
  }));
}

function response(manifest: Artifact, runId: string, stageId: string, state: string): vscode.LanguageModelToolResult {
  return new vscode.LanguageModelToolResult([new vscode.LanguageModelTextPart(JSON.stringify({
    runId, stageId, state, manifest,
    next: 'Read the manifest file, then its referenced per-job results and raw/normalized artifacts in bounded chunks. Include failed jobs. Do not replay this stage or infer approval from returned status.',
  }))]);
}
