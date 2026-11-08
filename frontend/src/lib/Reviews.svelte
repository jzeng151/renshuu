<script>
  import JapaneseText from './JapaneseText.svelte'
  import { getDue, answerReview, getItemDetail } from './api.js'
  let { embedded = false } = $props()
  let queue = $state([]), current = $state(null), revealed = $state(false)
  let detail = $state(null)
  let busy = $state(false), loadFailed = $state(false), rateFailed = $state(false)
  let requestId = null
  async function load() {
    try {
      queue = await getDue()
      current = queue[0] ?? null
      requestId = current ? crypto.randomUUID() : null
      detail = null
      if (current) {
        try { detail = await getItemDetail(current.item_type, current.item_id) }
        catch (e) { detail = null }
      }
      loadFailed = false
    } catch (e) {
      loadFailed = true
    }
    revealed = false
  }
  async function rate(rating) {
    if (busy) return
    busy = true
    rateFailed = false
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
</script>

<section class:embedded class="review-view">
  {#if loadFailed}
    <p class="error"><JapaneseText text="Backendに接続できません。" /> <button onclick={load}><JapaneseText text="再試行" center /></button></p>
  {:else if current}
    <div class="review-orbit">
      <div class="review-card">
        {#if detail && current.item_type === 'vocab'}
          {#if current.direction === 'production'}
            <p class="review-prompt">{detail.meaning}</p>
            {#if revealed}
              <h1><JapaneseText text={detail.expression} center /></h1>
              <p><JapaneseText text={detail.reading} center />{#if detail.pitch_accent !== null} · [{detail.pitch_accent}]{/if}</p>
            {/if}
          {:else}
            <h1><JapaneseText text={detail.expression} center /></h1>
            {#if revealed}
              <p><JapaneseText text={detail.reading} center />{#if detail.pitch_accent !== null} · [{detail.pitch_accent}]{/if}</p>
              <p>{detail.meaning}</p>
            {/if}
          {/if}
        {:else if detail && current.item_type === 'kanji'}
          <h1><JapaneseText text={detail.kanji} assist={current.direction === 'recognition' || revealed} center /></h1>
          <p><JapaneseText text={current.direction === 'recognition' ? '意味は？' : '読み方は？'} center /></p>
          {#if revealed}
            {#if current.direction === 'recognition'}
              <p>{detail.meanings.join(', ')}</p>
            {:else}
              <p><JapaneseText text={`音: ${detail.on_readings.join('、')} · 訓: ${detail.kun_readings.join('、')}`} center /></p>
            {/if}
          {/if}
        {:else if detail && current.item_type === 'grammar'}
          <h1><JapaneseText text={detail.pattern} center /></h1>
          {#if revealed}
            <p>{detail.explanation}</p>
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
