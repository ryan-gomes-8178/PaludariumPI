<style>
  .editor {
    scroll-margin-top: 5rem;
    border-radius: 12px;
    background: #839bbc10;
    padding: 1rem;
    margin: 1rem 0;
  }
  summary {
    font-weight: 600;
  }
  fieldset {
    margin-top: 1rem;
    min-width: 0;
  }
  .tabs {
    display: flex;
    align-items: end;
    gap: 0.55rem;
    flex-wrap: wrap;
    margin: 1rem 0;
  }
  .slot {
    display: grid;
    grid-template-columns: 9rem 1fr 5rem auto;
    gap: 0.65rem;
    align-items: center;
    max-width: 940px;
    margin: 0.45rem auto;
  }
  input {
    min-width: 0;
    accent-color: #17b99d;
  }
  input[type='number'] {
    width: 5rem;
  }
  input[type='range'] {
    display: block;
    width: 100%;
  }
  @media (max-width: 540px) {
    .slot {
      grid-template-columns: 1fr 5rem auto;
    }
    .slot input[type='range'] {
      grid-row: 2;
      grid-column: 1/-1;
    }
  }
  .tabs label,
  .tabs select {
    max-width: 100%;
    min-width: 0;
  }
  @media (max-width: 540px) {
    .editor {
      padding: 0.65rem;
    }
    .slot {
      gap: 0.4rem;
    }
  }
</style>

<script>
  import { exportLighting } from './lightingExport';
  export let hasDraft = false;
  import LightingCurve from './LightingCurve.svelte';
  export let record, fixture, busy, live, submit;
  const uv = fixture.role === 'UVB';
  const key = 'arcadia-' + record.address;
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const cycleName = (i) => (i < 2 ? 'Light Cycle ' + (i + 1) + ' · built in' : 'Custom ' + (i - 1));
  let mode = record.mode,
    cycle = record.cycle,
    level = record.rawLevel;
  let slot = cycle >= 2 ? cycle : 2;
  let slots = Object.fromEntries(Object.entries(record.schedules).map(([id, v]) => [id, clone(v.points || [])]));
  let editing = true,
    title = '',
    profiles = {},
    notice = '',
    acknowledged = false;
  try {
    profiles = JSON.parse(localStorage.getItem(key) || '{}');
  } catch {}
  const copyKey = 'lighting-copy-' + fixture.role + '-' + fixture.model;

  function copyDevice() {
    const copied = clone(slots);
    sessionStorage.setItem(copyKey, JSON.stringify(copied));
    notice = 'Custom cycles copied in this tab. Paste one cycle at a time into a matching model.';
  }
  function pasteDevice() {
    const saved = JSON.parse(sessionStorage.getItem(copyKey) || 'null');
    if (!saved?.[slot]?.length) {
      notice = 'No copied points for this cycle and model.';
      return;
    }
    slots[slot] = clone(saved[slot]);
    notice = 'Copied into the selected draft. Review before saving.';
  }
  $: hasDraft =
    mode !== record.mode ||
    cycle !== record.cycle ||
    level !== record.rawLevel ||
    Object.entries(slots).some(([id, p]) => JSON.stringify(p) !== JSON.stringify(record.schedules[id]?.points || []));
  function discard() {
    mode = record.mode;
    cycle = record.cycle;
    level = record.rawLevel;
    slots = Object.fromEntries(Object.entries(record.schedules).map(([id, v]) => [id, clone(v.points || [])]));
    acknowledged = false;
    notice = '';
  }
  $: points = slots[slot] || [];
  $: invalid =
    points.length < 2 ||
    points.length > 48 ||
    points.some(([t, v], i) => !t || (i > 0 && t <= points[i - 1][0]) || !Number.isInteger(v) || v < 0 || v > 100);
  $: manual = mode === 'Manual';
  $: change = editing
    ? { cycle: slot, points }
    : { mode, cycle: manual ? record.cycle : cycle, rawLevel: manual ? level : record.rawLevel };
  $: dirty = editing
    ? JSON.stringify(points) !== JSON.stringify(record.schedules[slot]?.points)
    : mode !== record.mode || change.cycle !== record.cycle || change.rawLevel !== record.rawLevel;
  $: enabled = live && record.editable && record.revision && record.custom_cycles_complete && (!uv || acknowledged);
  $: blocked = editing
    ? invalid
    : manual
      ? !Number.isInteger(level) || level < 0 || level > 100
      : cycle >= 2 && !(record.schedules[cycle]?.points?.length >= 2);
  function add() {
    let minutes = points.length
      ? points[points.length - 1][0].split(':').reduce((a, b) => a * 60 + Number(b), 0) + 60
      : 360;
    slots[slot] = [
      ...points,
      [
        minutes < 1440
          ? String(Math.floor(minutes / 60)).padStart(2, '0') + ':' + String(minutes % 60).padStart(2, '0')
          : '',
        0,
      ],
    ];
  }
  function store() {
    profiles = { ...profiles, [title.trim()]: clone(points) };
    localStorage.setItem(key, JSON.stringify(profiles));
    notice = 'Saved in this browser for this fixture.';
  }
  function save() {
    if (!enabled || busy || blocked || !dirty) return;
    const summary = editing
      ? cycleName(slot) + ' · ' + points.map((p) => p.join(' → ')).join(', ')
      : manual
        ? 'Manual · level ' + level
        : 'Auto · ' + cycleName(cycle);
    if (
      !confirm(
        fixture.model +
          ' · ' +
          record.address +
          '\n' +
          summary +
          '\n' +
          (uv ? 'UVB exposure may change immediately. ' : '') +
          'Apply to the physical fixture? Other unsaved drafts will be discarded.',
      )
    )
      return;
    acknowledged = false;
    submit({
      action: 'apply',
      address: record.address,
      revision: record.revision,
      confirm_fixture: record.address,
      confirm_uvb: uv ? record.address : undefined,
      draft: change,
    });
  }
