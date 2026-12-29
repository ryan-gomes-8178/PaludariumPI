<style>
  figure {
    background: #111d30;
    color: #edf4ff;
    border-radius: 14px;
    padding: 14px;
    margin: 0 auto 1rem;
    max-width: 940px;
  }
  figcaption {
    display: flex;
    justify-content: space-between;
    font-weight: 600;
    font-size: 0.94rem;
  }
  span {
    font-weight: 400;
    color: #bccde3;
    font-size: 0.82rem;
  }
  svg {
    display: block;
    width: 100%;
    margin: 0.5rem auto;
  }
  text {
    fill: #c1cfe4;
    font-size: 18px;
  }
  button {
    background: #20304a;
    border: 1px solid transparent;
    border-radius: 16px;
    color: inherit;
    padding: 4px 9px;
    margin: 3px;
    font-size: 0.8rem;
  }
  button[aria-pressed='true'],
  button:hover {
    border-color: #b3c7e2;
  }
  i {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 50%;
    margin-right: 6px;
  }
</style>

<script>
  export let points;
  export let labels;
  export let palette;
  export let raw = false;
  let solo = -1;
  function x(time) {
    const [h, m] = time.split(':').map(Number);
    return 42 + (h * 60 + m) * 0.4;
  }
  $: top = raw ? Math.max(100, ...points.map((p) => p[1])) : 100;
  $: valid = points.every(
    (p) =>
      /^\d\d:\d\d$/.test(p[0]) && labels.every((_, i) => Number.isFinite(p[i + 1]) && p[i + 1] >= 0 && p[i + 1] <= top),
  );
</script>

<figure>
  <figcaption>Daily schedule <span>{raw ? 'Raw levels' : 'Channel levels · %'}</span></figcaption>
  {#if valid}
    <svg viewBox="0 0 648 222" role="img" aria-label="Programmed levels by hour">
      {#each [0, 0.5, 1] as t}
        <path d="M42 {180 - 154 * t}h576" stroke="#364761"></path>
        <text x="34" y="{186 - 154 * t}" text-anchor="end">{top * t}</text>
      {/each}
      {#each [0, 6, 12, 18, 24] as h}
        <path d="M{42 + h * 24} 26v154" stroke="#364761" stroke-dasharray="4 6"></path>
        <text x="{42 + h * 24}" y="209" text-anchor="middle">{h}h</text>
      {/each}
      {#each labels as label, i}
        {@const line = points.map((p) => [x(p[0]), 180 - (154 * p[i + 1]) / top].join(',')).join(' ')}
        {#if solo === -1 || solo === i}
          <polygon
            points="{x(points[0][0])},180 {line} {x(points[points.length - 1][0])},180"
            fill="{palette[i]}"
            opacity=".09"
          ></polygon>
          <polyline points="{line}" fill="none" stroke="{palette[i]}" stroke-width="3" stroke-linejoin="round"
          ></polyline>
          {#each points as p}
            <circle
              cx="{x(p[0])}"
              cy="{180 - (154 * p[i + 1]) / top}"
              r="4"
              stroke="{palette[i]}"
              stroke-width="2.5"
              fill="#111d30"
            >
              <title>{label} · {p[0]} · {p[i + 1]}{raw ? '' : '%'}</title>
            </circle>
          {/each}
        {/if}
      {/each}
    </svg>
  {:else}
    <p>Complete the time and level fields to preview.</p>
  {/if}
  {#if labels.length > 1}
    {#each labels as label, i}
      <button type="button" aria-pressed="{solo === i}" on:click="{() => (solo = solo === i ? -1 : i)}">
        <i style:background="{palette[i]}"></i>{label}
      </button>
    {/each}
  {/if}
</figure>
