import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { Artifact, Job, normalizeResult, parsePlan, strictJson } from '../protocol.js';
import { Attempt, Capacity, Handle, Invoke, Journal, PreparedJob, runStage, sleep } from '../scheduler.js';

const job = (id: string): Job => ({
  id, agentName: 'Frontend Reviewer', description: 'Review frozen input', promptPath: '/external/prompt.txt',
  promptSha256: 'a'.repeat(64), resultKind: 'primary',
  expected: { packet_id: id, snapshot_id: 'snapshot', scope_id: 'scope', reviewer_id: id, skill_used: 'code-review-and-quality', skill_path: '/installed/skill/SKILL.md' },
});
const response = (item: Job, changes = {}): string => JSON.stringify({
  ...item.expected, status: 'completed', reviewed_scope: ['cell'], unreviewed_scope: [], findings: [], evidence: [], missing_evidence: [], ...changes,
});
class MemoryJournal implements Journal {
  attempts: Attempt[] = [];
  starts: number[] = [];
  retainedLock = false;
  async start(number: number) { this.starts.push(number); }
  async finish(attempt: Attempt) { this.attempts.push(attempt); }
  async release(unknown: boolean) { this.retainedLock = unknown; }
}
class MemorySink {
  files = new Map<string, string>();
  async put(text: string): Promise<Artifact> {
    const sha256 = createHash('sha256').update(text).digest('hex');
    this.files.set(sha256, text);
    return { id: `sha256:${sha256}`, sha256, size: Buffer.byteLength(text), path: `/external/${sha256}` };
  }
  async putJson(value: unknown) { return this.put(JSON.stringify(value)); }
}
const prepare = (id: string): PreparedJob => ({ job: job(id), prompt: 'frozen input', journal: new MemoryJournal() });
const handle = (result: Promise<string>): Handle => ({ result, cancel() {} });
const deferred = <T>() => {
  let resolve!: (value: T) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
};
const options = () => ({ maxRetries: 9, capacity: new Capacity(0), signal: new AbortController().signal, wait: async (_ms: number, _signal: AbortSignal) => {} });

test('launches all twenty ready jobs and returns only after the last one settles', async () => {
  const prepared = Array.from({ length: 20 }, (_, i) => prepare(`job-${i}`));
  const running = prepared.map(() => deferred<string>());
  let started = 0;
  let returned = false;
  const stage = runStage(prepared, () => handle(running[started++]!.promise), new MemorySink(), options()).then(results => { returned = true; return results; });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(started, 20);
  for (let i = 0; i < 19; i++) running[i]!.resolve(response(prepared[i]!.job));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(returned, false);
  running[19]!.resolve(response(prepared[19]!.job));
  assert.equal((await stage).filter(result => result.status === 'returned').length, 20);
});

test('nine failures then success on attempt ten, with exactly nine 3-second waits', async () => {
  const item = prepare('retry');
  const waits: number[] = [];
  let calls = 0;
  const result = await runStage([item], current => handle(++calls < 10 ? Promise.reject(new Error('connection interrupted')) : Promise.resolve(response(current))), new MemorySink(), {
    ...options(), wait: async ms => { waits.push(ms); },
  });
  assert.equal(result[0]!.status, 'returned');
  assert.equal(calls, 10);
  assert.deepEqual(waits, Array(9).fill(3_000));
});

test('configured twenty retries allow twenty failures and a successful twenty-first attempt', async () => {
  const item = prepare('twenty-retries'); let calls = 0;
  const [result] = await runStage([item], current => handle(++calls <= 20
    ? Promise.reject(new Error('connection interrupted')) : Promise.resolve(response(current))), new MemorySink(), { ...options(), maxRetries: 20 });
  assert.equal(result!.status, 'returned');
  assert.equal(calls, 21);
});

test('zero retries stop after the first failed attempt', async () => {
  let calls = 0;
  const [result] = await runStage([prepare('no-retries')], () => { calls++; return handle(Promise.reject(new Error('failed'))); }, new MemorySink(), { ...options(), maxRetries: 0 });
  assert.equal(result!.status, 'failed');
  assert.equal(calls, 1);
});

