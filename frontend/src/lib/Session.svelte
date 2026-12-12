<script>
  import { getContext, onDestroy } from 'svelte'
  import Reviews from './Reviews.svelte'
  import KanjiLessons from './KanjiLessons.svelte'
  import Conversation from './Conversation.svelte'
  import JapaneseText from './JapaneseText.svelte'
  import { getSessionPlan, generateInput, logSession, playAudio, stopAudio,
           transcribe, postMetrics, startRetell, getDashboard } from './api.js'
  const settings = getContext('readingAids')
  let minutes = $state(40)
  let plan = $state(null), block = $state(0), loadFailed = $state(false)
  let dashboard = $state(null), studyMode = $state('reviews')
  let conversationPhase = $state('chat')
  let blockStart = null, mins = { srs_min: 0, input_min: 0, conversation_min: 0, fluency_min: 0 }
  const KEYS = ['srs_min', 'input_min', 'conversation_min', 'fluency_min']
  let remaining = $state(0), ticker = null
  // input block
  let passage = $state(null), passageFailed = $state(false)
  // fluency block
  let timers = $state([120, 90, 60]), round = $state(0), tRemain = $state(0), tTicker = null
  let recording = $state(false), transcribing = $state(false), starting = $state(false), rec = null, segments = [], retellId = null
  let mediaStream = null, asrController = null, recordingRun = 0, destroyed = false
  let fluencyResult = $state(null), fluencyFailed = $state(false)
  let logged = $state(false), logFailed = $state(false)

  async function start() {
    try {
      const [nextPlan, nextDashboard] = await Promise.all([
        getSessionPlan(minutes),
        getDashboard().catch(() => null),
      ])
      plan = nextPlan
      dashboard = nextDashboard
      timers = plan.fluency.timers
      loadFailed = false
      enter(0)
    } catch (e) { loadFailed = true }
  }
  function enter(b) {
    if (!plan || conversationPhase === 'saving') return
    if (b !== block) {
      conversationPhase = 'chat'
      cancelRecording()
      stopAudio(settings)
    }
    if (blockStart !== null) mins[KEYS[block]] += (Date.now() - blockStart) / 60000
    block = b
    blockStart = Date.now()
    clearInterval(ticker)
    remaining = Math.round(plan.block_minutes * 60)
    ticker = setInterval(() => { if (remaining > 0) remaining -= 1 }, 1000)
  }
  async function loadPassage() {
    passage = null; passageFailed = false
    try {
      passage = await generateInput()
    } catch (e) { passageFailed = true }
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
  async function recStart() {
    if (recording || transcribing || starting) return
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
      stream.getTracks().forEach((track) => track.stop())
      return
    }
    mediaStream = stream
    let recorder
    try {
      const options = MediaRecorder.isTypeSupported?.('audio/webm') ? { mimeType: 'audio/webm' } : undefined
      recorder = new MediaRecorder(stream, options)
    } catch (error) {
      stream.getTracks().forEach((track) => track.stop())
      mediaStream = null
      starting = false
      fluencyFailed = true
      return
    }
    rec = recorder
    const chunks = []
    recorder.ondataavailable = (e) => chunks.push(e.data)
    recorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop())
      if (mediaStream === stream) mediaStream = null
      if (rec === recorder) rec = null
      if (destroyed || run !== recordingRun) return
      transcribing = true
      const controller = new AbortController()
      asrController = controller
      try {
        const r = await transcribe(new Blob(chunks, { type: 'audio/webm' }), controller.signal)
        if (destroyed || run !== recordingRun) return
        if (r.words?.length) segments.push(r.words)
      } catch (e) { /* keep going; metrics just lose this round */ }
      if (destroyed || run !== recordingRun) return
      if (round + 1 < timers.length) { round += 1 }
      else if (segments.length) {
        try { fluencyResult = await postMetrics(retellId, segments) }
        catch (e) { fluencyFailed = true }
      }
      if (!destroyed && run === recordingRun) transcribing = false
    }
    try {
      recorder.start(); recording = true; starting = false
    } catch (error) {
      recorder.onstop = null
      stream.getTracks().forEach((track) => track.stop())
      mediaStream = null
      rec = null
      starting = false
      fluencyFailed = true
      return
    }
    startTimer()
  }
  function stopRec() {
    if (rec && recording) { transcribing = true; recording = false; rec.stop() }
    clearInterval(tTicker)
  }
  function cancelRecording() {
    recordingRun += 1
    asrController?.abort()
    asrController = null
    if (rec && rec.state !== 'inactive') {
      rec.onstop = null
      rec.stop()
    }
    mediaStream?.getTracks().forEach((track) => track.stop())
    mediaStream = null
    rec = null
    recording = false
    transcribing = false
    starting = false
    clearInterval(tTicker)
  }
  async function finish() {
    enter(block)  // flush the last block's minutes
    clearInterval(ticker)
    const rounded = Object.fromEntries(KEYS.map((k) => [k, Math.round(mins[k] * 10) / 10]))
    try { await logSession(rounded); logged = true; logFailed = false }
    catch (e) { logFailed = true }
  }
  const fmt = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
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
    <button class="primary" onclick={start}><JapaneseText text="練習を始める" center /></button>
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
              <button disabled={conversationPhase === 'saving'} onclick={() => enter(i)} aria-current={block === i ? 'step' : undefined}>
                <span>{i + 1}</span><JapaneseText text={name} center />{#if block > i}<b aria-label="complete">✓</b>{/if}
              </button>
            </li>
          {/each}
        </ol>
        <h2><JapaneseText text="ことば" /></h2>
        {#if plan.conversation.targets.length && conversationPhase === 'chat'}
          <ul class="target-words">
            {#each plan.conversation.targets.slice(0, 3) as target}
              <li><JapaneseText text={target.expression} /></li>
            {/each}
          </ul>
        {:else}
          <p class="muted"><JapaneseText text="今日の対象語なし" /></p>
        {/if}
      </aside>

      <section class="session-content">
        <h2><JapaneseText text={sectionTitles[block]} /></h2>
        {#if logFailed}<p class="error"><JapaneseText text="記録できませんでした。" /> <button onclick={finish}><JapaneseText text="再試行" center /></button></p>{/if}

        {#if block === 0}
          {#if studyMode === 'reviews'}
            <Reviews embedded />
          {:else}
            <div class="kanji-stage"><KanjiLessons /></div>
          {/if}
        {:else if block === 1}
          <div class="input-stage">
            {#if !passage}
              <div class="empty-prompt">
                <p><JapaneseText text="今日の文章を用意します。" center /></p>
                <button class="primary" onclick={loadPassage}><JapaneseText text="文章を作る" center /></button>
                {#if passageFailed}<p class="error"><JapaneseText text="LLMを使えません。再試行するか、次へ進んでください。" /></p>{/if}
              </div>
            {:else if passage.text}
              {#if passage.passes === false}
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
                  <p class="japanese-line"><JapaneseText text={passage.text} /></p>
                </article>
              </details>
              <p class="chalk-note"><JapaneseText text="今週はゆっくりした音声に二回重ねて読みます。" /></p>
            {:else}
              <p>{passage.reason}</p>
            {/if}
          </div>
        {:else if block === 2}
          <Conversation embedded bind:phase={conversationPhase} preselect={{ task_id: plan.conversation.task.id,
                                              targets: plan.conversation.targets }}
                        onadvance={() => enter(3)} />
        {:else}
          <div class="fluency-stage">
            <p class="round-label">ROUND {round + 1} / 3</p>
            <div class="retell-timer">
              {#if recording}{fmt(tRemain)}{:else}<JapaneseText text={`${timers[round]}秒`} center />{/if}
            </div>
            <p><JapaneseText text="今日の文章か会話を、同じ内容でもう一度話します。" center /></p>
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
              <button class="primary" onclick={recStart} disabled={transcribing || starting}><JapaneseText text={`ラウンド ${round + 1} を始める`} center /></button>
              {#if fluencyFailed}<p class="error"><JapaneseText text="録音または送信に失敗しました。もう一度試せます。" /></p>{/if}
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
          <button class="primary" onclick={() => studyMode = studyMode === 'reviews' ? 'kanji' : 'reviews'}>
            <JapaneseText text={studyMode === 'reviews' ? '漢字へ' : '復習へ'} center />
          </button>
          <button onclick={() => enter(1)}><JapaneseText text="入力へ" center /></button>
        {:else if block === 1}
          <button class="primary" onclick={() => enter(2)}><JapaneseText text="会話へ" center /></button>
        {:else}
          <button class="primary" onclick={finish}><JapaneseText text="練習を終える" center /></button>
        {/if}
        <span><JapaneseText text="板書は消しません" /></span>
      </footer>
    {/if}
  </section>
{/if}
