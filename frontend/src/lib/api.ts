export type ReadingAids = {
  furiganaMode: string, romajiMode: string, ttsSpeed: number, ttsSpeaker: number,
  audioPlaying: boolean, audioNotice: string
}
export type Target = { id: number, expression: string }
export type Word = Target & { reading: string, meaning: string, example?: string, translation?: string }
export type Task = { id: number, title: string, register: string }
export type SessionPlan = {
  conversation: { task: Task, targets: Target[] }
  lesson: { words: Word[], previous?: Target[], goal: string, retell: string } | null
  fluency: { timers: number[] }
  block_minutes: number
}
type LessonSelection = { task_id: number, target_ids: number[] }
export type Outcome = 'independent' | 'with_help' | 'not_yet'
export type OutcomeCounts = { task_id: number, title: string } & Record<Outcome, number>
export type Metrics = { morae_per_min: number, mid_clause_pauses_per_min: number, self_repairs: number }
export type Sample = Metrics & { date: string }
export type DashboardData = {
  fluency: Sample[]
  week_minutes: Record<'srs' | 'input' | 'conversation' | 'fluency', number>
  known_vocab: number, kanji_learned: number, components_taught: number
  milestones: { components: number, n5_n4_kanji: number, n3_kanji: number }
}
export type Segment = { w: string, start: number, end: number }[]
export type Correction = {
  id: number, learner_form: string, corrected_form: string, note?: string | null,
  accepted?: boolean, acceptFailed?: boolean, revealed?: boolean
}
export type KanjiLesson = { kind: 'kanji' | 'component', target: string }
export type GrammarPoint = { id: number, pattern: string, jlpt_level: number, explanation: string, examples: string[] }
type Vocabulary = Pick<Word, 'expression' | 'reading' | 'meaning'>
export type ItemDetail =
  | ({ item_type: 'vocab', pitch_accent: number | null } & Vocabulary)
  | ({ item_type: 'grammar' } & Omit<GrammarPoint, 'id'>)
  | ({ item_type: 'correction', scene: string } & Pick<Correction, 'learner_form' | 'corrected_form' | 'note'>)
  | { item_type: 'component', meanings: string[], strokes: number }
  | { item_type: 'kanji', kanji: string, meanings: string[], components: string[],
      on_readings: string[], kun_readings: string[], unlocked_vocab: Vocabulary[] }
export type Review = { item_type: ItemDetail['item_type'], item_id: string, direction: string }

