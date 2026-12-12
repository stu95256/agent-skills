import { Artifact, Job, RATE_LIMIT_RETRY_DELAY_MS, RETRY_DELAY_MS, normalizeResult } from './protocol.js';

export interface Attempt {
  number: number;
  jobId: string;
  agentName: string;
  model?: string;
  modelSelection?: 'explicit' | 'agent-configured';
  // Optional only for histories written by older dispatcher versions. Those
  // records still consume attempts but cannot establish an assignment match.
  resultKind?: Job['resultKind'];
  expected?: Record<string, string>;
  promptSha256: string;
  status: 'returned' | 'error' | 'timeout' | 'cancelled' | 'unknown';
  startedAt: string;
  endedAt: string;
  error?: string;
  // Retain classification when raw error text is replaced by a parse error.
  rateLimited?: boolean;
  raw?: Artifact;
  normalized?: Artifact;
}
export interface JobResult {
  jobId: string;
  status: 'returned' | 'failed' | 'cancelled' | 'unknown';
  attempts: Attempt[];
  error?: string;
}
export interface Journal {
  attempts: Attempt[];
  start(number: number): Promise<void>;
  finish(attempt: Attempt): Promise<void>;
  release(unknown: boolean): Promise<void>;
}
export interface PreparedJob { job: Job; prompt: string; journal: Journal }
export interface Handle { result: Promise<string>; cancel(): void }
export type Invoke = (job: Job, prompt: string) => Handle;
export interface Sink { put(text: string): Promise<Artifact>; putJson(value: unknown): Promise<Artifact> }

export function sleep(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const abort = () => { clearTimeout(timer); signal.removeEventListener('abort', abort); reject(new Error('Cancelled')); };
    const timer = setTimeout(() => { signal.removeEventListener('abort', abort); resolve(); }, ms);
    signal.addEventListener('abort', abort, { once: true });
    if (signal.aborted) abort();
  });
}

export class Capacity {
  private active = 0;
  private readonly listeners = new Set<() => void>();
  unsafe = false;
  private lastLaunchAt = -Infinity;
  constructor(public limit: number, private readonly now = () => performance.now()) {}
  async launch(invoke: () => Handle, intervalMs: number, signal: AbortSignal, wait: (ms: number, signal: AbortSignal) => Promise<void>): Promise<Handle> {
    while (true) {
      if (signal.aborted) throw new Error('Stage cancelled before launch');
      if (this.unsafe) throw new Error('An earlier invocation has an unknown outcome; reload after resolving it');
      const now = this.now();
      const remaining = intervalMs - (now - this.lastLaunchAt);
      if (remaining <= 0) {
        // Claim the launch and invoke synchronously so another job cannot take the same slot.
        this.lastLaunchAt = now;
        return invoke();
      }
      await wait(Math.min(Math.ceil(remaining), 2_147_483_647), signal);
    }
  }
  async acquire(signal: AbortSignal): Promise<() => void> {
    while (this.limit > 0 && this.active >= this.limit) {
      await new Promise<void>((resolve, reject) => {
        const change = () => { cleanup(); resolve(); };
        const abort = () => { cleanup(); reject(new Error('Cancelled')); };
        const cleanup = () => { this.listeners.delete(change); signal.removeEventListener('abort', abort); };
        this.listeners.add(change); signal.addEventListener('abort', abort, { once: true });
        if (signal.aborted) abort();
      });
    }
    if (signal.aborted) throw new Error('Cancelled');
    if (this.unsafe) throw new Error('An earlier invocation has an unknown outcome; reload after resolving it');
    this.active++;
    let released = false;
    return () => {
      if (released) return;
      released = true; this.active--;
      for (const listener of [...this.listeners]) listener();
    };
  }
}

interface Options {
  model?: string | ((job: Job) => string | undefined);
  maxRetries: number;
  launchIntervalMs?: number;
  cancellationGraceMs?: number;
  capacity: Capacity;
  signal: AbortSignal;
  wait?: (ms: number, signal: AbortSignal) => Promise<void>;
  progress?: (message: string) => void;
}

function matchesAssignment(attempt: Attempt, job: Job, model: string | undefined): boolean {
  const expected = attempt.expected;
  return attempt.jobId === job.id
    && attempt.agentName === job.agentName
    && attempt.promptSha256 === job.promptSha256
    && attempt.resultKind === job.resultKind
    && attempt.model === model
    && attempt.modelSelection === (model ? 'explicit' : 'agent-configured')
    && expected !== undefined
    && Object.keys(expected).length === Object.keys(job.expected).length
    && Object.entries(job.expected).every(([key, value]) => Object.hasOwn(expected, key) && expected[key] === value);
}

