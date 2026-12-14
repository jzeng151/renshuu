from __future__ import annotations

import argparse
import hashlib
import io
import json
import statistics
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class RecognitionSample(TypedDict):
    row_index: int
    audio_sha256: str
    reference: str
    prediction: dict[str, object]
    audio_s: float
    wall_s: float
    real_time_factor: float
    edit_distance: int
    reference_chars: int


class SynthesisSample(TypedDict):
    text: str
    wav_file: str
    synthesis_s: float
    audio_s: float
    first_request: bool
    roundtrip_prediction: str
    roundtrip_edits: int
    reference_chars: int


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKC', text)
                   if not c.isspace() and unicodedata.category(c)[0] not in 'PZ')


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        next_row = [i]
        for j, right in enumerate(b, 1):
            next_row.append(min(next_row[-1] + 1, row[j] + 1,
                                row[j - 1] + (left != right)))
        row = next_row
    return row[-1]


def fetch(url, payload=None):
    body = json.dumps(payload).encode('utf-8') if payload is not None else None
    request = urllib.request.Request(url, data=body,
        headers={'Content-Type': 'application/json'} if body is not None else {})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--rows', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--voicevox', default='http://127.0.0.1:50021')
    parser.add_argument('--speaker', type=int, default=1)
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    rows = json.loads(args.rows.read_text(encoding='utf-8-sig'))['rows']
    asr_samples: list[RecognitionSample] = []
    tts_samples: list[SynthesisSample] = []
    result: dict[str, object] = {
        'scope': 'Small deterministic smoke sample, not full-corpus performance or learner-accent validation.',
        'source': 'https://huggingface.co/datasets/japanese-asr/ja_asr.jsut_basic5000',
        'original_corpus': 'https://sites.google.com/site/shinnosuketakamichi/publication/jsut',
        'citation': 'Sonobe, Takamichi, Saruwatari (2017), JSUT corpus, arXiv:1711.00354',
        'selection': 'First 12 rows of test split, fixed order; one native female reader.',
        'normalization': 'NFKC; remove whitespace and Unicode punctuation/separators; kanji and kana differences still count.',
        'asr': asr_samples, 'tts': tts_samples,
    }
    for row in rows:
        path = args.cache / f"jsut-{row['row_idx']:04d}.wav"
        if not path.exists():
            path.write_bytes(fetch(row['row']['audio'][0]['src']))
    from app.speech import asr
    started = time.perf_counter()
    model = asr._get_model()
    result['model'] = asr.MODEL_ID
    result['model_load_s'] = time.perf_counter() - started
    result['device'] = str(model.model.device)
    result['compute_type'] = str(model.model.compute_type)
    warmup = time.perf_counter()
    asr.transcribe(args.cache / f"jsut-{rows[0]['row_idx']:04d}.wav")
    result['asr_warmup_s'] = time.perf_counter() - warmup
    for row in rows:
        path = args.cache / f"jsut-{row['row_idx']:04d}.wav"
        with wave.open(str(path)) as wav:
            duration = wav.getnframes() / wav.getframerate()
        started = time.perf_counter()
        prediction = asr.transcribe(path)
        elapsed = time.perf_counter() - started
        reference = row['row']['transcription']
        edits = distance(normalize(reference), normalize(prediction['text']))
        asr_samples.append({
            'row_index': row['row_idx'], 'audio_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'reference': reference, 'prediction': prediction, 'audio_s': duration,
            'wall_s': elapsed, 'real_time_factor': elapsed / duration,
            'edit_distance': edits, 'reference_chars': len(normalize(reference)),
        })
        save(args.output, result)
        print(f"ASR {row['row_idx']:02d}: {elapsed:.2f}s, edits {edits}", flush=True)
    speakers = json.loads(fetch(args.voicevox + '/speakers'))
    result['tts_engine_version'] = json.loads(fetch(args.voicevox + '/version'))
    result['tts_voice'] = next(({'speaker': s['name'], 'style': style['name'], 'id': style['id']}
        for s in speakers for style in s['styles'] if style['id'] == args.speaker), None)
    if result['tts_voice'] is None:
        raise ValueError('Requested VOICEVOX speaker ID does not exist.')
    texts = [
        'こんにちは。今日は何をしましたか。',
        'そうなんだ。それで、どうなったの？',
        'もう一度、ゆっくり言ってもらえますか。',
        '明日は午後三時に駅で会おう。',
        'この電車は新宿に行きますか。',
        '昨日は映画を見て、友達とご飯を食べたよ。',
    ]
    for i, text in enumerate(texts):
        started = time.perf_counter()
        query_url = args.voicevox + '/audio_query?' + urllib.parse.urlencode({'text': text, 'speaker': args.speaker})
        query = json.loads(fetch(query_url, {}))
        query['speedScale'] = 1.0
        audio = fetch(args.voicevox + f'/synthesis?speaker={args.speaker}', query)
        elapsed = time.perf_counter() - started
        path = args.cache / f'voicevox-{i:02d}.wav'
        path.write_bytes(audio)
        with wave.open(io.BytesIO(audio)) as wav:
            duration = wav.getnframes() / wav.getframerate()
        prediction = asr.transcribe(path)
        tts_samples.append({
            'text': text, 'wav_file': str(path.resolve()), 'synthesis_s': elapsed,
            'audio_s': duration, 'first_request': i == 0,
            'roundtrip_prediction': prediction['text'],
            'roundtrip_edits': distance(normalize(text), normalize(prediction['text'])),
            'reference_chars': len(normalize(text)),
        })
        save(args.output, result)
        print(f'TTS {i}: {elapsed:.2f}s for {duration:.2f}s audio', flush=True)
    result['summary'] = {
        'asr_samples': len(asr_samples),
        'asr_cer': sum(x['edit_distance'] for x in asr_samples) / sum(x['reference_chars'] for x in asr_samples),
        'asr_total_audio_s': sum(x['audio_s'] for x in asr_samples),
        'asr_total_processing_s': sum(x['wall_s'] for x in asr_samples),
        'asr_median_s': statistics.median(x['wall_s'] for x in asr_samples),
        'tts_samples': len(tts_samples),
        'tts_warm_median_s': statistics.median(x['synthesis_s'] for x in tts_samples[1:]),
        'tts_roundtrip_cer': sum(x['roundtrip_edits'] for x in tts_samples) / sum(x['reference_chars'] for x in tts_samples),
        'tts_caveat': 'Roundtrip recognition is an intelligibility smoke test; it does not establish pitch accent, prosody, or human naturalness.',
    }
    save(args.output, result)
    print(json.dumps(result['summary'], ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
