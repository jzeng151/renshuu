<script lang="ts">
  import JapaneseText from './JapaneseText.svelte'
  import { getSetting, putSetting } from './api'
  const ROWS: [string, [string, string][]][] = [
    ['あ', [['あ','a'],['い','i'],['う','u'],['え','e'],['お','o']]],
    ['か', [['か','ka'],['き','ki'],['く','ku'],['け','ke'],['こ','ko']]],
    ['さ', [['さ','sa'],['し','shi'],['す','su'],['せ','se'],['そ','so']]],
    ['た', [['た','ta'],['ち','chi'],['つ','tsu'],['て','te'],['と','to']]],
    ['な', [['な','na'],['に','ni'],['ぬ','nu'],['ね','ne'],['の','no']]],
    ['は', [['は','ha'],['ひ','hi'],['ふ','fu'],['へ','he'],['ほ','ho']]],
    ['ま', [['ま','ma'],['み','mi'],['む','mu'],['め','me'],['も','mo']]],
    ['や', [['や','ya'],['ゆ','yu'],['よ','yo']]],
    ['ら', [['ら','ra'],['り','ri'],['る','ru'],['れ','re'],['ろ','ro']]],
    ['わ', [['わ','wa'],['を','wo'],['ん','n']]],
    ['が', [['が','ga'],['ぎ','gi'],['ぐ','gu'],['げ','ge'],['ご','go']]],
    ['ざ', [['ざ','za'],['じ','ji'],['ず','zu'],['ぜ','ze'],['ぞ','zo']]],
    ['だ', [['だ','da'],['ぢ','ji'],['づ','zu'],['で','de'],['ど','do']]],
    ['ば', [['ば','ba'],['び','bi'],['ぶ','bu'],['べ','be'],['ぼ','bo']]],
    ['ぱ', [['ぱ','pa'],['ぴ','pi'],['ぷ','pu'],['ぺ','pe'],['ぽ','po']]],
  ]
  const kata = (h: string) => String.fromCharCode(h.charCodeAt(0) + 0x60)
  let weak = $state<string[]>([]), loaded = $state(false), saveFailed = $state(false)
  let drilling = $state(false), deck = $state<string[][]>([]), i = $state(0), show = $state(false)
  async function load() {
    try { weak = (await getSetting('kana_weak_rows')).value; loaded = true }
    catch (e) { loaded = true }
  }
  function toggle(row: string) {
    weak = weak.includes(row) ? weak.filter((r) => r !== row) : [...weak, row]
  }
  async function save() {
    try { await putSetting('kana_weak_rows', weak); saveFailed = false }
    catch (e) { saveFailed = true }
  }
  function startDrill() {
    deck = ROWS.filter(([r]) => weak.includes(r))
      .flatMap(([, kana]) => kana.flatMap(([h, ro]) => [[h, ro], [kata(h), ro]]))
      .sort(() => Math.random() - 0.5)
    i = 0; show = false; drilling = true
  }
  load()
</script>

{#if !loaded}
  <p>Loading…</p>
{:else if drilling && deck.length}
  <p>{i + 1} / {deck.length}</p>
  <h1 style="font-size:4rem"><JapaneseText text={deck[i][0]} assist={false} center /></h1>
  {#if show}
    <p style="font-size:2rem">{deck[i][1]}</p>
    <button onclick={() => { i = (i + 1) % deck.length; show = false }}>Next</button>
  {:else}
    <button onclick={() => (show = true)}>Reveal</button>
  {/if}
  <button onclick={() => (drilling = false)}>Done</button>
{:else}
  <h2>Kana check</h2>
  <p>Mark any row you cannot read instantly, both hiragana and katakana. Weak rows unlock a drill.</p>
  {#each ROWS as [row, kana]}
    <label class="check-row">
      <input type="checkbox" checked={weak.includes(row)} onchange={() => toggle(row)} />
      <JapaneseText text={`${kana.map(([h]) => h).join(' ')} / ${kana.map(([h]) => kata(h)).join(' ')}`} assist={false} />
    </label>
  {/each}
  <button onclick={save}>Save</button>
  {#if saveFailed}<p>Could not save. Retry.</p>{/if}
  {#if weak.length}<button onclick={startDrill}>Drill weak rows</button>{/if}
{/if}
