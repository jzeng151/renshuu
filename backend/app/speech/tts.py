import hashlib
import os
from pathlib import Path

import httpx

DEFAULT_BASE = os.environ.get("VOICEVOX_URL", "http://localhost:50021")
DEFAULT_CACHE = Path(__file__).resolve().parents[3] / "data" / "tts_cache"
TIMEOUT_S = 10.0
DEFAULT_MAX_CACHE_FILES = int(os.environ.get("TTS_MAX_CACHE_FILES", "512"))


class TTSUnavailable(Exception):
    pass


def cache_path(cache_dir, text, speaker, speed):
    key = hashlib.sha256(f"{speaker}|{speed}|{text}".encode()).hexdigest()[:24]
    return Path(cache_dir) / f"{key}.wav"


class TTSClient:
    def __init__(self, base_url=DEFAULT_BASE, cache_dir=DEFAULT_CACHE, transport=None,
                 max_cache_files=DEFAULT_MAX_CACHE_FILES):
        if max_cache_files <= 0:
            raise ValueError("max_cache_files must be positive")
        self.cache_dir = Path(cache_dir)
        self.max_cache_files = max_cache_files
        self._http = httpx.AsyncClient(base_url=base_url, timeout=TIMEOUT_S,
                                       transport=transport)

    async def synth(self, text, speaker=1, speed=1.0):
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        out = cache_path(self.cache_dir, text, speaker, speed)
        if out.exists():
            return out
        try:
            q = await self._http.post("/audio_query",
                                      params={"text": text, "speaker": speaker})
            q.raise_for_status()
            query = q.json()
            query["speedScale"] = speed
            s = await self._http.post("/synthesis", params={"speaker": speaker},
                                      json=query)
            s.raise_for_status()
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            raise TTSUnavailable(str(e))
        out.write_bytes(s.content)
        cached = []
        for path in self.cache_dir.glob("*.wav"):
            try:
                if path != out:
                    cached.append((path.stat().st_mtime_ns, path))
            except FileNotFoundError:
                pass
        for _, old in sorted(cached)[:max(0, len(cached) + 1 - self.max_cache_files)]:
            old.unlink(missing_ok=True)
        return out

    async def speakers(self):
        try:
            response = await self._http.get("/speakers")
            response.raise_for_status()
            return [{"id": style["id"], "name": speaker["name"],
                     "style": style["name"]}
                    for speaker in response.json() for style in speaker["styles"]]
        except (httpx.TransportError, httpx.HTTPStatusError, KeyError, TypeError):
            raise TTSUnavailable("could not load speakers")

    async def aclose(self):
        await self._http.aclose()
