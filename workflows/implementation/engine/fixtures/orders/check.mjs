import assert from 'node:assert/strict'
import {readFileSync, existsSync} from 'node:fs'
import {orders} from './orders.mjs'

const expected = {
  query: {collection:'items', field:'status'},
  filters: {initial:'paid', all:'*'},
  table: {empty:'查無訂單'},
  page: {action:'reset', label:'清除篩選'}
}
const required = process.argv.slice(2)
const configs = Object.entries(expected).map(([key, fallback]) => {
  const file = key + '.json'
  if (!required.includes(key) && !existsSync(file)) return fallback
  const value = JSON.parse(readFileSync(file, 'utf8'))
  assert.deepEqual(value, fallback, key)
  return value
})
const model = orders(...configs, JSON.parse(readFileSync('data.json','utf8')))
assert.equal(model.view().text, 'A101')
model.select('pending')
assert.equal(model.view().text, 'A102')
model.select('void')
assert.equal(model.view().text, '查無訂單')
assert.deepEqual(model.clear(), {selected:'*', text:'A101, A102'})
assert.equal(model.view().text, 'A101, A102')
