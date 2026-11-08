import httpx
import pytest
from pathlib import Path
from app.speech.tts import TTSClient, TTSUnavailable, cache_path


def test_cache_path_is_deterministic(tmp_path):
    a = cache_path(tmp_path, "こんにちは", speaker=1, speed=1.0)
    b = cache_path(tmp_path, "こんにちは", speaker=1, speed=1.0)
    c = cache_path(tmp_path, "こんにちは", speaker=1, speed=0.8)
    assert a == b and a != c and a.suffix == ".wav"


@pytest.mark.anyio
async def test_synth_writes_cache_and_reuses(tmp_path):
    calls = {"n": 0}
    def handler(request):
        calls["n"] += 1
        if request.url.path == "/audio_query":
            return httpx.Response(200, json={"accent_phrases": [], "speedScale": 1.0})
        return httpx.Response(200, content=b"RIFFfakewav")
    client = TTSClient(base_url="http://test", cache_dir=tmp_path,
                       transport=httpx.MockTransport(handler))
    p1 = await client.synth("こんにちは", speaker=1, speed=1.0)
    p2 = await client.synth("こんにちは", speaker=1, speed=1.0)
    assert p1 == p2 and Path(p1).read_bytes() == b"RIFFfakewav"
    assert calls["n"] == 2  # query + synthesis once; second call served from cache


@pytest.mark.anyio
async def test_cache_evicts_old_files(tmp_path):
    def handler(request):
        if request.url.path == "/audio_query":
            return httpx.Response(200, json={"speedScale": 1.0})
        return httpx.Response(200, content=b"RIFFfakewav")
    client = TTSClient(base_url="http://test", cache_dir=tmp_path,
                       transport=httpx.MockTransport(handler), max_cache_files=2)
    for text in ("one", "two", "three"):
        latest = await client.synth(text)
    assert latest.exists() and len(list(tmp_path.glob("*.wav"))) == 2


@pytest.mark.anyio
async def test_engine_down_raises(tmp_path):
    def handler(request):
        raise httpx.ConnectError("refused")
    client = TTSClient(base_url="http://test", cache_dir=tmp_path,
                       transport=httpx.MockTransport(handler))
    with pytest.raises(TTSUnavailable):
        await client.synth("こんにちは", speaker=1, speed=1.0)


@pytest.mark.anyio
async def test_speakers_are_flattened_for_the_ui(tmp_path):
    def handler(request):
        return httpx.Response(200, json=[
            {"name": "四国めたん", "styles": [{"name": "ノーマル", "id": 2}]},
            {"name": "ずんだもん", "styles": [{"name": "ノーマル", "id": 3}]},
        ])
    client = TTSClient(base_url="http://test", cache_dir=tmp_path,
                       transport=httpx.MockTransport(handler))
    assert await client.speakers() == [
        {"id": 2, "name": "四国めたん", "style": "ノーマル"},
        {"id": 3, "name": "ずんだもん", "style": "ノーマル"},
    ]


def test_default_cache_is_repo_root_data():
    from app.speech.tts import DEFAULT_CACHE
    repo_root = Path(__file__).resolve().parents[2]
    assert DEFAULT_CACHE == repo_root / "data" / "tts_cache"
