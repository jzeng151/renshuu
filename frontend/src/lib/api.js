async function j(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw new Error(`${method} ${url}: ${res.status}`)
  return res.json()
}

/** @param {number} [limit] @param {number[]} [recall] */
export const getDue = (limit = 20, recall = []) => {
  const query = new URLSearchParams({ limit: String(limit) })
  for (const id of recall) query.append('recall', String(id))
  return j('GET', `/api/reviews/due?${query}`)
}
export const answerReview = (item) => j('POST', '/api/reviews/answer', item)
export const startPlacement = () => j('POST', '/api/placement/start', { per_level: 60 })
export const answerPlacement = (sid, index, known, choice = null) =>
  j('POST', `/api/placement/${sid}/answer`, { index, known, choice })
export const getConversationTasks = () => j('GET', '/api/conversation/tasks')
export const startConversation = (task_id, target_items = [], target_ids = []) =>
  j('POST', '/api/conversation/start', { task_id, target_items, target_ids })
export const sendTurn = (cid, text) => j('POST', `/api/conversation/${cid}/turn`, { text })
export const finishConversation = (cid) => j('POST', `/api/conversation/${cid}/finish`, null)
export const getOutcomes = () => j('GET', '/api/outcomes')
/** @param {number} attemptId @param {'independent'|'with_help'|'not_yet'} outcome */
export const saveOutcome = (attemptId, outcome) =>
  j('PUT', `/api/attempts/${attemptId}/outcome`, { outcome })
export const ttsUrl = (text, speed = 1.0, speaker = 1) =>
  `/api/tts?text=${encodeURIComponent(text)}&speed=${speed}&speaker=${speaker}`
export const getTtsSpeakers = () => j('GET', '/api/tts/speakers')
const activeAudio = new WeakMap()

export function stopAudio(settings) {
  const playback = activeAudio.get(settings)
  if (!playback) return
  playback.cancelled = true
  playback.audio?.pause()
  globalThis.speechSynthesis?.cancel()
  activeAudio.delete(settings)
  settings.audioPlaying = false
}

export function playAudio(settings, text, speedMultiplier = 1) {
  if (settings.audioPlaying || !text.trim()) return false
  const playback = { audio: null, cancelled: false }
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
export async function transcribe(blob, signal) {
  const form = new FormData()
  form.append('audio', blob, 'turn.webm')
  const res = await fetch('/api/asr', { method: 'POST', body: form, signal })
  if (!res.ok) throw new Error(`asr: ${res.status}`)
  return res.json()
}
export const postMetrics = (attemptId, segments) =>
  j('POST', `/api/attempts/${attemptId}/metrics`, { segments })
export const gradeAttempt = (attemptId) =>
  j('POST', `/api/attempts/${attemptId}/grade`, null)
export const acceptError = (error_id) => j('POST', '/api/errors/accept', { error_id })
export const getItemDetail = (item_type, item_id) =>
  j('GET', `/api/items/${item_type}/${encodeURIComponent(item_id)}`)
/** @param {string} text @param {string} [furigana_mode] @param {string} [romaji_mode] @param {(number|string)[]} [vocab_ids] */
export const getFurigana = (text, furigana_mode = 'unknown', romaji_mode = 'unknown', vocab_ids = []) =>
  j('POST', '/api/furigana', { text, furigana_mode, romaji_mode, vocab_ids })
export const getGrammar = () => j('GET', '/api/grammar')
export const addGrammar = (body) => j('POST', '/api/grammar', body)
export const postGrammarChecklist = (known_ids) =>
  j('POST', '/api/grammar/checklist', { known_ids })
export const getSetting = (key) => j('GET', `/api/settings/${key}`)
export const putSetting = (key, value) => j('PUT', `/api/settings/${key}`, { value })
export const getKanjiLessons = (n = 7) => j('GET', `/api/lessons/kanji/next?n=${n}`)
export const completeLessons = (lessons) => j('POST', '/api/lessons/complete', { lessons })
export const getPacePreview = (pace) => j('GET', `/api/lessons/kanji/pace_preview?pace=${pace}`)
/** @param {number} [minutes] @param {number|null} [taskId] */
export const getSessionPlan = (minutes = 40, taskId = null) => {
  const query = new URLSearchParams({ minutes: String(minutes) })
  if (taskId) query.set('task_id', String(taskId))
  return j('GET', `/api/session/plan?${query}`)
}
/** @typedef {{task_id: number, target_ids: number[]}} LessonSelection */
/** @param {LessonSelection} selection */
export const completeVocab = (selection) => j('POST', '/api/lessons/vocab/complete', selection)
/** @param {number} level */
export const getDeckLesson = (level) => j('GET', `/api/lessons/deck?level=${level}`)
/** @param {number} level @param {number[]} ids */
export const completeDeck = (level, ids) => j('POST', '/api/lessons/deck/complete', { level, target_ids: ids })
/** @param {LessonSelection|null} [selection] */
export const generateInput = (selection = null) => j('POST', '/api/session/input', selection)
export const logSession = (mins) => j('POST', '/api/session/log', mins)
export const startRetell = () => j('POST', '/api/session/retell', null)
export const getDashboard = () => j('GET', '/api/dashboard')
