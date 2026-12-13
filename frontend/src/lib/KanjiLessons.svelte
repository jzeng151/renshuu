<script lang="ts">
  import type { ItemDetail, KanjiLesson } from './api'
  import JapaneseText from './JapaneseText.svelte'
  import { getKanjiLessons, getItemDetail, completeLessons, getSetting, putSetting,
           getPacePreview } from './api'
  let lessons = $state<KanjiLesson[]>([]), i = $state(0)
  let detail = $state<ItemDetail | null>(null)
  let svg = $state<string | null>(null)
  let loadFailed = $state(false), finished = $state(false), finishFailed = $state(false)
  let pace = $state(7), preview = $state<{ projected_kanji_reviews_per_day: number } | null>(null), paceSaved = $state(false)
  let svgEl = $state<HTMLDivElement>(), animating = $state(false)
  const svgElements = new Set(['svg', 'g', 'path', 'text'])
  const svgAttributes = new Set([
    'width', 'height', 'viewBox', 'preserveAspectRatio', 'id', 'd',
    'transform', 'x', 'y', 'dx', 'dy',
  ])
  function sanitizeSvg(raw: string) {
    const start = raw.indexOf('<svg')
    if (start < 0) return null
    const parsed = new DOMParser().parseFromString(raw.slice(start), 'image/svg+xml')
    if (parsed.querySelector('parsererror') || parsed.documentElement.localName !== 'svg') return null
    const copy = (source: Element): SVGElement | null => {
      if (!svgElements.has(source.localName)) return null
      const target = document.createElementNS('http://www.w3.org/2000/svg', source.localName)
      for (const { name, value } of source.attributes) {
        if (svgAttributes.has(name) && !/url\s*\(|javascript:|data:/i.test(value)) {
          target.setAttribute(name, value)
        }
      }
      for (const child of source.childNodes) {
        if (child.nodeType === Node.TEXT_NODE && source.localName === 'text') {
          target.append(child.textContent ?? '')
        } else if (child instanceof Element) {
          const cleanChild = copy(child)
          if (cleanChild) target.append(cleanChild)
        }
      }
      return target
    }
    const clean = copy(parsed.documentElement)
    if (!clean) return null
    clean.setAttribute('aria-hidden', 'true')
    clean.setAttribute('focusable', 'false')
    return clean.outerHTML
  }
  async function load() {
    try {
      pace = (await getSetting('kanji_pace')).value
      lessons = await getKanjiLessons(pace)
      i = 0; finished = false; finishFailed = false
      await show()
      loadFailed = false
    } catch (e) { loadFailed = true }
  }
  async function show() {
    detail = null; svg = null
    const l = lessons[i]
    if (!l) return
    try {
      detail = await getItemDetail(l.kind, l.target)
    } catch (e) { detail = null }
    if (l.kind === 'kanji') {
      try {
        const res = await fetch(`/api/kanji/${encodeURIComponent(l.target)}/svg`)
        const raw = res.ok ? await res.text() : null
        svg = raw ? sanitizeSvg(raw) : null
      } catch (e) { svg = null }
    }
  }
  function animate() {
    if (!svgEl || animating) return
    const paths = [...svgEl.querySelectorAll('path')]
    if (!paths.length) return
    animating = true
    const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches
    const animations = paths.map((p, idx) => {
      const len = p.getTotalLength()
      return p.animate([
        { strokeDasharray: `${len}`, strokeDashoffset: `${len}` },
        { strokeDasharray: `${len}`, strokeDashoffset: '0' },
      ], { duration: reduceMotion ? 0 : 600, delay: reduceMotion ? 0 : idx * 700,
           easing: 'ease-out', fill: 'both' })
    })
    Promise.allSettled(animations.map((animation) => animation.finished))
      .then(() => {
        animations.forEach((animation) => animation.cancel())
        animating = false
      })
  }
  async function next() {
    if (i + 1 < lessons.length) { i += 1; await show() }
    else {
      try {
        await completeLessons(lessons)
        finished = true
      } catch (e) { finishFailed = true }
    }
  }
  async function previewPace(p: number) {
    pace = p
    try { preview = await getPacePreview(p) } catch (e) { preview = null }
  }
  async function savePace() {
    try { await putSetting('kanji_pace', pace); paceSaved = true; await load() }
    catch (e) { paceSaved = false }
  }
  load()
</script>

{#if loadFailed}
  <p>Could not reach the backend. <button onclick={load}>Retry</button></p>
{:else if finished}
  <p>Lessons done. New kanji are now in your review queue.</p>
  <button onclick={load}>More lessons</button>
{:else if lessons[i]}
  <p>{i + 1} / {lessons.length} · {lessons[i].kind}</p>
  <h1 style="font-size:4rem"><JapaneseText text={lessons[i].target} center /></h1>
  {#if lessons[i].kind === 'kanji' && svg}
    <div bind:this={svgEl} style="width:180px" class="kvg">{@html svg}</div>
    <button onclick={animate} disabled={animating}>
      {animating ? 'Drawing…' : 'Stroke order'}
    </button>
  {/if}
  {#if detail?.item_type === 'kanji' && lessons[i].kind === 'kanji'}
    <p>{detail.meanings.join(', ')}</p>
    <p><JapaneseText text={`音: ${detail.on_readings.join('、')} · 訓: ${detail.kun_readings.join('、')}`} /></p>
    <p><JapaneseText text={`部品: ${detail.components.join('、')}`} /></p>
    {#if detail.unlocked_vocab.length}
      <h3>Words you already know, now in writing</h3>
      {#each detail.unlocked_vocab as v}
        <p><JapaneseText text={`${v.expression}（${v.reading}）`} /> - {v.meaning}</p>
      {/each}
    {/if}
  {:else if detail?.item_type === 'component' && lessons[i].kind === 'component'}
    {#if detail.meanings?.length}<p>{detail.meanings.join(', ')}</p>{/if}
    <p>Component · {detail.strokes} strokes</p>
  {/if}
  {#if finishFailed}<p>Could not save completion. <button onclick={next}>Retry</button></p>{/if}
  <button onclick={next} disabled={animating}>{i + 1 < lessons.length ? 'Next' : 'Finish lessons'}</button>
{:else}
  <p>No lessons queued (all caught up, or ingest has not run).</p>
{/if}

<h3>Pace</h3>
<input type="range" min="3" max="15" value={pace}
       oninput={(e) => previewPace(Number(e.currentTarget.value))} />
<span>{pace}/day</span>
{#if preview}
  <p>Projected: about {preview.projected_kanji_reviews_per_day} kanji reviews/day at steady state.</p>
{/if}
<button onclick={savePace}>Save pace</button>
{#if paceSaved}<span>saved</span>{/if}

<style>
  .kvg :global(svg) { width: 100%; height: auto; }
  .kvg :global(path) {
    fill: none;
    stroke: var(--chalk);
    stroke-width: 3;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .kvg :global(text) { display: none; }
</style>
