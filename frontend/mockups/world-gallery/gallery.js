const SCREENS = {
  dashboard: { label: "Today", render: dashboard },
  session: { label: "Session", render: session },
  reviews: { label: "Reviews", render: reviews },
  kanji: { label: "Kanji", render: kanji },
  placement: { label: "Placement", render: placement },
  conversation: { label: "Conversation", render: conversation },
  grammar: { label: "Grammar", render: grammar },
  kana: { label: "Kana", render: kana },
  sources: { label: "Sources", render: sources },
};

const COLOR_WORDS = {
  black: "#11110f", charcoal: "#292a28", ink: "#111a22", navy: "#16263d",
  blue: "#275f93", cobalt: "#1647a4", cyan: "#16a9b7", turquoise: "#199f9c",
  teal: "#16736c", green: "#26734f", olive: "#667044", lime: "#96ba35",
  yellow: "#e5b928", amber: "#ca8522", orange: "#d76826", red: "#b72e35",
  crimson: "#9d2637", magenta: "#bd326d", pink: "#dc7298", lilac: "#9077b8",
  violet: "#68529b", purple: "#67427f", brown: "#6e4b35", umber: "#5d4435",
  terracotta: "#a55236", ochre: "#b47b28", clay: "#9b6148", copper: "#a35b37",
  gold: "#b68b2d", silver: "#b6bdc1", gray: "#777b7d", grey: "#777b7d",
  white: "#f5f0e6", ivory: "#eee4cd", cream: "#eee2c6", paper: "#e9dfca",
};

const BASES = {
  atmosphere: ["#151a1b", "#ecede5", "#69a98e", "#bd7c55"],
  interaction: ["#171a1d", "#eef0e8", "#5fc3a5", "#d69335"],
  graphic: ["#eee7d9", "#20201d", "#b83e32", "#235f73"],
};

const $ = (...ids) => ids.map((id) => document.getElementById(id)).find(Boolean);
const escapeHTML = (value = "") => String(value).replace(/[&<>'"]/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
}[char]));

let worlds = [];
let visible = [];
let worldIndex = 0;
let activeScreen = "dashboard";

function hexToRgb(hex) {
  const value = hex.replace("#", "");
  return [0, 2, 4].map((offset) => Number.parseInt(value.slice(offset, offset + 2), 16));
}

function mix(a, b, weight) {
  const aa = hexToRgb(a);
  const bb = hexToRgb(b);
  return `#${aa.map((channel, index) => Math.round(channel * (1 - weight) + bb[index] * weight)
    .toString(16).padStart(2, "0")).join("")}`;
}

