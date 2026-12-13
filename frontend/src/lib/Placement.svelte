<script lang="ts">
  import type { ReadingAids } from './api'
  import { getContext, untrack } from 'svelte'
  import JapaneseText from './JapaneseText.svelte'
  import { startPlacement, answerPlacement, playAudio, stopAudio } from './api'
  const settings = getContext<ReadingAids>('readingAids')
  type Session = {
    session_id: number, answered: number, max_items: number, resumed?: boolean,
    item: { index: number, reading: string, choices: string[] }
  }
  type Result = {
    status: string, false_alarm_rate: number,
    per_level: Record<string, { tested_count: number, verified_count: number, ratio: number }>
  }
  let session = $state<Session | null>(null), result = $state<Result | null>(null)
  let busy = $state(false), confirming = $state(false)
  const speak = (text: string) => playAudio(settings, text)
  $effect(() => {
    const item = session?.item
    if (!item) return
    untrack(() => speak(item.reading))
    return () => stopAudio(settings)
  })
  async function begin() {
    const next = await startPlacement()
    result = next.result ?? null
    session = result ? null : next
    confirming = false
  }
  async function mark(known: boolean, choice: number | null = null) {
    if (busy || !session) return
    busy = true
    try {
      const next = await answerPlacement(session.session_id, session.item.index, known, choice)
      if (next.done) {
        result = next.result
        session = null
      } else {
        session = next
      }
      confirming = false
    } finally {
      busy = false
    }
  }
</script>

{#if result}
  <h2>Placement {result.status}</h2>
  {#if result.status === 'inflated'}
    <p>Too many made-up words were marked as familiar for a reliable estimate. No review cards were added.</p>
    <button onclick={begin}>Redo</button>
  {:else}
    <p>Only real words whose meanings you chose correctly count as verified. Missed and untested words aren't added to review. Existing review progress stays unchanged.</p>
    <ul>
      {#each Object.entries(result.per_level) as [level, info]}
        <li>
          N{level}:
          {#if info.tested_count}
            {(info.ratio * 100).toFixed(0)}% estimated recognition · {info.verified_count} of {info.tested_count} words verified
          {:else}
            Not tested
          {/if}
        </li>
      {/each}
    </ul>
    {#if result.false_alarm_rate > 0}
      <p>Marking made-up words as familiar lowered the estimates, not the verified counts.</p>
    {/if}
  {/if}
{:else if session}
  <p>{session.answered + 1} / up to {session.max_items}{#if session.resumed} · resumed{/if}</p>
  <h1 style="font-size:3rem"><JapaneseText text={session.item.reading} center /></h1>
  <button onclick={() => session && speak(session.item.reading)} disabled={settings.audioPlaying}>
    <JapaneseText text="もう一度聞く" center />
  </button>
  {#if confirming}
    <p>Choose the meaning you recognize.</p>
    <div class="task-list">
      {#each session.item.choices as choice, index}
        <button onclick={() => mark(true, index)} disabled={busy}>{choice}</button>
      {/each}
      <button onclick={() => mark(false)} disabled={busy}>I was mistaken</button>
    </div>
  {:else}
    <p>Do you know this word (sound and meaning)?</p>
    <button onclick={() => (confirming = true)} disabled={busy}>Know it</button>
    <button onclick={() => mark(false)} disabled={busy}>Don't know</button>
  {/if}
{:else}
  <p>Up to 310 audio prompts across all levels. Progress resumes automatically.</p>
  <button onclick={begin}>Start placement</button>
{/if}
