import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as fs from 'node:fs/promises';
import * as path from 'node:path';
import { execFileSync } from 'node:child_process';
import { EvidenceStore, StageStore, hash } from '../store.js';
import { Job, Plan } from '../protocol.js';
import { runStage, Capacity } from '../scheduler.js';

async function fixture() {
  const root = await fs.mkdtemp(path.join(process.cwd(), '.dispatcher-test-'));
  assert.equal(path.dirname(root), process.cwd());
  const repo = path.join(root, 'repo'); await fs.mkdir(repo);
  execFileSync('git', ['init', '-q', repo]);
  const storePath = path.join(root, 'evidence');
  const store = await EvidenceStore.open(repo, storePath);
  const job = {
    id: 'seat-a', agentName: 'Frontend Reviewer' as const, description: 'Independent review', promptPath: path.join(storePath, 'prompt.txt'),
    promptSha256: hash('packet'), resultKind: 'primary' as const,
    expected: { packet_id: 'packet', snapshot_id: 'snapshot', scope_id: 'scope', reviewer_id: 'reviewer', skill_used: 'baseline', skill_path: '/installed/skill/SKILL.md' },
  };
  const plan: Plan = { schema: 'review-stage-v1', repoPath: repo, storePath, runId: 'run', stageId: 'primary', snapshotId: 'snapshot', kind: 'primary', jobs: [job] };
  return { root, repo, store, plan, cleanup: () => fs.rm(root, { recursive: true, force: true }) };
}

test('store retains exact UTF-8, shares evidence-helper content IDs and refuses overwritten artifacts', async () => {
  const f = await fixture();
  try {
    const bytes = Buffer.from('\uFEFF\r\n中文結果\r\n', 'utf8');
    const ref = await f.store.put(bytes); await f.store.verify(ref);
    assert.equal(ref.id, `sha256:${hash(bytes)}`); assert.equal(ref.size, bytes.length);
    assert.deepEqual(await f.store.read(ref.path), bytes);
    await f.store.publish(path.join(f.store.root, 'immutable.json'), Buffer.from('first'));
    await assert.rejects(() => f.store.publish(path.join(f.store.root, 'immutable.json'), Buffer.from('second')), /overwrite/);
    await fs.writeFile(ref.path, 'corrupted');
    await assert.rejects(() => f.store.verify(ref), /mismatch/);
  } finally { await f.cleanup(); }
});

test('rejects evidence inside checkout, Git metadata and symlinks into checkout', async () => {
  const f = await fixture();
  try {
    await assert.rejects(() => EvidenceStore.open(f.repo, path.join(f.repo, 'evidence')), /outside/);
    await assert.rejects(() => EvidenceStore.open(f.repo, path.join(f.repo, '.git', 'evidence')), /outside/);
    const redirected = path.join(f.root, 'redirected');
    await fs.symlink(f.repo, redirected, process.platform === 'win32' ? 'junction' : 'dir');
    await assert.rejects(() => EvidenceStore.open(f.repo, path.join(redirected, 'new-evidence')), /outside/);
    await assert.rejects(() => f.store.read(path.join(f.root, 'outside.txt')), /escapes/);
  } finally { await f.cleanup(); }
});

test('run identity and stage reservation prevent changed snapshots and duplicate dispatch', async () => {
  const f = await fixture();
  try {
    await StageStore.create(f.store, f.plan, Buffer.from(JSON.stringify(f.plan)));
    await assert.rejects(() => StageStore.create(f.store, f.plan, Buffer.from(JSON.stringify(f.plan))), /EEXIST/);
    const changed: Plan = { ...f.plan, stageId: 'other', snapshotId: 'changed' };
    await assert.rejects(() => StageStore.create(f.store, changed, Buffer.from(JSON.stringify(changed))), /overwrite/);
  } finally { await f.cleanup(); }
});

