<script lang="ts">
  import type { DashboardData, Sample, Metrics, OutcomeCounts } from './api'
  import { getContext } from 'svelte'
  import { getDashboard, getOutcomes } from './api'
  import JapaneseText from './JapaneseText.svelte'

  const navigate = getContext<(view: string) => void>('navigate')
  const metrics = [
    { key: 'morae_per_min', label: 'Morae per minute', short: 'Speech rate', digits: 0,
      higherIsBetter: true },
    { key: 'mid_clause_pauses_per_min', label: 'Mid-clause pauses per minute',
      short: 'Pauses', digits: 1, higherIsBetter: false },
    { key: 'self_repairs', label: 'Self-repairs', short: 'Self-repairs', digits: 0,
      higherIsBetter: false },
  ] as const
  const strands = [
    { key: 'srs', label: 'Review' },
    { key: 'input', label: 'Input' },
    { key: 'conversation', label: 'Conversation' },
    { key: 'fluency', label: 'Fluency' },
  ] as const

  let d = $state<DashboardData | null>(null), loadFailed = $state(false)
  let outcomes = $state<OutcomeCounts[] | null>(null)
  let outcomesFailed = $state(false)
  let activeMetric = $state<keyof Metrics>('morae_per_min')
  const latest = $derived(d?.fluency?.at(-1) ?? null)
  const selectedMetric = $derived(metrics.find((metric) => metric.key === activeMetric) ?? metrics[0])
  const chart = $derived(d && d.fluency.length >= 2
    ? chartData(d.fluency, activeMetric)
    : null)
  const week = $derived(d?.week_minutes)
  const weekTotal = $derived(week
    ? Object.values(week).reduce((sum, minutes) => sum + minutes, 0)
    : 0)

  async function load() {
    try { d = await getDashboard(); loadFailed = false }
    catch (e) { loadFailed = true }
  }

  async function loadOutcomes() {
    outcomesFailed = false
    try { outcomes = await getOutcomes() }
    catch { outcomesFailed = true }
  }

  function chartData(series: Sample[], key: keyof Metrics) {
    const width = 720, height = 224
    const left = 42, right = 14, top = 14, bottom = 34
    const values = series.map((point) => Number(point[key]))
    const times = series.map((point) => Date.parse(`${point.date}T00:00:00Z`))
    const rawMin = Math.min(...values), rawMax = Math.max(...values)
    const padding = Math.max((rawMax - rawMin) * 0.12, rawMax * 0.04, 1)
    const min = Math.max(0, rawMin - padding), max = rawMax + padding
    const valueSpan = max - min || 1
    const timeMin = Math.min(...times), timeMax = Math.max(...times)
    const timeSpan = timeMax - timeMin
    const x = (time: number, index: number) => left + (timeSpan
      ? ((time - timeMin) / timeSpan) * (width - left - right)
      : (index / Math.max(series.length - 1, 1)) * (width - left - right))
    const y = (value: number) => top + (1 - ((value - min) / valueSpan)) * (height - top - bottom)
    return {
      width, height, left, right, top, bottom, min, max,
      points: series.map((point, index) => ({
        x: x(times[index], index), y: y(values[index]), point,
      })),
    }
  }

  function formatNumber(value: number, digits = 0) {
    return Number(value).toLocaleString(undefined, {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    })
  }

  function formatDate(date: string, includeYear = false) {
    return new Date(`${date}T00:00:00`).toLocaleDateString(undefined, {
      month: 'short', day: 'numeric', year: includeYear ? 'numeric' : undefined,
    })
  }

  function trend(metric: typeof metrics[number]) {
    if (!d || !latest || d.fluency.length < 2) return null
    const first = d.fluency[0][metric.key]
    const last = latest[metric.key]
    const difference = last - first
    const better = difference === 0 ? null
      : metric.higherIsBetter ? difference > 0 : difference < 0
    return {
      better,
      text: difference === 0
        ? `No change since ${formatDate(d.fluency[0].date)}`
        : `${difference > 0 ? '+' : '-'}${formatNumber(Math.abs(difference), metric.digits)} since ${formatDate(d.fluency[0].date)}`,
    }
  }

  const percent = (value: number, total: number) => total ? Math.max(0, (value / total) * 100) : 0
  const progress = (value: number, total: number) => Math.min(100, percent(value, total))
  load()
  loadOutcomes()
</script>

