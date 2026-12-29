<style>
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
  pre {
    white-space: pre-wrap;
  }
</style>

<script>
  import ArcadiaEditor from './ArcadiaEditor.svelte';
  import FluvalTools from './FluvalTools.svelte';
  function submit(body) {
    requested = body.address;
    previousUpdate = state.imports[requested]?.updated;
    awaiting = true;
    run(body);
  }
  import LightingCurve from './LightingCurve.svelte';
  import { onMount } from 'svelte';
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
      state = await lightingRequest(body ? { ...body, adapter } : undefined);
      if (!adapter) adapter = state.devices[0]?.adapter || state.adapters?.[0] || 'hci0';
      if (state.busy && !stopped) timer = setTimeout(() => run(), 800);
      else if (!state.busy) {
        const latest = state.imports[requested];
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
  $: stored = Object.values(state.saved || {}).filter((r) => r.product === '0133');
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
      requested = source.address;
      previousUpdate = source.updated;
      awaiting = true;
      run({ action: 'apply', address: source.address, revision: source.revision, draft: changes });
    }
  }
</script>

<PageHeader>Lighting</PageHeader>
<div class="container-fluid">
  <div class="mb-3">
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
  <div class="row">
    {#each ['Aquarium — Fluval Plant 3.0', 'Canopy — Arcadia JungleDawn', 'UVB — Arcadia ProT5'] as title, i}
      <div class="col-12 col-lg-4">
        <section class="card card-outline {i === 2 ? 'card-warning' : 'card-info'}">
          <div class="card-header"><h2 class="card-title">{title}</h2></div>
          <div class="card-body">
            {#if i === 0}
              {#each stored as record}
                {#if curve(record.settings).length}
                  <LightingCurve points="{curve(record.settings)}" labels="{record.channels}" palette="{colors}" />
                {/if}
                <button class="btn btn-primary mb-2" disabled="{busy}" on:click="{() => load(record)}"
                  >Configure from backup</button
                >
                <p>{record.settings.mode} · {record.address} · {new Date(record.updated).toLocaleString()}</p>
              {/each}
              {#each plants as p}
                <strong>Classic · {p.product}</strong> · {p.address}
                <p>{p.rssi} dBm · Advertised {new Date(p.seen).toLocaleString()}</p>
                <button class="btn btn-outline-primary" disabled="{busy}" on:click="{() => readFixture(p.address)}"
                  >Import current settings</button
                >
              {:else}
                Close Fluval Connect, then scan and import to enable device saves.
              {/each}
            {:else}
              <strong>{i === 2 ? 'Protected UVB' : 'Canopy control'}</strong>
              {#each assignments.filter(([, f]) => f.role === (i === 2 ? 'UVB' : 'Canopy')) as [address, fixture]}
                {@const last = state.imports[address] || state.saved?.[address]}
                <p class="mt-2">{fixture.model} · {address}</p>
                {#if last}
                  {#if last.schedules?.[last.cycle]?.complete && last.schedules[last.cycle].points.length}
                    <LightingCurve
                      raw
                      points="{last.schedules[last.cycle].points}"
                      labels="{[fixture.model]}"
                      palette="{['#48dfbf']}"
                    />
                  {:else if last.cycle < 2}
                    <p>Built-in schedule unavailable from the fixture.</p>
                  {/if}
                  Last read {new Date(last.updated).toLocaleString()} · {last.mode} · {cycleName(last.cycle)}
                  <p>Open the fixture editor below to prepare changes.</p>
                {/if}
              {:else}
                <p class="mt-2">Fixture assignment unknown. Use LumenIZE until verified.</p>
              {/each}
            {/if}
          </div>
        </section>
      </div>
    {/each}
  </div>
  {#each [...nearbyArcadia, ...savedArcadia] as d (d.address)}
    <section class="card">
      <div class="card-body">
        {#if d.offline}
          <strong>{state.fixtures?.[d.address]?.model || 'Arcadia'} backup · {d.address}</strong> · Scan nearby lights to
          refresh.
        {:else}
          <label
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
          <button
            class="btn btn-outline-secondary float-right"
            disabled="{busy}"
            on:click="{() => readFixture(d.address)}">Read status & cycles</button
          >
          <b>{state.fixtures?.[d.address]?.model || d.name || 'Arcadia candidate'}</b> · {d.address} · 5148 / {d.product}
          · {d.rssi} dBm · Seen {new Date(d.seen).toLocaleString()}
        {/if}
        {#if state.imports[d.address] || state.saved?.[d.address]}
          {@const r = state.imports[d.address] || state.saved[d.address]}
          <p>
            Last read · {r.mode} · {cycleName(r.cycle)} · Raw level {r.rawLevel} (unscaled) · {Object.keys(r.schedules)
              .length} of 5 custom slots received · {new Date(r.updated).toLocaleString()}
          </p>
          {#if state.fixtures?.[d.address] && r.custom_cycles_complete}
            {#key r.updated}
              <ArcadiaEditor
                record="{r}"
                fixture="{state.fixtures[d.address]}"
                {busy}
                {submit}
                live="{!d.offline && adapter === 'garage' && r.adapter === adapter && !!state.imports[d.address]}"
              />
            {/key}
          {/if}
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
        {/if}
      </div>
    </section>
  {/each}
  {#if source && draft}
    <section class="card">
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
        <p>
          Connections close after each operation. Only the active bank is readable. Switching modes activates stored
          settings immediately on save.
        </p>
        <div class="mb-3">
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
            <p>Professional · 4–10 points in increasing order</p>
            {#each draft.points as point, i}
              <div class="slot d-flex flex-wrap align-items-end">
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
            {#if draft.times}
              {#each ['Sunrise start', 'Day starts', 'Sunset start', 'Night starts'] as label, i}
                <label>{label}<input type="time" class="form-control" bind:value="{draft.times[i]}" /></label>
              {/each}
              {#if draft.sleep !== undefined}
                <label
                  ><input type="checkbox" bind:checked="{draft.enabled}" /> Sleep<input
                    class="form-control"
                    type="time"
                    bind:value="{draft.sleep}"
                  /></label
                >
              {/if}
            {/if}
            {#each draft.times ? ['day', 'night'] : ['channels'] as bank}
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
            {/each}
          {/if}
          {#key source.updated}
            <FluvalTools
              {source}
              {changed}
              {submit}
              live="{!source.offline && source.adapter === adapter && plants.some((p) => p.address === source.address)}"
              mix="{(channels) => (draft = { ...draft, channels: [...channels], effect: 0 })}"
            />
          {/key}
          <hr />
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
        {/if}
        {#if invalid}<p role="alert" class="text-danger">{invalid}</p>{/if}
        {#if changed}
          <details open>
            <summary>Pending changes</summary>
            <pre>{JSON.stringify(changes)}</pre>
          </details>
        {/if}
        <button
          class="btn btn-primary"
          disabled="{source.offline ||
            source.adapter !== adapter ||
            !!invalid ||
            !changed ||
            !plants.some((p) => p.address === source.address)}"
          on:click="{apply}">Save to Device</button
        >
        <button class="btn btn-secondary" on:click="{() => edit(source.settings)}">Discard edits</button>
      </fieldset>
    </section>
  {/if}
</div>
