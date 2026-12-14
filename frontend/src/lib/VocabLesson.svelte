<script lang="ts">
  import type { ReadingAids, Word } from './api'
  import { getContext, onDestroy } from 'svelte'
  import JapaneseText from './JapaneseText.svelte'
  import Gloss from './Gloss.svelte'
  import { playAudio, stopAudio } from './api'

  type Props = {
    words: Word[], index: number, saved: boolean, busy: boolean, failed: boolean,
    onsave: () => void, onreview: () => void
  }
  let { words, index = $bindable(0), saved, busy, failed, onsave, onreview }: Props = $props()
  const settings = getContext<ReadingAids>('readingAids')
  const word = $derived(words[index])

  function step(delta: number) {
    stopAudio(settings)
    index += delta
  }
  onDestroy(() => stopAudio(settings))
</script>

<section aria-label="Vocabulary lesson" class="word-lesson">
  {#if saved}
    <p role="status">Added to reviews. Practice recognizing the words and saying them from memory.</p>
    <button class="primary" onclick={onreview}>Practice recall</button>
  {:else}
    <div class="word-progress">Word {index + 1} of {words.length}</div>
    <article aria-live="polite">
      <h3 lang="ja">{word.expression}</h3>
      {#if word.reading !== word.expression}<span lang="ja" class="reading">{word.reading}</span>{/if}
      <p class="meaning"><Gloss text={word.meaning} /></p>
      {#if word.example}
        <div class="example">
          <p class="japanese-line"><JapaneseText text={word.example} vocabIds={[word.id]} /></p>
          <p>{word.translation}</p>
          <button disabled={settings.audioPlaying} onclick={() => word.example && playAudio(settings, word.example)}>Listen to example</button>
        </div>
      {:else}
        <button disabled={settings.audioPlaying} onclick={() => playAudio(settings, word.reading)}>Listen to word</button>
      {/if}
    </article>
    <p class="chalk-note">{word.example ? 'Say the example aloud, then try it with one detail changed.'
      : 'Say the word aloud, then try using it in a sentence about your day.'}</p>
    {#if failed}<p role="alert" class="error">Could not save these words. Try again.</p>{/if}
    <div class="inline-actions">
      {#if index > 0}<button disabled={busy} onclick={() => step(-1)}>Back</button>{/if}
      {#if index + 1 < words.length}
        <button class="primary" onclick={() => step(1)}>Next word</button>
      {:else}
        <button class="primary" disabled={busy} onclick={onsave}>{busy ? 'Saving…' : 'Add to reviews'}</button>
      {/if}
    </div>
  {/if}
</section>

<style>
  .word-lesson { margin: auto 0; padding: 16px 0 24px; overflow-wrap: anywhere; }
  .word-progress { color: var(--chalk-muted); font-size: 0.86rem; }
  h3 { font-size: clamp(1.8rem, 3.5vw, 3rem); margin: 0.3em 0 0; line-height: 1.3; }
  .reading { color: var(--yellow); }
  .meaning { margin: 0.35em 0 1.2em; font-size: 1.1rem; }
  .example { border-left: 2px solid var(--blue); padding-left: 1rem; }
  .example p + p { margin: 0.25rem 0 0.6rem; color: var(--chalk-muted); }
  .example button { min-height: 36px; font-size: 0.86rem; }
</style>
