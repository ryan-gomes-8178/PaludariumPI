<style>
  .quick {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    flex-wrap: wrap;
    padding: 0.8rem;
    border-radius: 12px;
    background: #ffffff0a;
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
  }
  button {
    background: var(--accent);
    color: #101d30;
    font-weight: 600;
    font-size: 0.88rem;
  }
  button.resume {
    background: transparent;
    border: 1px solid var(--accent);
    color: var(--accent);
  }
  button:hover {
    filter: brightness(1.12);
    color: #101d30;
  }
</style>

<script>
  export let record, busy, connect, submit, live;
  export let canopy = false,
    dirty = false;
  let level = canopy && record.mode === 'Manual' && record.rawLevel > 0 ? record.rawLevel : 10;
  $: ready =
    live &&
    record.revision &&
    (canopy
      ? record.product === '0050' && record.editable && record.custom_cycles_complete
      : record.product === '0133');
  $: manual = (canopy ? record.mode : record.settings.mode) === 'Manual';
  $: on = manual && (canopy ? record.rawLevel > 0 : record.settings.power);
  $: resume = canopy ? 'Auto' : record.previous;
  function send(label, draft) {
    if (!ready || busy || dirty) return;
    if (
      !confirm(
        (canopy ? 'JungleDawn' : 'Fluval') +
          ' · ' +
          record.address +
          '\n' +
          label +
          '\nThis changes output immediately and discards unsaved fixture drafts. Manual mode stays active until you resume a program. Continue?',
      )
    )
      return;
    submit({
      action: 'apply',
      address: record.address,
      revision: record.revision,
      confirm_fixture: canopy ? record.address : undefined,
      draft,
    });
  }
  function control(mode, rawLevel) {
    return { mode, rawLevel, cycle: record.cycle };
  }
</script>

<div class="quick">
  <strong>Manual control</strong>
  {#if dirty}
    <span>Save or discard channel edits first.</span>
  {:else if !ready}
    <button class="btn" disabled="{busy}" on:click="{() => connect(record.address)}">Read for manual control</button>
  {:else}
    {#if canopy}
      <label
        >On level · {level}
        <input type="range" min="1" max="100" bind:value="{level}" disabled="{busy}" />
      </label>
      <button
        class="btn"
        disabled="{busy || (manual && level === record.rawLevel)}"
        on:click="{() => send('Set manual level ' + level, control('Manual', level))}">On · {level}</button
      >
      <button
        class="btn"
        disabled="{busy || (manual && !on)}"
        on:click="{() => send('Manual off', control('Manual', 0))}">Off</button
      >
    {:else if manual}
      <button class="btn" disabled="{busy}" on:click="{() => send(on ? 'Turn off' : 'Turn on', { power: !on })}"
        >{on ? 'Turn off' : 'Turn on'}</button
      >
    {:else}
      <button
        class="btn"
        disabled="{busy}"
        on:click="{() => send('Activate the saved manual mix and power state', { mode: 'Manual' })}"
        >Switch to Manual</button
      >
      <span>Loads the saved mix before you can toggle power.</span>
    {/if}
    {#if manual}
      <span>Last read · {on ? 'On' : 'Off'}{canopy ? ' · level ' + record.rawLevel : ''}</span>
      {#if ['Auto', 'Professional'].includes(resume)}
        <button
          class="btn resume"
          disabled="{busy}"
          on:click="{() => send('Resume ' + resume, canopy ? control('Auto', record.rawLevel) : { mode: resume })}"
          >Resume {resume}</button
        >
      {:else}
        <span>Select a program in Edit channels to exit Manual.</span>
      {/if}
    {/if}
  {/if}
</div>
