// Run from the repository root after npm ci and npm install --no-save --package-lock=false jsdom@24.
// Compile the real Svelte page with simulated authentication and a memory-only gateway.
const { JSDOM } = require('jsdom'),
  fs = require('fs'),
  assert = require('assert/strict');

const dom = new JSDOM('<body/>', { url: 'http://localhost/', runScripts: 'outside-only', pretendToBeVisual: true }),
  w = dom.window;
let calls = [],
  updated = 0;
const device = (address, product, kind) => ({ adapter: 'garage', address, product, kind });
const devices = [device('a', '0133', 'plant'), device('b', '0050', 'arcadia'), device('c', '0036', 'arcadia')];
const records = devices.map((d, i) => ({
  ...d,
  updated: 123,
  revision: 'rev',
  editable: true,
  custom_cycles_complete: true,
  ...(i
    ? {
        mode: 'Auto',
        rawLevel: 50,
        cycle: 2,
        schedules: {
          2: {
            complete: true,
            points: [
              ['01:00', 0],
              ['03:00', 80],
            ],
          },
          3: { points: [] },
          4: { points: [] },
          5: { points: [] },
          6: { points: [] },
        },
      }
    : {
        settings: { mode: 'Professional', points: [1, 2, 3, 4].map((h) => ['0' + h + ':00', 0, 10, 20, 30, 40]) },
        channels: ['Pink', 'Blue', 'Cold White', 'Pure White', 'Warm White'],
        backups: [],
        previous: 'Professional',
      }),
}));
let state = {
  devices,
  adapters: ['garage'],
  imports: Object.fromEntries(records.map((d) => [d.address, d])),
  fixtures: { b: { role: 'Canopy', model: 'LumenIZE LED 80w' }, c: { role: 'UVB', model: 'LumenIZE ProT5 54w' } },
};
w.request = async (body, guest) => {
  calls.push([body, guest]);
  if (guest) return { devices: [], imports: {}, saved: state.imports, fixtures: state.fixtures };
  if (body && w.fail) return JSON.parse(JSON.stringify(state));
  if (body) {
    const r = state.imports[body.address],
      d = body.draft;
    if (body.address === 'a' && d.mode === 'Auto')
      r.settings = {
        mode: 'Auto',
        times: ['10:30', '13:00', '17:00', '20:30'],
        sleep: '22:00',
        enabled: true,
        day: Array(5).fill(80),
        night: [0, 100, 10, 0, 0],
      };
    else if (body.address === 'a' && d.mode === 'Professional')
      r.settings = { mode: 'Professional', points: [1, 2, 3, 4].map((h) => ['0' + h + ':00', 0, 10, 20, 30, 40]) };
    else if (body.address === 'a')
      r.settings = {
        ...r.settings,
        ...d,
        channels: d.channels || [10, 20, 30, 40, 50],
        power: d.power ?? true,
        effect: 0,
        presets: Array(4).fill([5, 10, 15, 20, 25]),
      };
    else Object.assign(r, d);
    r.updated = ++updated;
  }
  return JSON.parse(JSON.stringify(state));
};
(async () => {
  const out = await require('esbuild').build({
    entryPoints: ['gui/pages/LightingPage.svelte'],
    conditions: ['browser', 'svelte'],
    write: false,
    bundle: true,
    globalName: 'Page',
    plugins: [
      {
        name: 's',
        setup(b) {
          b.onResolve({ filter: /authentication$|providers\/api$/ }, (a) => ({ path: a.path, namespace: 'fake' }));
          b.onLoad({ filter: /.*/, namespace: 'fake' }, () => ({
            contents:
              'import {writable} from "svelte/store"; export const isAuthenticated=window.auth??=writable(false),showLogin=()=>isAuthenticated.set(true),lightingRequest=window.request;',
            resolveDir: process.cwd(),
          }));
          b.onResolve({ filter: /keenmate/ }, () => ({ path: 'header', namespace: 'stub' }));
          b.onLoad({ filter: /.*/, namespace: 'stub' }, () => ({
            contents: require('svelte/compiler').compile('<slot/>').js.code + ';export {Component as PageHeader}',
            resolveDir: process.cwd(),
          }));
          b.onLoad({ filter: /\.svelte$/ }, (a) => ({
            contents: require('svelte/compiler').compile(fs.readFileSync(a.path, 'utf8'), { filename: a.path }).js.code,
          }));
        },
      },
    ],
  });
  w.eval(out.outputFiles[0].text);
  new w.Page.default({ target: w.document.body });
  const wait = () => new Promise((r) => setImmediate(r)),
    btn = async (name) => {
      let b = [...w.document.querySelectorAll('button')].find((x) => x.textContent.trim() === name);
      assert(b && !b.disabled, name);
      b.click();
      await wait();
    };
  await wait();
  assert.equal(calls[0][1], true);
  assert.equal(w.document.querySelectorAll('.quick').length, 0);
  assert.equal(w.document.querySelectorAll('figure').length, 3);
  await btn('Sign in to control lights');
  assert.equal(calls[1][1], false);
  assert.equal(w.document.querySelectorAll('.quick').length, 2);

  const quick = (i) => w.document.querySelectorAll('.quick')[i];
  const act = async (i, n) => {
    let b = [...quick(i).querySelectorAll('button')].find((x) => x.textContent.trim() === n);
    assert(b && !b.disabled, n + ' ' + quick(i).textContent);
    let before = calls.length;
    b.click();
    await wait();
    assert.equal(calls.length, before + 1);
    assert.equal(calls.at(-1)[0].address, i ? 'b' : 'a');
  };
  const slide = async (i, v) => {
    let el = quick(i).querySelector('input');
    let before = calls.length;
    el.value = v;
    el.dispatchEvent(new w.Event('input'));
    await wait();
    assert.equal(calls.length, before);
  };
  w.confirm = () => {
    throw new Error('Unexpected confirmation');
  };
  await slide(1, 24);
  await act(1, 'Manual');
  assert.equal(calls.at(-1)[0].draft.rawLevel, 24);
  await act(1, 'Off');
  await act(1, 'On · 24');
  await act(1, 'Auto');
  assert.equal(calls.at(-1)[0].draft.cycle, 2);
  await act(0, 'Manual');
  await act(0, 'Turn off');
  await act(0, 'Turn on');
  quick(0).querySelector('[aria-label="Blue"]').click();
  await wait();
  await slide(0, 77);
  await act(0, 'Apply mix');
  assert.equal(calls.at(-1)[0].draft.channels.join(), '10,77,30,40,50');
  await btn('P2');
  await act(0, 'Apply mix');
  assert.equal(calls.at(-1)[0].draft.channels.join(), '5,10,15,20,25');
  await act(0, 'Auto');
  assert.equal(w.document.querySelector('[aria-label="Sunset End"]').value, '20:30');
  await act(0, 'Professional');
  assert.equal(w.document.querySelectorAll('.timeline button').length, 4);
  let download;
  w.URL.createObjectURL = () => 'blob:mock';
  w.URL.revokeObjectURL = () => {};
  w.HTMLAnchorElement.prototype.click = function () {
    download = this.download;
  };
  await btn('Export JSON');
  assert.equal(download, 'Fluval-Professional.json');
  let count = calls.length;
  await btn('Copy custom cycles');
  const edit = w.document.querySelector('[aria-label="Slot 1 level slider"]');
  edit.value = 45;
  edit.dispatchEvent(new w.Event('input'));
  await wait();
  assert(quick(1).textContent.includes('discard editor changes'));
  await btn('Paste matching cycle into draft');
  assert.equal(edit.value, '0');
  assert.equal(calls.length, count);
  assert(quick(1).querySelector('button'));
  w.fail = true;
  await act(1, 'Manual');
  assert(quick(1).textContent.includes('Read for manual control'));
  w.auth.set(false);
  await wait();
  assert.equal(w.document.querySelectorAll('.quick').length, 0);
  assert(!calls.some(([b]) => b?.address === 'c'));
  console.log('Lighting controls passed');
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