test('ten failures are terminal without an eleventh invocation or rerunning a successful sibling', async () => {
  const calls = new Map<string, number>();
  const waits: number[] = [];
  const result = await runStage([prepare('good'), prepare('bad')], current => {
    calls.set(current.id, (calls.get(current.id) ?? 0) + 1);
    return handle(current.id === 'good' ? Promise.resolve(response(current)) : Promise.reject(new Error('disconnected')));
  }, new MemorySink(), { ...options(), wait: async ms => { waits.push(ms); } });
  assert.deepEqual(result.map(item => item.status), ['returned', 'failed']);
  assert.equal(calls.get('good'), 1); assert.equal(calls.get('bad'), 10);
  assert.equal(result[1]!.attempts.length, 10);
  assert.deepEqual(waits, Array(9).fill(3_000));
});

test('error text in a fulfilled tool result is retried and exact raw text is retained', async () => {
  const raw = 'Agent error: connection reset\r\n';
  const sink = new MemorySink();
  const result = await runStage([prepare('bad')], () => handle(Promise.resolve(raw)), sink, options());
  assert.equal(result[0]!.status, 'failed');
  assert.equal(result[0]!.attempts.length, 10);
  assert.equal(sink.files.get(result[0]!.attempts[0]!.raw!.sha256), raw);
});

test('each failure selects its own delay from thrown or returned rate-limit messages', async () => {
  const item = prepare('mixed-errors'); const sink = new MemorySink();
  const waits: number[] = []; const progress: string[] = []; let calls = 0;
  const result = await runStage([item], current => {
    switch (++calls) {
      case 1: return handle(Promise.reject(new Error('Agent interrupted: Rate limit exceeded. Try again later.')));
      case 2: return handle(Promise.reject(new Error('connection interrupted')));
      case 3: return handle(Promise.resolve('Agent interrupted: RATE LIMIT EXCEEDED\r\n'));
      case 4: return handle(Promise.resolve('Agent error: connection reset'));
      case 5: throw new Error('Rate limit exceeded during invocation');
      case 6: return handle(Promise.reject('Rate limit exceeded'));
      default: return handle(Promise.resolve(response(current)));
    }
  }, sink, { ...options(), wait: async ms => { waits.push(ms); }, progress: message => { progress.push(message); } });
  assert.equal(result[0]!.status, 'returned'); assert.equal(calls, 7);
  assert.deepEqual(waits, [60_000, 3_000, 60_000, 3_000, 60_000, 60_000]);
  assert.deepEqual(progress.filter(message => message.includes('retry after')), waits.map(ms => `mixed-errors: retry after ${ms / 1_000} seconds`));
  assert.equal(sink.files.get(result[0]!.attempts[2]!.raw!.sha256), 'Agent interrupted: RATE LIMIT EXCEEDED\r\n');
});

test('rate-limit classification survives a persisted journal between stages', async () => {
  const item = prepare('persisted-rate-limit'); const sink = new MemorySink();
  const controller = new AbortController(); const waits: number[] = [];
  await runStage([item], () => handle(Promise.resolve('Agent interrupted: Rate limit exceeded')), sink, {
    ...options(), signal: controller.signal, wait: async (ms, signal) => { controller.abort(); await sleep(ms, signal); },
  });
  const journal = new MemoryJournal();
  journal.attempts = JSON.parse(JSON.stringify(item.journal.attempts));
  assert.equal(journal.attempts[0]!.rateLimited, true);
  const [result] = await runStage([{ ...item, journal }], current => handle(Promise.resolve(response(current))), sink, {
    ...options(), wait: async ms => { waits.push(ms); },
  });
  assert.equal(result!.status, 'returned'); assert.equal(result!.attempts.length, 2);
  assert.deepEqual(waits, [60_000]);
});

test('blocked review is returned for main-agent repair, without pretending acceptance or retrying blindly', async () => {
  const item = prepare('blocked');
  const result = await runStage([item], current => handle(Promise.resolve(response(current, { status: 'blocked', reviewed_scope: [], unreviewed_scope: ['cell'], missing_evidence: ['caller'] }))), new MemorySink(), options());
  assert.equal(result[0]!.status, 'returned');
  assert.equal(result[0]!.attempts.length, 1);
});

test('normalization preserves raw bytes and records the sole complete fence extraction', async () => {
  const item = prepare('fenced'); const sink = new MemorySink();
  const raw = '\uFEFF\n```json\n' + response(item.job) + '\n```\n';
  const [result] = await runStage([item], () => handle(Promise.resolve(raw)), sink, options());
  const attempt = result!.attempts[0]!;
  assert.equal(sink.files.get(attempt.raw!.sha256), raw);
  const normalized = JSON.parse(sink.files.get(attempt.normalized!.sha256)!);
  assert.deepEqual(normalized.transformations, ['strip BOM', 'strip outer whitespace', 'unwrap one complete JSON fence']);
});