function luminance(hex) {
  const channels = hexToRgb(hex).map((value) => {
    const channel = value / 255;
    return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}

function contrast(a, b) {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

function colorsIn(text) {
  const lower = text.toLowerCase();
  return Object.entries(COLOR_WORDS)
    .flatMap(([name, value]) => [...lower.matchAll(new RegExp(`\\b${name}\\b`, "g"))]
      .map((match) => ({ name, value, at: match.index })))
    .sort((a, b) => a.at - b.at);
}

function themeFor(world) {
  const paletteRule = world.system[0] || "";
  const found = colorsIn(paletteRule);
  const base = BASES[world.wellTier] || BASES.graphic;
  const groundWord = paletteRule.toLowerCase().indexOf("ground");
  const beforeGround = found.filter((color) => color.at < groundWord);
  let ground = (beforeGround.at(-1) || found[0])?.value || base[0];
  if (/near-black|dark room|night|abyss|vacuum|black as (?:the )?ground/i.test(paletteRule)) ground = "#111518";
  if (/white (?:paper )?as (?:the )?(?:luxury )?ground|newsprint white/i.test(paletteRule)) ground = "#eee8db";
  const ink = contrast(ground, "#171815") >= 4.5 ? "#171815" : "#f1eee6";
  const accent = found.map((color) => color.value).find((color) => contrast(color, ground) >= 2.2 && color !== ink) || base[2];
  const accent2 = found.map((color) => color.value).find((color) => color !== accent && contrast(color, ground) >= 1.8) || base[3];
  const typeRule = (world.system[1] || "").toLowerCase();
  const mono = /mono|terminal|computer|segment|bitmap|pixel|instrument|technical|tabular|score/.test(typeRule);
  const serif = /serif|roman|didot|engraved|book|editorial|newspaper|magazine/.test(typeRule);
  const rounded = /rounded|soft|bubble|inflated/.test(`${world.form} ${world.system.join(" ")}`.toLowerCase());
  const signature = [...world.id].reduce((hash, char) => (hash * 31 + char.charCodeAt(0)) >>> 0, 2166136261);
  return {
    ground,
    surface: mix(ground, ink, 0.07),
    ink,
    muted: mix(ink, ground, 0.28),
    accent,
    accent2,
    line: mix(ink, ground, 0.7),
    radius: rounded ? "16px" : /plate|sheet|poster|grid|terminal|instrument|record/i.test(world.form) ? "0px" : "6px",
    display: mono ? '"Renshuu Data", monospace' : serif ? '"Renshuu Display", Georgia, serif' : '"Renshuu Sans", sans-serif',
    body: '"Renshuu Sans", sans-serif',
    data: '"Renshuu Data", monospace',
    "texture-angle": `${signature % 150 + 15}deg`,
    "texture-size": `${signature % 13 + 9}px`,
    "texture-strength": `${signature % 4 + 2}%`,
  };
}

function archetypeFor(world) {
  const text = `${world.name} ${world.form} ${world.system.join(" ")}`.toLowerCase();
  if (/\b(?:oscilloscope|detector|instrument|cockpit|gauge|meter|radar|console)\b|\bcontrol bench\b/.test(text)) return "instrument";
  if (/\b(?:ascii|terminal|teletext|bitmap|pixel|crt|seven-segment)\b|\b(?:computer display|code editor)\b/.test(text)) return "terminal";
  if (/\b(?:calendar|almanac|daybook|planner|timeline)\b|\btime table\b/.test(text)) return "calendar";
  if (/\b(?:cereal|package|packaging|box|label|shelf|aisle|cabinet|drawer|rack)\b|\barchive bin\b/.test(text)) return "packaging";
  if (/\b(?:notation|score|staff|blueprint|map|atlas|chart|diagram|route|transit|schematic)\b|\bplan view\b/.test(text)) return "notation";
  if (/\b(?:book|manual|zine|magazine|spread|ledger|sheet|newspaper|catalog)\b|\b(?:record card|field guide)\b/.test(text)) return "manual";
  if (/\b(?:poster|handbill|billboard|cover|broadsheet|playbill|flyer|specimen|placard)\b|\btitle card\b/.test(text)) return "poster";
  if (/\b(?:garden|forest|understory|tower|architecture|room|cathedral|landscape|island|depth|dive|trail|ocean|space|observatory)\b/.test(text)) return "spatial";
  if (world.wellTier === "atmosphere") return "atmosphere";
  if (world.wellTier === "interaction") return "queue";
  return "editorial";
}

function motionFor(world) {
  const rule = (world.system[4] || "").toLowerCase();
  if (/step|snap|detent|pixel|frame/.test(rule)) return "stepped";
  if (/pulse|glow|breath|signal|flicker/.test(rule)) return "pulse";
  if (/slide|drift|scroll|dolly|sweep|pan/.test(rule)) return "glide";
  if (/overshoot|mass|settle|spring|swing/.test(rule)) return "settle";
  if (/reveal|wipe|open|unfold|grow|draw/.test(rule)) return "reveal";
  return "still";
}

function materialFor(world) {
  const rule = (world.system[0] || "").toLowerCase();
  if (/glass|screen|crt|phosphor|backlit|neon/.test(rule)) return "glass";
  if (/paper|newsprint|card|board|print|ink|graphite/.test(rule)) return "paper";
  if (/metal|steel|aluminum|chrome|copper|brass/.test(rule)) return "metal";
  if (/clay|earth|stone|ceramic|concrete|sand/.test(rule)) return "mineral";
  if (/fabric|cloth|felt|velvet|canvas|thread/.test(rule)) return "textile";
  if (/wood|timber|bark|cork/.test(rule)) return "wood";
  if (/water|ocean|ice|mist|rain|liquid/.test(rule)) return "fluid";
  return "plain";
}

function controlsFor(world) {
  const rule = (world.system[3] || "").replace(/^Controls\/state:\s*/i, "");
  const [actions, states = ""] = rule.split(/\s+with\s+/i);
  const controls = actions.split(/,|\s+and\s+/i).map((item) => item.trim()).filter(Boolean).slice(0, 3);
  return { controls, state: states.split(/[.;]/)[0].trim() };
}

function screenHead(title, description, action = "") {
  return `<header class="screen-head"><div><h2>${title}</h2><p>${description}</p></div>${action}</header>`;
}

function metric(label, value, note) {
  return `<div class="metric"><span>${label}</span><strong>${value}</strong><small>${note}</small></div>`;
}

function dashboard() {
  return `${screenHead("Practice out loud today", "A 40-minute session keeps speaking at the center.", '<button class="mock-action primary" type="button">Start session</button>')}
    <div class="lead-panel"><div><p class="label">Today's focus</p><h3>Describe a place you know well</h3><p>Review the words, read a covered passage, then use them in conversation and a timed retell.</p></div><div class="timer">40:00</div></div>
    <div class="metrics">${metric("Speech rate", "86", "morae/min, 4-week mean")}${metric("Mid-clause pauses", "4.2", "per minute")}${metric("Self-repairs", "2.1", "per minute")}</div>
    <section class="sequence"><h3>Session plan</h3>${[
      ["10 min", "Deliberate study", "Reviews and 3 new kanji"], ["10 min", "Input", "Generated passage, at least 98% known"],
      ["10 min", "Conversation", "Task-based push-to-talk"], ["10 min", "Fluency", "4/3/2 timed retell"],
    ].map(([time, title, note]) => `<div class="sequence-row"><time>${time}</time><strong>${title}</strong><span>${note}</span></div>`).join("")}</section>
    <p class="illustrative">Illustrative learner data for visual review.</p>`;
}

function session() {
  return `${screenHead("Session in progress", "Input is checked against your known set before it appears.", '<button class="mock-action" type="button">Pause</button>')}
    <div class="status-strip"><strong>Input · 03:18</strong><span>Coverage gate passed at 98.6%</span><span>Ollama local · 21s</span></div>
    <article class="practice-panel reading"><p lang="ja"><ruby>昨日<rt>きのう</rt></ruby>、駅の近くにある小さな店へ行きました。店の人と少し話して、おすすめを聞きました。</p><button class="mock-action primary" type="button">Read aloud</button></article>
    <div class="coverage-meter"><span style="width:98.6%"></span></div>
    <dl class="gate-detail"><div><dt>Known words</dt><dd>73 / 74</dd></div><div><dt>Target</dt><dd>98%</dd></div><div><dt>Fallback</dt><dd>Not needed</dd></div></dl>`;
}

function reviews() {
  return `${screenHead("Production review", "Recall the Japanese before revealing the answer.", '<span class="queue-count">12 cards left</span>')}
    <article class="practice-panel review-card"><p class="prompt">Say: "I ended up asking the shop clerk."</p><button class="mock-action primary" type="button">Reveal answer</button><p class="answer" lang="ja" hidden>店の人に聞くことになりました。</p></article>
    <div class="answer-grid" aria-label="Review grades"><button type="button">Again<small>1 min</small></button><button type="button">Hard<small>3 days</small></button><button type="button">Good<small>8 days</small></button><button type="button">Easy<small>18 days</small></button></div>
    <p class="illustrative">Intervals are illustrative. The app uses FSRS for the actual schedule.</p>`;
}

function kanji() {
  return `${screenHead("Learn 店", "Component first, then the kanji, then vocabulary it unlocks.", '<button class="mock-action" type="button">Replay strokes</button>')}
    <div class="lesson-layout"><div class="stroke-stage"><span lang="ja">店</span><svg viewBox="0 0 160 160" aria-label="Illustrative stroke order diagram" role="img"><path d="M30 31H130M72 18v27M48 55v78M49 77h71v55M69 98h35"/><g><circle cx="30" cy="31" r="4"/><circle cx="72" cy="18" r="4"/><circle cx="48" cy="55" r="4"/></g></svg></div><div class="lesson-notes"><h3>shop · store</h3><dl><div><dt>On reading</dt><dd lang="ja">テン</dd></div><div><dt>Kun reading</dt><dd lang="ja">みせ</dd></div><div><dt>Strokes</dt><dd>8</dd></div></dl><p>Topokanji order. This lesson unlocks <span lang="ja">店員</span> and <span lang="ja">売店</span>.</p></div></div>
    <div class="pace-line"><span>Daily pace 6 kanji</span><span>Projected peak: 41 reviews/day</span></div>`;
}

function placement() {
  return `${screenHead("Vocabulary check", "Listen and answer from meaning. The prompt never shows kanji.", '<span class="queue-count">18 of 36</span>')}
    <article class="practice-panel audio-prompt"><button class="play-button" type="button" aria-label="Play Japanese audio"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M7 12h6l7-6v20l-7-6H7zM24 11c3 3 3 7 0 10"/></svg></button><p lang="ja">たしかめる</p><span>Do you know this word?</span></article>
    <div class="answer-grid binary"><button type="button">No</button><button type="button">Yes</button></div>
    <p class="placement-note">Some prompts are pseudowords. They help catch inflated self-assessment without penalizing uncertainty.</p>`;
}

function conversation() {
  return `${screenHead("Ask for a recommendation", "Casual register · neighborhood lunch shop", '<button class="mock-action" type="button">End conversation</button>')}
    <div class="transcript"><div class="bubble partner"><span>Partner · local voice</span><p lang="ja">今日は何を食べたいですか。</p></div><div class="bubble learner"><span>You · 4.8 sec</span><p lang="ja">何かこの店のおすすめがありますか。</p></div><div class="bubble partner pending"><span>Checking response · local model</span><p>Generating a reply within your known set…</p></div></div>
    <div class="composer"><button class="record-button" type="button"><span></span>Hold to talk</button><label><span>Text fallback</span><input type="text" placeholder="Type in Japanese" lang="ja" /></label></div>
    <div class="status-strip"><span>Microphone ready</span><span>Known-word target 95%</span><span>VOICEVOX local</span></div>`;
}

function grammar() {
  return `${screenHead("Grammar patterns", "Meaning, form, and production practice stay together.", '<button class="mock-action primary" type="button">Review due items</button>')}
    <div class="grammar-index"><button class="active" type="button">ことになる</button><button type="button">ようにする</button><button type="button">てもらう</button><button type="button">そうだ</button></div>
    <article class="grammar-sheet"><h3 lang="ja">ことになる</h3><p>Expresses a decision or outcome that came about through circumstances, not solely by the speaker's choice.</p><div class="formula"><span>dictionary form</span><b>＋</b><strong lang="ja">ことになる</strong></div><blockquote lang="ja"><ruby>来月<rt>らいげつ</rt></ruby>から大阪で働くことになりました。</blockquote><p>"It has been decided that I'll work in Osaka starting next month."</p></article>`;
}

function kana() {
  return `${screenHead("Kana tune-up", "Only weak rows return to the drill.", '<span class="queue-count">3 rows to check</span>')}
    <div class="kana-board" lang="ja">${["あ い う え お", "か き く け こ", "さ し す せ そ", "た ち つ て と", "な に ぬ ね の"].map((row, index) => `<button class="${index === 2 ? "weak" : ""}" type="button">${row}</button>`).join("")}</div>
    <article class="practice-panel kana-prompt"><p>Type the kana you hear.</p><button class="play-button" type="button" aria-label="Play kana audio"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M7 12h6l7-6v20l-7-6H7zM24 11c3 3 3 7 0 10"/></svg></button><label><span>Your answer</span><input lang="ja" autocomplete="off" /></label></article>`;
}

function sources() {
  return `${screenHead("Sources and attribution", "Language data and local models used by this installation.")}
    <div class="source-list"><article><h3>UniDic and fugashi</h3><p>Japanese morphological analysis used by the known-word coverage gate.</p><a href="https://github.com/polm/fugashi" target="_blank" rel="noreferrer">Project source</a></article><article><h3>KanjiVG</h3><p>Stroke-order SVG data for 6,702 kanji and kana diagrams.</p><a href="https://kanjivg.tagaini.net/" target="_blank" rel="noreferrer">Project source</a></article><article><h3>TopoKanji</h3><p>Component-aware ordering for kanji lessons.</p></article><article><h3>Local model services</h3><p>Ollama, faster-whisper, and VOICEVOX run on this machine. Session use has no network dependency.</p></article></div>`;
}

function frameWorld(world, screen, content, archetype) {
  const name = escapeHTML(world.name);
  const controls = controlsFor(world);
  const chrome = {
    instrument: `<header class="mock-chrome"><span>CH 1 · RENSHUU</span><strong>${escapeHTML(SCREENS[screen].label)}</strong><span>LOCAL / READY</span></header><div class="instrument-dials" aria-hidden="true"><i></i><i></i><i></i></div>`,
    terminal: `<header class="mock-chrome"><span>renshuu.local/${screen}</span><span class="terminal-caret">READY_</span></header>`,
    poster: `<header class="mock-masthead"><strong>練習</strong><span>${name}</span><b>${escapeHTML(SCREENS[screen].label)}</b></header>`,
    manual: `<header class="mock-masthead"><strong>Renshuu field manual</strong><span>${name}</span><b>${escapeHTML(SCREENS[screen].label)}</b></header>`,
    notation: `<header class="mock-chrome"><span>REN / ${screen.toUpperCase()}</span><strong>${name}</strong><span>LOCAL ROUTE</span></header><div class="notation-rule" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></div>`,
    spatial: `<header class="mock-chrome"><strong>${name}</strong><span>Practice route · ${escapeHTML(SCREENS[screen].label)}</span></header><div class="coordinate-rail" aria-hidden="true"><i></i><i></i><i></i><i></i></div>`,
    packaging: `<header class="mock-masthead"><strong>練習</strong><span>${name}</span><b>${escapeHTML(SCREENS[screen].label)}</b></header><div class="package-seal">LOCAL</div>`,
    calendar: `<header class="mock-chrome"><strong>Today · practice day</strong><span>${name}</span><b>${escapeHTML(SCREENS[screen].label)}</b></header>`,
    atmosphere: `<header class="mock-chrome"><strong>${name}</strong><span>${escapeHTML(SCREENS[screen].label)} · local practice</span></header>`,
    queue: `<header class="mock-chrome"><strong>${escapeHTML(SCREENS[screen].label)}</strong><span>Queue · local · ${name}</span></header>`,
    editorial: `<header class="mock-masthead"><strong>renshuu</strong><span>${name}</span><b>${escapeHTML(SCREENS[screen].label)}</b></header>`,
  }[archetype];
  const nav = Object.entries(SCREENS).map(([id, item]) => `<span${id === screen ? ' aria-current="page"' : ""}>${escapeHTML(item.label)}</span>`).join("");
  const motion = motionFor(world);
  const controlStrip = `<div class="world-controls" aria-label="World-specific control grammar">${controls.controls.map((label) => `<button type="button">${escapeHTML(label)}</button>`).join("")}<span>${escapeHTML(controls.state || "ready")}</span></div>`;
  return `<section class="world-mock motion-${motion}" data-archetype="${archetype}" data-material="${materialFor(world)}" data-motion="${motion}" data-tier="${escapeHTML(world.wellTier)}" data-screen="${screen}">
    <div class="mock-shell">${chrome}<nav class="mock-nav" aria-hidden="true">${nav}</nav>${controlStrip}<main class="mock-content"><div class="screen-canvas">${content}</div></main><footer class="mock-footer"><span>Illustrative data</span><span>Local-only Japanese practice</span></footer></div>
  </section>`;
}

function applyTheme(element, theme) {
  Object.entries(theme).forEach(([key, value]) => element.style.setProperty(`--${key.replace("accent2", "accent-2")}`, value));
}

function updateURL(world) {
  const url = new URL(location.href);
  url.searchParams.set("world", world.id);
  url.searchParams.set("screen", activeScreen);
  history.replaceState(null, "", url);
}

function renderTabs() {
  const tabs = $("screen-tabs");
  if (!tabs) return;
  if (!tabs.querySelector("[data-screen]")) {
    tabs.innerHTML = Object.entries(SCREENS).map(([id, item]) => `<button type="button" data-screen="${id}">${escapeHTML(item.label)}</button>`).join("");
  }
  tabs.querySelectorAll("[data-screen]").forEach((button) => {
    const selected = button.dataset.screen === activeScreen;
    button.setAttribute("aria-selected", String(selected));
    button.tabIndex = selected ? 0 : -1;
    if (selected) $("mock-stage")?.setAttribute("aria-labelledby", button.id);
  });
}

function renderList() {
  const list = $("world-list");
  const count = $("world-count");
  if (!list) return;
  if (count) count.textContent = `${visible.length} / ${worlds.length}`;
  const status = $("catalog-status");
  if (status) status.textContent = visible.length ? `${visible.length} worlds shown` : "No matching worlds";
  if (!visible.length) {
    list.innerHTML = '<p class="catalog-empty">No worlds match that search.</p>';
    return;
  }
  const selected = worlds[worldIndex];
  list.innerHTML = visible.map((world) => {
    const index = worlds.indexOf(world);
    return `<button class="world-item" type="button" data-world-id="${escapeHTML(world.id)}" data-world-index="${index}" aria-current="${world === selected ? "true" : "false"}"><span class="world-item__index">${String(index + 2).padStart(3, "0")}</span><span class="world-item__name">${escapeHTML(world.name)}</span><span class="world-item__tier">${escapeHTML(world.wellTier)}</span></button>`;
  }).join("");
  list.querySelector('[aria-current="true"]')?.scrollIntoView({ block: "nearest" });
}

function renderWorld() {
  const world = worlds[worldIndex];
  if (!world) return;
  const set = (ids, value) => { const node = $(...ids); if (node) node.textContent = value; };
  set(["world-name"], world.name);
  set(["world-index", "world-position"], `${String(worldIndex + 2).padStart(3, "0")} / 255`);
  set(["world-tier"], world.wellTier);
  set(["world-form"], world.form);
  set(["world-spark"], world.spark);
  const rules = $("system-rules", "world-rules");
  if (rules) rules.innerHTML = world.system.map((rule) => `<li>${escapeHTML(rule)}</li>`).join("");
  const source = $("source-link");
  if (source) source.href = world.cardHero;
  const board = $("world-board");
  if (board) board.href = world.cardBoard;
  const hero = $("world-hero");
  if (hero) hero.href = world.cardHero;
  const stage = $("mock-stage");
  if (stage) {
    stage.innerHTML = frameWorld(world, activeScreen, SCREENS[activeScreen].render(), archetypeFor(world));
    applyTheme(stage.firstElementChild, themeFor(world));
  }
  renderTabs();
  renderList();
  updateURL(world);
}

function filterWorlds() {
  const query = ($("search", "world-search")?.value || "").trim().toLowerCase();
  const tier = $("tier-filter")?.value || "all";
  visible = worlds.filter((world) => (tier === "all" || world.wellTier === tier) &&
    (!query || `${world.name} ${world.form} ${world.spark} ${world.system.join(" ")}`.toLowerCase().includes(query)));
  renderList();
}

function moveWorld(step) {
  const current = worlds[worldIndex];
  const pool = visible.length ? visible : worlds;
  const position = pool.indexOf(current);
  const next = position < 0 ? (step > 0 ? 0 : pool.length - 1) : (position + step + pool.length) % pool.length;
  worldIndex = worlds.indexOf(pool[next]);
  renderWorld();
}

let catalogReturnFocus;

function toggleCatalog(open) {
  const panel = $("catalog-panel");
  const toggle = $("catalog-toggle");
  if (!panel || !toggle) return;
  const next = open ?? !panel.classList.contains("is-open");
  panel.classList.toggle("is-open", next);
  panel.toggleAttribute("data-open", next);
  toggle.setAttribute("aria-expanded", String(next));
  if (!matchMedia("(max-width: 760px)").matches) return;
  const header = document.querySelector(".atlas-header");
  const main = $("gallery-main");
  if (next) {
    catalogReturnFocus = document.activeElement;
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-modal", "true");
    header?.setAttribute("inert", "");
    main?.setAttribute("inert", "");
    $("catalog-close")?.focus();
  } else {
    panel.removeAttribute("role");
    panel.removeAttribute("aria-modal");
    header?.removeAttribute("inert");
    main?.removeAttribute("inert");
    catalogReturnFocus?.focus?.();
  }
}

function bind() {
  $("search", "world-search")?.addEventListener("input", filterWorlds);
  $("tier-filter")?.addEventListener("change", filterWorlds);
  $("prev-world")?.addEventListener("click", () => moveWorld(-1));
  $("next-world")?.addEventListener("click", () => moveWorld(1));
  $("catalog-toggle")?.addEventListener("click", () => toggleCatalog());
  $("catalog-close")?.addEventListener("click", () => toggleCatalog(false));
  $("world-list")?.addEventListener("click", (event) => {
    const button = event.target.closest("[data-world-index]");
    if (!button) return;
    worldIndex = Number(button.dataset.worldIndex);
    toggleCatalog(false);
    renderWorld();
  });
  $("screen-tabs")?.addEventListener("click", (event) => {
    const button = event.target.closest("[data-screen]");
    if (!button || !SCREENS[button.dataset.screen]) return;
    activeScreen = button.dataset.screen;
    renderWorld();
  });
  $("screen-tabs")?.addEventListener("keydown", (event) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
    const ids = Object.keys(SCREENS);
    const next = (ids.indexOf(activeScreen) + (event.key === 'ArrowRight' ? 1 : -1) + ids.length) % ids.length;
    activeScreen = ids[next];
    renderWorld();
    $("screen-tabs")?.querySelector(`[data-screen="${activeScreen}"]`)?.focus();
  });
  addEventListener("keydown", (event) => {
    if (event.key === "Escape") toggleCatalog(false);
    if (event.key !== "Tab" || !$("catalog-panel")?.classList.contains("is-open")) return;
    const focusable = [...$("catalog-panel").querySelectorAll('button:not([disabled]), [href], input, select, [tabindex]:not([tabindex="-1"])')];
    const edge = event.shiftKey ? focusable[0] : focusable.at(-1);
    if (document.activeElement !== edge) return;
    event.preventDefault();
    (event.shiftKey ? focusable.at(-1) : focusable[0])?.focus();
  });
  addEventListener("popstate", () => loadRoute());
}

function loadRoute() {
  const params = new URLSearchParams(location.search);
  const requestedWorld = worlds.findIndex((world) => world.id === params.get("world"));
  const requestedScreen = params.get("screen");
  if (requestedWorld >= 0) worldIndex = requestedWorld;
  if (SCREENS[requestedScreen]) activeScreen = requestedScreen;
  renderWorld();
}

export function selfCheck(data = worlds) {
  console.assert(data.length === 254, `Expected 254 worlds, received ${data.length}`);
  console.assert(new Set(data.map((world) => world.id)).size === data.length, "World IDs must be unique");
  console.assert(Object.keys(SCREENS).length === 9 && Object.values(SCREENS).every((screen) => typeof screen.render === "function"), "All nine screens need renderers");
  console.assert(data.every((world) => world.system?.length === 5), "Every world needs five system rules");
  console.assert(data.every((world) => materialFor(world) && controlsFor(world).controls.length), "Every world needs material and control grammar");
  console.assert(archetypeFor(data.find((world) => world.id === "clay-ceramics-fracture-coiled-earth-tower")) === "spatial", "Cracking must not match rack");
  console.assert(archetypeFor(data.find((world) => world.id === "operate-b-exposure-record-zone-sheets")) === "manual", "Tracked must not match rack");
  return data.length === 254 && new Set(data.map((world) => world.id)).size === data.length;
}

async function start() {
  const response = await fetch("./worlds.json");
  if (!response.ok) throw new Error(`Could not load world catalog (${response.status})`);
  const data = await response.json();
  worlds = data.worlds;
  visible = worlds;
  selfCheck(worlds);
  bind();
  loadRoute();
}

if (typeof document !== "undefined") {
  start().catch((error) => {
    console.error(error);
    const stage = $("mock-stage");
    if (stage) stage.innerHTML = `<p class="catalog-empty">The world catalog could not load. ${escapeHTML(error.message)}</p>`;
  });
}

export { SCREENS, archetypeFor, controlsFor, materialFor, motionFor, themeFor };
