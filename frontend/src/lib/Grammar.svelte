<script lang="ts">
  import type { GrammarPoint } from './api'
  import JapaneseText from './JapaneseText.svelte'
  import GrammarPractice from './GrammarPractice.svelte'
  import Gloss from './Gloss.svelte'
  import { getGrammar, addGrammar, postGrammarChecklist } from './api'
  let points = $state<GrammarPoint[]>([]), loadFailed = $state(false)
  let mode = $state('list')
  let checked = $state<Record<number, boolean>>({})
  let expanded = $state<Record<number, boolean>>({})
  let draft = $state({ pattern: '', jlpt_level: 3, explanation: '', examples: '' })
  let saved = $state<string | null>(null)
  async function load() {
    try { points = await getGrammar(); loadFailed = false }
    catch (e) { loadFailed = true }
  }
  async function submitChecklist() {
    const ids = points.filter((p) => checked[p.id]).map((p) => p.id)
    try {
      const r = await postGrammarChecklist(ids)
      saved = `Marked ${r.seeded} groups as known.`
      mode = 'list'
    } catch (e) { saved = 'Could not save the checklist.' }
  }
  async function submitNew() {
    try {
      await addGrammar({
        pattern: draft.pattern, jlpt_level: Number(draft.jlpt_level),
        explanation: draft.explanation,
        examples: draft.examples.split('\n').filter((s) => s.trim()),
      })
      draft = { pattern: '', jlpt_level: 3, explanation: '', examples: '' }
      await load()
      saved = 'Added.'
    } catch (e) { saved = 'Could not add (duplicate pattern?).' }
  }
  load()
</script>

{#if mode === 'list'}
  {#if saved && !loadFailed}<p>{saved}</p>{/if}
  <button class="primary" onclick={() => (mode = 'practice')}>Practice in context</button>
{/if}

{#if mode === 'practice'}
  <GrammarPractice onexit={() => (mode = 'list')} />
{:else if loadFailed}
  <p>Could not reach the backend. <button onclick={load}>Retry</button></p>
{:else if mode === 'checklist'}
  <h2>Grammar I already know</h2>
  <p>Coarse is fine. Conversation grading refines this in use.</p>
  {#each points.filter((p) => p.jlpt_level >= 4) as p}
    <label class="check-row">
      <input type="checkbox" bind:checked={checked[p.id]} />
      <span class="check-row-copy"><JapaneseText text={p.pattern} /> (N{p.jlpt_level})</span>
    </label>
  {/each}
  <button onclick={submitChecklist}>Save checklist</button>
{:else}
  <button onclick={() => (mode = 'checklist')}>First-run checklist</button>
  <h2>Grammar points</h2>
  {#each points as p (p.id)}
    <details bind:open={expanded[p.id]}>
      <summary><JapaneseText text={p.pattern} /> (N{p.jlpt_level})</summary>
      <p><Gloss text={p.explanation} /></p>
      {#each p.examples as ex}
        <p><JapaneseText text={ex} assist={!!expanded[p.id]} /></p>
      {/each}
    </details>
  {/each}
  <h3>Add a point (N3 authoring)</h3>
  <form class="grammar-form" onsubmit={(event) => { event.preventDefault(); submitNew() }}>
    <input aria-label="Grammar pattern" lang="ja" bind:value={draft.pattern} placeholder="pattern 〜わけではない (~wake dewa nai)" />
    <select aria-label="JLPT level" bind:value={draft.jlpt_level}>
      {#each [5, 4, 3, 2, 1] as l}<option value={l}>N{l}</option>{/each}
    </select>
    <textarea aria-label="Explanation" bind:value={draft.explanation} placeholder="explanation"></textarea>
    <textarea aria-label="Examples" lang="ja" bind:value={draft.examples} placeholder="one example per line"></textarea>
    <button class="primary" disabled={!draft.pattern || !draft.explanation}>Add</button>
  </form>
{/if}