test('pending worker waits for settlement without an attempt timeout', async () => {
  const item = prepare('pending'); const pending = deferred<string>(); let calls = 0;
  const stage = runStage([item], () => { calls++; return handle(pending.promise); }, new MemorySink(), options());
  await new Promise(resolve => setTimeout(resolve, 25));
  assert.equal(calls, 1);
  assert.equal(item.journal.attempts.length, 0);
  pending.resolve(response(item.job));
  assert.equal((await stage)[0]!.status, 'returned');
});

test('unacknowledged cancellation retains the lock, interrupts the stage and never duplicates the call', async () => {
  const item = prepare('unknown'); const capacity = new Capacity(0); let calls = 0;
  const controller = new AbortController();
  const result = await runStage([item], () => {
    calls++; queueMicrotask(() => controller.abort()); return handle(new Promise(() => {}));
  }, new MemorySink(), { ...options(), capacity, signal: controller.signal, cancellationGraceMs: 5 });
  assert.equal(result[0]!.status, 'unknown'); assert.equal(calls, 1);
  assert.equal(capacity.unsafe, true); assert.equal((item.journal as MemoryJournal).retainedLock, true);
});

test('user cancellation during retry delay prevents any further dispatch', async () => {
  const controller = new AbortController(); let calls = 0;
  const result = await runStage([prepare('cancel')], () => { calls++; return handle(Promise.reject(new Error('interrupted'))); }, new MemorySink(), {
    ...options(), signal: controller.signal, wait: async (ms, signal) => { controller.abort(); await sleep(ms, signal); },
  });
  assert.equal(calls, 1); assert.equal(result[0]!.status, 'cancelled');
});

test('cancellation while recording an attempt never launches a new worker', async () => {
  const item = prepare('before-launch'); const controller = new AbortController(); let calls = 0;
  item.journal.start = async () => { controller.abort(); };
  const result = await runStage([item], () => { calls++; return handle(Promise.resolve(response(item.job))); }, new MemorySink(), { ...options(), signal: controller.signal });
  assert.equal(calls, 0); assert.equal(result[0]!.status, 'cancelled');
});

test('failure to request cancellation is unknown and cannot cause a duplicate retry', async () => {
  let calls = 0;
  const controller = new AbortController();
  const result = await runStage([prepare('cancel-error')], () => {
    calls++; queueMicrotask(() => controller.abort());
    return { result: new Promise(() => {}), cancel() { throw new Error('cancel transport failed'); } };
  }, new MemorySink(), { ...options(), signal: controller.signal });
  assert.equal(calls, 1); assert.equal(result[0]!.status, 'unknown');
});

test('positive concurrency cap is shared across simultaneous stages', async () => {
  const capacity = new Capacity(2); let active = 0; let peak = 0;
  const invoke: Invoke = current => handle((async () => {
    active++; peak = Math.max(peak, active);
    await new Promise(resolve => setTimeout(resolve, 5)); active--; return response(current);
  })());
  await Promise.all([
    runStage([prepare('a'), prepare('b')], invoke, new MemorySink(), { ...options(), capacity }),
    runStage([prepare('c'), prepare('d')], invoke, new MemorySink(), { ...options(), capacity }),
  ]);
  assert.equal(peak, 2);
});

test('retry cooldown releases capacity so a queued sibling can execute', async () => {
  const sequence: string[] = []; const firstWait = deferred<void>(); let calls = 0;
  const stage = runStage([prepare('a'), prepare('b')], current => {
    sequence.push(current.id);
    if (current.id === 'a' && ++calls === 1) return handle(Promise.reject(new Error('interrupted')));
    return handle(Promise.resolve(response(current)));
  }, new MemorySink(), { ...options(), capacity: new Capacity(1), wait: async () => firstWait.promise });
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(sequence, ['a', 'b']); firstWait.resolve(); await stage;
  assert.deepEqual(sequence, ['a', 'b', 'a']);
});

test('prior attempts consume the same ten-attempt budget across correction stages', async () => {
  const item = prepare('lineage'); let calls = 0;
  await runStage([item], () => { calls++; return handle(Promise.reject(new Error('interrupted'))); }, new MemorySink(), options());
  const second = await runStage([item], () => { calls++; return handle(Promise.resolve(response(item.job))); }, new MemorySink(), options());
  assert.equal(calls, 10); assert.equal(second[0]!.status, 'failed');
});

