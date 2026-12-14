<script lang="ts">
  import type { DashboardData, Metrics, ReadingAids, Segment, SessionPlan, Task } from './api'
  import { getContext, onDestroy } from 'svelte'
  import { record, discardRecording, releaseMicrophone } from './recording'
  import Reviews from './Reviews.svelte'
  import VocabLesson from './VocabLesson.svelte'
  import KanjiLessons from './KanjiLessons.svelte'
  import Conversation from './Conversation.svelte'
  import JapaneseText from './JapaneseText.svelte'
  import { getSessionPlan, getConversationTasks, completeVocab, generateInput, logSession, playAudio, stopAudio,
           transcribe, postMetrics, startRetell, getDashboard } from './api'
  const settings = getContext<ReadingAids>('readingAids')
  let minutes = $state(40)
  let plan = $state<SessionPlan | null>(null)
  let block = $state(0), loadFailed = $state(false)
  let dashboard = $state<DashboardData | null>(null), studyMode = $state('reviews')
  let tasks = $state<Task[]>([])
  let taskId = $state<number | null>(null)
  let wordIndex = $state(0), saved = $state(false), saving = $state(false), saveFailed = $state(false)
  let loadingPlan = $state(false), loadingPassage = $state(false)
  let conversationPhase = $state('chat')
  const hasLesson = $derived.by(() => Boolean(plan?.lesson?.words.length))
  const selection = $derived.by(() => plan?.lesson?.words.length ? {
    task_id: plan.conversation.task.id,
    target_ids: plan.lesson.words.map((t) => t.id),
  } : null)
  const targets = $derived.by(() => hasLesson && !saved ? plan?.lesson?.previous ?? [] : plan?.conversation.targets ?? [])
  const practice = $derived.by(() => plan?.lesson && targets.length ? {
    task_id: plan.conversation.task.id,
    target_ids: targets.map((t) => t.id),
  } : null)
  let tasksFailed = $state(false)
  async function loadTasks() {
    tasksFailed = false
    try { tasks = await getConversationTasks() }
    catch (e) { tasksFailed = true }
  }
  loadTasks()
  let blockStart: number | null = null
  const mins = { srs_min: 0, input_min: 0, conversation_min: 0, fluency_min: 0 }
  const KEYS = ['srs_min', 'input_min', 'conversation_min', 'fluency_min'] as const
  let remaining = $state(0), ticker: ReturnType<typeof setInterval> | undefined
  let passage = $state<{
    text: string | null, source?: string, passes: boolean | null, reason?: string, ratio: number | null
  } | null>(null)
  let passageFailed = $state(false)
  let timers = $state([120, 90, 60]), round = $state(0), tRemain = $state(0), tTicker: ReturnType<typeof setInterval> | undefined
  let recording = $state(false), transcribing = $state(false), starting = $state(false)
  let rec: MediaRecorder | null = null, retellId: number | null = null
  const measuredRounds = new Map<number, Segment>()
  let asrController: AbortController | null = null
  let recordingRun = 0, destroyed = false
  let fluencyResult = $state<Metrics | null>(null), fluencyFailed = $state(false)
  let missedRound = $state<number | null>(null)
  let logging = $state(false), logged = $state(false), logFailed = $state(false)

  async function start() {
    if (loadingPlan) return
    loadingPlan = true
    try {
      const [nextPlan, nextDashboard] = await Promise.all([
        getSessionPlan(minutes, taskId),
        getDashboard().catch(() => null),
      ])
      plan = nextPlan
      studyMode = hasLesson ? 'words' : 'reviews'
      dashboard = nextDashboard
      timers = nextPlan.fluency.timers
      loadFailed = false
      enter(0)
    } catch (e) { loadFailed = true }
    finally { loadingPlan = false }
  }
  async function saveWords() {
    if (!selection || saving || saved) return
    saving = true; saveFailed = false
    stopAudio(settings)
    try {
      await completeVocab(selection)
      saved = true
      passage = null; passageFailed = false
    } catch (e) { saveFailed = true }
    finally { saving = false }
  }
  function finishBlock() {
    if (blockStart !== null) mins[KEYS[block]] += (Date.now() - blockStart) / 60000
    blockStart = null
    clearInterval(ticker)
  }
  function enter(b: number) {
    if (!plan || logging || logged || saving || conversationPhase === 'saving') return
    if (b !== block) {
      conversationPhase = 'chat'
      cancelRecording()
      stopAudio(settings)
    }
    finishBlock()
    block = b
    remaining = Math.round(plan.block_minutes * 60)
    resumeBlock()
  }
  function resumeBlock() {
    blockStart = Date.now()
    ticker = setInterval(() => { if (remaining > 0) remaining -= 1 }, 1000)
  }
  async function loadPassage() {
    if (loadingPassage) return
    loadingPassage = true; passage = null; passageFailed = false
    const focus = practice
    try {
      const result = await generateInput(focus)
      if (focus === practice) passage = result
    } catch (e) { if (focus === practice) passageFailed = true }
    finally { loadingPassage = false }
  }
  function play(speedMultiplier = 1) {
    if (!passage?.text) return
    playAudio(settings, passage.text, speedMultiplier)
  }
  function startTimer() {
    tRemain = timers[round]
    clearInterval(tTicker)
    tTicker = setInterval(() => {
      if (tRemain > 0) tRemain -= 1
      else { clearInterval(tTicker); stopRec() }
    }, 1000)
  }
  async function recStart(index: number) {
    if (logging || logged || recording || transcribing || starting) return
    round = index
    missedRound = null
    fluencyResult = null
    fluencyFailed = false
    starting = true
    const run = ++recordingRun
    if (!retellId) {
      try {
        const attemptId = (await startRetell()).attempt_id
        if (destroyed || run !== recordingRun) return
        retellId = attemptId
      } catch (e) {
        if (!destroyed && run === recordingRun) { starting = false; fluencyFailed = true }
        return
      }
    }
    let stream
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }) }
    catch (e) {
      if (!destroyed && run === recordingRun) { starting = false; fluencyFailed = true }
      return
    }
    if (destroyed || run !== recordingRun || block !== 3) {
      releaseMicrophone(stream)
      return
    }
    try {
      rec = record(stream, audio => finishRound(audio, run))
      recording = true
      startTimer()
    } catch {
      fluencyFailed = true
    } finally {
      starting = false
    }
  }
  async function finishRound(audio: Blob, run: number) {
    if (destroyed || run !== recordingRun) return
    rec = null
    recording = false
    clearInterval(tTicker)
    transcribing = true
    const controller = new AbortController()
    asrController = controller
    try {
      const result = await transcribe(audio, controller.signal)
      if (run !== recordingRun) return
      if (result.words?.length) measuredRounds.set(round, result.words)
      else missedRound = round
    } catch {
      if (run !== recordingRun) return
      missedRound = round
    } finally {
      if (asrController === controller) asrController = null
    }
    if (destroyed || run !== recordingRun) return
    if (round + 1 < timers.length) round += 1
    else if (measuredRounds.size && retellId !== null) {
      try {
        const result = await postMetrics(retellId, [...measuredRounds.values()])
        if (run === recordingRun) fluencyResult = result
      } catch { if (run === recordingRun) fluencyFailed = true }
    }
    if (run === recordingRun) transcribing = false
  }
  function stopRec() {
    if (rec && recording) { transcribing = true; recording = false; rec.stop() }
    clearInterval(tTicker)
  }
  function cancelRecording() {
    recordingRun += 1
    asrController?.abort()
    asrController = null
    discardRecording(rec)
    rec = null
    recording = false
    transcribing = false
    starting = false
    clearInterval(tTicker)
  }
  async function finish() {
    if (logging || logged || block !== 3) return
    logging = true
    logFailed = false
    cancelRecording()
    finishBlock()
    const rounded = Object.fromEntries(KEYS.map((k) => [k, Math.round(mins[k] * 10) / 10]))
    try {
      await logSession(rounded)
      logged = true
    } catch {
      logFailed = true
      if (!destroyed) resumeBlock()
    } finally { logging = false }
  }
  const fmt = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
  const strandNames = ['復習', '入力', '会話', '流暢さ']
  const sectionTitles = $derived([
    'きょうの ことば・復習',
    'いまの学習・入力「聞く」',
    `会話・「${plan?.conversation?.task?.title ?? ''}」`,
    '流暢さ・4 / 3 / 2',
  ])
  const latest = $derived(dashboard?.fluency?.at(-1) ?? null)
  onDestroy(() => {
    destroyed = true
    cancelRecording()
    clearInterval(ticker)
    stopAudio(settings)
  })
