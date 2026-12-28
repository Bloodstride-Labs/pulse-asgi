import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {execute} from '../site/workbench/operation.mjs'
import {config} from '../site/workbench/config.mjs'
const sample=Object.fromEntries(config.fields.map(f=>[f.id,f.value]))
const check=(values={})=>execute({...sample,sample:true,...values},url=>readFile(url))
const result=await check()
assert.ok(result.report!==undefined||result.file)

assert.equal(result.stats.Requests,5)
assert.equal(result.stats.Failures,1)
assert.equal(result.report.total.p95_ms,311)
assert.equal(result.report.total.disconnected,1)
assert.equal(result.report.total.slow,2)
assert.deepEqual((await check({log:sample.log+'\nprivate note'})).report.skippedLines,[6])
assert.ok(!JSON.stringify(result.report).includes('response_bytes'))
await assert.rejects(check({log:'bad'}))

console.log('Pulse ASGI workbench checks passed')
