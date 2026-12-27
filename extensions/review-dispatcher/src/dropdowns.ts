import AdmZip from 'adm-zip';

export const modelKeys = ['primaryModel', 'validationModel', 'model'];

export function withModelDropdowns(bytes: Buffer, labels: string[], version: string) {
  const archive = new AdmZip(bytes);
  const file = 'extension/package.json';
  const manifest = JSON.parse(archive.readAsText(file));
  if (manifest.publisher !== 'agent-skills' || manifest.name !== 'review-dispatcher' || manifest.version !== version) {
    throw new Error(`請選擇評審派送器 ${version} 的原始 VSIX。`);
  }
  const models = [...new Set(labels.filter(Boolean))].sort();
  if (!models.length) throw new Error('尚未偵測到模型，請先啟用模型供應商。');
  for (const key of modelKeys) {
    const property = manifest.contributes.configuration.properties['reviewDispatcher.' + key];
    property.enum = ['', ...models];
    property.enumItemLabels = [key === 'model' ? '沿用計畫設定' : '沿用共用備用模型', ...models];
  }
  archive.updateFile(file, Buffer.from(JSON.stringify(manifest, null, 4)));
  return archive.toBuffer();
}
