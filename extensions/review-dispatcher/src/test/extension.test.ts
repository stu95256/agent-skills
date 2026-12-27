import { test } from 'node:test';
import assert from 'node:assert/strict';
import Module from 'node:module';
import * as fs from 'node:fs/promises';
import * as path from 'node:path';
import { execFileSync } from 'node:child_process';
import type * as vscode from 'vscode';
import { hash } from '../store.js';

test('Extension prioritizes stage model settings, selects repair models per job, and returns only file references', async () => {
  const root = await fs.mkdtemp(path.join(process.cwd(), '.dispatcher-test-'));
  assert.equal(path.dirname(root), process.cwd());
  const repo = path.join(root, 'repo'); const store = path.join(root, 'store');
  await fs.mkdir(repo); await fs.mkdir(store); execFileSync('git', ['init', '-q', repo]);
  const registered = new Map<string, vscode.LanguageModelTool<unknown>>();
  const calls: { name: string; token: unknown; input: Record<string, string> }[] = [];
  class TextPart { constructor(readonly value: string) {} }
  class ToolResult { constructor(readonly content: unknown[]) {} }
  class TokenSource { token = {}; cancel() {} dispose() {} }
  const config = new Map<string, unknown>([['maxConcurrency', 0], ['maxRetries', 20]]);
  const hostEnvironment: { remoteName?: string } = {};
  const commands = new Map<string, () => Promise<void>>();
  const choices: string[] = [];
  const fake = {
    ConfigurationTarget: { Global: 1 },
    version: '1.148.0', env: hostEnvironment,
    LanguageModelTextPart: TextPart, LanguageModelToolResult: ToolResult, CancellationTokenSource: TokenSource,
    commands: { registerCommand(name: string, callback: () => Promise<void>) { commands.set(name, callback); return { dispose() {} }; } },
    window: {
      async showQuickPick(items: vscode.QuickPickItem[]) {
        const choice = choices.shift();
        if (!choice) return;
        const item = items.find(item => item.label === choice);
        assert.ok(item, choice);
        return item;
      },
      createOutputChannel() { return { appendLine() {}, show() {}, dispose() {} }; },
    },
    workspace: {
      isTrusted: true, workspaceFolders: [{ uri: { scheme: 'file', fsPath: repo } }],
      getConfiguration() {
        return {
          get(key: string, fallback: unknown) { return config.get(key) ?? fallback; },
          async update(key: string, value: unknown, target: number) {
            assert.equal(target, 1);
            if (value === undefined) config.delete(key);
            else config.set(key, value);
          },
        };
      },
    },
    lm: {
      tools: [{ name: 'runSubagent', inputSchema: { properties: { prompt: {}, description: {}, agentName: {}, model: {} } } }],
      async selectChatModels() {
        return [
          { id: 'company-model', name: 'Company BYOK', vendor: 'company' },
          { id: 'other-model', name: 'Other BYOK', vendor: 'other' },
        ];
      },
      registerTool(name: string, tool: vscode.LanguageModelTool<unknown>) { registered.set(name, tool); return { dispose() {} }; },
      async invokeTool(name: string, options: { toolInvocationToken: unknown; input: Record<string, string> }) {
        calls.push({ name, token: options.toolInvocationToken, input: options.input });
        return new ToolResult([new TextPart(options.input.prompt!)]);
      },
    },
  };
  // Exercise the actual Extension adapter without launching an editor or provider.
  const loader = Module as unknown as { _load: (...args: unknown[]) => unknown };
  const original = loader._load;
  loader._load = function (...args: unknown[]) {
    return args[0] === 'vscode' ? fake : Reflect.apply(original, this, args);
  };
  try {
    const extension = require('../extension.js') as typeof import('../extension.js');
    extension.activate({ subscriptions: [] } as unknown as vscode.ExtensionContext);
    const tool = registered.get('reviewDispatcher_runStage')!;
    const jobs = [];
    for (const id of ['seat-a', 'seat-b']) {
      const expected = { packet_id: id, snapshot_id: 'snapshot', scope_id: 'scope', reviewer_id: id, skill_used: 'baseline', skill_path: '/installed/SKILL.md' };
      const prompt = JSON.stringify({ ...expected, status: 'completed', reviewed_scope: [], unreviewed_scope: [], findings: [], evidence: [], missing_evidence: [], padding: 'large-result-content'.repeat(20_000) });
      const promptPath = path.join(store, `${id}.txt`); await fs.writeFile(promptPath, prompt);
      jobs.push({ id, agentName: id === 'seat-a' ? 'Frontend Reviewer' : 'Frontend Security Reviewer', description: 'Review frozen source', promptPath, promptSha256: hash(prompt), resultKind: 'primary', expected });
    }
    const planPath = path.join(store, 'plan.json');
    await fs.writeFile(planPath, JSON.stringify({ schema: 'review-stage-v1', repoPath: repo, storePath: store, runId: 'run', stageId: 'primary', snapshotId: 'snapshot', kind: 'primary', jobs }));
    const chatToken = {};
    const cancellation = { isCancellationRequested: false, onCancellationRequested() { return { dispose() {} }; } } as vscode.CancellationToken;
    const options = { input: { planPath }, toolInvocationToken: chatToken } as unknown as vscode.LanguageModelToolInvocationOptions<unknown>;
    const result = await tool.invoke(options, cancellation) as unknown as ToolResult;
    assert.equal(calls.length, 2);
    for (const call of calls) {
      assert.equal(call.name, 'runSubagent'); assert.equal(call.token, chatToken);
      assert.ok(['Frontend Reviewer', 'Frontend Security Reviewer'].includes(call.input.agentName!));
      assert.equal(Object.hasOwn(call.input, 'model'), false);
      assert.equal(call.input.description, 'Review frozen source');
    }
    const returnedText = (result.content[0] as TextPart).value;
    assert.ok(Buffer.byteLength(returnedText) < 2_000);
    assert.ok(!returnedText.includes('large-result-content'));
    const returned = JSON.parse(returnedText);
    const bytes = await fs.readFile(returned.manifest.path);
    assert.equal(hash(bytes), returned.manifest.sha256);
    const manifest = JSON.parse(bytes.toString('utf8'));
    assert.equal(manifest.counts.returned, 2);
    assert.equal(Object.hasOwn(manifest.execution, 'model'), false);
    assert.equal(manifest.execution.modelPolicy, 'extension-model-first');
    assert.equal(manifest.execution.maxRetries, 20);
    assert.equal(Object.hasOwn(manifest.execution, 'attemptTimeoutMinutes'), false);
    const firstJob = JSON.parse(await fs.readFile(manifest.jobs[0].result.path, 'utf8'));
    const matchingCall = calls.find(call => JSON.parse(call.input.prompt!).packet_id === firstJob.jobId)!;
    assert.equal(hash(await fs.readFile(firstJob.attempts[0].raw.path)), hash(matchingCall.input.prompt!));
    assert.equal(Object.hasOwn(firstJob.attempts[0], 'model'), false);
    assert.equal(firstJob.attempts[0].modelSelection, 'agent-configured');
    await assert.rejects(async () => tool.invoke(options, cancellation), /EEXIST/);
    assert.equal(calls.length, 2);
    // A stage setting wins over the shared setting and the plan, even when invalid.
    config.set('primaryModel', 'Unknown model (wrong-provider)');
    config.set('model', 'Other BYOK (other)');
    hostEnvironment.remoteName = 'ssh-remote';
    fake.workspace.workspaceFolders[0]!.uri.scheme = 'vscode-remote';
    const remotePlan = JSON.parse(await fs.readFile(planPath, 'utf8'));
    remotePlan.runId = 'remote-run';
    remotePlan.model = 'Other BYOK (other)';
    await fs.writeFile(planPath, JSON.stringify(remotePlan));
    await assert.rejects(async () => tool.invoke(options, cancellation), /Unavailable model "Unknown model/);
    assert.equal(calls.length, 2);
    const select = commands.get('reviewDispatcher.selectPrimary')!;
    await select();
    assert.equal(config.get('primaryModel'), 'Unknown model (wrong-provider)');
    choices.push('Company BYOK (company)');
    await select();
    assert.equal(config.get('primaryModel'), 'Company BYOK (company)');
    await tool.invoke(options, cancellation);
    assert.equal(calls.length, 4);
    assert.deepEqual(calls.slice(2).map(call => call.input.model), ['Company BYOK (company)', 'Company BYOK (company)']);

    config.delete('primaryModel');
    await fs.writeFile(planPath, JSON.stringify({ ...remotePlan, runId: 'primary-shared-fallback', model: 'Company BYOK (company)' }));
    await tool.invoke(options, cancellation);
    assert.deepEqual(calls.slice(4).map(call => call.input.model), ['Other BYOK (other)', 'Other BYOK (other)']);

    // Copilot SDK sessions may invoke the tool without a ChatRequest token.
    await fs.writeFile(planPath, JSON.stringify({ ...remotePlan, runId: 'tokenless' }));
    const sdk = require('../sdk.js') as typeof import('../sdk.js');
    const agents: string[] = [];
    let stopped = false;
    sdk.connectSdk = async () => ({
      models: ['sdk-model', 'model-b'],
      efforts: { 'sdk-model': ['high', 'low'], 'model-b': ['none', 'low', 'med', 'high', 'xhigh', 'max'] },
      client: {
        async createSession(config: import('@github/copilot-sdk', { with: { 'resolution-mode': 'import' } }).SessionConfig) {
          assert.equal(config.model, 'sdk-model');
          assert.equal(config.reasoningEffort, 'high');
          assert.equal(config.customAgents![0]!.reasoningEffort, 'high');
          assert.equal(config.agent, config.customAgents![0]!.name);
          assert.ok(config.customAgents![0]!.prompt.length > 100);
          agents.push(config.agent!);
          return {
            rpc: { agent: { async getCurrent() { return { agent: { name: config.agent } }; } } },
            async sendAndWait({ prompt }: { prompt: string }) { return { data: { content: prompt } }; },
            async disconnect() {},
          };
        },
        async stop() { stopped = true; },
      } as unknown as Awaited<ReturnType<typeof sdk.connectSdk>>['client'],
    });
    const tools = fake.lm.tools;
    fake.lm.tools = [];
    await assert.rejects(async () => tool.invoke({ input: { planPath }, toolInvocationToken: undefined }, cancellation), /sdkModels/);
    assert.equal(stopped, true);
    stopped = false;
    assert.equal(agents.length, 0);
    const effort = commands.get('reviewDispatcher.selectEffort')!;
    choices.push('model-b', 'none');
    await effort();
    choices.push('Other BYOK (other)', 'sdk-model', 'high');
    await commands.get('reviewDispatcher.selectMapping')!();
    assert.deepEqual(config.get('sdkModels'), { 'Other BYOK (other)': 'sdk-model' });
    assert.deepEqual(config.get('sdkReasoningEfforts'), { 'model-b': 'none', 'sdk-model': 'high' });
    choices.push('model-b', '使用模型預設值');
    await effort();
    assert.deepEqual(config.get('sdkReasoningEfforts'), { 'sdk-model': 'high' });
    config.set('sdkReasoningEfforts', { 'sdk-model': 'max' });
    await assert.rejects(async () => tool.invoke({ input: { planPath }, toolInvocationToken: undefined }, cancellation), /sdk-model.*max/);
    assert.equal(agents.length, 0);
    choices.push('sdk-model', 'high');
    await effort();
    assert.equal(stopped, true);
    stopped = false;
    const tokenless = await tool.invoke({ input: { planPath }, toolInvocationToken: undefined }, cancellation) as unknown as ToolResult;
    fake.lm.tools = tools;
    assert.equal(calls.length, 6);
    assert.equal(stopped, true);
    assert.deepEqual(agents.sort(), ['frontend-reviewer', 'frontend-security-reviewer']);
    const tokenlessRef = JSON.parse((tokenless.content[0] as TextPart).value);
    const tokenlessManifest = JSON.parse(await fs.readFile(tokenlessRef.manifest.path, 'utf8'));
    assert.equal(tokenlessManifest.counts.returned, 2);

    config.delete('model');
    config.set('primaryModel', 'Company BYOK (company)');
    const expected = { packet_id: 'validator-packet', snapshot_id: 'snapshot', scope_id: 'scope', pass_id: 'coverage', batch_id: 'batch', draft_id: 'draft' };
    const validatorPrompt = JSON.stringify({ ...expected, valid: true, verdict_supported: true, checked_ids: [], unresolved_ids: [], inspected_raw_ids: [], inspected_evidence_ids: [], finding_checks: [], errors: [], missing_evidence: [] });
    const validatorPath = path.join(store, 'validator.txt'); await fs.writeFile(validatorPath, validatorPrompt);
    const validator = { id: 'validator', agentName: 'Frontend Review Validator', description: 'Validate frozen evidence', promptPath: validatorPath, promptSha256: hash(validatorPrompt), resultKind: 'validator', expected };
    const validationPlan = { ...remotePlan, stageId: 'validation', kind: 'validation', jobs: [validator] };
    delete validationPlan.model;
    await fs.writeFile(planPath, JSON.stringify(validationPlan));
    await assert.rejects(async () => tool.invoke(options, cancellation), /Missing validator model/);
    assert.equal(calls.length, 6);

    config.set('model', 'Company BYOK (company)');
    config.set('validationModel', 'Other BYOK (other)');
    await fs.writeFile(planPath, JSON.stringify({ ...validationPlan, model: 'Company BYOK (company)' }));
    const validationResult = await tool.invoke(options, cancellation) as unknown as ToolResult;
    assert.equal(calls.at(-1)!.input.agentName, 'Frontend Review Validator');
    assert.equal(calls.at(-1)!.input.model, 'Other BYOK (other)');
    const validationRef = JSON.parse((validationResult.content[0] as TextPart).value);
    const validationManifest = JSON.parse(await fs.readFile(validationRef.manifest.path, 'utf8'));
    assert.equal(validationManifest.execution.model, 'Other BYOK (other)');
    const validatorResult = JSON.parse(await fs.readFile(validationManifest.jobs[0].result.path, 'utf8'));
    assert.equal(validatorResult.attempts[0].model, 'Other BYOK (other)');
    assert.equal(validatorResult.attempts[0].modelSelection, 'explicit');

    config.delete('model');
    config.delete('validationModel');
    await fs.writeFile(planPath, JSON.stringify({ ...validationPlan, runId: 'validation-plan-fallback', model: 'Company BYOK (company)' }));
    await tool.invoke(options, cancellation);
    assert.equal(calls.at(-1)!.input.model, 'Company BYOK (company)');

    // Repairs keep each job's prior model unless the repair job specifies one.
    config.set('model', 'Unknown model (wrong-provider)');
    config.set('primaryModel', 'Unknown primary model (wrong-provider)');
    config.set('validationModel', 'Unknown validation model (wrong-provider)');
    const repairJobs = await Promise.all([...jobs, validator].map(async job => {
      const prompt = (await fs.readFile(job.promptPath, 'utf8')) + '\n';
      const promptPath = `${job.promptPath}.repair`;
      await fs.writeFile(promptPath, prompt);
      return { ...job, promptPath, promptSha256: hash(prompt) };
    }));
    const repairOverride = { ...repairJobs[1]!, model: 'Other BYOK (other)' };
    const repairPlan = {
      ...validationPlan, stageId: 'repair', kind: 'repair', model: 'Unknown plan model (wrong-provider)',
      jobs: [repairJobs[0], repairOverride, repairJobs[2]],
    };
    await fs.writeFile(planPath, JSON.stringify(repairPlan));
    const beforeMixed = calls.length;
    const repairResult = await tool.invoke(options, cancellation) as unknown as ToolResult;
    assert.deepEqual(Object.fromEntries(calls.slice(beforeMixed).map(call => [call.input.agentName, call.input.model])), {
      'Frontend Reviewer': 'Company BYOK (company)',
      'Frontend Security Reviewer': 'Other BYOK (other)',
      'Frontend Review Validator': 'Other BYOK (other)',
    });
    const repairRef = JSON.parse((repairResult.content[0] as TextPart).value);
    const repairManifest = JSON.parse(await fs.readFile(repairRef.manifest.path, 'utf8'));
    for (const job of repairManifest.jobs) {
      const jobResult = JSON.parse(await fs.readFile(job.result.path, 'utf8'));
      assert.equal(jobResult.attempts.length, 2);
      const lastAttempt = jobResult.attempts.at(-1);
      assert.equal(lastAttempt.model, calls.slice(beforeMixed).find(call => call.input.agentName === lastAttempt.agentName)!.input.model);
    }

    await fs.writeFile(planPath, JSON.stringify({ ...repairPlan, runId: 'run', jobs: [repairJobs[0]] }));
    await tool.invoke(options, cancellation);
    assert.equal(Object.hasOwn(calls.at(-1)!.input, 'model'), false);
  } finally {
    loader._load = original;
    await fs.rm(root, { recursive: true, force: true });
  }
});
