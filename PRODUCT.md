# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

One person: an adult self-directed learner of Japanese, lower-intermediate. Solid
kana, spoken vocabulary around N4-N3, zero kanji at the start, and cannot yet hold
a conversation. Single-user by design; no auth, no accounts, no multi-tenancy.

Primary scene (confirmed): at the desktop machine, where the microphone and the
local GPU are. Phone over LAN is a secondary convenience for reviews away from the
desk. Session time of day is not fixed, so the product is used in both bright and
dim conditions.

## Product Purpose

Take that one learner to real conversational ability in Japanese, building kanji
from scratch alongside. It exists because commercial apps train recognition
knowledge that does not transfer to speaking (Loewen et al. 2019, ReCALL 31(3),
consistent with the owner's own Duolingo experience).

Success is measured inside the app as a fluency trend computed from the learner's
own recorded speech: speech rate in morae/min, mid-clause pauses/min, and
self-repairs, over rolling 4-week windows. A secondary measure is growth in
the FSRS known set across vocab, kanji, and grammar. Conversation self-checks
track whether the learner reports accomplishing each task without help, with
help, or not yet. They are separate from grading and the FSRS known set.

## Positioning

Generated Japanese is checked with fugashi/UniDic against the learner's
FSRS-derived recognition vocabulary plus the session's explicit practice targets.
The targets are 98% coverage for listening passages and 95% for conversation.
After two unsuccessful rewrites, conversation uses a pre-authored line and
focused listening replays the lesson examples. Untargeted passages may instead
be shown with a difficulty warning. Everything runs locally: LLM, speech
recognition, and speech synthesis.

## Operating Context

A 40-minute daily session in four roughly equal blocks (a 20-minute session halves
each): deliberate study (scenario words, SRS reviews and kanji lessons), input (a generated
passage at >= 98% known-word coverage, read aloud), conversation (a task-based
scenario with push-to-talk), and fluency (a 4/3/2 shrinking-timer retell at
120/90/60 seconds). Deliberate study is capped at its quarter and is the first
block cut when time is short, never the last.

All model services are local and time-boxed so a hung service degrades rather than
freezes a session: Ollama (`qwen3:32b`) 30s, faster-whisper ASR 20s, VOICEVOX TTS
10s. Measured reality: the LLM spills to CPU on a 24GB card and takes roughly
17-25s per grading call, so waiting is a normal, visible part of using this app.

## Capabilities and Constraints

Confirmed and built: first-run kana check with a drill for weak rows; adaptive
yes/no vocab placement presented as audio plus kana, never kanji, with pseudoword
traps that flag inflated self-assessment. Placement estimates are separate from
verified answers: only confirmed words seed new recognition cards. Other features
include short, level-based word lessons from the imported deck, contextual
grammar exercises with explanations, an FSRS review queue across vocab, kanji,
grammar, and components, with separate recognition and production directions;
kanji lessons in TopoKanji order with KanjiVG stroke-order animation, component
then kanji then unlocked vocabulary; kanji pace 3-15/day with a projected
review-load preview; generated input passages behind the coverage gate;
task-based conversation in text or push-to-talk voice across casual, polite, and
keigo registers, with a weekly register mix; post-conversation grading that emits
lexical, grammar, and register errors and feeds accepted corrections back into SRS
as corrected-phrase recall cards with an immediate self-check; fluency metrics from ASR word timestamps; a
dashboard; a dedicated sources and attribution screen.

Adaptive furigana is a derived rule, not a stored field: at render time any word
containing a kanji whose recognition state is below the known threshold takes ruby
over the whole word; otherwise it renders bare.

Constraints: offline-capable and local-only; no network dependency at use time; a
single SQLite file; degraded paths are first-class, because Ollama, VOICEVOX, or
the microphone can each be unavailable and the session must still run.

Undecided and deliberately not invented: the VOICEVOX speaker is chosen at first
run by listening to candidates; `KNOWN_STABILITY_DAYS` (14) is to be tuned after
two weeks of real use.

## Brand Commitments

Working name: renshuu (練習, "practice"), currently the repository name only. It is
not a registered or defended mark, and an unrelated public product uses the same
name; nothing in the interface depends on it today.

Binding, confirmed by the owner: no gamification, ever. XP, streaks, badges,
mascots, celebration confetti, and combo counters are explicit non-metrics in the
spec and must not return as visual devices. Japanese interface text and the
conversation partner's lines are not frozen and may be revised.

## Evidence on Hand

Real, in the repository: 8,034 imported vocabulary entries across N5-N1;
2,211 kanji with meanings, readings, and stroke counts; 253 krad components;
6,702 KanjiVG stroke-order SVGs; ten authored conversation scenarios with personas
and fallback lines; 60 scenario expressions (44 supplemental entries);
24 seeded N5/N4 grammar groups and six N3 practice notes; a 20-transcript grader eval
set with planted errors.

Measured, not estimated: the grader eval gate passed on 2026-07-24 at an 80%
lexical catch rate with 0.03 false flags per transcript.

There are no customers, no testimonials, no pricing, and no benchmarks against
other products. None may be invented.

## Product Principles

1. Measured speech is the only headline metric. If a number is celebrated in this
   interface, it is derived from the learner's own recorded voice.
2. Introduce unfamiliar words deliberately. Allow them in practice without
   counting exposure as mastery, and make the coverage check visible.
3. Degrade honestly and visibly. When a local model is down or a gate is missed,
   say so in place and keep the session running.
4. Deliberate study is capped, not maximized. The interface must never make drilling
   feel like the point; speaking is the point.
5. No streaks, no XP, no mascots. Motivation comes from audible progress.

## Accessibility & Inclusion

Japanese text needs `lang="ja"` for correct font selection and ruby rendering.
Furigana must remain legible at the size the ruby is rendered, since it is the
mechanism that makes unknown kanji readable at all. The product is used in both
bright and dim conditions, so light and dark must each be designed and legible,
not one auto-inverted from the other.
