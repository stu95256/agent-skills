import * as vscode from 'vscode';
import { randomUUID } from 'node:crypto';
import { connectSdk } from './sdk.js';

const stages = ['primaryModel', 'validationModel', 'model'];
const settings = () => vscode.workspace.getConfiguration('reviewDispatcher');

export async function openModelPanel(context: vscode.ExtensionContext) {
  const panel = vscode.window.createWebviewPanel('reviewDispatcher.models', '評審派送器 · 模型設定',
    vscode.ViewColumn.Active, { enableScripts: true, localResourceRoots: [], retainContextWhenHidden: true });
  context.subscriptions.push(panel);
  const labels = new Set<string>();
  let efforts: Record<string, string[]> = {};
  const post = (message: unknown) => panel.webview.postMessage(message);
  const refresh = () => post({
    values: Object.fromEntries(stages.map(key => [key, settings().get(key, '')])),
    aliases: settings().get('sdkModels', {}),
    selected: settings().get('sdkReasoningEfforts', {}),
  });
  const listener = vscode.workspace.onDidChangeConfiguration(event => {
    if (event.affectsConfiguration('reviewDispatcher')) void refresh();
  });
  panel.onDidDispose(() => listener.dispose());
  panel.webview.onDidReceiveMessage(async ({ key, id, value }) => {
    try {
      if (key === 'ready') {
        await refresh();
        for (const model of await vscode.lm.selectChatModels({})) labels.add(model.name + ' (' + model.vendor + ')');
        await post({ labels: [...labels].sort() });
        const backend = await connectSdk();
        try {
          efforts = backend.efforts;
          await post({ efforts });
        } finally {
          await backend.client.stop();
        }
        return;
      }
      if (typeof value !== 'string') return;
      const config = settings();
      if (stages.includes(key)) {
        if (value && !labels.has(value)) return;
        await config.update(key, value || undefined, vscode.ConfigurationTarget.Global);
      } else {
        if (typeof id !== 'string') return;
        if (key === 'sdkModels') {
          if (!labels.has(id) || (value && !Object.hasOwn(efforts, value))) return;
        } else if (key === 'sdkReasoningEfforts') {
          if (!Object.hasOwn(efforts, id) || (value && !efforts[id]?.includes(value))) return;
        } else return;
        const updated = { ...config.get<Record<string, string>>(key, {}) };
        if (value) updated[id] = value;
        else delete updated[id];
        await config.update(key, updated, vscode.ConfigurationTarget.Global);
      }
      await refresh();
      await post({ status: stages.includes(key) && settings().get(key, '') !== value
        ? '已儲存，工作區設定優先。' : '已儲存' });
    } catch (error) {
      await refresh();
      await post({ status: String(error) });
    }
  });
  const nonce = randomUUID();
  panel.webview.html = panelHtml(nonce);
}

function panelHtml(nonce: string) {
  return `<!DOCTYPE html>
<html lang="zh-Hant">
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'nonce-${nonce}'; script-src 'nonce-${nonce}'">
<style nonce="${nonce}">
body { max-width: 1050px; margin: 28px auto; padding: 0 24px; }
h1 { font-size: 20px; font-weight: 500; }
section { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,240px),1fr)); gap: 24px; }
article { min-width: 0; }
h2 { font-size: 16px; border-bottom: 1px solid var(--vscode-panel-border); padding-bottom: 10px; }
label { display: block; margin: 16px 0; }
select { display: block; margin-top: 6px; width: 100%; padding: 6px; font: inherit; color: var(--vscode-dropdown-foreground); background: var(--vscode-dropdown-background); border: 1px solid var(--vscode-dropdown-border); }
select:focus { outline: 1px solid var(--vscode-focusBorder); }
p { color: var(--vscode-descriptionForeground); }
</style>
<h1>子代理模型設定</h1>
<section></section>
<p>初審與驗證優先使用各自的模型。SDK 對應依 VS Code 模型共用，思考程度依 SDK 模型共用。</p>
<p>SDK 派送會將評審內容送至所選的 SDK 模型，請確認公司允許使用該模型。</p>
<div role="status">正在讀取模型…</div>
<script nonce="${nonce}">
const api = acquireVsCodeApi();
const state = {};
const statusLine = document.querySelector('[role=status]');
function dropdown(parent, title, options, current, fallback, key, id, disabled) {
  const label = document.createElement('label');
  label.textContent = title;
  const select = document.createElement('select');
  select.add(new Option(fallback, ''));
  if (current && !options.includes(current)) select.add(new Option(current + '（清單外）', current));
  for (const option of options) select.add(new Option(option, option));
  select.value = current;
  select.disabled = disabled;
  select.onchange = () => api.postMessage({ key, id, value: select.value });
  label.append(select);
  parent.append(label);
}
function render() {
  const section = document.querySelector('section');
  section.replaceChildren();
  for (const [key, title] of Object.entries({primaryModel:'初審', validationModel:'語意驗證', model:'共用備用'})) {
    const column = document.createElement('article');
    const heading = document.createElement('h2');
    heading.textContent = title;
    column.append(heading);
    const current = state.values[key];
    const source = current || state.values.model;
    const mapped = state.aliases[source] || '';
    const ids = Object.keys(state.efforts || {});
    const id = mapped || (ids.includes(source) ? source : '');
    const levels = state.efforts?.[id] || [];
    dropdown(column, 'VS Code 模型', state.labels || [], current,
      key === 'model' ? '沿用計畫設定' : '沿用共用備用模型', key, '', !state.labels);
    dropdown(column, 'Copilot SDK 對應', ids, mapped, '使用原始 ID 或代理設定',
      'sdkModels', source, !current || !state.efforts);
    dropdown(column, 'SDK 思考程度', levels, state.selected[id] || '',
      !id ? '請先設定 SDK 對應' : levels.length ? '使用模型預設值' : '未提供可選等級',
      'sdkReasoningEfforts', id, !id || !state.efforts || (!levels.length && !state.selected[id]));
    section.append(column);
  }
}
window.addEventListener('message', ({data}) => {
  Object.assign(state, data);
  if (data.status !== undefined) statusLine.textContent = data.status;
  if (data.efforts) statusLine.textContent = '';
  if (data.labels) statusLine.textContent = '正在讀取 SDK 模型…';
  if (state.values && !data.status) render();
});
api.postMessage({key:'ready'});
</script></html>`;
}