async function request(method: string, url: string, body?: unknown) {
  const res = await fetch(url, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw new Error(`${method} ${url}: ${res.status}`)
  return res.json()
}

export const getDue = (limit = 20, recall: number[] = []): Promise<Review[]> => {
  const query = new URLSearchParams({ limit: String(limit) })
  for (const id of recall) query.append('recall', String(id))
  return request('GET', `/api/reviews/due?${query}`)
}
export const answerReview = (item: Review & { rating: number, request_id: string }) =>
  request('POST', '/api/reviews/answer', item)
export const startPlacement = () => request('POST', '/api/placement/start', { per_level: 60 })
export const answerPlacement = (sid: number, index: number, known: boolean, choice: number | null = null) =>
  request('POST', `/api/placement/${sid}/answer`, { index, known, choice })
export const getConversationTasks = (): Promise<Task[]> => request('GET', '/api/conversation/tasks')
export const startConversation = (task_id: number, target_items: string[] = [], target_ids: number[] = []) =>
  request('POST', '/api/conversation/start', { task_id, target_items, target_ids })
export const sendTurn = (cid: number, text: string) =>
  request('POST', `/api/conversation/${cid}/turn`, { text })
export const finishConversation = (cid: number) => request('POST', `/api/conversation/${cid}/finish`, null)
export const getOutcomes = (): Promise<OutcomeCounts[]> => request('GET', '/api/outcomes')
export const saveOutcome = (attemptId: number, outcome: Outcome) =>
  request('PUT', `/api/attempts/${attemptId}/outcome`, { outcome })
const ttsUrl = (text: string, speed = 1.0, speaker = 1) =>
  `/api/tts?text=${encodeURIComponent(text)}&speed=${speed}&speaker=${speaker}`
export const getTtsSpeakers = (): Promise<{ id: number, name: string, style: string }[]> =>
  request('GET', '/api/tts/speakers')
type Playback = { audio: HTMLAudioElement | null, cancelled: boolean }
const activeAudio = new WeakMap<ReadingAids, Playback>()

export function stopAudio(settings: ReadingAids) {
  const playback = activeAudio.get(settings)
  if (!playback) return
  playback.cancelled = true
  playback.audio?.pause()
  globalThis.speechSynthesis?.cancel()
  activeAudio.delete(settings)
  settings.audioPlaying = false
}

export function playAudio(settings: ReadingAids, text: string, speedMultiplier = 1) {
  if (settings.audioPlaying || !text.trim()) return false
  const playback: Playback = { audio: null, cancelled: false }
  activeAudio.set(settings, playback)
  settings.audioPlaying = true
  settings.audioNotice = ''
  const parts = text.split(/(?<=[。！？!?])/).filter((part) => part.trim())
  const speed = Math.min(1.5, Math.max(0.5, settings.ttsSpeed * speedMultiplier))
  let index = 0
  const finish = () => {
    if (activeAudio.get(settings) !== playback) return
    activeAudio.delete(settings)
    settings.audioPlaying = false
  }
  const next = () => {
    if (playback.cancelled || index >= parts.length) { finish(); return }
    const part = parts[index++]
    const audio = new Audio(ttsUrl(part, speed, settings.ttsSpeaker))
    playback.audio = audio
    let failed = false
    const fallback = () => {
      if (failed || playback.cancelled) return
      failed = true
      if (!globalThis.speechSynthesis || !globalThis.SpeechSynthesisUtterance) {
        settings.audioNotice = '音声を再生できませんでした。'
        finish(); return
      }
      settings.audioNotice = '音声サーバーを使えないため、端末の音声を使っています。'
      const utterance = new SpeechSynthesisUtterance(part)
      utterance.lang = 'ja-JP'
      utterance.rate = speed
      utterance.onend = next
      utterance.onerror = finish
      speechSynthesis.speak(utterance)
    }
    audio.onended = next
    audio.onerror = fallback
    audio.play().catch(fallback)
  }
  next()
  return true
}
export async function transcribe(blob: Blob, signal: AbortSignal): Promise<{ words: Segment, text: string, low_confidence: boolean }> {
  const form = new FormData()
  form.append('audio', blob, 'turn.webm')
  const res = await fetch('/api/asr', { method: 'POST', body: form, signal })
  if (!res.ok) throw new Error(`asr: ${res.status}`)
  return res.json()
}
export const postMetrics = (attemptId: number, segments: Segment[]): Promise<Metrics> =>
  request('POST', `/api/attempts/${attemptId}/metrics`, { segments })
export const gradeAttempt = (attemptId: number): Promise<{ errors: Correction[] }> =>
  request('POST', `/api/attempts/${attemptId}/grade`, null)
export const acceptError = (error_id: number) => request('POST', '/api/errors/accept', { error_id })
export const getItemDetail = (item_type: ItemDetail['item_type'], item_id: string): Promise<ItemDetail> =>
  request('GET', `/api/items/${item_type}/${encodeURIComponent(item_id)}`)
export const getFurigana = (text: string, furigana_mode = 'unknown', romaji_mode = 'unknown', vocab_ids: (string | number)[] = []) =>
  request('POST', '/api/furigana', { text, furigana_mode, romaji_mode, vocab_ids })
export const getGrammar = (): Promise<GrammarPoint[]> => request('GET', '/api/grammar')
export const addGrammar = (body: Omit<GrammarPoint, 'id'>) => request('POST', '/api/grammar', body)
export const postGrammarChecklist = (known_ids: number[]) =>
  request('POST', '/api/grammar/checklist', { known_ids })
export const getSetting = (key: string) => request('GET', `/api/settings/${key}`)
export const putSetting = (key: string, value: unknown) => request('PUT', `/api/settings/${key}`, { value })
export const getKanjiLessons = (n = 7): Promise<KanjiLesson[]> => request('GET', `/api/lessons/kanji/next?n=${n}`)
export const completeLessons = (lessons: KanjiLesson[]) =>
  request('POST', '/api/lessons/complete', { lessons })
export const getPacePreview = (pace: number) => request('GET', `/api/lessons/kanji/pace_preview?pace=${pace}`)
export const getSessionPlan = (minutes = 40, taskId: number | null = null): Promise<SessionPlan> => {
  const query = new URLSearchParams({ minutes: String(minutes) })
  if (taskId) query.set('task_id', String(taskId))
  return request('GET', `/api/session/plan?${query}`)
}
export const completeVocab = (selection: LessonSelection) =>
  request('POST', '/api/lessons/vocab/complete', selection)
export const getDeckLesson = (level: number): Promise<{ words: Word[], remaining: number }> =>
  request('GET', `/api/lessons/deck?level=${level}`)
export const completeDeck = (level: number, ids: number[]) =>
  request('POST', '/api/lessons/deck/complete', { level, target_ids: ids })
export const generateInput = (selection: LessonSelection | null = null) =>
  request('POST', '/api/session/input', selection)
export const logSession = (mins: Record<string, number>) => request('POST', '/api/session/log', mins)
export const startRetell = () => request('POST', '/api/session/retell', null)
export const getDashboard = (): Promise<DashboardData> => request('GET', '/api/dashboard')