</script>

<details class="editor">
  <summary>Edit {fixture.role} · {fixture.model}</summary>
  <fieldset disabled="{busy}">
    <p>
      Levels are native device values, not measured output. Editing a custom cycle does not select it. Changes to the
      active cycle can take effect immediately.
    </p>
    <div class="tabs">
      {#each ['Custom schedules', 'Operating mode'] as tab, i}
        <button
          class="btn"
          class:btn-primary="{editing === (i === 0)}"
          class:btn-outline-secondary="{editing !== (i === 0)}"
          on:click="{() => (editing = i === 0)}">{tab}</button
        >
      {/each}
    </div>
    {#if hasDraft}<button class="btn btn-outline-secondary" on:click="{discard}">Discard all drafts</button>{/if}
    {#if editing}
      <div class="tabs">
        <button class="btn btn-outline-info" on:click="{copyDevice}">Copy custom cycles</button>
        <button class="btn btn-outline-info" on:click="{pasteDevice}">Paste matching cycle into draft</button>
        <button
          class="btn btn-outline-info"
          on:click="{() => exportLighting('LumenIZE-' + fixture.role, { model: fixture.model, customCycles: slots })}"
          >Export cycles JSON</button
        >
      </div>
      <div class="tabs">
        {#each [2, 3, 4, 5, 6] as id}
          <button
            class="btn btn-sm"
            class:btn-info="{slot === id}"
            class:btn-outline-secondary="{slot !== id}"
            on:click="{() => (slot = id)}">{cycleName(id)}{record.cycle === id ? ' • selected' : ''}</button
          >
        {/each}
      </div>
      {#if points.length}
        <LightingCurve interactive raw {points} labels="{[fixture.role]}" palette="{[uv ? '#bc9aff' : '#48dfbf']}" />
      {/if}
      {#each points as point, i}
        <div class="slot">
          <input
            class="form-control"
            type="time"
            aria-label="{'Slot ' + (i + 1) + ' time'}"
            bind:value="{slots[slot][i][0]}"
          />
          <input
            type="range"
            min="0"
            max="100"
            aria-label="{'Slot ' + (i + 1) + ' level slider'}"
            bind:value="{slots[slot][i][1]}"
          />
          <input
            class="form-control"
            type="number"
            min="0"
            max="100"
            aria-label="{'Slot ' + (i + 1) + ' level'}"
            bind:value="{slots[slot][i][1]}"
          />
          <button
            class="btn btn-outline-danger"
            aria-label="{'Remove slot ' + (i + 1)}"
            on:click="{() => (slots[slot] = points.filter((_, j) => i !== j))}">×</button
          >
        </div>
      {:else}<p>No programmed times in this slot.</p>{/each}
      <div class="tabs">
        <button class="btn btn-outline-primary" disabled="{points.length >= 48}" on:click="{add}"
          >Add time · {points.length}/48</button
        >
        <button
          class="btn btn-outline-secondary"
          on:click="{() => (slots[slot] = clone(record.schedules[slot]?.points || []))}">Reset draft</button
        >
        <label
          >Copy into this draft
          <select
            class="form-control"
            on:change="{(e) => {
              if (e.target.value) slots[slot] = JSON.parse(e.target.value);
              e.target.selectedIndex = 0;
            }}"
          >
            <option value="">Choose a source</option>
            {#each Object.entries(slots) as [id, p]}{#if +id !== slot && p.length}<option value="{JSON.stringify(p)}"
                  >{cycleName(+id)}</option
                >{/if}{/each}
            {#each record.history || [] as backup}
              {#if backup.slots[slot]?.length}
                <option value="{JSON.stringify(backup.slots[slot])}">Backup · {backup.name.slice(0, 19)} UTC</option>
              {/if}
            {/each}
            {#each Object.entries(profiles) as [name, p]}<option value="{JSON.stringify(p)}">{name}</option>{/each}
          </select></label
        >
        <label>Profile name<input class="form-control" maxlength="48" bind:value="{title}" /></label>
        <button class="btn btn-outline-primary" disabled="{!title.trim() || invalid}" on:click="{store}"
          >Save locally</button
        >{notice}
      </div>
      {#if invalid}<p>Use 2–48 increasing times and whole levels from 0 to 100.</p>{/if}
    {:else}
      <div class="tabs">
        {#each ['Manual', 'Auto'] as option}
          <button
            class="btn"
            class:btn-primary="{mode === option}"
            class:btn-outline-secondary="{mode !== option}"
            aria-pressed="{mode === option}"
            on:click="{() => (mode = option)}">{option} draft</button
          >
        {/each}
        {#if manual}
          <label>Device level · {level}<input type="range" min="0" max="100" bind:value="{level}" /></label>
          <input
            class="form-control"
            aria-label="Manual device level"
            type="number"
            min="0"
            max="100"
            bind:value="{level}"
          />
        {:else}
          <label
            >Activate saved cycle<select class="form-control" bind:value="{cycle}">
              {#each [0, 1, 2, 3, 4, 5, 6] as id}<option value="{id}">{cycleName(id)}</option>{/each}
            </select></label
          >
          <p>Auto uses the saved device schedule. Save custom edits separately before activation.</p>
        {/if}
      </div>
    {/if}
    {#if !live || !record.editable}
      <p>
        {uv ? 'UVB device saves require a verified driver and separate gateway authorization. ' : ''}Local draft only. A
        complete garage import with editing enabled is required.
      </p>
    {:else if uv}
      <label
        ><input type="checkbox" bind:checked="{acknowledged}" /> I authorize editing this UVB fixture and have reviewed exposure.</label
      >
    {/if}
    <button class="btn btn-primary" disabled="{!enabled || blocked || !dirty}" on:click="{save}"
      >{editing ? 'Review schedule' : 'Review mode'} & save to fixture</button
    >
  </fieldset>
</details>
