import { test } from 'node:test';
import assert from 'node:assert/strict';
import Module from 'node:module';
import * as fs from 'node:fs/promises';
import * as path from 'node:path';
import { execFileSync } from 'node:child_process';
import type * as vscode from 'vscode';
import { hash } from '../store.js';

test('Extension defers reviewer models to agent configuration, preserves validator selection, and returns only file references', async () => {
  const root = await fs.mkdtemp(path.join(process.cwd(), '.dispatcher-test-'));
  assert.equal(path.dirname(root), process.cwd());
  const repo = path.join(root, 'repo'); const store = path.join(root, 'store');
  await fs.mkdir(repo); await fs.mkdir(store); execFileSync('git', ['init', '-q', repo]);
  const registered = new Map<string, vscode.LanguageModelTool<unknown>>();
  const calls: { name: string; token: unknown; input: Record<string, string> }[] = [];
  class TextPart { constructor(readonly value: string) {} }
  class ToolResult { constructor(readonly content: unknown[]) {} }
  class TokenSource { token = {}; cancel() {} dispose() {} }
  const config = new Map<string, unknown>([['maxConcurrency', 0], ['maxRetries', 20], ['model', 'Company BYOK (company)']]);
  const hostEnvironment: { remoteName?: string } = {};
  const fake = {
    version: '1.148.0', env: hostEnvironment,
    LanguageModelTextPart: TextPart, LanguageModelToolResult: ToolResult, CancellationTokenSource: TokenSource,
    commands: { registerCommand() { return { dispose() {} }; } },
    window: { createOutputChannel() { return { appendLine() {}, show() {}, dispose() {} }; } },
    workspace: { isTrusted: true, workspaceFolders: [{ uri: { scheme: 'file', fsPath: repo } }], getConfiguration() { return { get(key: string, fallback: unknown) { return config.get(key) ?? fallback; } }; } },
    lm: {
      tools: [{ name: 'runSubagent', inputSchema: { properties: { prompt: {}, description: {}, agentName: {}, model: {} } } }],
      async selectChatModels() { return [{ id: 'company-model', name: 'Company BYOK', vendor: 'company' }]; },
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
    assert.equal(manifest.execution.modelPolicy, 'agent-configured-reviewers-explicit-validators');
    assert.equal(manifest.execution.maxRetries, 20);
    assert.equal(Object.hasOwn(manifest.execution, 'attemptTimeoutMinutes'), false);
    const firstJob = JSON.parse(await fs.readFile(manifest.jobs[0].result.path, 'utf8'));
    const matchingCall = calls.find(call => JSON.parse(call.input.prompt!).packet_id === firstJob.jobId)!;
    assert.equal(hash(await fs.readFile(firstJob.attempts[0].raw.path)), hash(matchingCall.input.prompt!));
    assert.equal(Object.hasOwn(firstJob.attempts[0], 'model'), false);
    assert.equal(firstJob.attempts[0].modelSelection, 'agent-configured');
    await assert.rejects(async () => tool.invoke(options, cancellation), /EEXIST/);
    assert.equal(calls.length, 2);
    await assert.rejects(async () => tool.invoke({ input: { planPath }, toolInvocationToken: undefined }, cancellation), /active Local Chat/);
    // Neither a global setting nor a stage override may replace reviewer frontmatter.
    config.set('model', 'Unknown model (wrong-provider)');
    hostEnvironment.remoteName = 'ssh-remote';
    fake.workspace.workspaceFolders[0]!.uri.scheme = 'vscode-remote';
    const remotePlan = JSON.parse(await fs.readFile(planPath, 'utf8'));
    remotePlan.runId = 'remote-run';
    remotePlan.model = 'Unknown plan override (wrong-provider)';
    await fs.writeFile(planPath, JSON.stringify(remotePlan));
    await tool.invoke(options, cancellation);
    assert.equal(calls.length, 4);
    for (const call of calls) assert.equal(Object.hasOwn(call.input, 'model'), false);

    const expected = { packet_id: 'validator-packet', snapshot_id: 'snapshot', scope_id: 'scope', pass_id: 'coverage', batch_id: 'batch', draft_id: 'draft' };
    const validatorPrompt = JSON.stringify({ ...expected, valid: true, verdict_supported: true, checked_ids: [], unresolved_ids: [], inspected_raw_ids: [], inspected_evidence_ids: [], finding_checks: [], errors: [], missing_evidence: [] });
    const validatorPath = path.join(store, 'validator.txt'); await fs.writeFile(validatorPath, validatorPrompt);
    const validator = { id: 'validator', agentName: 'Frontend Review Validator', description: 'Validate frozen evidence', promptPath: validatorPath, promptSha256: hash(validatorPrompt), resultKind: 'validator', expected };
    const validationPlan = { ...remotePlan, runId: 'validation-run', stageId: 'validation', kind: 'validation', jobs: [validator] };
    delete validationPlan.model;
    await fs.writeFile(planPath, JSON.stringify(validationPlan));
    await assert.rejects(async () => tool.invoke(options, cancellation), /No model fallback/);
    config.delete('model');
    await assert.rejects(async () => tool.invoke(options, cancellation), /No model fallback/);
    assert.equal(calls.length, 4);

    config.set('model', 'Company BYOK (company)');
    const validationResult = await tool.invoke(options, cancellation) as unknown as ToolResult;
    assert.equal(calls.at(-1)!.input.agentName, 'Frontend Review Validator');
    assert.equal(calls.at(-1)!.input.model, 'Company BYOK (company)');
    const validationRef = JSON.parse((validationResult.content[0] as TextPart).value);
    const validationManifest = JSON.parse(await fs.readFile(validationRef.manifest.path, 'utf8'));
    assert.equal(validationManifest.execution.model, 'Company BYOK (company)');
    const validatorResult = JSON.parse(await fs.readFile(validationManifest.jobs[0].result.path, 'utf8'));
    assert.equal(validatorResult.attempts[0].model, 'Company BYOK (company)');
    assert.equal(validatorResult.attempts[0].modelSelection, 'explicit');

    // The plan still overrides the configured validator model, including repair/final passes.
    config.set('model', 'Unknown model (wrong-provider)');
    await fs.writeFile(planPath, JSON.stringify({ ...validationPlan, runId: 'mixed-repair-run', kind: 'repair', model: 'Company BYOK (company)', jobs: [...jobs, validator] }));
    const beforeMixed = calls.length;
    await tool.invoke(options, cancellation);
    const mixedCalls = calls.slice(beforeMixed);
    assert.equal(mixedCalls.length, 3);
    for (const call of mixedCalls) {
      assert.equal(Object.hasOwn(call.input, 'model'), call.input.agentName === 'Frontend Review Validator');
    }
    config.delete('model');
    await fs.writeFile(planPath, JSON.stringify({ ...validationPlan, runId: 'no-setting-review', jobs }));
    await tool.invoke(options, cancellation);
    assert.equal(calls.length, beforeMixed + 5);
  } finally {
    loader._load = original;
    await fs.rm(root, { recursive: true, force: true });
  }
});
