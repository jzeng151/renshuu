import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import PackageNotFoundError, version
from io import TextIOWrapper
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def get_json(url):
    try:
        with urlopen(url, timeout=3) as response:
            return json.load(response), None
    except (URLError, OSError, ValueError) as error:
        return None, str(error)


def main():
    from app.speech.asr import ASRError, _ffmpeg_executable, _preload_cublas

    if sys.platform == "win32" and isinstance(sys.stdout, TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    failures = 0
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    if sys.version_info[:2] != (3, 12):
        print("MISSING: Python 3.12; run uv sync --directory backend --frozen.")
        failures += 1
    for package in ("fastapi", "uvicorn", "faster-whisper", "tzdata", "imageio-ffmpeg"):
        try:
            print(f"{package}: {version(package)}")
        except PackageNotFoundError:
            print(f"MISSING: {package}; run uv sync --directory backend --frozen.")
            failures += 1
    try:
        ZoneInfo("Asia/Tokyo")
        ZoneInfo("America/New_York")
        print("Timezones: ready")
    except ZoneInfoNotFoundError:
        print("MISSING: IANA timezone data")
        failures += 1
    try:
        ffmpeg = _ffmpeg_executable()
        result = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True, timeout=10, check=True)
        version_line = result.stdout.partition("\n")[0]
        print(f"FFmpeg: {ffmpeg}\n  {version_line}")
        _preload_cublas()
        import ctranslate2
        print(f"CUDA devices: {ctranslate2.get_cuda_device_count()} (transcription not exercised)")
    except (ASRError, ImportError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Speech dependency check failed: {error}")
        failures += 1
    ollama = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    voicevox = os.environ.get("VOICEVOX_URL", "http://localhost:50021").rstrip("/")
    with ThreadPoolExecutor(max_workers=2) as pool:
        checks = list(pool.map(get_json, [f"{ollama}/api/tags", f"{voicevox}/version"]))
    models, error = checks[0]
    if error:
        print(f"UNAVAILABLE: Ollama at {ollama}: {error}")
        failures += 1
    else:
        names = [model.get("name", "") for model in models.get("models", [])]
        desired = os.environ.get("OLLAMA_MODEL", "qwen3:32b")
        print(f"Ollama: ready; models: {', '.join(names) or '(none)'}")
        if desired not in names and f"{desired}:latest" not in names:
            print(f"MISSING: configured conversation model {desired}")
            failures += 1
    tts_version, error = checks[1]
    if error:
        print(f"UNAVAILABLE: VOICEVOX at {voicevox}: {error}")
        failures += 1
    else:
        print(f"VOICEVOX: ready (version {tts_version})")
    print(f"ASR model: {os.environ.get('ASR_MODEL', 'large-v3')} (loaded on first transcription)")
    print("Ready." if not failures else f"{failures} prerequisite/service check(s) need attention.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
