# renshuu

Personal Japanese tutor with a FastAPI + SQLite backend and Svelte frontend.
Includes vocabulary placement, FSRS reviews, personalized kanji lessons,
session planning, a dashboard, and spoken conversations with correction and
fluency feedback. Speech runs locally through faster-whisper, Ollama, and
VOICEVOX. Installing dependencies and model weights requires internet access.
See `PRODUCT.md` for the product brief.

## Native setup (Windows or Linux)

Install [Bun](https://bun.sh/docs/installation) and
[uv](https://docs.astral.sh/uv/getting-started/installation/). Clone the
repository, then run these commands from its root in PowerShell or a Linux shell:

```text
git clone https://github.com/jzeng151/renshuu.git
cd renshuu
uv python install 3.12
uv sync --directory backend --frozen
bun install --cwd frontend --frozen-lockfile
```

The backend requires Python 3.12; the system Python version can remain unchanged.
The locked environment includes timezone data for Windows, FFmpeg through
`imageio-ffmpeg`, and the CUDA libraries used by speech recognition. An FFmpeg
executable already on PATH is also supported. NVIDIA GPU recognition requires a
compatible NVIDIA driver; initialization failures are logged before CPU fallback.

Then build the local database once:

```text
bun run ingest
```

This imports the vocabulary and kanji datasets in `data/sources/` into
`data/app.db` and checks their expected counts. The database holds your learning
progress and is not tracked by git; back it up to keep progress, and copy it to
move progress to another machine (ingestion is then not needed). Optionally copy
`.env.example` to `.env.local` to configure the speech services (see below).

`bash scripts/fetch_data.sh` re-downloads the datasets from their upstream
sources (requires Bash, curl, unzip, sha256sum, and uv).

## Run

```text
bun run dev
```

In Git Bash or a Linux/macOS shell, `scripts/dev_up.sh` does the same and also
installs missing frontend dependencies and builds `data/app.db` if it is absent.

Open [http://localhost:5173](http://localhost:5173). The backend runs on port 8710.
Ctrl+C stops the development processes started by the launcher. The root commands
work in PowerShell without GNU Make or Bash. Separate terminals can use
`bun run dev:backend` and `bun run dev:frontend`.

The launcher reads optional `.env.local` configuration from the repository root.
Use `OLLAMA_EXECUTABLE` and `VOICEVOX_EXECUTABLE` to let it start installed native
speech services when they are not already running. Set these to their full
executable paths; use forward slashes in the file on Windows, for example:

```dotenv
OLLAMA_EXECUTABLE=C:/path/to/ollama.exe
VOICEVOX_EXECUTABLE=C:/path/to/voicevox/run.exe
OLLAMA_MODEL=hf.co/JMingo/gemma-4-26B-A4B-it-qat-japanese-pruned-GGUF:128e-Q4_0
OLLAMA_URL=http://127.0.0.1:11434
VOICEVOX_URL=http://127.0.0.1:50021
ASR_MODEL=large-v3
```

Install [Ollama](https://ollama.com/download/windows) and
[VOICEVOX Engine](https://github.com/VOICEVOX/voicevox_engine/releases) if these
services have not been provisioned. An already-running Ollama or VOICEVOX service
can be used without the executable settings. Keep the services bound to loopback.
To download the recommended conversation model, see
[Choosing the conversation model](#choosing-the-conversation-model); for a
portable Ollama installation, invoke its full executable path.
Changing `OLLAMA_MODEL` selects a different model already pulled into Ollama.

The speech recognition default is **large-v3**, which downloads from Hugging Face
on first use. Allow extra time for that first multi-gigabyte download. Use
`ASR_MODEL` only when intentionally selecting another compatible faster-whisper
model. The initial vocabulary placement helps the conversation engine choose
appropriate words; an unplaced learner may receive frequent fallback lines.

## Practice a scenario

1. Open **Session** and select a scenario, or keep **Automatic** for the weekly
   mix of casual, polite, and business Japanese. Try **コンビニで買い物** first.
2. In **Words**, listen to each example and try saying it with one detail
   changed. **Add to reviews** schedules separate recognition and recall cards.
   **Practice recall** puts the lesson's due speaking prompts first.
   Skipping the lesson does not add cards or mark the words known. If you've
   practiced this scenario before, you can still use the earlier words.
3. Continue to listening and conversation. The same words become permitted
   practice targets for this session. If the local model is down, placement
   is too small, or no suitable passage is generated, listening reuses the
   lesson examples and labels them as such. A **Scripted reply** is a prepared
   line, not a live response to what you said. Retell the scenario without hints.
4. Accept a correction after conversation to practice the corrected expression
   in **Reviews**, including grammar and politeness corrections.
5. After a conversation with at least one reply, you can record whether you
   completed the task without help, with help, or not yet. **Dashboard** groups
   these self-checks by scenario. They do not change your review schedule.

Each of the ten scenarios teaches six expressions, up to three at a time.
Already-studied words fill any remaining practice slots. After both sets,
the session revisits that scenario's upcoming recall cards. Try ordering a
meal, changing trains, checking into a hotel or describing a lost wallet.

## Practice between sessions

- **Reviews → Learn deck words**: choose N5–N1 for up to three entries at a
  time. Listen to each reading, use the word in your own sentence, then choose
  **Add to reviews** and **Practice recall**. The next batch skips words that
  already have recall cards. Previewing alone changes nothing. This activity
  leaves scenario terms for their lessons and skips entries with missing or
  multiple readings, affix-only glosses and variant lists. It also skips bare
  nouns whose audio adds する, and avoids giving away the reading in the
  English cue. Color words distinguish nouns from adjectives. Other duplicate
  English prompts are held back until
  they have distinguishing cues. Deck cards have no authored examples.
- **Grammar → Practice in context**: choose the best fit for a situation,
  compare alternatives and retry. The ten exercises cover the four conditionals
  and six intermediate patterns. Answers here do not mark a pattern as known.

This is a starter curriculum, not a complete course. Level labels are study
guidance, not official lists.

For existing installations, back up `data/app.db` with the backend stopped.
On launch the backend upgrades the schema and adds lessons to an imported deck;
no reset or re-import is required. New placement results separate estimates
from verified answers. Existing review history is not erased or reclassified.

## Choosing the conversation model

The recommended model is Gemma 4 26B-A4B (QAT, Q4_0), all 128 experts, from
[JMingo/gemma-4-26B-A4B-it-qat-japanese-pruned-GGUF](https://huggingface.co/JMingo/gemma-4-26B-A4B-it-qat-japanese-pruned-GGUF):

```text
ollama pull hf.co/JMingo/gemma-4-26B-A4B-it-qat-japanese-pruned-GGUF:128e-Q4_0
```

Then set `OLLAMA_MODEL` in `.env.local` to that name. The code default remains
`qwen3:32b` when `OLLAMA_MODEL` is unset.

The same repository also has Japanese expert-pruned versions, where experts were
removed according to how rarely they are used on Japanese text. On this app's
tasks the pruning cost quality, so the full 128-expert file is recommended.

Measured on 2026-11-11 with `backend/scripts/japanese_benchmark.py` (24
correction cases, of which 12 contain a planted error and 12 are error-free, plus
12 conversation turns), Ollama 0.40.13, and an RTX 4090 (24.6 GB):

| Model | Download | Errors caught (of 12) | Fully correct, JSON schema (of 24) | Fully correct, plain JSON (of 24) | Invalid JSON, plain (of 24) | GPU used with Whisper `large-v3` | Speed |
|---|---|---|---|---|---|---|---|
| **Gemma 4 26B-A4B, 128 experts** | 13.3 GiB | **11** | **23** | 22 | 0 | 21.1 GB | 174 tok/s |
| Gemma 4 26B-A4B, Japanese-pruned to 96 experts | 10.3 GiB | 10 | 21 | 9 | 14 | 17.8 GB | 164 tok/s |
| Gemma 4 26B-A4B, Japanese-pruned to 72 experts | 8.0 GiB | 0 | not run | 0 | 24 | not run | not run |
| `qwen3.8:27b` | 17 GB | 8 | 20 | 20 | 0 | 24.0 GB (0.6 GB free) | 31 tok/s |
| `gemma4:12b` | 8 GB | 7 | 14 | 14 | 0 | 15.7 GB | 152 tok/s |
| `qwen3:32b` | 20 GB | 8 | not run | 16 | 0 | does not fit | not run |
| `llm-jp-4.1-8b-thinking` (Q4_K_M) | 5.5 GB | 7 | not run | 17 | 0 | not run | not run |
| `qwen3.5:27b` | 17 GB | 5 | not run | 15 | 1 | not run | not run |
| `qwen3.5:9b` | 6.6 GB | 2 | not run | 11 | 1 | not run | not run |

- **Errors caught** comes from the schema run where one exists, otherwise from
  the plain-JSON run. "Fully correct" means the case passed strict scoring:
  every planted error found, no false flags, valid JSON.
- **JSON schema** is how the app grades: since commit `a120bf9`, grading output is
  constrained to `GRADER_SCHEMA` in `backend/app/engine/grader.py`. **Plain
  JSON** is the older mode, which only asked for "any JSON".
- The 96-expert version gives good corrections but, under plain JSON, often omits
  the required `register_ok` field. The 72-expert version produced malformed
  JSON in every case and got stuck repeating one phrase in a conversation reply.
- GPU use includes about 2–2.7 GB taken by other desktop applications. Whisper
  `large-v3` itself uses about 4.3 GB. A model that leaves under 1 GB free will
  slow sharply if anything else uses the GPU.
- This is a small, locally authored test set; differences of one or two cases
  are not conclusive. It does not score naturalness or teaching quality.

`japanese_benchmark.py` exits with status `2` if any case request failed, even
when you reopen a completed report. Status `0` means the requests succeeded,
not that every answer was correct. Resuming skips recorded cases. Use a new
`--output` path to run them again.

## Check and test

```text
bun run doctor
bun run test
bun run build
```

`doctor` reports local prerequisites and speech service readiness. To install
the browser used by end-to-end tests, then run them:

```text
cd frontend
bunx playwright install chromium
cd ..
bun run e2e
```

Each browser test gets a fresh in-memory database. The test servers use ports 8711/5199. Automated
tests use controlled speech responses; they do not prove model quality or GPU
inference. For a complete speech check, run the app, allow microphone access,
complete placement if needed, and send a short Japanese turn in Conversation.
Confirm that the transcript appears, the tutor responds, and Japanese audio
plays. Inspect backend output to confirm CUDA recognition or understand a CPU
fallback.

## Optional Docker setup

Native Windows operation does not require Docker or WSL. The existing Compose
stack runs a Linux backend and CPU VOICEVOX while connecting to native Ollama.
It uses host networking to reach loopback services. On Windows it requires Linux
containers and Docker Desktop **4.34 or later**, with **Settings → Resources →
Network → Enable host networking** enabled; see
[Docker's host networking documentation](https://docs.docker.com/engine/network/drivers/host/).

Start native Ollama first. Create `.cache/huggingface` in the repository before
starting Compose, or set `HF_CACHE_DIR` to an existing writable cache to reuse
downloaded weights. On Linux, set `RENSHUU_CONTAINER_USER` to your `uid:gid` if
different from the default `1000:1000`; for example,
`export RENSHUU_CONTAINER_USER="$(id -u):$(id -g)"`.

```text
docker compose up -d --build
bun run dev:frontend
```

Do not start the native backend and container backend on the same port. Stop
containers with `docker compose down`. If Docker GPU support is configured,
apply `docker-compose.gpu.yml` as a second file to give ASR GPU access:

```text
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
```

Compose passes `OLLAMA_MODEL`, `OLLAMA_URL`, `VOICEVOX_URL`, and `ASR_MODEL` to the
backend. Set them in the shell, in Compose's `.env`, or pass
`docker compose --env-file .env.local ...`; Compose does not automatically read
`.env.local`. Keep the default loopback bind addresses. `scripts/dev_up.sh
--docker` starts the Compose services, waits for them, and then runs the
frontend; the Makefile provides convenience aliases on systems with Make installed.

## Data and licenses

The N5 and N4 grammar groups follow Jonathan Waller’s [Tanos JLPT lists](https://www.tanos.co.uk/jlpt/) (CC BY). The explanations and intermediate practice are original.

The vocabulary, kanji, decomposition, kanji-order, and stroke-order data in
`data/sources/` come from third-party open datasets: open-anki-jlpt-decks,
kanji-data (KANJIDIC2), krad-unicode (RADKFILE/KRADFILE), TopoKanji, KanjiVG,
and the Unicode Character Database. They keep their own licenses (MIT, CC BY,
CC BY-SA, and the Unicode License) and are not covered by
the license of this project's code. See
[`data/sources/NOTICE.md`](data/sources/NOTICE.md) for sources, licenses, and
changes, and [`data/sources/LICENSES/`](data/sources/LICENSES/) for license texts.
The app's Sources screen shows the same attributions.

The kanji and decomposition data use the KANJIDIC2 and RADKFILE/KRADFILE
dictionary files. These files are the property of the
[Electronic Dictionary Research and Development Group](https://www.edrdg.org/),
and are used in conformance with the Group's
[licence](https://www.edrdg.org/edrdg/licence.html). Stroke-order data is from
[KanjiVG](https://kanjivg.tagaini.net), copyright Ulrich Apel, CC BY-SA 3.0.
