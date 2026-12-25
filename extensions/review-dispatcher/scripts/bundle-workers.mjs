import { readdir, readFile, writeFile } from 'node:fs/promises';

const workers = {};
for (const domain of ['frontend', 'backend']) {
  const directory = new URL(`../../../plugins/${domain}/com.github.copilot/agents/`, import.meta.url);
  for (const file of await readdir(directory)) {
    if (!/-review(er|-validator)\.agent\.md$/.test(file)) continue;
    const source = await readFile(new URL(file, directory), 'utf8');
    const match = /^---\r?\nname: ([^\r\n]+)\r?\n[\s\S]*?\r?\n---\r?\n([\s\S]+)$/.exec(source);
    if (!match || !match[2].trim() || workers[match[1]]) throw new Error(`Invalid worker: ${file}`);
    workers[match[1]] = match[2].trim();
  }
}
await writeFile('dist/workers.json', JSON.stringify(workers, null, 2));

