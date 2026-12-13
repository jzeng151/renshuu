<script>
  import { getContext } from 'svelte'
  import { getFurigana } from './api.js'

  let { text = '', assist = true, center = false, vocabIds = [] } = $props()
  const readingAids = getContext('readingAids')
  let annotation = $state(null)
  let request = 0

  async function load(value, furiganaMode, romajiMode) {
    const current = ++request
    annotation = null
    if (!assist || !value || (furiganaMode === 'off' && romajiMode === 'off')) {
      return
    }
    try {
      const result = await getFurigana(value, furiganaMode, romajiMode, vocabIds)
      if (current === request) annotation = result
    } catch (error) {
      if (current === request) annotation = null
    }
  }

  $effect(() => { load(text, readingAids.furiganaMode, readingAids.romajiMode) })
</script>

<span class="reading-text" class:center lang="ja" aria-hidden="true">
  <span class="reading-base">
    {#if annotation}
      {#each annotation.tokens as token}
        {#if token.ruby}<ruby>{token.surface}<rt>{token.ruby}</rt></ruby>{:else}{token.surface}{/if}
      {/each}
    {:else}
      {text}
    {/if}
  </span>
  {#if annotation?.romaji}
    <span class="reading-romaji" aria-hidden="true">{annotation.romaji}</span>
  {/if}
</span>
<span class="sr-only" lang="ja">{text}</span>