test('unchanged assignments reuse success even when expected keys are reordered', async () => {
  const item = prepare('reuse'); const sink = new MemorySink(); let calls = 0;
  const invoke: Invoke = current => { calls++; return handle(Promise.resolve(response(current))); };
  await runStage([item], invoke, sink, options());
  const reordered = { ...item, job: { ...item.job, expected: Object.fromEntries(Object.entries(item.job.expected).reverse()) } };
  const [result] = await runStage([reordered], invoke, sink, options());
  assert.equal(result!.status, 'returned'); assert.equal(calls, 1);
  assert.equal(result!.attempts.length, 1);
});

test('changing the named worker with the same packet launches the requested worker', async () => {
  const item = prepare('security'); const sink = new MemorySink(); const workers: string[] = [];
  const invoke: Invoke = current => { workers.push(current.agentName); return handle(Promise.resolve(response(current))); };
  await runStage([item], invoke, sink, options());
  const changed = { ...item, job: { ...item.job, agentName: 'Frontend Security Reviewer' as const } };
  const [result] = await runStage([changed], invoke, sink, options());
  assert.deepEqual(workers, ['Frontend Reviewer', 'Frontend Security Reviewer']);
  assert.equal(result!.status, 'returned'); assert.equal(result!.attempts.length, 2);
  assert.equal(result!.attempts.at(-1)!.agentName, 'Frontend Security Reviewer');
});

test('changed result kinds or expected identities cannot reuse a successful packet', async () => {
  for (const change of ['kind', 'value', 'added-key', 'removed-key']) {
    const item = prepare(change); item.job.expected.revision = 'original';
    const sink = new MemorySink(); let calls = 0;
    const invoke: Invoke = current => {
      calls++;
      return handle(Promise.resolve(current.resultKind === 'auxiliary'
        ? JSON.stringify({ ...current.expected, status: 'matched', checks: [] }) : response(current)));
    };
    await runStage([item], invoke, sink, options());
    const changed: PreparedJob = { ...item, job: { ...item.job, expected: { ...item.job.expected } } };
    if (change === 'kind') changed.job.resultKind = 'auxiliary';
    if (change === 'value') changed.job.expected.reviewer_id = 'replacement';
    if (change === 'added-key') changed.job.expected.extra_identity = 'new';
    if (change === 'removed-key') delete changed.job.expected.revision;
    const [result] = await runStage([changed], invoke, sink, options());
    assert.equal(calls, 2, change); assert.equal(result!.status, 'returned', change);
    const normalized = JSON.parse(sink.files.get(result!.attempts.at(-1)!.normalized!.sha256)!);
    for (const [key, value] of Object.entries(changed.job.expected)) assert.equal(normalized.record[key], value, change);
  }
});

test('changing an explicit model requires a fresh attempt within the original budget', async () => {
  const item = prepare('model'); const sink = new MemorySink(); let calls = 0;
  const invoke: Invoke = current => { calls++; return handle(Promise.resolve(response(current))); };
  await runStage([item], invoke, sink, { ...options(), model: 'First (provider)' });
  const [result] = await runStage([item], invoke, sink, { ...options(), model: 'Second (provider)' });
  await runStage([item], invoke, sink, { ...options(), model: 'Second (provider)' });
  assert.equal(calls, 2); assert.equal(result!.attempts.length, 2);
  assert.equal(result!.attempts.at(-1)!.model, 'Second (provider)');
  const [agentConfigured] = await runStage([item], invoke, sink, options());
  await runStage([item], invoke, sink, options());
  assert.equal(calls, 3); assert.equal(agentConfigured!.attempts.length, 3);
  assert.equal(agentConfigured!.attempts.at(-1)!.modelSelection, 'agent-configured');
  assert.equal(Object.hasOwn(agentConfigured!.attempts.at(-1)!, 'model'), false);
});

test('legacy results without assignment metadata are audited but never reused as a match', async () => {
  const item = prepare('legacy'); const sink = new MemorySink(); let calls = 0;
  const invoke: Invoke = current => { calls++; return handle(Promise.resolve(response(current))); };
  await runStage([item], invoke, sink, options());
  const legacy = item.journal.attempts[0]!;
  delete legacy.resultKind; delete legacy.expected;
  const [result] = await runStage([item], invoke, sink, options());
  assert.equal(calls, 2); assert.equal(result!.attempts.length, 2);
});

