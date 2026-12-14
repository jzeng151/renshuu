<script lang="ts">
  import type { Correction, Metrics, ReadingAids, Segment, Target, Task } from './api'
  import { getContext, onDestroy } from 'svelte'
  import { record, discardRecording, releaseMicrophone } from './recording'
  import JapaneseText from './JapaneseText.svelte'
  import OutcomeCheck from './OutcomeCheck.svelte'
  import { getConversationTasks, startConversation, sendTurn, finishConversation,
           playAudio, stopAudio, transcribe, postMetrics, gradeAttempt, acceptError } from './api'
  const settings = getContext<ReadingAids>('readingAids')
  type Props = {
    preselect?: { task_id: number, targets: Target[] } | null
    embedded?: boolean, onadvance?: () => void, phase?: string
  }
  let { preselect = null, embedded = false, onadvance, phase = $bindable('chat') }: Props = $props()
  let tasks = $state<Task[]>([])
  let log = $state<{ who: string, text: string, fallback?: boolean }[]>([])
  let draft = $state('')
  let convo = $state<{ conversation_id: number } | null>(null)
  let busy = $state(false), done = $state(false), loadFailed = $state(false)
  let endFailed = $state(false)
  let rec = $state<MediaRecorder | null>(null), recording = $state(false), transcribing = $state(false)
  let segments: Segment[] = []
  let feedback = $state<{
    metrics: Metrics | null, grade: { errors: Correction[] } | null, attemptId: number | null
  } | null>(null)
  let starting = $state(false)
  let hasReply = false
  let goal = $state('')
  let held = false, destroyed = false
  let asrController: AbortController | null = null
  let selectedTask: number | null = null
  async function load() {
    loadFailed = false
    const id = preselect?.task_id ?? selectedTask
    if (id !== null) return begin(id)
    try {
      tasks = await getConversationTasks()
    } catch (e) {
      loadFailed = true
    }
  }
  async function begin(id: number) {
    if (busy || convo) return
    selectedTask = id
    loadFailed = false
    busy = true
    try {
      const started = await startConversation(id, targets.map(t => t.expression), targetIds)
      convo = started
      goal = started.goal ?? ''
      hasReply = false
      log = [{ who: 'partner', text: started.opening }]
      if (started.known_words < 50) {
        log = [{ who: 'partner', text: '単語の勉強がまだ少ないみたい。先にPlacementをやってみて。' },
               ...log]
      }
      done = false
      endFailed = false
      feedback = null
    } catch (e) {
      loadFailed = true
    } finally { busy = false }
  }
  async function send() {
    if (busy || endFailed || !convo || !draft.trim()) return
    busy = true
    try {
      const text = draft.trim()
      draft = ''
      log.push({ who: 'me', text })
      const reply = await sendTurn(convo.conversation_id, text)
      hasReply = true
      log.push({ who: 'partner', text: reply.text, fallback: reply.fallback })
      speak(reply.text)
    } catch (e) {
      log.push({ who: 'partner', text: '返事を受け取れなかった。もう一度送って。' })
    } finally { busy = false }
  }
  async function holdStart(e: PointerEvent & { currentTarget: HTMLButtonElement }) {
    if (recording || starting || transcribing || busy) return
    held = true; starting = true
    e.currentTarget.setPointerCapture(e.pointerId)
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch (err) {
      starting = false
      if (!destroyed) log.push({ who: 'partner', text: 'マイクが使えなかった。設定を確認して。' })
      return
    }
    starting = false
    if (destroyed || !held) { releaseMicrophone(stream); return }
    try {
      rec = record(stream, sendAudio)
      recording = true
    } catch {
      log.push({ who: 'partner', text: '録音を始められなかった。別のブラウザを試して。' })
    }
  }
  async function sendAudio(audio: Blob) {
    rec = null
    recording = false
    if (destroyed) return
    transcribing = true
    const controller = new AbortController()
    asrController = controller
    try {
      const result = await transcribe(audio, controller.signal)
      if (destroyed) return
      if (result.low_confidence || !result.text) {
        const line = 'すみません、もう一度お願いします。'
        log.push({ who: 'partner', text: line })
        speak(line)
      } else {
        segments.push(result.words)
        draft = result.text
        await send()
      }
    } catch {
      if (!destroyed && !controller.signal.aborted) {
        log.push({ who: 'partner', text: '音声を送れなかった。もう一度話して。' })
      }
    } finally {
      if (asrController === controller) asrController = null
      if (!destroyed) transcribing = false
    }
  }
  function holdStop() {
    held = false
    if (rec && recording) { transcribing = true; recording = false; rec.stop() }
  }
  function speak(text: string) {
    playAudio(settings, text)
  }
  async function end() {
    if (busy || !convo) return false
    busy = true
    phase = 'saving'
    const cid = convo.conversation_id
    let fin
    try {
      fin = await finishConversation(cid)
    } catch (e) {
      endFailed = true
      busy = false
      if (!destroyed) phase = 'chat'
      return false
    }
    endFailed = false
    let metrics = null
    if (segments.length) {
      try { metrics = await postMetrics(fin.attempt_id, segments) } catch (e) { metrics = null }
    }
    let grade = null
    try { grade = await gradeAttempt(fin.attempt_id) } catch (e) { grade = null }
    feedback = { metrics, grade, attemptId: hasReply ? fin.attempt_id : null }
    busy = false
    if (!destroyed) phase = 'feedback'
    done = true; convo = null; segments = []
    return true
  }
  async function accept(err: Correction) {
    if (phase === 'saving' || err.accepted) return
    phase = 'saving'
    err.acceptFailed = false
    try {
      await acceptError(err.id)
      err.accepted = true
    } catch (e) {
      err.acceptFailed = true
    } finally {
      if (!destroyed) phase = 'feedback'
    }
  }
  const targets = $derived(preselect?.targets ?? [])
  const targetIds = $derived(targets.map(t => t.id))
  load()
  onDestroy(() => {
    destroyed = true
    held = false
    asrController?.abort()
    discardRecording(rec)
    stopAudio(settings)
  })