async function observe(handle: Handle, options: Options): Promise<{ status: Attempt['status']; raw?: string; error?: string }> {
  const settled = handle.result.then(
    raw => ({ status: 'returned' as const, raw }),
    error => ({ status: 'error' as const, error: error instanceof Error ? error.message : String(error) }),
  );
  let abort: (() => void) | undefined;
  const stop = new Promise<{ status: 'cancelled'; error: string }>(resolve => {
    abort = () => resolve({ status: 'cancelled', error: 'Stage cancelled' });
    options.signal.addEventListener('abort', abort, { once: true });
    if (options.signal.aborted) abort();
  });
  const first = await Promise.race([settled, stop]);
  if (abort) options.signal.removeEventListener('abort', abort);
  if (first.status !== 'cancelled') return first;
  try { handle.cancel(); }
  catch (error) { return { status: 'unknown', error: `Cancellation failed: ${String(error)}. No duplicate invocation was started.` }; }
  let grace: ReturnType<typeof setTimeout> | undefined;
  const acknowledgement = await Promise.race([
    settled,
    new Promise<undefined>(resolve => { grace = setTimeout(() => resolve(undefined), options.cancellationGraceMs ?? 5_000); }),
  ]);
  clearTimeout(grace);
  if (!acknowledgement) return { status: 'unknown', error: `${first.error}; cancellation did not settle the tool call. No duplicate invocation was started.` };
  return { ...first, ...(acknowledgement.status === 'returned'
    ? { raw: acknowledgement.raw }
    : { error: `${first.error}; ${acknowledgement.error}` }) };
}

export async function runStage(prepared: PreparedJob[], invoke: Invoke, sink: Sink, options: Options): Promise<JobResult[]> {
  if (!Number.isSafeInteger(options.maxRetries) || options.maxRetries < 0 || options.maxRetries >= Number.MAX_SAFE_INTEGER) throw new Error('Invalid maxRetries');
  const maxAttempts = options.maxRetries + 1;
  const controller = new AbortController();
  const abort = () => controller.abort();
  options.signal.addEventListener('abort', abort, { once: true });
  if (options.signal.aborted) controller.abort();
  const localOptions = { ...options, signal: controller.signal };
  const wait = options.wait ?? sleep;
  const run = async ({ job, prompt, journal }: PreparedJob): Promise<JobResult> => {
    let status: JobResult['status'] = 'failed';
    let error: string | undefined;
    try {
      const model = typeof options.model === 'function' ? options.model(job) : options.model;
      const last = journal.attempts.at(-1);
      if (last?.status === 'returned' && matchesAssignment(last, job, model)) {
        status = 'returned';
      } else {
        while (journal.attempts.length < maxAttempts) {
          if (controller.signal.aborted) { status = 'cancelled'; break; }
          const previous = journal.attempts.at(-1);
          if (previous && previous.status !== 'returned') {
            const delay = previous.rateLimited || /rate limit exceeded/i.test(previous.error ?? '')
              ? RATE_LIMIT_RETRY_DELAY_MS : RETRY_DELAY_MS;
            options.progress?.(`${job.id}: retry after ${delay / 1_000} seconds`);
            await wait(delay, controller.signal);
          }
          const release = await options.capacity.acquire(controller.signal);
          let attempt: Attempt;
          try {
            const number = journal.attempts.length + 1;
            const startedAt = new Date().toISOString();
            await journal.start(number);
            options.progress?.(`${job.id}: attempt ${number}/${maxAttempts}`);
            let observed: Awaited<ReturnType<typeof observe>>;
            try {
              const handle = await options.capacity.launch(() => invoke(job, prompt), options.launchIntervalMs ?? 0, controller.signal, wait);
              observed = await observe(handle, localOptions);
            }
            catch (failure) { observed = { status: controller.signal.aborted ? 'cancelled' : 'error', error: failure instanceof Error ? failure.message : String(failure) }; }
            attempt = { number, jobId: job.id, agentName: job.agentName, ...(model ? { model } : {}), modelSelection: model ? 'explicit' : 'agent-configured', resultKind: job.resultKind, expected: { ...job.expected }, promptSha256: job.promptSha256, status: observed.status, startedAt, endedAt: new Date().toISOString() };
            if (observed.error) attempt.error = observed.error;
            // Persist the exact tool-returned text before any parsing, including error text.
            if (observed.raw !== undefined) {
              attempt.raw = await sink.put(observed.raw);
              if (observed.status === 'returned') {
                try {
                  const normalized = normalizeResult(observed.raw, job);
                  attempt.normalized = await sink.putJson({ ...normalized, raw_ref: attempt.raw });
                } catch (failure) {
                  attempt.status = 'error';
                  attempt.error = failure instanceof Error ? failure.message : String(failure);
                }
              }
            }
            if (attempt.status !== 'returned') {
              attempt.rateLimited = /rate limit exceeded/i.test(`${attempt.error ?? ''}\n${observed.raw ?? ''}`);
            }
            await journal.finish(attempt);
            error = attempt.error;
            if (attempt.status === 'returned') { status = 'returned'; break; }
            if (attempt.status === 'unknown') {
              status = 'unknown'; options.capacity.unsafe = true; controller.abort(); break;
            }
            if (attempt.status === 'cancelled') { status = 'cancelled'; break; }
          } finally { release(); }
        }
      }
    } catch (failure) {
      error = failure instanceof Error ? failure.message : String(failure);
      status = controller.signal.aborted ? 'cancelled' : 'unknown';
      if (status === 'unknown') { options.capacity.unsafe = true; controller.abort(); }
    } finally { await journal.release(status === 'unknown'); }
    return { jobId: job.id, status, attempts: [...journal.attempts], ...(error ? { error } : {}) };
  };
  try {
    // All jobs are submitted before waiting. One failure never short-circuits siblings.
    const outcomes = await Promise.allSettled(prepared.map(run));
    return outcomes.map((outcome, index) => outcome.status === 'fulfilled' ? outcome.value : {
      jobId: prepared[index]!.job.id, status: 'unknown', attempts: [...prepared[index]!.journal.attempts], error: String(outcome.reason),
    });
  } finally { options.signal.removeEventListener('abort', abort); }
}
