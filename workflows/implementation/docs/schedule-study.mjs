// Synthetic discrete-time experiment. No Git, filesystem or worker operations.
import assert from 'node:assert/strict';

const deps = { A: '', B: 'A', C: 'A', D: 'A', E: 'B', F: 'E', G: 'CDF', H: 'G' };
const ids = Object.keys(deps);
const parents = x => [...deps[x]];
const children = x => ids.filter(y => deps[y].includes(x));
const wave = x => 1 + Math.max(0, ...parents(x).map(wave));

function simulate(times, workers, gate, policy) {
  const duration = Object.fromEntries(ids.map((x, i) => [x, times[i]]));
  const rank = x => duration[x] + gate + Math.max(0, ...children(x).map(rank));
  const start = {}, end = {}, integrated = {}, queue = [];
  let free = 0;
  for (let t = 0; t < 1000; t++) {
    queue.push(...ids.filter(x => end[x] === t));
    if (queue.length && t >= free) {
      free = t + gate;
      integrated[queue.shift()] = free;
    }
    const left = ids.filter(x => !(integrated[x] <= t));
    if (!left.length) {
      for (const x of ids) {
        assert(parents(x).every(y => integrated[y] <= start[x]));
        assert(end[x] + gate <= integrated[x]);
      }
      return t;
    }
    const first = Math.min(...left.map(wave));
    const ready = left.filter(x => !(x in start) &&
      parents(x).every(y => integrated[y] <= t) &&
      (policy !== 'wave' || wave(x) === first));
    if (policy === 'critical') ready.sort((a, b) => rank(b) - rank(a));
    const slots = workers - ids.filter(x => end[x] > t).length;
    for (const x of ready.slice(0, slots)) {
      start[x] = t;
      end[x] = t + duration[x];
    }
  }
  throw new Error('Unfinished schedule');
}

for (const [scenario, times] of Object.entries({
  slowC: [3, 3, 12, 5, 4, 5, 4, 3],
  slowD: [3, 3, 4, 12, 4, 5, 4, 3],
  balanced: [3, 3, 5, 5, 4, 5, 4, 3]
})) {
  for (const gate of [1, 4]) for (const workers of [1, 2, 3, 4]) {
    const results = ['wave', 'id', 'critical'].map(p => simulate(times, workers, gate, p));
    console.log(scenario, gate, workers, ...results);
  }
}
