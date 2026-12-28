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

// Exercise the shipped selection and copy callbacks with a clipboard double.
const {runInNewContext}=await import('node:vm')
const script=await readFile(new URL('../site/pulse.js',import.meta.url),'utf8')
const markup=await readFile(new URL('../site/index.html',import.meta.url),'utf8')
const fields={install:{textContent:markup.match(/<code id="install"[^>]*>([^<]+)/)[1]},
  python:{value:'3.12'},'wheel-status':{}}
const button={dataset:{},hasAttribute:()=>true,setAttribute(){}}
let copied
runInNewContext(script.slice(script.indexOf("document.querySelectorAll('[data-copy]"),script.indexOf('const study =')),{
  document:{querySelectorAll:()=>[button],querySelector:()=>fields.install,getElementById:id=>fields[id]},
  navigator:{clipboard:{writeText:async s=>{copied=s}}},setTimeout(){}
})
for(const version of ['3.12','3.14','3.13','3.12']){
  fields.python.value=version
  fields.python.onchange()
  await button.onclick()
  const tag='cp'+version.replace('.','')
  assert.ok(fields['wheel-status'].textContent.includes(version+' · '+tag))
  assert.equal(copied,fields.install.textContent)
  assert.ok(copied.endsWith(tag+'-'+tag+'-manylinux_2_34_x86_64.whl'))
}