</script>

{#if !plan}
  <section class="session-setup">
    <p class="section-label"><JapaneseText text="本日の練習" center /></p>
    <h1><JapaneseText text="板書をはじめる" center /></h1>
    <p><JapaneseText text="復習、入力、会話、流暢さをひとつの流れで。" center /></p>
    <label><JapaneseText text="練習時間" />
      <select bind:value={minutes}>
        <option value={20} lang="ja">20分</option><option value={40} lang="ja">40分</option>
      </select>
    </label>
    {#if tasks.length}
      <label class="scenario">Practice scenario
        <select bind:value={taskId}>
          <option value={null}>Automatic · weekly mix</option>
          {#each tasks as task}<option value={task.id} lang="ja">{task.title}</option>{/each}
        </select>
      </label>
    {:else if tasksFailed}
      <p role="alert" class="error">Could not load scenarios. Automatic practice is still available.
        <button onclick={loadTasks}>Retry scenarios</button>
      </p>
    {/if}
    <button class="primary" disabled={loadingPlan} onclick={start}><JapaneseText text="練習を始める" center /></button>
    {#if loadFailed}<p class="error"><JapaneseText text="Backendに接続できません。もう一度試してください。" /></p>{/if}
  </section>
{:else if logged}
  <section class="session-setup">
    <p class="section-label"><JapaneseText text="本日の練習" center /></p>
    <h1><JapaneseText text="おつかれさま。" center /></h1>
    <p>Session logged.</p>
  </section>
{:else}
  <section class="lesson-session">
    <span class="session-clock">{fmt(remaining)} <JapaneseText text="残り" /></span>
    <div class="session-columns">
      <aside class="lesson-goals">
        <h2><JapaneseText text="本日のめあて" /></h2>
        <ol>
          {#each strandNames as name, i}
            <li class:current={block === i} class:complete={block > i}>
              <button disabled={logging || saving || conversationPhase === 'saving'} onclick={() => enter(i)} aria-current={block === i ? 'step' : undefined}>
                <span>{i + 1}</span><JapaneseText text={name} center />{#if block > i}<b aria-label="complete">✓</b>{/if}
              </button>
            </li>
          {/each}
        </ol>
        <h2><JapaneseText text="ことば" /></h2>
        {#if targets.length && block !== 3 && conversationPhase === 'chat' && !(block === 0 && studyMode === 'reviews')}
          <ul class="target-words">
            {#each targets.slice(0, 3) as target}
              <li><JapaneseText text={target.expression} vocabIds={[target.id]} /></li>
            {/each}
          </ul>
        {:else if hasLesson && !saved}
          <p class="muted">Finish the word lesson to use these words in practice.</p>
        {:else if !targets.length}
          <p class="muted"><JapaneseText text="今日の対象語なし" /></p>
        {/if}
      </aside>

      <section class="session-content">
        <h2><JapaneseText text={sectionTitles[block]} /></h2>
        {#if block === 3 && logFailed}<p class="error" role="alert"><JapaneseText text="記録できませんでした。" /> <button onclick={finish}><JapaneseText text="再試行" center /></button></p>{/if}

        {#if plan.lesson && block !== 3}
          <p class="goal">{plan.lesson.goal}</p>
        {/if}
        {#if block === 0}
          <div class="study-modes" role="group" aria-label="Study activities">
            {#if hasLesson}<button aria-pressed={studyMode === 'words'} onclick={() => studyMode = 'words'}>Words</button>{/if}
            <button disabled={saving} aria-pressed={studyMode === 'reviews'} onclick={() => studyMode = 'reviews'}>Reviews</button>
            <button disabled={saving} aria-pressed={studyMode === 'kanji'} onclick={() => studyMode = 'kanji'}>Kanji</button>
          </div>
          {#if studyMode === 'words' && plan.lesson}
            <VocabLesson words={plan.lesson.words} bind:index={wordIndex} {saved} busy={saving}
                         failed={saveFailed} onsave={saveWords} onreview={() => studyMode = 'reviews'} />
          {:else if studyMode === 'reviews'}
            <Reviews embedded recall={practice?.target_ids ?? []} />
          {:else}
            <div class="kanji-stage"><KanjiLessons /></div>
          {/if}
        {:else if block === 1}
          <div class="input-stage">
            {#if !passage}
              <div class="empty-prompt">
                <p><JapaneseText text="今日の文章を用意します。" center /></p>
                <button class="primary" disabled={loadingPassage} onclick={loadPassage}><JapaneseText text="文章を作る" center /></button>
                {#if passageFailed}<p class="error"><JapaneseText text="LLMを使えません。再試行するか、次へ進んでください。" /></p>{/if}
              </div>
            {:else if passage.text}
              {#if passage.source === 'examples'}
                <p class="chalk-note">Lesson examples · {passage.reason}</p>
              {:else if passage.passes === false && passage.ratio !== null}
                <p class="correction"><JapaneseText text={`既知語率 ${Math.round(passage.ratio * 100)}% — いつもより難しい文章です。`} /></p>
              {/if}
              <div class="inline-actions">
                <button onclick={() => play()} disabled={settings.audioPlaying}>
                  ▶ <JapaneseText text="聞く" center />
                </button>
                <button onclick={() => play(0.75)} disabled={settings.audioPlaying}>
                  <JapaneseText text="ゆっくり聞く" center />
                </button>
              </div>
              <details class="input-transcript">
                <summary><JapaneseText text="文章を読む" center /></summary>
                <article class="reading-line">
                  <span class="speaker partner"><JapaneseText text="手本" /></span>
                  <p class="japanese-line"><JapaneseText text={passage.text} vocabIds={practice?.target_ids} /></p>
                </article>
              </details>
              <p class="chalk-note"><JapaneseText text="今週はゆっくりした音声に二回重ねて読みます。" /></p>
            {:else}
              <p>{passage.reason}</p>
            {/if}
          </div>
        {:else if block === 2}
          <Conversation embedded bind:phase={conversationPhase} preselect={{ task_id: plan.conversation.task.id,
                                              targets }}
                        onadvance={() => enter(3)} />
        {:else}
          <div class="fluency-stage">
            <p class="round-label">ROUND {round + 1} / 3</p>
            <div class="retell-timer">
              {#if recording}{fmt(tRemain)}{:else}<JapaneseText text={`${timers[round]}秒`} center />{/if}
            </div>
            {#if plan.lesson && targets.length}
              <p>{plan.lesson.retell}</p>
            {:else}
              <p><JapaneseText text="今日の文章か会話を、同じ内容でもう一度話します。" center /></p>
            {/if}
            {#if recording}
              <button onclick={stopRec}><JapaneseText text="ここで止める" center /></button>
            {:else if transcribing || starting}
              <button disabled><JapaneseText text="音声を送信中…" center /></button>
            {:else if fluencyResult}
              <div class="metric-line">
                <span><JapaneseText text="モーラ/分" /> <b>{fluencyResult.morae_per_min}</b></span>
                <span><JapaneseText text="節中ポーズ/分" /> <b>{fluencyResult.mid_clause_pauses_per_min}</b></span>
                <span><JapaneseText text="言い直し" /> <b>{fluencyResult.self_repairs}</b></span>
              </div>
            {:else}
              <button class="primary" onclick={() => recStart(round)} disabled={logging}><JapaneseText text={`ラウンド ${round + 1} を始める`} center /></button>
              {#if fluencyFailed}<p class="error"><JapaneseText text="録音または送信に失敗しました。もう一度試せます。" /></p>{/if}
            {/if}
            {#if missedRound !== null && !transcribing}
              {@const missed = missedRound}
              <p class="error" role="status">Round {missed + 1}: no transcript. Only measured speech counts.</p>
              {#if missed < round || fluencyResult}
                <button disabled={logging} onclick={() => recStart(missed)}>Retry round {missed + 1}</button>
              {/if}
            {/if}
          </div>
        {/if}
      </section>

      <aside class="lesson-summary">
        <h2><JapaneseText text="まとめ" /></h2>
        <dl>
          <div><dt><JapaneseText text="モーラ／分" /></dt><dd>{latest?.morae_per_min ?? '—'}</dd></div>
          <div><dt><JapaneseText text="節中ポーズ" /></dt><dd>{latest ? `${latest.mid_clause_pauses_per_min}／分` : '—'}</dd></div>
          <div><dt><JapaneseText text="言い直し" /></dt><dd>{latest?.self_repairs ?? '—'}</dd></div>
          <div><dt><JapaneseText text="既知語" /></dt><dd>{dashboard?.known_vocab?.toLocaleString() ?? '—'}</dd></div>
          <div><dt><JapaneseText text="漢字" /></dt><dd>{dashboard?.kanji_learned?.toLocaleString() ?? '—'}</dd></div>
        </dl>
        <h2><JapaneseText text="直し" /></h2>
        <p class="correction"><JapaneseText text="会話のあとに表示します" /></p>
      </aside>
    </div>

    {#if block !== 2}
      <footer class="session-footer">
        {#if block === 0}
          <button class="primary" disabled={saving} onclick={() => enter(1)}><JapaneseText text="入力へ" center /></button>
        {:else if block === 1}
          <button class="primary" onclick={() => enter(2)}><JapaneseText text="会話へ" center /></button>
        {:else}
          <button class="primary" disabled={logging} onclick={finish}><JapaneseText text="練習を終える" center /></button>
        {/if}
        <span><JapaneseText text="板書は消しません" /></span>
      </footer>
    {/if}
  </section>
{/if}

<style>
  .session-setup .scenario { flex-wrap: wrap; justify-content: center; margin-top: 1rem; }
  .scenario select { max-width: 100%; }
  .goal { margin: 0 0 12px; line-height: 1.5; }
  .study-modes { display: flex; gap: 8px; flex-wrap: wrap; }
  .study-modes button { font-size: 0.88rem; min-height: 38px; padding: 5px 12px; }
  .study-modes [aria-pressed='true'] { color: var(--yellow); border-color: currentColor; }
</style>