</script>

<section class:embedded class="conversation-view">
  {#if !embedded && goal && (convo || feedback?.attemptId)}
    <p class="goal">{goal}</p>
  {/if}
  {#if convo}
    <div class="conversation-log" aria-live="polite">
      {#each log as m}
        <article class="conversation-turn" class:learner={m.who === 'me'}>
          <span class="speaker"><JapaneseText text={m.who === 'me' ? 'あなた' : '相手'} /></span>
          {#if m.fallback}<small class="chalk-note">Scripted reply · no suitable live response</small>{/if}
          <p class="japanese-line"><JapaneseText text={m.text} vocabIds={targetIds} /></p>
          {#if m.who === 'partner'}
            <button onclick={() => speak(m.text)} disabled={settings.audioPlaying}>
              <JapaneseText text="もう一度聞く" center />
            </button>
          {/if}
        </article>
      {/each}
      {#if phase === 'saving'}
        <p class="chalk-note" role="status">Finishing conversation…</p>
      {:else if busy}
        <p class="chalk-note"><JapaneseText text="相手が考えています…" /></p>
      {/if}
    </div>
    <div class="conversation-composer">
      {#if endFailed}
        <span class="error" role="alert">Could not confirm the conversation was saved.</span>
        <button disabled={busy} onclick={end}>Retry finish</button>
      {:else}
        <button class="primary talk-button" disabled={busy || starting || transcribing}
                onpointerdown={holdStart} onpointerup={holdStop}
                onpointercancel={holdStop} onlostpointercapture={holdStop}>
          <JapaneseText text={recording ? '録音中… 離して送る' : transcribing ? '音声を送信中…' : '押して話す'} center />
        </button>
        <input aria-label="返事を書く" lang="ja" bind:value={draft} disabled={busy || transcribing}
               onkeydown={(e) => e.key === 'Enter' && send()} placeholder="返事を書く" />
        <button disabled={busy || transcribing || !draft.trim()} onclick={send}><JapaneseText text="送る" center /></button>
        <button class="advance" disabled={busy || recording || starting || transcribing} onclick={end}>
          <JapaneseText text={embedded ? '会話を終えて採点' : '会話を終わる'} center />
        </button>
      {/if}
    </div>
  {:else}
    <div class="conversation-results">
      {#if done}<p><JapaneseText text="おつかれさま。会話を保存しました。" /></p>{/if}
      {#if feedback}
        {#if feedback.attemptId}
          <OutcomeCheck attemptId={feedback.attemptId} bind:phase />
        {/if}
        {#if feedback.grade}
          {#if feedback.grade.errors.length === 0}<p><JapaneseText text="間違いは見つかりませんでした。" /></p>{/if}
          {#each feedback.grade.errors as err}
            <article class="feedback-item">
              {#if err.accepted && !err.revealed}
                <p role="status"><JapaneseText text="復習に追加しました。正しく直して、もう一度言ってみましょう。" /></p>
                <p class="japanese-line"><JapaneseText text={err.learner_form} /></p>
                <button onclick={() => (err.revealed = true)}><JapaneseText text="答えを見る" center /></button>
              {:else}
                <p><JapaneseText text={`${err.learner_form} → ${err.corrected_form}`} /></p>
                {#if err.note}<p><JapaneseText text={err.note} /></p>{/if}
                {#if err.accepted}
                  ✓ <JapaneseText text="復習に追加済み" />
                {:else}
                  {#if err.acceptFailed}<p class="error" role="alert"><JapaneseText text="復習に追加できませんでした。" /></p>{/if}
                  <button disabled={phase === 'saving'} onclick={() => accept(err)}><JapaneseText text="復習に追加" center /></button>
                {/if}
              {/if}
            </article>
          {/each}
        {:else}
          <p><JapaneseText text="採点できませんでした。" /></p>
        {/if}
        {#if feedback.metrics}
          <div class="metric-line">
            <span><JapaneseText text="モーラ/分" /> <b>{feedback.metrics.morae_per_min}</b></span>
            <span><JapaneseText text="節中ポーズ/分" /> <b>{feedback.metrics.mid_clause_pauses_per_min}</b></span>
            <span><JapaneseText text="言い直し" /> <b>{feedback.metrics.self_repairs}</b></span>
          </div>
        {/if}
      {/if}
      {#if embedded && done}<button class="primary" disabled={phase === 'saving'} onclick={onadvance}><JapaneseText text="流暢さへ" center /></button>{/if}
    </div>
    {#if loadFailed}<p class="error"><JapaneseText text="Backendに接続できません。" /> <button onclick={load}><JapaneseText text="再試行" center /></button></p>{/if}
    {#if !embedded && !done}
      <div class="task-list">
        {#each tasks as t}
          <button disabled={busy} onclick={() => begin(t.id)}><JapaneseText text={t.title} center /> · {t.register}</button>
        {/each}
      </div>
    {/if}
  {/if}
</section>