test('full disk-backed stage preserves successful and failed jobs in a small final manifest', async () => {
  const f = await fixture();
  try {
    const good = f.plan.jobs[0]!; good.id = 'manifest'; // Job names cannot collide with stage bookkeeping.
    const bad = { ...good, id: 'seat-b' };
    f.plan.jobs.push(bad);
    const stage = await StageStore.create(f.store, f.plan, Buffer.from(JSON.stringify(f.plan)));
    const prepared = await Promise.all(f.plan.jobs.map(async job => ({ job, prompt: 'packet', journal: await stage.journal(job) })));
    const raw = JSON.stringify({ ...good.expected, status: 'completed', reviewed_scope: [], unreviewed_scope: [], findings: [], evidence: [], missing_evidence: [], padding: '大'.repeat(100_000) });
    const results = await runStage(prepared, job => ({ result: job.id === good.id ? Promise.resolve(raw) : Promise.reject(new Error('random interruption')), cancel() {} }), f.store, {
      signal: new AbortController().signal, capacity: new Capacity(0), maxRetries: 9, wait: async () => {},
    });
    const ref = await stage.finish(results, 'settled'); await f.store.verify(ref);
    const manifestBytes = await f.store.read(ref.path);
    assert.ok(manifestBytes.length < 5_000);
    const manifest = JSON.parse(manifestBytes.toString('utf8'));
    assert.equal(manifest.state, 'settled'); assert.equal(manifest.counts.returned, 1); assert.equal(manifest.counts.failed, 1);
    assert.equal(manifest.jobs[1].attempts, 10); assert.equal(manifest.jobs[1].status, 'failed');
    const success = JSON.parse((await f.store.read(manifest.jobs[0].result.path)).toString('utf8'));
    assert.equal((await f.store.read(success.attempts[0].raw.path)).toString('utf8'), raw);
    // Repair stages cannot reset the consumed budget by repeating the same job ID.
    const repair = { ...f.plan, stageId: 'repair', kind: 'repair' as const };
    const next = await StageStore.create(f.store, repair, Buffer.from(JSON.stringify(repair)));
    const journal = await next.journal(bad); assert.equal(journal.attempts.length, 10); await journal.release(false);
  } finally { await f.cleanup(); }
});

test('unfinished attempt after a host interruption cannot be silently retried', async () => {
  const f = await fixture();
  try {
    const stage = await StageStore.create(f.store, f.plan, Buffer.from(JSON.stringify(f.plan)));
    const journal = await stage.journal(f.plan.jobs[0]!); await journal.start(1);
    await journal.release(true);
    await assert.rejects(() => stage.journal(f.plan.jobs[0]!), /EEXIST/);
  } finally { await f.cleanup(); }
});

test('disk-backed correction stages reuse only the same worker and result contract', async () => {
  const f = await fixture(); const workers: string[] = [];
  try {
    const original = f.plan.jobs[0]!;
    const execute = async (stageId: string, job: Job) => {
      // Reopen the store so reuse depends on persisted metadata, not an in-memory journal.
      const evidence = await EvidenceStore.open(f.repo, f.store.root);
      const plan: Plan = { ...f.plan, stageId, kind: 'repair', jobs: [job] };
      const stage = await StageStore.create(evidence, plan, Buffer.from(JSON.stringify(plan)));
      const journal = await stage.journal(job);
      const results = await runStage([{ job, prompt: 'packet', journal }], current => {
        workers.push(current.agentName);
        return { result: Promise.resolve(JSON.stringify({ ...current.expected, status: 'completed', reviewed_scope: [], unreviewed_scope: [], findings: [], evidence: [], missing_evidence: [] })), cancel() {} };
      }, evidence, { signal: new AbortController().signal, capacity: new Capacity(0), maxRetries: 9, wait: async () => {} });
      await stage.finish(results, 'settled');
      return results[0]!;
    };
    await execute('original', original);
    const reused = await execute('unchanged', { ...original, expected: Object.fromEntries(Object.entries(original.expected).reverse()) });
    assert.equal(reused.attempts.length, 1); assert.equal(workers.length, 1);
    const security = await execute('security', { ...original, agentName: 'Frontend Security Reviewer' });
    assert.equal(security.status, 'returned'); assert.equal(security.attempts.length, 2);
    assert.deepEqual(workers, ['Frontend Reviewer', 'Frontend Security Reviewer']);
    const corrected = await execute('corrected', { ...original, agentName: 'Frontend Security Reviewer', expected: { ...original.expected, reviewer_id: 'corrected-reviewer' } });
    assert.equal(corrected.status, 'returned'); assert.equal(corrected.attempts.length, 3);
    const latest = corrected.attempts.at(-1)!;
    assert.equal(latest.agentName, 'Frontend Security Reviewer');
    const normalized = JSON.parse((await f.store.read(latest.normalized!.path)).toString('utf8'));
    assert.equal(normalized.record.reviewer_id, 'corrected-reviewer');
  } finally { await f.cleanup(); }
});
