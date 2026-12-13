<script lang="ts">
  import type { ReadingAids } from './lib/api'
  import { setContext } from 'svelte'
  import Reviews from './lib/Reviews.svelte'
  import Placement from './lib/Placement.svelte'
  import Conversation from './lib/Conversation.svelte'
  import Grammar from './lib/Grammar.svelte'
  import KanaCheck from './lib/KanaCheck.svelte'
  import KanjiLessons from './lib/KanjiLessons.svelte'
  import Session from './lib/Session.svelte'
  import Dashboard from './lib/Dashboard.svelte'
  import About from './lib/About.svelte'
  import JapaneseText from './lib/JapaneseText.svelte'
  import { getSetting, getTtsSpeakers, putSetting, stopAudio } from './lib/api'
  const TABS = [
    ['dashboard', 'Dashboard', Dashboard],
    ['session', 'Session', Session],
    ['reviews', 'Reviews', Reviews],
    ['kanji', 'Kanji', KanjiLessons],
    ['placement', 'Placement', Placement],
    ['conversation', 'Conversation', Conversation],
    ['grammar', 'Grammar', Grammar],
    ['kana', 'Kana', KanaCheck],
    ['about', 'About', About],
  ] as const
  type View = typeof TABS[number][0]
  let view = $state<View>('dashboard')
  let settingsOpen = $state(false)
  let settingError = $state('')
  let speakers = $state([{ id: 1, name: 'Default voice', style: '' }])
  const confirmed: ReadingAids = {
    furiganaMode: 'unknown', romajiMode: 'unknown', ttsSpeed: 1, ttsSpeaker: 1,
    audioPlaying: false, audioNotice: ''
  }
  const settings = $state({ ...confirmed })
  setContext('readingAids', settings)
  setContext('navigate', navigate)
  const Current = $derived(TABS.find(([id]) => id === view)?.[2] ?? Dashboard)

  function navigate(next: View) {
    stopAudio(settings)
    view = next
    settingsOpen = false
  }

  const saved = new Set<keyof ReadingAids>()
  const pending = new Map<keyof ReadingAids, Promise<void>>()

  async function loadSetting<K extends keyof ReadingAids>(key: string, property: K) {
    const { value } = await getSetting(key)
    if (saved.has(property)) return
    confirmed[property] = value
    if (!pending.has(property)) settings[property] = value
  }

  async function loadSettings() {
    await Promise.allSettled([
      loadSetting('furigana_mode', 'furiganaMode'), loadSetting('romaji_mode', 'romajiMode'),
      loadSetting('tts_speed', 'ttsSpeed'), loadSetting('tts_speaker', 'ttsSpeaker'),
    ])
    try {
      const available = await getTtsSpeakers()
      speakers = available.some((voice) => voice.id === settings.ttsSpeaker)
        ? available
        : [{ id: settings.ttsSpeaker, name: 'Current voice', style: '' }, ...available]
    } catch {}
    try {
      const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone
      const current = await getSetting('timezone')
      if (timezone && current.value !== timezone) await putSetting('timezone', timezone)
    } catch {}
  }
  loadSettings()

  function saveSetting<K extends keyof ReadingAids>(key: string, property: K, value: ReadingAids[K]) {
    settings[property] = value
    settingError = ''
    const prior = pending.get(property) ?? Promise.resolve()
    const write = prior.then(async () => {
      try {
        await putSetting(key, value)
        confirmed[property] = value
        saved.add(property)
      } catch {
        if (pending.get(property) === write) {
          settings[property] = confirmed[property]
          settingError = 'Could not save settings.'
        }
      } finally {
        if (pending.get(property) === write) pending.delete(property)
      }
    })
    pending.set(property, write)
  }
</script>

<div class="app-shell">
  <header class="board-header">
    <span class="brand"><JapaneseText text="練習 板書" center /></span>
    <nav class="header-nav" aria-label="App navigation">
      {#each TABS as [id, label]}
        <button class:active={view === id} aria-current={view === id ? 'page' : undefined}
                onclick={() => navigate(id)}>
          {label}
        </button>
      {/each}
    </nav>
    <div class="app-settings">
      <button class="settings-trigger" aria-label="Settings" aria-expanded={settingsOpen}
              onclick={() => (settingsOpen = !settingsOpen)}>
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor"
             stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.09a2 2 0 0 1 1 1.74v.5a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.38a2 2 0 0 0-.73-2.73l-.15-.09a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2Z" />
          <circle cx="12" cy="12" r="3" />
        </svg>
      </button>
      {#if settingsOpen}<div class="settings-panel">
        <h2><span lang="ja">設定</span> / Settings</h2>
        <section class="settings-section" aria-labelledby="audio-settings-title">
          <h3 id="audio-settings-title"><span lang="ja">音声</span> / Audio</h3>
          <label>
            <span>Speed / <span lang="ja">速度</span></span>
            <select value={settings.ttsSpeed}
                    onchange={(e) => saveSetting('tts_speed', 'ttsSpeed', Number(e.currentTarget.value))}>
              <option value={0.75}>0.75× Slow</option>
              <option value={0.9}>0.9× Relaxed</option>
              <option value={1}>1.0× Normal</option>
              <option value={1.1}>1.1× Quick</option>
              <option value={1.25}>1.25× Fast</option>
            </select>
          </label>
          <label>
            <span>Speaker / <span lang="ja">話者</span></span>
            <select value={settings.ttsSpeaker}
                    onchange={(e) => saveSetting('tts_speaker', 'ttsSpeaker', Number(e.currentTarget.value))}>
              {#each speakers as speaker}
                <option value={speaker.id} lang="ja">{speaker.name}{speaker.style ? ` — ${speaker.style}` : ''}</option>
              {/each}
            </select>
          </label>
        </section>
        <section class="settings-section" aria-labelledby="reading-settings-title">
          <h3 id="reading-settings-title">Reading aids / <span lang="ja">読み方</span></h3>
          <label>
            <span>Hiragana / <span lang="ja">ふりがな</span></span>
            <select value={settings.furiganaMode}
                    onchange={(e) => saveSetting('furigana_mode', 'furiganaMode', e.currentTarget.value)}>
              <option value="all" lang="ja">いつも</option>
              <option value="unknown" lang="ja">未知の漢字</option>
              <option value="off" lang="ja">なし</option>
            </select>
          </label>
          <label>
            <span>Romaji / <span lang="ja">ローマ字</span></span>
            <select value={settings.romajiMode}
                    onchange={(e) => saveSetting('romaji_mode', 'romajiMode', e.currentTarget.value)}>
              <option value="all" lang="ja">いつも</option>
              <option value="unknown" lang="ja">未知の漢字</option>
              <option value="off" lang="ja">なし</option>
            </select>
          </label>
        </section>
        {#if settingError}
          <p class="setting-error" role="status">{settingError}</p>
        {:else}
          <p class="setting-status" role="status">Saved automatically</p>
        {/if}
      </div>{/if}
    </div>
  </header>
  {#if settings.audioNotice}
    <p class="audio-notice" role="status" lang="ja">{settings.audioNotice}</p>
  {/if}
  <main class:session-view={view === 'session'} class="standalone-view">
    <Current />
  </main>
</div>
