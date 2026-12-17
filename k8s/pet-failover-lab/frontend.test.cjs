const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

async function main() {
  const elements = new Map();
  const handlers = {};
  const calls = [];
  const queue = [];
  let assigned;
  function element(id) {
    if (!elements.has(id)) elements.set(id, {textContent:'', className:'', disabled:false,
      addEventListener(name, fn) {handlers[name] = fn;}});
    return elements.get(id);
  }
  const response = (ok, data, extra={}) => ({ok, json:async()=>data, url:'http://localhost:8080/backend-login', redirected:false, ...extra});
  queue.push(response(true, {db:true}));
  const context = vm.createContext({
    document: {getElementById:element},
    fetch: async (url, opts) => {
      calls.push({url, opts});
      const item = queue.shift();
      if (item instanceof Error) throw item;
      if (!item) throw new Error('Unexpected request');
      return typeof item === 'function' ? item() : item;
    },
    AbortSignal:{timeout:()=>({})},
    FormData: class { *[Symbol.iterator]() {yield ['email','test@example.invalid']; yield ['password','test'];}},
    URLSearchParams, URL,
    window:{location:{origin:'http://localhost:8080',assign:value=>assigned=value}},
    setInterval:()=>0
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname,'frontend.js'),'utf8'),context);
  await new Promise(setImmediate);
  assert.equal(element('status').className,'status up');

  queue.push(response(false, {})); await context.checkHealth();
  assert.equal(element('status').className,'status down');
  queue.push(response(true,{db:false})); await context.checkHealth();
  assert.equal(element('status').className,'status down');
  queue.push(new Error('network timeout')); await context.checkHealth();
  assert.equal(element('status').className,'status down');
  queue.push(response(true,{db:true})); await context.checkHealth();
  assert.equal(element('status').className,'status up');

  const submit=()=>handlers.submit({preventDefault(){}});
  queue.push(response(true,{})); await submit();
  assert.match(element('form-message').textContent,/email/);
  assert.equal(assigned,undefined);
  queue.push(response(true,{}, {redirected:true,url:'http://localhost:8080/owner'}));
  await submit(); assert.equal(assigned,'/owner');
  assigned=undefined;
  queue.push(response(false,{})); await submit();
  assert.equal(element('status').className,'status down');
  assert.equal(assigned,undefined);
  assert.equal(element('submit').disabled,false);
  queue.push(new Error('network down')); await submit();
  assert.match(element('form-message').textContent,/Нет ответа/);

  let release;
  queue.push(()=>new Promise(resolve=>release=resolve));
  const pending=submit();
  const before=calls.length;
  await submit();
  await context.checkHealth();
  assert.equal(calls.length,before,'No duplicate submit or overlapping health during login');
  release(response(true,{})); await pending;
  const posts=calls.filter(c=>c.opts.method==='POST');
  assert.equal(posts.length,5,'No automatic POST retry');
  assert.equal(posts[0].opts.body.get('email'),'test@example.invalid');
  assert.equal(posts[0].opts.credentials,'same-origin');
  console.log('PASS: availability, DB failure, timeout, recovery, login success, invalid login, outage, duplicate protection, no POST retry');
}
main().catch(e=>{console.error(e);process.exitCode=1;});
