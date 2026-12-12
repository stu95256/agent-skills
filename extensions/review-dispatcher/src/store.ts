import { createHash, randomUUID } from 'node:crypto';
import { execFile } from 'node:child_process';
import * as fs from 'node:fs/promises';
import * as path from 'node:path';
import { promisify } from 'node:util';
import { Artifact, Job, Plan, strictJson } from './protocol.js';
import type { Attempt, JobResult } from './scheduler.js';

const execute = promisify(execFile);
export const hash = (bytes: Uint8Array | string): string => createHash('sha256').update(bytes).digest('hex');
const json = (value: unknown): Buffer => Buffer.from(JSON.stringify(value, null, 2) + '\n', 'utf8');

export function contains(parent: string, child: string): boolean {
  const relative = path.relative(parent, child);
  return relative === '' || (!relative.startsWith(`..${path.sep}`) && relative !== '..' && !path.isAbsolute(relative));
}

// Resolve existing ancestors as well, so a not-yet-created path cannot hide a symlink.
export async function resolvePath(candidate: string): Promise<string> {
  if (!path.isAbsolute(candidate)) throw new Error('Expected an absolute filesystem path');
  try { return await fs.realpath(candidate); }
  catch (error) {
    if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error;
    const parent = path.dirname(candidate);
    if (parent === candidate) throw error;
    return path.join(await resolvePath(parent), path.basename(candidate));
  }
}

export class EvidenceStore {
  private constructor(readonly root: string, readonly repo: string, readonly boundaries: string[]) {}

  static async open(repoPath: string, storePath: string): Promise<EvidenceStore> {
    const candidate = await fs.realpath(repoPath);
    const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.toUpperCase().startsWith('GIT_')));
    Object.assign(env, { GIT_OPTIONAL_LOCKS: '0', GIT_TERMINAL_PROMPT: '0', GIT_NO_REPLACE_OBJECTS: '1', GIT_NO_LAZY_FETCH: '1' });
    const git = async (flag: string) => {
      const result = await execute('git', ['--no-optional-locks', '-C', candidate, 'rev-parse', flag], { env, maxBuffer: 1_048_576 });
      const value = result.stdout.replace(/[\r\n]+$/, '');
      return fs.realpath(path.resolve(candidate, value));
    };
    const repo = await git('--show-toplevel');
    const boundaries = [repo, await git('--git-dir'), await git('--git-common-dir')];
    const root = await resolvePath(storePath);
    if (boundaries.some(boundary => contains(boundary, root))) throw new Error('Store must be outside the checkout and Git directories');
    const store = new EvidenceStore(root, repo, boundaries);
    await fs.mkdir(await store.checked('objects'), { recursive: true });
    return store;
  }

  async checked(...parts: string[]): Promise<string> {
    const candidate = path.resolve(this.root, ...parts);
    const resolved = await resolvePath(candidate);
    if (!contains(this.root, resolved) || this.boundaries.some(boundary => contains(boundary, resolved))) {
      throw new Error('Evidence path escapes the external store');
    }
    return resolved;
  }

  async read(candidate: string): Promise<Buffer> {
    const checked = await this.checked(candidate);
    return fs.readFile(checked);
  }

  async put(bytes: Buffer | string): Promise<Artifact> {
    const data = typeof bytes === 'string' ? Buffer.from(bytes, 'utf8') : bytes;
    const sha256 = hash(data);
    const target = await this.checked('objects', sha256);
    await this.publish(target, data);
    return { id: `sha256:${sha256}`, sha256, size: data.length, path: target };
  }

  async putJson(value: unknown): Promise<Artifact> { return this.put(json(value)); }

  async verify(artifact: Artifact): Promise<void> {
    const bytes = await this.read(artifact.path);
    if (artifact.id !== `sha256:${artifact.sha256}` || bytes.length !== artifact.size || hash(bytes) !== artifact.sha256) {
      throw new Error(`Artifact hash/length mismatch: ${artifact.path}`);
    }
  }

  async publish(target: string, bytes: Buffer): Promise<void> {
    target = await this.checked(target);
    await fs.mkdir(await this.checked(path.dirname(target)), { recursive: true });
    const pending = await this.checked(path.dirname(target), `.pending-${randomUUID()}`);
    const file = await fs.open(pending, 'wx', 0o600);
    try { await file.writeFile(bytes); await file.sync(); } finally { await file.close(); }
    try {
      try { await fs.link(pending, target); }
      catch (error) { if ((error as NodeJS.ErrnoException).code !== 'EEXIST') throw error; }
      if (!(await fs.readFile(target)).equals(bytes)) throw new Error(`Refusing to overwrite immutable artifact: ${target}`);
    } finally { await fs.unlink(pending); }
  }

  async writeJson(target: string, value: unknown): Promise<Artifact> {
    const artifact = await this.putJson(value);
    await this.publish(target, json(value));
    return artifact;
  }
}

