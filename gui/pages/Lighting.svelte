<style>
  .lighting {
    container-type: inline-size;
  }

  .modes {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .lighting .card-body :global(select) {
    max-width: 100%;
  }
  .lighting .card-body label {
    max-width: 100%;
  }
  .fixture :global(figure) {
    margin-bottom: 0 !important;
  }
  .lighting .radio {
    margin-bottom: 0.55rem;
  }
  .lighting .radio details {
    border: 0;
    padding: 0;
  }
  .lighting .radio summary {
    margin: 0;
  }
  .lighting .radio input {
    margin-top: 0.4rem;
  }

  .lighting {
    max-width: 1620px;
    margin: auto;
    overflow-wrap: anywhere;
  }
  .toolbar,
  .actions,
  .radio {
    display: flex;
    align-items: center;
    gap: 0.65rem;
    flex-wrap: wrap;
  }
  .toolbar {
    margin-bottom: 1rem;
  }
  .toolbar label {
    margin: 0;
    display: flex;
    align-items: center;
    gap: 0.65rem;
    flex-wrap: wrap;
  }
  .toolbar select {
    width: auto;
  }
  .toolbar span,
  .meta {
    font-size: 0.85rem;
    opacity: 0.88;
  }
  .lighting :global(.btn) {
    white-space: normal;
    border-radius: 8px;
  }
  :global(.dark-mode) .lighting :global(.btn[class*='btn-outline-']:not(:hover)) {
    color: #e2ebfa;
    border-color: #8596ad;
    background: #303b4a;
  }
  :global(.dark-mode) .lighting :global(.btn-outline-danger:not(:hover)) {
    color: #ffb6bf;
  }
  .tiles {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 1rem;
    margin-bottom: 1rem;
    container-type: inline-size;
  }
  .fixture {
    --accent: #94bcff;
    display: flex;
    flex-direction: column;
    gap: 0.7rem;
    background: linear-gradient(145deg, #1c2f49, #101d30);
    color: #eef5ff;
    margin: 0;
    padding: 1.1rem;
    border: 1px solid #354660;
  }
  .fixture.canopy {
    --accent: #50e0be;
  }
  .fixture.uv {
    --accent: #c6acff;
  }
  .fixture .eyebrow {
    font-size: 0.74rem;
    text-transform: uppercase;
    letter-spacing: 0.13em;
    font-weight: 700;
    color: var(--accent);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.35rem;
    flex-wrap: wrap;
  }
  .badge-mode {
    font-size: 0.8rem;
    letter-spacing: 0;
    text-transform: none;
    background: #ffffff12;
    padding: 0.28rem 0.7rem;
    border-radius: 1rem;
  }
  .fixture h2 {
    font-size: 1.22rem;
    font-weight: 600;
    margin: 0;
  }
  .fixture .meta {
    color: #d6e4f5;
    font-variant-numeric: tabular-nums;
  }
  .fixture :global(figure),
  .unavailable {
    width: 100%;
    margin: 0 auto;
    flex: 1;
    background: #0b1728;
    border: 1px solid #33435a;
    border-radius: 12px;
  }
  .unavailable {
    padding: 1.05rem;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 0.55rem;
    min-height: 10rem;
    color: #c1cfe4;
  }
  .unavailable b {
    font-size: 1.2rem;
    color: var(--accent);
  }
  .actions {
    margin-top: auto;
    gap: 0.5rem;
  }
  .actions button {
    color: #101d30;
    background: var(--accent);
    font-weight: 600;
    font-size: 0.88rem;
    padding: 0.55rem 0.85rem;
  }
  .actions button:hover {
    filter: brightness(1.1);
  }
  .actions button.secondary {
    background: transparent;
    color: var(--accent);
    border: 1px solid #7487a4;
  }
  .radio {
    justify-content: space-between;
  }
  .radio label {
    margin: 0;
  }
  .radio input {
    max-width: 10rem;
  }
  .lighting .card-title {
    white-space: normal;
    overflow: visible;
  }
  .lighting fieldset {
    min-width: 0;
  }
  .lighting .slot {
    display: grid;
    gap: 0.65rem;
    grid-template-columns: repeat(6, minmax(0, 1fr)) auto;
    align-items: end;
  }
  .slot label {
    min-width: 0;
    margin: 0;
  }
  .slot input {
    max-width: 100%;
    width: 100%;
    min-width: 0;
  }
  .slot input[type='range'] {
    margin: 0.3rem 0;
  }
  .slot button {
    margin: 0 !important;
  }
  @media (max-width: 1199px) {
    .tiles {
      grid-template-columns: 1fr;
    }
    .fixture {
      max-width: 720px;
      width: 100%;
      justify-self: center;
    }
    .lighting .slot {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }
  @media (max-width: 660px) {
    .lighting .slot {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .fixture,
    .lighting .card-body {
      padding: 0.85rem;
    }
    .lighting .slot label:first-child {
      grid-column: 1/-1;
    }
    .toolbar label {
      width: 100%;
    }
    .toolbar select {
      flex: 1;
    }
    .lighting :global(.form-control) {
      max-width: 100%;
    }
    .lighting label {
      max-width: 100%;
    }
  }

  label {
    margin-right: 0.8rem;
    font-size: 0.88rem;
  }
  input[type='range'] {
    display: block;
  }
  input[type='number'] {
    width: 7rem;
  }
  .card {
    border-radius: 14px;
    overflow: hidden;
    scroll-margin-top: 5rem;
  }
  details {
    padding: 0.7rem;
    border-bottom: 1px solid #8794ad44;
  }
  summary {
    margin-bottom: 0.5rem;
  }
  .slot {
    padding: 0.8rem;
    margin-bottom: 0.6rem;
    background: #839bbc16;
    border-radius: 10px;
  }
  .draft-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 0.7rem;
    align-items: end;
    margin: 0.9rem 0;
  }
  .draft-actions label {
    margin: 0;
    min-width: 0;
  }
  .review {
    background: #839bbc16;
    border-radius: 10px;
    margin: 1rem 0;
  }
  .review li {
    padding: 0.25rem 0.2rem;
    font-variant-numeric: tabular-nums;
  }
  .slot label {
    padding-top: 0.25rem;
  }
  .slot input[type='number'] {
    width: 100%;
  }
  .lighting .mode-note {
    font-size: 0.9rem;
    opacity: 0.92;
  }
  @container (max-width:1040px) {
    .lighting .slot {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }
  @container (max-width:610px) {
    .lighting .slot {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .lighting .slot label:first-child {
      grid-column: 1/-1;
    }
  }
  .timeline {
    display: flex;
    gap: 0.6rem;
    overflow-x: auto;
    padding: 0.3rem 0.2rem 0.85rem;
    scroll-snap-type: x proximity;
  }
  .timeline button {
    flex: 1 0 6rem;
    scroll-snap-align: start;
    text-align: left;
    border-radius: 12px;
    border: 1px solid #405472;
    background: linear-gradient(155deg, #223750, #0c192c);
    color: #fff;
    padding: 0.65rem;
    font-variant-numeric: tabular-nums;
  }
  .timeline button:hover,
  .timeline button:focus-visible {
    border-color: #86cfff;
  }
  .timeline span {
    display: block;
    font-size: 0.82rem;
    margin-top: 0.24rem;
  }
  .timeline i {
    display: inline-block;
    width: 0.62rem;
    height: 0.62rem;
    border-radius: 50%;
    margin-right: 0.45rem;
  }
  .periods {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr));
    gap: 0.85rem;
    margin: 0.85rem 0;
  }
  .periods section {
    padding: 1rem;
    background: #839bbc16;
    border: 1px solid #839bbc4a;
    border-radius: 12px;
  }
  .periods label {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
    margin-bottom: 0.8rem;
  }
  .periods input:not([type='checkbox']) {
    width: 100%;
    min-width: 0;
  }
  .lighting .slot {
    scroll-margin-top: 5rem;
  }
</style>

<script>
  import { exportLighting } from './lightingExport';
  let editorDirty = {},
    requiresRead = {};
  import ManualControl from './ManualControl.svelte';
  import { showLogin } from '../stores/authentication';
  export let guest;
  let scanFor = '';
  function connect(address) {
    if (busy || guest) return;
    if (state.devices.some((d) => d.address === address && d.adapter === adapter)) return readFixture(address);
    scanFor = address;
    run({ action: 'scan' });
  }
  import ArcadiaEditor from './ArcadiaEditor.svelte';
  import FluvalTools from './FluvalTools.svelte';
  function submit(body) {
    if (guest || busy || requiresRead[body.address]) return;
    requested = body.address;
    requiresRead[requested] = true;
    previousUpdate = state.imports[requested]?.updated;
    awaiting = true;
    run(body);
  }
  import LightingCurve from './LightingCurve.svelte';
  import { onMount, tick } from 'svelte';
  import { PageHeader } from '@keenmate/svelte-adminlte';
  import { lightingRequest } from '../providers/api';
  let state = { devices: [], imports: {} },
    pending = false,
    error = '',
    timer,
    stopped = false;
  let adapter = '';
  let pins = {},
    previousUpdate,
    awaiting = false;
  function readFixture(address) {
    requested = address;
    requiresRead[address] = true;
    previousUpdate = state.imports[address]?.updated;
    awaiting = true;
    const pin = pins[address];
    pins[address] = '';
    run({ action: 'read', address, pin });
  }
  let requested = '',
    draft,
    name = '',
    profiles = {},
    selected = '',
    target = '',
    source,
    notice = '';
  const colors = ['#ff72ae', '#659fff', '#49e3dc', '#e3eeff', '#ffc169'];
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const key = () => 'lighting-' + source.address + '-' + source.settings.mode;

  function edit(settings) {
    draft = clone(settings);
    target = draft.mode;
    selected = '';
    notice = '';
  }
  let aquarium;
  async function reveal(record) {
    if (source?.address !== record.address || !draft || (!changed && source.updated !== record.updated)) load(record);
    await tick();
    aquarium?.scrollIntoView({ block: 'start' });
  }
  function openEditor(address) {
    const panel = document.getElementById('arc-' + address);
    const editor = panel?.querySelector('details.editor');
    if (editor) editor.open = true;
    (editor || panel)?.scrollIntoView({ block: 'start' });
  }
  function stamp(record) {
    return new Date(record.updated).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      second: '2-digit',
    });
  }
  function load(record) {
    source = record;
    edit(source.settings);
    profiles = JSON.parse(localStorage.getItem(key()) || '{}');
  }
  async function run(body) {
    clearTimeout(timer);
    pending = true;
    error = '';
    try {
      const result = await lightingRequest(body ? { ...body, adapter } : undefined, guest);
      if (stopped) return;
      state = result;
      if (!adapter) adapter = state.devices[0]?.adapter || state.adapters?.[0] || 'hci0';
      if (state.busy && !stopped) timer = setTimeout(() => run(), 800);
      else if (!state.busy) {
        if (scanFor) {
          const address = scanFor;
          scanFor = '';
          if (state.devices.some((d) => d.address === address && d.adapter === adapter)) {
            timer = setTimeout(() => {
              if (!stopped) readFixture(address);
            }, 0);
          } else error = 'Fixture unavailable. Check the connection and scan again.';
        }
        const latest = state.imports[requested];
        if (awaiting && latest?.updated && latest.updated !== previousUpdate) requiresRead[requested] = false;
        if (awaiting && latest?.settings && latest.updated !== previousUpdate) {
          if (source?.address === requested && changed && source.revision === latest.revision) {
            source = latest;
          } else {
            if (source?.address === requested && changed && state.message !== 'Readback verified')
              error = 'Device settings changed. Review the new import before editing.';
            load(latest);
          }
        }
        awaiting = false;
      }
    } catch (e) {
      scanFor = '';
      state = { ...state, busy: false, imports: {}, devices: [] };
      awaiting = false;
      error = e.message + ' Check status before retrying.';
    } finally {
      pending = false;
    }
  }
  onMount(() => {
    run();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  });
  $: assignments = Object.entries(state.fixtures || {});
  function cycleName(index) {
    return index < 2 ? 'Light Cycle ' + (index + 1) + ' (built in)' : 'Custom ' + (index - 1);
  }
  $: stored = Object.values({ ...state.saved, ...state.imports }).filter((r) => r.product === '0133');
  $: plants = state.devices.filter((d) => d.adapter === adapter && d.kind === 'plant');
  $: nearbyArcadia = state.devices.filter((d) => d.adapter === adapter && d.kind === 'arcadia');
  $: savedArcadia = Object.values(state.saved || {}).filter(
    (r) => r.schedules && !nearbyArcadia.some((d) => d.address === r.address),
  );
  $: busy = pending || state.busy;
  $: changes = draft && (target === draft.mode ? draft : { mode: target });
  $: changed = source && JSON.stringify(changes) !== JSON.stringify(source.settings);
  $: points = draft ? curve(draft) : [];
  function minutes(time) {
    const [h, m] = time.split(':').map(Number);
    return h * 60 + m;
  }
  function curve(d) {
    if (d.points) return d.points;
    if (!d.times) return [];
    const zero = Array(5).fill(0);
    const pts = d.times.map((t, i) => [t, ...(i === 0 ? (d.enabled ? zero : d.night) : i === 3 ? d.night : d.day)]);
    if (d.enabled) pts.push([d.sleep, ...d.night], [d.sleep, ...zero]);
    return pts.sort((a, b) => minutes(a[0]) - minutes(b[0]));
  }
  function saveProfile() {
    profiles = { ...profiles, [name.trim()]: clone(draft) };
    localStorage.setItem(key(), JSON.stringify(profiles));
    notice = 'Profile saved in this browser.';
  }
  function review(original, next, labels) {
    const rows = [];
    function compare(label, before, after) {
      if (before !== after) rows.push(label + ' · ' + (before ?? 'unset') + ' → ' + (after ?? 'unset'));
    }
    compare('Mode', original.mode, next.mode);
    if (original.mode !== next.mode) return rows;
    if (next.points) {
      for (const [time] of original.points) if (!next.points.some((p) => p[0] === time)) rows.push('Remove ' + time);
      for (const [time, ...mix] of next.points) {
        const previous = original.points.find((p) => p[0] === time);
        if (!previous) rows.push('Add ' + time + ' · ' + labels.map((name, i) => name + ' ' + mix[i] + '%').join(', '));
        else labels.forEach((name, i) => compare(time + ' · ' + name, previous[i + 1] + '%', mix[i] + '%'));
      }
    }
    if (next.times) {
      ['Sunrise', 'Day', 'Sunset', 'Night'].forEach((name, i) => compare(name, original.times[i], next.times[i]));
      compare('Sleep', original.sleep, next.sleep);
      compare('Sleep enabled', original.enabled, next.enabled);
    }
    for (const bank of ['day', 'night', 'channels'])
      if (next[bank])
        labels.forEach((name, i) =>
          compare((bank === 'channels' ? 'Manual' : bank) + ' · ' + name, original[bank][i] + '%', next[bank][i] + '%'),
        );
    compare('Effect', original.effect, next.effect);
    return rows;
  }
  function validation(d) {
    if (!d || !d.mode) return '';
    const valid = (t) => typeof t === 'string' && /^([01][0-9]|2[0-3]):[0-5][0-9]$/.test(t);
    const times = d.times || d.points?.map((p) => p[0]) || [];
    if (times.some((t, i) => !valid(t) || (i && (d.points ? t <= times[i - 1] : t < times[i - 1]))))
      return 'Check time order and HH:MM values.';
    if (d.times && (minutes(times[1]) - minutes(times[0]) > 240 || minutes(times[3]) - minutes(times[2]) > 240))
      return 'Ramps cannot exceed four hours.';
    if (d.sleep !== undefined && (!valid(d.sleep) || (d.enabled && d.sleep > times[0] && d.sleep < times[3])))
      return 'Choose a sleep time outside daylight hours.';
    const values = d.points?.flatMap((p) => p.slice(1)) || d.channels || (d.day ? [...d.day, ...d.night] : []);
    if (values.some((v) => !Number.isInteger(v) || v < 0 || v > 100)) return 'Use whole percentages from 0 to 100.';
    if (d.channels && (!d.power || d.effect)) return 'Check power and disable effects in Fluval Connect first.';
    return '';
  }
  $: invalid = validation(changes);
  function apply() {
    if (invalid || source.offline || busy || !changed) return;
    if (
      confirm(
        'Apply to ' + source.address + '? This changes physical lighting. Supervise the fixture and verify the result.',
      )
    ) {
      submit({ action: 'apply', address: source.address, revision: source.revision, draft: changes });
    }
  }
</script>

<PageHeader>Lighting</PageHeader>
<div class="container-fluid lighting">
  {#if guest}
    <div class="toolbar">
      <button class="btn btn-primary" on:click="{showLogin}">Sign in to control lights</button>
      <span role="status"
        >{error || (pending ? 'Loading readings...' : 'Read only. Graphs show the last saved readings.')}</span
      >
    </div>
  {:else}
    <div class="toolbar">
      <label
        >Lighting connection
        <select class="form-control" disabled="{busy}" bind:value="{adapter}">
          {#each state.adapters || [] as id}<option value="{id}"
              >{id === 'garage' ? 'Garage · Pi 5' : 'Local · ' + id}</option
            >{/each}
        </select>
      </label>
      <button class="btn btn-primary" disabled="{busy || !adapter}" on:click="{() => run({ action: 'scan' })}"
        ><i class="fab fa-bluetooth-b mr-1"></i> Scan nearby lights</button
      >
      <span role="status" class="ml-2"
        >{error || state.message || 'Scan to check availability. No automatic changes.'}</span
      >
    </div>
  {/if}
  <div class="tiles">
    <section class="card fixture">
      <div class="eyebrow">
        Aquarium {#if stored.length === 1}<span class="badge-mode">{stored[0].settings.mode}</span>{/if}
      </div>
      <h2>Fluval Plant 3.0</h2>
      {#each stored as record}
        {@const fresh = plants.find((p) => p.address === record.address)}
        <div class="meta">
          {fresh ? fresh.rssi + ' dBm' : 'Saved settings'}{#if !guest}
            · {record.address}{/if}
        </div>
        {#if curve(record.settings).length}
          <LightingCurve points="{curve(record.settings)}" labels="{record.channels}" palette="{colors}" />
        {:else}
          <div class="unavailable">
            <b>Manual mix · {record.settings.power ? 'On' : 'Off'}</b>
            {#each record.channels as name, j}<div>{name} · {record.settings.channels[j]}%</div>{/each}
          </div>
        {/if}
        <div class="meta">Last read · {stamp(record)}</div>
        {#if !guest}
          <ManualControl
            {record}
            {busy}
            {connect}
            {submit}
            live="{(busy || !requiresRead[record.address]) && !!fresh && !record.offline && record.adapter === adapter}"
            dirty="{changed && source?.address === record.address}"
          />
          <div class="actions">
            <button class="btn" disabled="{busy}" on:click="{() => reveal(record)}"
              >{record.offline ? 'Edit backup' : 'Edit channels'}</button
            >
            {#if fresh}<button class="btn secondary" disabled="{busy}" on:click="{() => readFixture(record.address)}"
                >Import settings</button
              >{/if}
          </div>
        {/if}
      {:else}<div class="unavailable">
          {guest ? 'No saved readings yet.' : 'Scan and import to view the saved channel mix.'}
        </div>{/each}
      {#each plants.filter((p) => !stored.some((r) => r.address === p.address)) as p}
        <div class="actions">
          <button class="btn" disabled="{busy}" on:click="{() => readFixture(p.address)}">Import {p.address}</button>
        </div>
      {/each}
    </section>
    {#each ['Canopy', 'UVB'] as role}
      <section class="card fixture" class:canopy="{role === 'Canopy'}" class:uv="{role === 'UVB'}">
        {#each assignments.filter(([, f]) => f.role === role) as [address, fixture]}
          {@const last = state.imports[address] || state.saved?.[address]}
          {@const radio = nearbyArcadia.find((d) => d.address === address)}
          <div class="eyebrow">
            {role}
            {#if last}<span class="badge-mode">{last.mode} · {cycleName(last.cycle)}</span>{/if}
          </div>
          <h2>{role === 'UVB' ? 'Arcadia ProT5' : 'Arcadia JungleDawn'}</h2>
          <div class="meta">
            {radio ? radio.rssi + ' dBm' : fixture.model}{#if !guest}
              · {address}{/if}
          </div>
          {#if last?.schedules?.[last.cycle]?.complete && last.schedules[last.cycle].points.length}
            <LightingCurve
              raw
              points="{last.schedules[last.cycle].points}"
              labels="{[fixture.model]}"
              palette="{[role === 'UVB' ? '#c6acff' : '#48dfbf']}"
            />
          {:else if last}
            <div class="unavailable">
              <b>Reported level · {last.rawLevel}</b>
              <span
                >{last.cycle < 2
                  ? 'Built-in cycles do not report time points.'
                  : 'No active time points received.'}</span
              >
              {#if !guest}<span>{Object.keys(last.schedules).length} of 5 custom slots received</span>{/if}
              {#if !guest && role === 'UVB' && !last.editable}<span>UVB protected · local drafts only</span>{/if}
            </div>
          {:else}<div class="unavailable">
              {guest ? 'No saved readings yet.' : 'Scan and read the fixture to load cycles.'}
            </div>{/if}
          {#if last}<div class="meta">Last read · {stamp(last)}</div>{/if}
          {#if !guest}
            {#if role === 'Canopy' && last && fixture.model === 'LumenIZE LED 80w' && adapter === 'garage'}
              <ManualControl
                record="{last}"
                canopy
                {busy}
                {connect}
                {submit}
                dirty="{editorDirty[address]}"
                live="{(busy || !requiresRead[address]) && !!radio && !last.offline && last.adapter === adapter}"
              />
            {/if}
            <div class="actions">
              {#if last?.custom_cycles_complete}<button
                  class="btn"
                  disabled="{busy}"
                  on:click="{() => openEditor(address)}"
                  >{role === 'UVB' && !last.editable ? 'Edit local draft' : 'Edit cycles'}</button
                >{/if}
              {#if radio}<button class="btn secondary" disabled="{busy}" on:click="{() => readFixture(address)}"
                  >Read {role}</button
                >{/if}
            </div>
          {/if}
        {:else}<div class="eyebrow">{role}</div>
          <p>Fixture assignment unknown. Verify in LumenIZE.</p>{/each}
      </section>
    {/each}
  </div>
  {#if !guest}
    {#each [...nearbyArcadia, ...savedArcadia] as d (d.address)}
      <section class="card" id="{'arc-' + d.address}">
        <div class="card-body">
          {#if d.offline}
            <strong>{state.fixtures?.[d.address]?.model || 'Arcadia'} backup · {d.address}</strong> · Scan nearby lights to
            refresh.
          {:else}
            <div class="radio">
              <details>
                <summary>Login options</summary><label
                  >{state.fixtures?.[d.address]?.factory_login
                    ? 'Verified factory login · optional PIN override'
                    : 'Optional LumenIZE PIN for this read'}
                  <input
                    type="password"
                    inputmode="numeric"
                    autocomplete="off"
                    maxlength="4"
                    class="form-control"
                    bind:value="{pins[d.address]}"
                  />
                </label>
              </details>
              <button class="btn btn-outline-secondary" disabled="{busy}" on:click="{() => readFixture(d.address)}"
                >Read status & cycles</button
              >
            </div>
            <b>{state.fixtures?.[d.address]?.model || d.name || 'Arcadia candidate'}</b> · {d.address} · 5148 / {d.product}
            · {d.rssi} dBm · Seen {new Date(d.seen).toLocaleString()}
          {/if}
          {#if state.imports[d.address] || state.saved?.[d.address]}
            {@const r = state.imports[d.address] || state.saved[d.address]}
            <p>
              Last read · {r.mode} · {cycleName(r.cycle)} · Raw level {r.rawLevel} (unscaled) · {Object.keys(
                r.schedules,
              ).length} of 5 custom slots received · {new Date(r.updated).toLocaleString()}
            </p>
            {#if state.fixtures?.[d.address] && r.custom_cycles_complete}
              {#key r.updated}
                <ArcadiaEditor
                  record="{r}"
                  bind:hasDraft="{editorDirty[d.address]}"
                  fixture="{state.fixtures[d.address]}"
                  {busy}
                  {submit}
                  live="{!requiresRead[d.address] &&
                    !d.offline &&
                    adapter === 'garage' &&
                    r.adapter === adapter &&
                    !!state.imports[d.address]}"
                />
              {/key}
            {/if}
            <details>
              <summary>View imported cycles</summary>
              {#each Object.entries(r.schedules) as [index, cycle]}
                <details>
                  <summary>{+index < 2 ? 'Light cycle ' + (+index + 1) : 'Custom ' + (+index - 1)}</summary>
                  {#if cycle.complete}
                    {#if cycle.points.length}
                      <LightingCurve raw points="{cycle.points}" labels="{['Level']}" palette="{['#48dfbf']}" />
                    {/if}
                    {#each cycle.points as point}<div>{point[0]} · Raw level {point[1]}</div>{:else}No active slots{/each}
                  {:else}Incomplete response{/if}
                </details>
              {/each}
            </details>
          {/if}
        </div>
      </section>
    {/each}
    {#if source && draft}
      <section class="card" bind:this="{aquarium}">
        <div class="card-header">
          <h2 class="card-title">
            Aquarium · {source.address} · {source.settings.mode} · Last read {new Date(source.updated).toLocaleString()}
          </h2>
        </div>
        <fieldset class="card-body" disabled="{busy}">
          {#if source.offline}<p class="alert alert-info">
              Editing a saved copy. Scan and import to enable device saves. Save a local profile first to keep edits if
              device settings have changed.
            </p>{/if}
          <p class="mode-note">
            These tabs preview a change for review. Use Live controls above for immediate switching. Only the active
            bank is readable. Switching modes activates stored settings immediately on save.
          </p>
          <div class="mb-3 modes">
            {#each ['Manual', 'Auto', 'Professional'] as mode}
              <button
                class="btn {target === mode ? 'btn-primary' : 'btn-outline-secondary'}"
                on:click="{() => (target = mode)}">{mode === 'Manual' ? 'Manual override' : mode}</button
              >
            {/each}
            {#if source.previous && draft.mode === 'Manual'}
              <button class="btn btn-outline-info" on:click="{() => (target = source.previous)}"
                >Resume {source.previous}</button
              >
            {/if}
          </div>
          {#if target === draft.mode}
            {#if points.length}
              <LightingCurve interactive {points} labels="{source.channels}" palette="{colors}" />
            {/if}
            {#if draft.points}
              <p>Professional · {draft.points.length} of 10 time points set · minimum 4</p>
              <div class="timeline" aria-label="Jump to time point">
                {#each draft.points as point, i}
                  <button on:click="{() => document.getElementById('fluval-point-' + i)?.focus()}">
                    <strong>{point[0] || 'Set time'}</strong>
                    {#each source.channels as name, j}
                      <span title="{name}"
                        ><i style:background="{colors[j]}"></i><span class="sr-only">{name}</span>{point[j + 1]}%</span
                      >
                    {/each}
                  </button>
                {/each}
              </div>
              {#each draft.points as point, i}
                <div class="slot" tabindex="-1" id="{'fluval-point-' + i}">
                  <label>Time<input type="time" class="form-control" bind:value="{point[0]}" /></label>
                  {#each source.channels as label, j}
                    <label style:border-top="{'3px solid ' + colors[j]}"
                      >{label} %
                      <input
                        aria-label="{label + ' at ' + point[0]}"
                        style:accent-color="{colors[j]}"
                        type="range"
                        min="0"
                        max="100"
                        bind:value="{point[j + 1]}"
                      />
                      <input type="number" class="form-control" min="0" max="100" bind:value="{point[j + 1]}" /></label
                    >
                  {/each}
                  <button
                    class="btn btn-outline-danger mb-2"
                    disabled="{draft.points.length <= 4}"
                    on:click="{() => (draft.points = draft.points.filter((_, k) => k !== i))}">Remove</button
                  >
                </div>
              {/each}
              <button
                class="btn btn-outline-primary"
                disabled="{draft.points.length >= 10}"
                on:click="{() => (draft.points = [...draft.points, ['23:59', 0, 0, 0, 0, 0]])}">Add timepoint</button
              >
            {:else}
              <div class="periods">
                {#if draft.times}
                  {#each ['Sunrise', 'Sunset'] as period, i}
                    <section>
                      <h5>{period}</h5>
                      {#each ['Start', 'End'] as edge, j}<label
                          >{edge}<input
                            type="time"
                            class="form-control"
                            aria-label="{period + ' ' + edge}"
                            bind:value="{draft.times[i * 2 + j]}"
                          /></label
                        >{/each}
                    </section>
                  {/each}
                  {#if draft.sleep !== undefined}
                    <section>
                      <label
                        ><input type="checkbox" bind:checked="{draft.enabled}" /> Sleep<input
                          class="form-control"
                          type="time"
                          bind:value="{draft.sleep}"
                        /></label
                      >
                    </section>
                  {/if}
                {/if}
              </div>
              <div class="periods">
                {#each draft.times ? ['day', 'night'] : ['channels'] as bank}
                  <section>
                    <h5 class="text-capitalize">{bank === 'channels' ? 'Stored manual levels' : bank}</h5>
                    {#each source.channels as label, j}
                      <label
                        >{label}
                        {draft[bank][j]}%<input
                          type="range"
                          min="0"
                          max="100"
                          style:accent-color="{colors[j]}"
                          bind:value="{draft[bank][j]}"
                        /></label
                      >
                    {/each}
                  </section>
                {/each}
              </div>
            {/if}
            {#key source.updated}
              <FluvalTools
                {source}
                {changed}
                {submit}
                live="{!requiresRead[source.address] &&
                  !source.offline &&
                  source.adapter === adapter &&
                  plants.some((p) => p.address === source.address)}"
                mix="{(channels) => (draft = { ...draft, channels: [...channels], effect: 0 })}"
              />
            {/key}
            <hr />
            <div class="draft-actions">
              <button
                class="btn btn-outline-info"
                disabled="{!!invalid}"
                on:click="{() =>
                  exportLighting('Fluval-' + draft.mode, {
                    model: 'Plant 3.0',
                    channels: source.channels,
                    settings: draft,
                  })}">Export JSON</button
              >
              <label>Local profile<input class="form-control" maxlength="48" bind:value="{name}" /></label>
              <button class="btn btn-outline-primary" disabled="{!name.trim()}" on:click="{saveProfile}"
                >Save locally</button
              >
              <label
                >Restore to editor<select
                  class="form-control"
                  bind:value="{selected}"
                  on:change="{() => {
                    if (selected) edit(selected);
                  }}"
                >
                  <option value="">Choose a profile or backup</option>
                  {#each Object.entries(profiles) as [title, item]}<option value="{item}">{title}</option>{/each}
                  {#each source.backups as b}<option value="{b.settings}">{b.name}</option>{/each}
                </select></label
              >
              {notice}
            </div>
          {/if}
          {#if invalid}<p role="alert" class="text-danger">{invalid}</p>{/if}
          {#if changed}
            <details open class="review">
              <summary>Pending changes</summary>
              <ul>
                {#each review(source.settings, changes, source.channels) as line}<li>{line}</li>{/each}
              </ul>
            </details>
          {/if}
          <div class="draft-actions">
            <button
              class="btn btn-primary"
              disabled="{requiresRead[source.address] ||
                source.offline ||
                source.adapter !== adapter ||
                !!invalid ||
                !changed ||
                !plants.some((p) => p.address === source.address)}"
              on:click="{apply}">Save to Device</button
            >
            <button class="btn btn-secondary" on:click="{() => edit(source.settings)}">Discard edits</button>
          </div>
        </fieldset>
      </section>
    {/if}
  {/if}
</div>
