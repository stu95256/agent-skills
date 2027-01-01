// Invoked by the controller inside the pinned image. No installation or external URLs.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {isDeepStrictEqual} = require('node:util');
const {createHash} = require('node:crypto');
const rule = JSON.parse(fs.readFileSync(0, 'utf8'));

async function property() {
  const fc = require('fast-check');
  const mod = await import(pathToFileURL(path.resolve(rule.entry)).href);
  const first = mod[rule.transform];
  const second = mod[rule.inverse || rule.transform];
  if (typeof first !== 'function' || typeof second !== 'function') throw Error('missing export');
  const input = rule.domain === 'integer' ? fc.integer() : fc.string({maxLength: 80});
  const result = await fc.check(fc.asyncProperty(input, async value => {
    const mapped = await first(value);
    const before = structuredClone(mapped);
    const again = await second(mapped);
    return isDeepStrictEqual(again, rule.inverse ? value : before);
  }), {seed: rule.seed, numRuns: rule.runs});
  return {kind: rule.kind, passed: !result.failed && !result.interrupted && result.numRuns === rule.runs,
          runs: result.numRuns, seed: result.seed, replay: result.counterexamplePath || ''};
}

async function browser() {
  const {chromium} = require('playwright-core');
  const instance = await chromium.launch({headless: true, executablePath: process.env.CHROMIUM_PATH});
  try {
    const page = await instance.newPage({viewport: rule.viewport, deviceScaleFactor: 1,
        serviceWorkers: 'block', locale: 'en-US', timezoneId: 'UTC', reducedMotion: 'reduce'});
    page.setDefaultTimeout(4000);
    const origin = 'http://fixture.invalid';
    const files = new Set(rule.files);
    const loaded = new Set();
    const mime = {'.html':'text/html', '.js':'text/javascript', '.mjs':'text/javascript',
                  '.css':'text/css', '.json':'application/json'};
    let broken = false;
    page.on('pageerror', () => { broken = true; });
    await page.route('**/*', async route => {
      const url = new URL(route.request().url());
      const file = decodeURIComponent(url.pathname.slice(1));
      if (url.origin !== origin || !files.has(file)) {
        broken = true;
        return route.abort();
      }
      loaded.add(file);
      return route.fulfill({path: file, contentType: mime[path.extname(file)] || 'application/octet-stream'});
    });
    const response = await page.goto(origin + '/' + rule.entry.split('/').map(encodeURIComponent).join('/'));
    if (!response?.ok()) throw Error('entry unavailable');
    let assertions = 0;
    for (const step of rule.steps) {
      const el = page.locator(step.selector);
      switch (step.action) {
        case 'click': await el.click(); break;
        case 'fill': await el.fill(step.value); break;
        case 'press': await el.press(step.value); break;
        case 'visible': await el.waitFor({state:'visible'}); assertions++; break;
        case 'text':
          await el.waitFor({state:'visible'});
          await page.waitForFunction(({selector, value}) =>
            document.querySelector(selector)?.innerText === value, step);
          assertions++;
          break;
        case 'focused':
          await page.waitForFunction(selector => document.activeElement === document.querySelector(selector),
                                     step.selector);
          assertions++;
          break;
        default: throw Error('unsupported browser action');
      }
    }
    const result = {kind: rule.kind, assertions, passed: assertions > 0};
    if (rule.kind === 'visual') {
      await page.evaluate(() => document.fonts.ready);
      const png = await page.screenshot({animations:'disabled', caret:'hide'});
      result.screenshotSha256 = createHash('sha256').update(png).digest('hex');
      result.passed &&= result.screenshotSha256 === rule.baselineSha256;
    }
    result.passed &&= !broken && loaded.size === files.size;
    return result;
  } finally {
    await instance.close();
  }
}

(rule.kind === 'property' ? property() : browser()).then(r => process.stdout.write(JSON.stringify(r)))
  .catch(error => {
    if (error.name === 'TimeoutError') process.stdout.write(JSON.stringify({kind:rule.kind, passed:false}));
    else process.exitCode = 2;
  });
