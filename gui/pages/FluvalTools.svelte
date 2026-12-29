<style>
  .tools {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.6rem;
    margin: 0.8rem 0;
  }
  details {
    margin: 1rem 0;
  }
  summary {
    font-weight: 600;
  }
</style>

<script>
  export let source, live, changed, submit, mix;
  const state = source.settings;
  const effects = [
    'Thunderstorm',
    'Lightning',
    'Sun and lightning',
    'Colour cycle',
    'Mostly sunny',
    'Partly sunny',
    'Partly cloudy',
    'Mostly cloudy',
    'Full moon',
    'Half moon',
    'Crescent moon',
  ];
  let effect = 9;
  let timed = source.window
    ? { ...source.window }
    : { enabled: true, start: '19:00', end: '20:00', effect: 9, days: 127 };
  $: disabled = !live || changed;
  function send(draft, description) {
    if (
      disabled ||
      !confirm(source.address + ' · ' + description + '\nThis changes the physical light. Effects may flash. Continue?')
    )
      return;
    submit({ action: 'apply', address: source.address, revision: source.revision, draft });
  }
</script>

<details>
  <summary>{state.mode === 'Manual' ? 'Power, presets & weather' : 'Weekly effect'}</summary>
  {#if !live || changed}<p>
      Import live settings and save or discard channel edits before sending a separate command.
    </p>{/if}
  {#if state.mode === 'Manual'}
    <div class="tools">
      <button
        class="btn btn-outline-primary"
        {disabled}
        on:click="{() => send({ power: !state.power }, state.power ? 'Turn off' : 'Turn on')}"
        >{state.power ? 'Turn off' : 'Turn on'}</button
      >
      <label
        >Weather or moon<select class="form-control" bind:value="{effect}"
          >{#each effects as name, i}<option value="{i + 1}">{name}</option>{/each}</select
        ></label
      >
      <button
        class="btn btn-outline-info"
        disabled="{disabled || !state.power}"
        on:click="{() => send({ effect }, effects[effect - 1])}">Start effect</button
      >
      {#if state.effect}<button class="btn btn-outline-primary" on:click="{() => mix(state.channels)}"
          >Load static levels to stop effect on save</button
        >{/if}
    </div>
    {#each state.presets as preset, i}
      <div class="tools">
        <strong>Preset {i + 1}</strong>{preset.join(' · ')}
        <button class="btn btn-outline-primary" on:click="{() => mix(preset)}">Load into editor</button>
        <button
          class="btn btn-outline-secondary"
          disabled="{disabled || !state.power || !!state.effect}"
          on:click="{() => send({ preset: i }, 'Replace preset ' + (i + 1) + ' with current device levels')}"
          >Store current mix</button
        >
      </div>
    {/each}
  {:else}
    <p>One weekly window on this controller. Effects can include flashing lights.</p>
    <div class="tools">
      <label
        >Effect<select class="form-control" bind:value="{timed.effect}"
          >{#each effects as name, i}<option value="{i + 1}">{name}</option>{/each}</select
        ></label
      >
      <label>Start<input type="time" class="form-control" bind:value="{timed.start}" /></label>
      <label>End<input type="time" class="form-control" bind:value="{timed.end}" /></label>
      <label><input type="checkbox" bind:checked="{timed.enabled}" /> Enabled</label>
    </div>
    <div class="tools">
      {#each ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] as day, i}
        <button
          class="btn btn-sm"
          class:btn-info="{!!(timed.days & (1 << i))}"
          class:btn-outline-secondary="{!(timed.days & (1 << i))}"
          aria-pressed="{!!(timed.days & (1 << i))}"
          on:click="{() => (timed.days ^= 1 << i)}">{day}</button
        >
      {/each}
      <button
        class="btn btn-outline-primary"
        disabled="{disabled || !timed.days || !timed.start || !timed.end || timed.start >= timed.end}"
        on:click="{() =>
          send(
            { window: timed },
            effects[timed.effect - 1] +
              ' ' +
              timed.start +
              '–' +
              timed.end +
              (timed.enabled ? ' enabled' : ' disabled'),
          )}">Save effect window</button
      >
      {#if source.window}<button
          class="btn btn-outline-danger"
          {disabled}
          on:click="{() => send({ window: null }, 'Remove weekly effect')}">Remove window</button
        >{/if}
    </div>
  {/if}
</details>
