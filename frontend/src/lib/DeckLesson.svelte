<script>
  import { getContext } from 'svelte'
  import { completeDeck, getDeckLesson, stopAudio } from './api.js'
  import VocabLesson from './VocabLesson.svelte'

  /** @type {{level: number, onexit: (ids?: number[]) => void}} */
  let { level = $bindable(5), onexit } = $props()
  const settings = getContext('readingAids')
  /** @type {{words: {id: number, expression: string, reading: string, meaning: string}[], remaining: number} | null} */
  let batch = $state(null)
  let loading = $state(false), index = $state(0)
  let saving = $state(false), saved = $state(false), failed = $state(false)
  function selectedIds() {
    return batch?.words.map(word => word.id) ?? []
  }

  async function load() {
    loading = true; batch = null; index = 0; failed = false
    try { batch = await getDeckLesson(level) }
    catch (e) { batch = null }
    finally { loading = false }
  }

  async function save() {
    const ids = selectedIds()
    if (saving || saved || !ids.length) return
    stopAudio(settings)
    saving = true; failed = false
    try { await completeDeck(level, ids); saved = true }
    catch (e) { failed = true }
    finally { saving = false }
  }
  load()
</script>

<section class="deck" aria-label="Deck words">
  <div class="controls">
    <label>Deck level
      <select disabled={loading || saving || saved} value={level}
              onchange={e => { level = Number(e.currentTarget.value); load() }}>
        {#each [5, 4, 3, 2, 1] as n}<option value={n}>N{n}</option>{/each}
      </select>
    </label>
    <button disabled={saving} onclick={() => onexit()}>Back to reviews</button>
  </div>
  {#if loading}
    <p role="status">Loading words…</p>
  {:else if !batch}
    <p role="alert">Could not load this level. <button onclick={load}>Retry</button></p>
  {:else if !batch.words.length}
    <p>No new words available at this level. Try another level or return to reviews.</p>
  {:else}
    {#if !saved}<p class="muted">{batch.remaining.toLocaleString()} entries without a recall card in this level.</p>{/if}
    <VocabLesson words={batch.words} bind:index {saved} busy={saving} {failed}
                 onsave={save} onreview={() => onexit(selectedIds())} />
  {/if}
</section>

<style>
  .deck { width: min(100%, 38rem); }
  .controls { display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: center; justify-content: space-between; }
  select { margin-left: 0.5rem; }
</style>