{#if loadFailed}
  <section class="dashboard-state" aria-labelledby="dashboard-error-title">
    <h1 id="dashboard-error-title">Dashboard unavailable</h1>
    <p>The local backend did not respond. Your saved practice data is still on this machine.</p>
    <button class="primary" onclick={load}>Retry</button>
  </section>
{:else if !d}
  <p class="dashboard-loading" role="status">Loading practice history…</p>
{:else}
  <div class="dashboard">
    <section class="dashboard-start" aria-labelledby="practice-title">
      <div>
        <h1 id="practice-title">Ready to practice?</h1>
        <p>Review, input, conversation, and retell in one guided session.</p>
      </div>
      <div class="dashboard-start-action">
        <button class="primary" onclick={() => navigate('session')}>Start practice</button>
        <span>Choose 20 or 40 minutes next</span>
      </div>
    </section>

    <section class="dashboard-section speaking-progress" aria-labelledby="speaking-title">
      <div class="dashboard-section-heading">
        <div>
          <h2 id="speaking-title">Your speaking</h2>
          <p>Changes across your recorded conversations and retells from the last four weeks.</p>
        </div>
        {#if latest}<time datetime={latest.date}>Last recorded {formatDate(latest.date, true)}</time>{/if}
      </div>

      {#if latest}
        <dl class="fluency-metrics">
          {#each metrics as metric}
            {@const change = trend(metric)}
            <div>
              <dt>{metric.label}</dt>
              <dd>{formatNumber(latest[metric.key], metric.digits)}</dd>
              <span class:better={change?.better === true} class:worse={change?.better === false}>
                {change?.text ?? 'Baseline recorded'}
              </span>
            </div>
          {/each}
        </dl>
      {/if}

      {#if chart && latest}
        <div class="metric-tabs" role="group" aria-label="Chart metric">
          {#each metrics as metric}
            <button aria-pressed={activeMetric === metric.key}
                    onclick={() => activeMetric = metric.key}>{metric.short}</button>
          {/each}
        </div>
        <div class="fluency-chart">
          <svg viewBox={`0 0 ${chart.width} ${chart.height}`} role="img"
               aria-labelledby="fluency-chart-title fluency-chart-desc">
            <title id="fluency-chart-title">{selectedMetric.label} over the last four weeks</title>
            <desc id="fluency-chart-desc">
              {d.fluency.length} measurements from {formatDate(d.fluency[0].date, true)} to
              {formatDate(latest.date, true)}.
            </desc>
            {#each [0, 0.5, 1] as position}
              {@const y = chart.top + position * (chart.height - chart.top - chart.bottom)}
              <line class="chart-grid" x1={chart.left} x2={chart.width - chart.right} y1={y} y2={y} />
            {/each}
            <text class="chart-label" x="0" y={chart.top + 4}>{formatNumber(chart.max, selectedMetric.digits)}</text>
            <text class="chart-label" x="0" y={chart.height - chart.bottom + 4}>{formatNumber(chart.min, selectedMetric.digits)}</text>
            <polyline class="chart-line" pathLength="1"
                      points={chart.points.map((point) => `${point.x},${point.y}`).join(' ')} />
            {#each chart.points as item}
              <circle class="chart-point" cx={item.x} cy={item.y} r="4">
                <title>{formatDate(item.point.date, true)}: {formatNumber(item.point[activeMetric], selectedMetric.digits)}</title>
              </circle>
            {/each}
            <text class="chart-date" x={chart.left} y={chart.height - 8}>{formatDate(d.fluency[0].date)}</text>
            <text class="chart-date end" x={chart.width - chart.right} y={chart.height - 8}>{formatDate(latest.date)}</text>
          </svg>
        </div>
      {:else if d.fluency.length === 1}
        <div class="dashboard-empty">
          <p>Baseline recorded. One more recording will show a trend.</p>
          <button onclick={() => navigate('session')}>Record another sample</button>
        </div>
      {:else}
        <div class="dashboard-empty">
          <p>Complete a conversation or retell to record your speaking baseline.</p>
          <button onclick={() => navigate('session')}>Record a baseline</button>
        </div>
      {/if}

      {#if d.fluency.length}
        <details class="measurement-details">
          <summary>View all {d.fluency.length} measurements</summary>
          <div class="table-scroll">
            <table>
              <thead><tr><th>Date</th><th>Morae/min</th><th>Pauses/min</th><th>Repairs</th></tr></thead>
              <tbody>
                {#each d.fluency as point}
                  <tr><td>{formatDate(point.date, true)}</td><td>{point.morae_per_min}</td>
                      <td>{point.mid_clause_pauses_per_min}</td><td>{point.self_repairs}</td></tr>
                {/each}
              </tbody>
            </table>
          </div>
        </details>
      {/if}
    </section>

    <div class="dashboard-lower">
      <section class="dashboard-section weekly-balance" aria-labelledby="week-title">
        <div class="dashboard-section-heading">
          <div>
            <h2 id="week-title">This week</h2>
            <p>How your practice time was divided.</p>
          </div>
          <strong>{Math.round(weekTotal)} min</strong>
        </div>
        {#if week && weekTotal}
          <div class="strand-bar" role="img"
               aria-label={strands.map((strand) => `${strand.label} ${Math.round(week[strand.key])} minutes`).join(', ')}>
            {#each strands as strand}
              <span class={`strand-${strand.key}`}
                    style:width={`${percent(d.week_minutes[strand.key], weekTotal)}%`}></span>
            {/each}
          </div>
        {:else}
          <p class="week-empty">No completed session has been logged this week.</p>
        {/if}
        <dl class="strand-legend">
          {#each strands as strand}
            <div><dt><span class={`strand-key strand-${strand.key}`}></span>{strand.label}</dt>
              <dd>{Math.round(d.week_minutes[strand.key])} min</dd></div>
          {/each}
        </dl>
      </section>

      <section class="dashboard-section known-language" aria-labelledby="known-title">
        <div class="dashboard-section-heading">
          <div>
            <h2 id="known-title">Known language</h2>
            <p>Items currently stable enough to use in generated practice.</p>
          </div>
        </div>
        <p class="vocab-total"><strong>{d.known_vocab.toLocaleString()}</strong> known vocabulary</p>
        <dl class="knowledge-progress">
          <div>
            <dt><span>Components</span><b>{d.components_taught} / {d.milestones.components}</b></dt>
            <dd class="progress-track" role="progressbar" aria-label="Components taught"
                aria-valuenow={d.components_taught} aria-valuemin="0" aria-valuemax={d.milestones.components}>
              <span style:width={`${progress(d.components_taught, d.milestones.components)}%`}></span>
            </dd>
          </div>
          <div>
            <dt><span>N5 and N4 kanji</span><b>{Math.min(d.kanji_learned, d.milestones.n5_n4_kanji)} / {d.milestones.n5_n4_kanji}</b></dt>
            <dd class="progress-track" role="progressbar" aria-label="N5 and N4 kanji learned"
                aria-valuenow={Math.min(d.kanji_learned, d.milestones.n5_n4_kanji)} aria-valuemin="0"
                aria-valuemax={d.milestones.n5_n4_kanji}>
              <span style:width={`${progress(d.kanji_learned, d.milestones.n5_n4_kanji)}%`}></span>
            </dd>
          </div>
          <div>
            <dt><span>Kanji through N3</span><b>{Math.min(d.kanji_learned, d.milestones.n3_kanji)} / {d.milestones.n3_kanji}</b></dt>
            <dd class="progress-track" role="progressbar" aria-label="Kanji through N3 learned"
                aria-valuenow={Math.min(d.kanji_learned, d.milestones.n3_kanji)} aria-valuemin="0"
                aria-valuemax={d.milestones.n3_kanji}>
              <span style:width={`${progress(d.kanji_learned, d.milestones.n3_kanji)}%`}></span>
            </dd>
          </div>
        </dl>
      </section>
    </div>

    <section class="dashboard-section" aria-labelledby="self-checks-title">
      <div class="dashboard-section-heading">
        <div>
          <h2 id="self-checks-title">Conversation self-checks</h2>
          <p>Your own answers by scenario, not grades. Each conversation counts once.</p>
        </div>
      </div>
      {#if outcomesFailed}
        <p class="error" role="alert">Could not load self-checks. <button onclick={loadOutcomes}>Retry</button></p>
      {:else if !outcomes}
        <p role="status">Loading self-checks…</p>
      {:else if !outcomes.length}
        <p class="chalk-note">After a conversation, answer the optional self-check to see it here.</p>
      {:else}
        <div class="table-scroll">
          <table aria-labelledby="self-checks-title">
            <thead><tr><th>Scenario</th><th>Without help</th><th>With help</th><th>Not yet</th></tr></thead>
            <tbody>
              {#each outcomes as row (row.task_id)}
                <tr>
                  <th scope="row"><JapaneseText text={row.title} /></th>
                  <td>{row.independent}</td><td>{row.with_help}</td><td>{row.not_yet}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {/if}
    </section>
  </div>
{/if}
