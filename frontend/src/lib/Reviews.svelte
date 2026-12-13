<script lang="ts">
  import type { ItemDetail, ReadingAids, Review } from './api'
  import { getContext, onDestroy } from 'svelte'
  import DeckLesson from './DeckLesson.svelte'
  import JapaneseText from './JapaneseText.svelte'
  import Gloss from './Gloss.svelte'
  import { getDue, answerReview, getItemDetail, playAudio, stopAudio } from './api'
  const settings = getContext<ReadingAids>('readingAids')
  let { embedded = false, recall = [] }: { embedded?: boolean, recall?: number[] } = $props()
  let studying = $state(false), level = $state(5)
  let deckRecall = $state<number[]>([])
  let queue = $state<Review[]>([])
  const current = $derived(queue[0])
  const isCorrection = $derived(current?.item_type === 'correction')
  let detail = $state<ItemDetail | null>(null)
  let revealed = $state(false), loading = $state(true)
  let busy = $state(false), loadFailed = $state(false), rateFailed = $state(false)
  let requestId: string | null = null
  async function load() {
    loading = true
    revealed = false
    try {
      queue = await getDue(20, embedded ? recall : deckRecall)
      requestId = current ? crypto.getRandomValues(new Uint32Array(4)).join('-') : null
      detail = null
      if (current) {
        try { detail = await getItemDetail(current.item_type, current.item_id) }
        catch (e) { detail = null }
      }
      loadFailed = false
    } catch (e) {
      loadFailed = true
    } finally {
      loading = false
    }
  }
  function returnToReviews(ids: number[] = []) {
    studying = false
    deckRecall = ids
    load()
  }
  async function rate(rating: number) {
    if (busy || !revealed || !requestId) return
    busy = true
    rateFailed = false
    if (isCorrection) stopAudio(settings)
    try {
      await answerReview({ item_type: current.item_type, item_id: current.item_id,
                           direction: current.direction, rating, request_id: requestId })
      await load()
    } catch (error) {
      rateFailed = true
    } finally {
      busy = false
    }
  }
  load()
  onDestroy(() => { if (isCorrection) stopAudio(settings) })
</script>

{#if !embedded && !studying}
  <button disabled={loading || busy || rateFailed} onclick={() => { stopAudio(settings); studying = true }}>Learn deck words</button>
{/if}
<section class:embedded class="review-view">
  {#if studying}
    <DeckLesson bind:level onexit={returnToReviews} />
  {:else if loading}
    <p role="status"><JapaneseText text="読み込み中…" /></p>
  {:else if loadFailed}
    <p class="error"><JapaneseText text="Backendに接続できません。" /> <button onclick={load}><JapaneseText text="再試行" center /></button></p>
  {:else if current && (!detail || detail.item_type !== current.item_type
                          || (detail.item_type === 'correction' && (!detail.learner_form || !detail.corrected_form))
                          || (detail.item_type === 'vocab' && (!detail.expression || !detail.meaning)))}
    <p class="error" role="alert"><JapaneseText text="復習カードを読み込めませんでした。" /> <button onclick={load}><JapaneseText text="再試行" center /></button></p>
  {:else if current && detail}
    <div class="review-orbit">
      <div class="review-card">
        {#if detail.item_type === 'correction'}
          {@const corrected = detail.corrected_form}
          {#if detail.scene}<p><JapaneseText text={detail.scene} center /></p>{/if}
          <p><JapaneseText text={revealed ? 'あなたの答えと比べましょう。' : '正しく言い直しましょう。'} center /></p>
          <p class:review-prompt={!revealed}><JapaneseText text={detail.learner_form} center /></p>
          {#if revealed}
            <p class="review-prompt"><JapaneseText text={corrected} center /></p>
            {#if detail.note}<p><JapaneseText text={detail.note} center /></p>{/if}
            <button disabled={busy || settings.audioPlaying} onclick={() => playAudio(settings, corrected)}>
              <JapaneseText text="答えを聞く" center />
            </button>
          {/if}
        {:else if detail.item_type === 'vocab'}
          {#if current.direction === 'production'}
            <p class="review-prompt"><Gloss text={detail.meaning} /></p>
            {#if revealed}
              <h1><JapaneseText text={detail.expression} vocabIds={[current.item_id]} center /></h1>
              <p><JapaneseText text={detail.reading} center />{#if detail.pitch_accent !== null} · [{detail.pitch_accent}]{/if}</p>
            {/if}
          {:else}
            <h1><JapaneseText text={detail.expression} vocabIds={[current.item_id]} center /></h1>
            {#if revealed}
              <p><JapaneseText text={detail.reading} center />{#if detail.pitch_accent !== null} · [{detail.pitch_accent}]{/if}</p>
              <p><Gloss text={detail.meaning} /></p>
            {/if}
          {/if}
        {:else if detail.item_type === 'kanji'}
          <h1><JapaneseText text={detail.kanji} assist={current.direction === 'recognition' || revealed} center /></h1>
          <p><JapaneseText text={current.direction === 'recognition' ? '意味は？' : '読み方は？'} center /></p>
          {#if revealed}
            {#if current.direction === 'recognition'}
              <p>{detail.meanings.join(', ')}</p>
            {:else}
              <p><JapaneseText text={`音: ${detail.on_readings.join('、')} · 訓: ${detail.kun_readings.join('、')}`} center /></p>
            {/if}
          {/if}
        {:else if detail.item_type === 'grammar'}
          <h1><JapaneseText text={detail.pattern} center /></h1>
          {#if revealed}
            <p><Gloss text={detail.explanation} /></p>
            {#each detail.examples.slice(0, 1) as ex}
              <p><JapaneseText text={ex} center /></p>
            {/each}
          {/if}
        {:else}
          <h1><JapaneseText text={current.item_id} assist={revealed} center /></h1>
        {/if}
      </div>
      <span class="review-count">× {queue.length}</span>
    </div>
    <div class="review-actions">
      {#if revealed}
        <button onclick={() => rate(1)} disabled={busy}><JapaneseText text="もう一度" center /></button>
        <button onclick={() => rate(2)} disabled={busy}><JapaneseText text="難しい" center /></button>
        <button class="primary" onclick={() => rate(3)} disabled={busy}><JapaneseText text="できた" center /></button>
        <button onclick={() => rate(4)} disabled={busy}><JapaneseText text="簡単" center /></button>
      {:else}
        <button class="primary" onclick={() => (revealed = true)}><JapaneseText text="答えを見る" center /></button>
      {/if}
    </div>
    {#if rateFailed}<p class="error"><JapaneseText text="記録できませんでした。同じ答えを再試行してください。" /></p>{/if}
  {:else}
    <div class="empty-prompt"><p><JapaneseText text="今日の復習はありません。" center /></p></div>
  {/if}
</section>
