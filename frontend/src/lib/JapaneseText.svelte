<script lang="ts">
  import type { ReadingAids } from './api'
  import { getContext } from 'svelte'
  import { getFurigana } from './api'

  type Props = { text?: string, assist?: boolean, center?: boolean, vocabIds?: (string | number)[] }
  let { text = '', assist = true, center = false, vocabIds = [] }: Props = $props()
  const readingAids = getContext<ReadingAids>('readingAids')
  type Annotation = { tokens: { surface: string, ruby: string | null }[], romaji: string }
  let annotation = $state<Annotation | null>(null)
  let request = 0

  async function load(value: string, furiganaMode: string, romajiMode: string) {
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
