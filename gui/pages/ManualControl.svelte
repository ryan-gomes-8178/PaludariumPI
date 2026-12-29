<style>
  .quick {
    display: flex;
    align-items: center;
    gap: 0.65rem;
    flex-wrap: wrap;
    padding: 0.85rem;
    border-radius: 14px;
    background: #ffffff08;
    border: 1px solid #ffffff26;
    font-size: 0.88rem;
  }
  strong,
  span,
  label {
    width: 100%;
    margin: 0;
  }
  span {
    color: #d6e4f5;
  }
  input {
    display: block;
    width: 100%;
    accent-color: var(--accent);
    margin-top: 0.4rem;
  }
  button {
    background: var(--accent);
    color: #101d30;
    font-weight: 600;
    font-size: 0.88rem;
  }
  button:hover {
    filter: brightness(1.12);
  }
  .segments,
  .spectrum {
    display: flex;
    width: 100%;
    gap: 0.3rem;
  }
  .segments {
    background: #091526;
    padding: 0.25rem;
    border-radius: 12px;
    flex-wrap: wrap;
  }
  .segments button {
    flex: 1;
    padding: 0.5rem 0.25rem;
    background: transparent;
    color: #d6e4f5;
  }
  .segments button[aria-pressed='true'] {
    background: var(--accent);
    color: #0c1d33;
    opacity: 1;
  }
  .segments button:enabled:hover {
    background: #243751;
  }
  .spectrum button {
    flex: 1;
    min-width: 0;
    position: relative;
    height: 5rem;
    overflow: hidden;
    background: #091526;
    border: 1px solid var(--tone);
    border-radius: 9px;
    padding: 0;
  }
  .spectrum button[aria-pressed='true'] {
    outline: 2px solid var(--tone);
    outline-offset: 1px;
  }
  .spectrum b {
    position: absolute;
    bottom: 0;
    left: 0;
    width: 100%;
    background: var(--tone);
    min-height: 4px;
  }
  .spectrum span {
    position: relative;
    background: #071221e6;
    color: white;
    font-size: 0.78rem;
    padding: 0.18rem;
    border-radius: 4px;
  }
</style>

<script>
  export let record, busy, connect, submit, live;
  export let canopy = false,
    dirty = false;
  const modes = canopy ? ['Manual', 'Auto'] : ['Manual', 'Auto', 'Professional'];
  const colors = ['#ff739c', '#619dff', '#b3e4ff', '#f6f7ff', '#ffbf75'];
  let level = 10,
    selected = 0,
    mix = [],
    version;
  $: state = canopy ? record : record.settings;
  $: manual = state.mode === 'Manual';
  $: ready =
    live &&
    !record.offline &&
    record.revision &&
    (canopy
      ? record.product === '0050' && record.editable && record.custom_cycles_complete
      : record.product === '0133');
  $: if (version !== record.updated) {
    version = record.updated;
    if (canopy && state.mode === 'Manual' && state.rawLevel > 0 && state.rawLevel <= 100) level = state.rawLevel;
    mix = [...(state.channels || [])];
  }
  $: adjustable = state.power && !state.effect;
  $: same = JSON.stringify(mix) === JSON.stringify(state.channels);
  $: valid = mix.length === 5 && mix.every((v) => Number.isInteger(v) && v >= 0 && v <= 100);
  function send(draft) {
    if (!ready || busy || dirty) return;
    submit({
      action: 'apply',
      address: record.address,
      revision: record.revision,
      confirm_fixture: canopy ? record.address : undefined,
      draft,
    });
  }
  function switchMode(mode, value = level) {
    if (!modes.includes(mode)) return;
    if (canopy) send({ mode, cycle: record.cycle, rawLevel: mode === 'Auto' ? record.rawLevel : value });
    else send({ mode });
  }
</script>

<div class="quick">
  {#if dirty}
    <span>Save or discard editor changes before switching modes.</span>
  {:else if !ready}
    <button class="btn" disabled="{busy}" on:click="{() => connect(record.address)}">Read for manual control</button>
  {:else}
    <strong>Live controls</strong>
    <span
      >Mode and power buttons take effect immediately. Sliders preview until applied. Manual pauses the schedule until
      you select a program.</span
    >
    <div class="segments" role="group" aria-label="{canopy ? 'JungleDawn mode' : 'Fluval mode'}">
      {#each modes as mode}
        <button
          class="btn"
          aria-pressed="{state.mode === mode}"
          disabled="{busy || state.mode === mode}"
          on:click="{() => switchMode(mode)}">{mode}</button
        >
      {/each}
    </div>
    {#if canopy}
      <label
        >Manual level · {level}
        <input type="range" min="0" max="100" bind:value="{level}" disabled="{busy}" />
      </label>
      <span>{manual ? 'Last read · level ' + record.rawLevel : 'Manual starts at the selected device level.'}</span>
      <button
        class="btn"
        disabled="{busy || (manual && level === record.rawLevel)}"
        on:click="{() => switchMode('Manual')}">{level ? 'On · ' + level : 'Set level · Off'}</button
      >
      <button class="btn" disabled="{busy || (manual && !record.rawLevel)}" on:click="{() => switchMode('Manual', 0)}"
        >Off</button
      >
    {:else if manual}
      <button class="btn" disabled="{busy}" on:click="{() => send({ power: !state.power })}"
        >{state.power ? 'Turn off' : 'Turn on'}</button
      >
      {#if record.previous}<span>Last program · {record.previous}</span>{/if}
      <div class="spectrum" role="group" aria-label="Fluval channel mix">
        {#each record.channels as name, i}
          <button
            style:--tone="{colors[i]}"
            aria-label="{name}"
            aria-pressed="{selected === i}"
            disabled="{busy}"
            on:click="{() => (selected = i)}"
          >
            <b style:height="{mix[i] + '%'}"></b><span>{mix[i]}%</span>
          </button>
        {/each}
      </div>
      <label
        >{record.channels[selected]} · {mix[selected]}%
        <input
          style:accent-color="{colors[selected]}"
          type="range"
          min="0"
          max="100"
          bind:value="{mix[selected]}"
          disabled="{busy || !adjustable}"
        />
      </label>
      <div class="segments" role="group" aria-label="Load preset into mix">
        {#each state.presets as preset, i}
          <button class="btn" disabled="{busy || !adjustable}" on:click="{() => (mix = [...preset])}">P{i + 1}</button>
        {/each}
      </div>
      <span
        >{!state.power
          ? 'Turn on to adjust levels.'
          : state.effect
            ? 'Stop the effect in Edit channels first.'
            : 'Select a colour or load a preset. Switching modes discards this preview.'}</span
      >
      <button
        class="btn"
        disabled="{busy || !adjustable || same || !valid}"
        on:click="{() => send({ ...state, channels: [...mix] })}">Apply mix</button
      >
      {#if !same}<button class="btn" disabled="{busy}" on:click="{() => (mix = [...state.channels])}">Reset mix</button
        >{/if}
      {#if !valid}<span>Choose whole percentages for all five channels.</span>{/if}
    {:else}
      <span>Manual activates the stored mix and power state.</span>
    {/if}
  {/if}
</div>