test('changing assignment identity cannot reset an exhausted ten-attempt budget', async () => {
  const item = prepare('exhausted'); const sink = new MemorySink(); let calls = 0;
  await runStage([item], () => { calls++; return handle(Promise.reject(new Error('interrupted'))); }, sink, options());
  const changed = { ...item, job: { ...item.job, agentName: 'Frontend Security Reviewer' as const } };
  const [result] = await runStage([changed], current => { calls++; return handle(Promise.resolve(response(current))); }, sink, options());
  assert.equal(calls, 10); assert.equal(result!.status, 'failed'); assert.equal(result!.attempts.length, 10);
});

test('duplicate keys, surrounding prose, wrong identities and truncated JSON are rejected', () => {
  assert.throws(() => strictJson('{"a":1,"a":2}'), /Duplicate/);
  assert.throws(() => strictJson('{"a":{"x":1,"x":2}}'), /Duplicate/);
  assert.throws(() => strictJson('{"a":1e400}'), /Non-finite/);
  assert.deepEqual(strictJson('{"a":[1,{"escaped\\\"key":true}],"b":null}'), { a: [1, { 'escaped"key': true }], b: null });
  const current = job('valid');
  assert.throws(() => normalizeResult('Explanation\n' + response(current), current));
  assert.throws(() => normalizeResult(response(current, { snapshot_id: 'other' }), current), /identity/);
  assert.throws(() => normalizeResult(response(current).slice(0, -1), current));
});

test('worker allowlist is a domain-neutral role pattern', () => {
  const plan = { schema: 'review-stage-v1', repoPath: '/repo', storePath: '/store', runId: 'run', stageId: 'primary', snapshotId: 'snapshot', kind: 'primary', jobs: [job('seat')] };
  for (const name of ['Frontend Reviewer', 'Backend Reviewer', 'Backend Security Reviewer']) {
    assert.equal(parsePlan(JSON.stringify({ ...plan, jobs: [{ ...job('seat'), agentName: name }] })).jobs.length, 1, name);
  }
  for (const name of ['Backend Review', 'Reviewer', 'Backend Implementer', 'VS Code Skill Creator', 'frontend Reviewer', 'Backend  Reviewer']) {
    assert.throws(() => parsePlan(JSON.stringify({ ...plan, jobs: [{ ...job('seat'), agentName: name }] })), /allowlisted/, name);
  }
});

test('plan rejects duplicate seats, inherited coordinators, wrong snapshots and role mismatch', () => {
  const plan = { schema: 'review-stage-v1', repoPath: '/repo', storePath: '/store', runId: 'run', stageId: 'primary', snapshotId: 'snapshot', kind: 'primary', jobs: [job('seat')] };
  assert.equal(parsePlan(JSON.stringify(plan)).jobs.length, 1);
  assert.throws(() => parsePlan(JSON.stringify({ ...plan, jobs: [job('seat'), job('seat')] })), /duplicate/);
  assert.throws(() => parsePlan(JSON.stringify({ ...plan, jobs: [{ ...job('seat'), agentName: 'Frontend Review' }] })), /allowlisted/);
  assert.throws(() => parsePlan(JSON.stringify({ ...plan, snapshotId: 'other' })), /snapshot/);
  assert.throws(() => parsePlan(JSON.stringify({ ...plan, jobs: [{ ...job('seat'), agentName: 'Frontend Review Validator' }] })), /mismatch/);
});

test('launch interval spaces actual invocations even when journal writes finish out of order', async () => {
  let now = 0;
  const slowJournal = deferred<void>();
  const first = prepare('a');
  const start = first.journal.start.bind(first.journal);
  first.journal.start = async number => {
    await slowJournal.promise;
    now += 1900;
    await start(number);
  };
  const launches: [string, number][] = [];
  const invoke: Invoke = item => {
    launches.push([item.id, now]);
    return handle(Promise.resolve(response(item)));
  };
  const o = {
    ...options(), capacity: new Capacity(0, () => now), launchIntervalMs: 2000,
    wait: async (ms: number) => { now += ms; },
  };
  const sink = new MemorySink();
  const slowStage = runStage([first], invoke, sink, o);
  const ready = await runStage([prepare('b')], invoke, sink, o);
  slowJournal.resolve();
  const slow = await slowStage;
  assert.deepEqual([ready[0]?.status, slow[0]?.status], ['returned', 'returned']);
  assert.deepEqual(launches, [['b', 0], ['a', 2000]]);
});
