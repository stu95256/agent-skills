// Worker agents are named "<Domain> <Role>" (for example "Frontend Reviewer" or "Backend Review Validator").
// The same Extension serves every domain plugin, so the allowlist is a role pattern, not a fixed roster.
export const WORKER_NAME_PATTERN = /^[A-Z][A-Za-z0-9]*(?: (?:Security Reviewer|Reviewer|Review Validator))$/;
export const VALIDATOR_SUFFIX = ' Review Validator';
export const isWorkerName = (name: unknown): name is string => typeof name === 'string' && WORKER_NAME_PATTERN.test(name);
export const isValidatorName = (name: string): boolean => name.endsWith(VALIDATOR_SUFFIX);
export const DEFAULT_MAX_RETRIES = 20;
export const RETRY_DELAY_MS = 3_000;
export const RATE_LIMIT_RETRY_DELAY_MS = 60_000;

export interface Artifact {
  id: string;
  path: string;
  sha256: string;
  size: number;
}

export interface Job {
  id: string;
  agentName: string;
  model?: string;
  description: string;
  promptPath: string;
  promptSha256: string;
  resultKind: 'primary' | 'validator' | 'auxiliary';
  expected: Record<string, string>;
}

export interface Plan {
  schema: 'review-stage-v1';
  repoPath: string;
  storePath: string;
  runId: string;
  stageId: string;
  snapshotId: string;
  kind: 'primary' | 'validation' | 'final-manifest' | 'repair';
  model?: string;
  jobs: Job[];
}

export function object(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

export function nonempty(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0;
}

export function safeId(value: unknown): value is string {
  return typeof value === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}$/.test(value);
}

// JSON.parse alone silently accepts duplicate keys and non-finite numbers.
export function strictJson(text: string): unknown {
  const parsed: unknown = JSON.parse(text);
  let offset = 0;
  const space = () => { while (/\s/.test(text[offset] ?? '') && offset < text.length) offset++; };
  const string = (): string => {
    const start = offset++;
    while (offset < text.length) {
      const char = text[offset++];
      if (char === '\\') offset++;
      else if (char === '"') break;
    }
    return JSON.parse(text.slice(start, offset)) as string;
  };
  const visit = (): void => {
    space();
    if (text[offset] === '{') {
      offset++;
      space();
      const keys = new Set<string>();
      while (text[offset] !== '}') {
        const key = string();
        if (keys.has(key)) throw new Error(`Duplicate JSON key: ${key}`);
        keys.add(key);
        space(); offset++; // colon; syntax was checked by JSON.parse
        visit(); space();
        if (text[offset] !== ',') break;
        offset++; space();
      }
      offset++;
    } else if (text[offset] === '[') {
      offset++; space();
      while (text[offset] !== ']') {
        visit(); space();
        if (text[offset] !== ',') break;
        offset++;
      }
      offset++;
    } else if (text[offset] === '"') {
      string();
    } else {
      const start = offset;
      while (offset < text.length && !/[\s,\]}]/.test(text[offset]!)) offset++;
      const atom: unknown = JSON.parse(text.slice(start, offset));
      if (typeof atom === 'number' && !Number.isFinite(atom)) throw new Error('Non-finite JSON number');
    }
  };
  visit();
  return parsed;
}

export function parsePlan(text: string): Plan {
  const plan = strictJson(text.replace(/^\uFEFF/, ''));
  if (!object(plan) || plan.schema !== 'review-stage-v1') throw new Error('Invalid stage plan schema');
  for (const key of ['repoPath', 'storePath', 'snapshotId']) {
    if (!nonempty(plan[key])) throw new Error(`Missing plan ${key}`);
  }
  if (!safeId(plan.runId) || !safeId(plan.stageId)) throw new Error('Invalid run/stage ID');
  if (!['primary', 'validation', 'final-manifest', 'repair'].includes(String(plan.kind))) throw new Error('Invalid stage kind');
  if (plan.model !== undefined && !nonempty(plan.model)) throw new Error('Invalid model');
  if (!Array.isArray(plan.jobs)) throw new Error('jobs must be an array');
  const ids = new Set<string>();
  for (const job of plan.jobs) {
    if (!object(job) || !safeId(job.id) || ids.has(job.id)) throw new Error('Invalid or duplicate job ID');
    ids.add(job.id);
    if (!isWorkerName(job.agentName)) throw new Error('Worker is not allowlisted');
    if (plan.kind === 'repair' && job.model !== undefined && !nonempty(job.model)) throw new Error(`Invalid repair model for job ${job.id}`);
    for (const key of ['description', 'promptPath']) if (!nonempty(job[key])) throw new Error(`Missing job ${key}`);
    if (typeof job.promptSha256 !== 'string' || !/^[a-f0-9]{64}$/.test(job.promptSha256)) throw new Error('Invalid prompt SHA-256');
    if (!['primary', 'validator', 'auxiliary'].includes(String(job.resultKind))) throw new Error('Invalid result kind');
    if ((job.resultKind === 'validator') !== isValidatorName(job.agentName)) throw new Error('Worker/result kind mismatch');
    if (!object(job.expected) || Object.values(job.expected).some(value => !nonempty(value))) throw new Error('Invalid expected identities');
    const required = ['packet_id', 'snapshot_id', 'scope_id'];
    if (job.resultKind === 'primary') required.push('reviewer_id', 'skill_used', 'skill_path');
    if (job.resultKind === 'validator') required.push('pass_id', 'batch_id', 'draft_id');
    for (const key of required) if (!nonempty(job.expected[key])) throw new Error(`Missing expected ${key}`);
    if (job.expected.snapshot_id !== plan.snapshotId) throw new Error('Job snapshot differs from stage');
  }
  return plan as unknown as Plan;
}

export function normalizeResult(raw: string, job: Job): { record: Record<string, unknown>; transformations: string[] } {
  let text = raw;
  const transformations: string[] = [];
  if (text.startsWith('\uFEFF')) { text = text.slice(1); transformations.push('strip BOM'); }
  if (text.trim() !== text) { text = text.trim(); transformations.push('strip outer whitespace'); }
  const fence = /^```(?:json)?[ \t]*\r?\n([\s\S]*?)\r?\n```$/.exec(text);
  if (fence) { text = fence[1]!; transformations.push('unwrap one complete JSON fence'); }
  const record = strictJson(text);
  if (!object(record)) throw new Error('Expected one complete JSON object');
  for (const [key, expected] of Object.entries(job.expected)) {
    if (record[key] !== expected) throw new Error(`Mismatched result identity: ${key}`);
  }
  if (job.resultKind === 'primary') {
    if (!['completed', 'blocked', 'degraded'].includes(String(record.status))) throw new Error('Missing primary completion status');
    for (const key of ['findings', 'reviewed_scope', 'unreviewed_scope', 'evidence', 'missing_evidence']) {
      if (!Array.isArray(record[key])) throw new Error(`Missing primary ${key}`);
    }
  } else if (job.resultKind === 'validator') {
    for (const key of ['valid', 'verdict_supported']) if (typeof record[key] !== 'boolean') throw new Error(`Missing validator ${key}`);
    for (const key of ['checked_ids', 'unresolved_ids', 'inspected_raw_ids', 'inspected_evidence_ids', 'finding_checks', 'errors', 'missing_evidence']) {
      if (!Array.isArray(record[key])) throw new Error(`Missing validator ${key}`);
    }
  } else {
    if (!['matched', 'mismatch', 'skipped', 'unavailable', 'partial'].includes(String(record.status)) || !Array.isArray(record.checks)) {
      throw new Error('Invalid auxiliary result');
    }
  }
  return { record, transformations };
}