export class StageStore {
  private constructor(readonly evidence: EvidenceStore, readonly plan: Plan, readonly directory: string, readonly planRef: Artifact, readonly execution: Record<string, unknown>) {}

  static async create(evidence: EvidenceStore, plan: Plan, original: Buffer, execution: Record<string, unknown> = {}): Promise<StageStore> {
    const run = await evidence.checked('dispatch', plan.runId);
    await fs.mkdir(run, { recursive: true });
    await evidence.writeJson(path.join(run, 'identity.json'), {
      schema: 'review-run-v1', runId: plan.runId, repo: evidence.repo, snapshotId: plan.snapshotId,
    });
    const directory = await evidence.checked(run, 'stages', plan.stageId);
    await fs.mkdir(path.dirname(directory), { recursive: true });
    // Exclusive stage creation prevents a second main-agent invocation from replaying it.
    await fs.mkdir(directory);
    const planRef = await evidence.put(original);
    await evidence.writeJson(path.join(directory, 'stage.json'), { plan: planRef, execution, state: 'running' });
    return new StageStore(evidence, plan, directory, planRef, execution);
  }

  async journal(job: Job): Promise<JobJournal> {
    const directory = await this.evidence.checked('dispatch', this.plan.runId, 'jobs', job.id);
    await fs.mkdir(directory, { recursive: true });
    const lock = await this.evidence.checked(directory, 'active');
    await fs.mkdir(lock); // Left in place on an unknown outcome or host crash.
    try {
      const attempts: Attempt[] = [];
      for (let n = 1; ; n++) {
        const start = path.join(directory, `${n}-start.json`);
        try { await fs.access(start); }
        catch (error) { if ((error as NodeJS.ErrnoException).code === 'ENOENT') break; throw error; }
        const attempt = strictJson((await this.evidence.read(path.join(directory, `${n}-result.json`))).toString('utf8')) as Attempt;
        if (attempt.number !== n || attempt.jobId !== job.id || attempt.status === 'unknown') throw new Error('Unsettled/corrupt prior attempt; cannot redispatch');
        if (attempt.raw) await this.evidence.verify(attempt.raw);
        if (attempt.normalized) await this.evidence.verify(attempt.normalized);
        attempts.push(attempt);
      }
      return new JobJournal(this, job, directory, lock, attempts);
    } catch (error) {
      await fs.rmdir(lock);
      throw error;
    }
  }

  async finish(results: JobResult[], state: 'settled' | 'interrupted'): Promise<Artifact> {
    const jobs = [];
    for (const result of results) {
      const artifact = await this.evidence.writeJson(path.join(this.directory, 'jobs', `${result.jobId}.json`), result);
      jobs.push({ jobId: result.jobId, status: result.status, attempts: result.attempts.length, result: artifact });
    }
    const counts = Object.fromEntries(['returned', 'failed', 'cancelled', 'unknown'].map(status => [status, results.filter(result => result.status === status).length]));
    return this.evidence.writeJson(path.join(this.directory, 'manifest.json'), {
      schema: 'review-stage-result-v1', runId: this.plan.runId, stageId: this.plan.stageId,
      snapshotId: this.plan.snapshotId, kind: this.plan.kind, state, counts,
      plan: this.planRef, execution: this.execution, jobs,
      note: 'returned means a well-formed worker response, not review acceptance or approval. Read raw and normalized artifacts and apply the review gates.',
    });
  }
}

export class JobJournal {
  constructor(readonly stage: StageStore, readonly job: Job, readonly directory: string, readonly lock: string, readonly attempts: Attempt[]) {}

  async start(number: number): Promise<void> {
    await this.stage.evidence.writeJson(path.join(this.directory, `${number}-start.json`), {
      jobId: this.job.id, stageId: this.stage.plan.stageId, number, startedAt: new Date().toISOString(), promptSha256: this.job.promptSha256,
      agentName: this.job.agentName, resultKind: this.job.resultKind, expected: this.job.expected,
    });
  }

  async finish(attempt: Attempt): Promise<void> {
    await this.stage.evidence.writeJson(path.join(this.directory, `${attempt.number}-result.json`), attempt);
    this.attempts.push(attempt);
  }

  async release(unknown: boolean): Promise<void> { if (!unknown) await fs.rmdir(this.lock); }
}
