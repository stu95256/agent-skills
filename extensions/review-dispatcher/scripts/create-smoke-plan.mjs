import * as path from 'node:path';
import { randomUUID } from 'node:crypto';
import { EvidenceStore, hash } from '../dist/store.js';

const args = process.argv.slice(2);
const values = new Map();
for (let i = 0; i < args.length; i += 2) {
  if (!['--repo', '--store', '--domain'].includes(args[i]) || !args[i + 1]) throw new Error('Usage: node scripts/create-smoke-plan.mjs --repo ABSOLUTE_PATH --store EXTERNAL_ABSOLUTE_PATH [--domain Frontend]');
  values.set(args[i], args[i + 1]);
}
for (const key of ['--repo', '--store']) if (!values.has(key)) throw new Error(`Missing ${key}`);
const domain = values.get('--domain') ?? 'Frontend';
const store = await EvidenceStore.open(values.get('--repo'), values.get('--store'));
const runId = `smoke-${randomUUID()}`;
const jobs = [];
for (const id of ['smoke-a', 'smoke-b']) {
  const expected = { packet_id: `${runId}-${id}`, snapshot_id: runId, scope_id: 'transport-smoke', reviewer_id: id, skill_used: 'dispatcher-transport-smoke', skill_path: 'injected:dispatcher-transport-smoke' };
  const result = { ...expected, skill_read: false, skill_criteria_injected: true, status: 'completed', reviewed_scope: ['transport-only'], unreviewed_scope: [], findings: [], evidence: [], missing_evidence: [] };
  const prompt = `This is a transport smoke check, not a code review. Do not read, edit, execute tools, delegate, or claim review approval. Injected criterion: return the following JSON object exactly as your complete final response, without a fence or commentary:\n${JSON.stringify(result)}\n`;
  const promptPath = await store.checked('smoke-plans', runId, `${id}.txt`);
  await store.publish(promptPath, Buffer.from(prompt, 'utf8'));
  jobs.push({ id, agentName: id === 'smoke-a' ? `${domain} Reviewer` : `${domain} Security Reviewer`, description: 'Verify dispatcher transport', promptPath, promptSha256: hash(prompt), resultKind: 'primary', expected });
}
const plan = { schema: 'review-stage-v1', repoPath: store.repo, storePath: store.root, runId, stageId: 'primary', snapshotId: runId, kind: 'primary', jobs };
const planPath = path.join(store.root, 'smoke-plans', runId, 'plan.json');
await store.writeJson(planPath, plan);
process.stdout.write(JSON.stringify({ planPath, note: 'No workers were started. Invoke the runStage Chat tool once with this path.' }) + '\n');
