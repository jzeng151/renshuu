import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import wave
import pytest
from app.speech import asr


def make_tone_webm(path):
    subprocess.run(
        [asr._ffmpeg_executable(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
         "-c:a", "libopus", str(path)],
        check=True, capture_output=True)


def test_to_wav16k_converts(tmp_path):
    src = tmp_path / "in.webm"
    make_tone_webm(src)
    wav = asr.to_wav16k(src, tmp_path / "out.wav")
    with wave.open(str(wav)) as audio:
        assert audio.getframerate() == 16000
        assert audio.getnchannels() == 1
        assert audio.getnframes() > 0


def test_ffmpeg_prefers_system_executable(monkeypatch):
    monkeypatch.setattr(asr.shutil, "which", lambda name: "/system/ffmpeg")
    bundled = Mock(side_effect=AssertionError("Bundled executable should not be consulted"))
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", SimpleNamespace(get_ffmpeg_exe=bundled))
    assert asr._ffmpeg_executable() == "/system/ffmpeg"


def test_ffmpeg_uses_bundled_executable_without_path(tmp_path, monkeypatch):
    monkeypatch.setattr(asr.shutil, "which", lambda name: None)
    # Exercise the actual bundled binary, including Windows paths with spaces.
    src = tmp_path / "recorded audio.webm"
    make_tone_webm(src)
    wav = asr.to_wav16k(src, tmp_path / "converted audio.wav")
    with wave.open(str(wav)) as audio:
        assert audio.getframerate() == 16000
        assert audio.getnchannels() == 1


def test_ffmpeg_missing_has_install_guidance(monkeypatch):
    monkeypatch.setattr(asr.shutil, "which", lambda name: None)
    bundled = Mock(side_effect=RuntimeError("No ffmpeg executable found"))
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", SimpleNamespace(get_ffmpeg_exe=bundled))
    with pytest.raises(asr.ASRError, match="uv sync --frozen"):
        asr._ffmpeg_executable()


def test_ffmpeg_launch_failure_is_controlled(tmp_path, monkeypatch):
    monkeypatch.setattr(asr, "_ffmpeg_executable", lambda: "missing-ffmpeg")
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=FileNotFoundError("missing")))
    with pytest.raises(asr.ASRError, match="could not be started"):
        asr.to_wav16k(tmp_path / "in.webm", tmp_path / "out.wav")


def test_to_wav16k_bad_input_raises(tmp_path):
    src = tmp_path / "junk.webm"
    src.write_bytes(b"not audio")
    with pytest.raises(asr.ASRError):
        asr.to_wav16k(src, tmp_path / "out.wav")


def test_to_wav16k_timeout_is_controlled(tmp_path, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(asr.ASRError, match="timed out"):
        asr.to_wav16k(tmp_path / "in.webm", tmp_path / "out.wav")


def test_model_is_lazy():
    assert asr._model is None  # importing the module must not load weights


@pytest.mark.parametrize("platform,subdirectory,filenames", [
    ("win32", "bin", ["cublasLt64_12.dll", "cublas64_12.dll"]),
    ("linux", "lib", ["libcublasLt.so.12", "libcublas.so.12"]),
])
def test_preload_cublas_loads_dependencies_in_order(
        tmp_path, monkeypatch, platform, subdirectory, filenames):
    package_dir = tmp_path / "nvidia" / "cublas"
    lib_dir = package_dir / subdirectory
    lib_dir.mkdir(parents=True)
    for filename in filenames:
        (lib_dir / filename).touch()
    monkeypatch.setattr(asr.sys, "platform", platform)
    monkeypatch.setattr(asr.importlib.util, "find_spec",
                        lambda name: SimpleNamespace(submodule_search_locations=[str(package_dir)]))
    handles, libraries, loaded = [], [], []
    monkeypatch.setattr(asr, "_dll_directory_handles", handles)
    monkeypatch.setattr(asr, "_cuda_libraries", libraries)
    handle = object()
    add_dir = Mock(return_value=handle)
    monkeypatch.setattr(asr.os, "add_dll_directory", add_dir, raising=False)
    monkeypatch.setattr(asr.ctypes, "RTLD_GLOBAL", 256, raising=False)

    def load(path, **kwargs):
        loaded.append((Path(path).name, kwargs))
        return path

    monkeypatch.setattr(asr.ctypes, "CDLL", load)
    asr._preload_cublas()
    assert [name for name, options in loaded] == filenames
    assert len(libraries) == 2
    if platform == "win32":
        add_dir.assert_called_once_with(str(lib_dir))
        assert handles == [handle]
        assert all(options == {} for name, options in loaded)
    else:
        add_dir.assert_not_called()
        assert all(options == {"mode": 256} for name, options in loaded)


def test_model_cuda_failure_logs_cpu_fallback(monkeypatch, caplog):
    cpu_model = object()
    factory = Mock(side_effect=[RuntimeError("CUDA DLL missing"), cpu_model])
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=factory))
    monkeypatch.setattr(asr, "_preload_cublas", lambda: None)
    monkeypatch.setattr(asr, "_model", None)
    with caplog.at_level("INFO", logger=asr.__name__):
        assert asr._get_model() is cpu_model
        assert asr._get_model() is cpu_model
    assert factory.call_count == 2
    assert factory.call_args_list[0].kwargs == {"device": "cuda", "compute_type": "float16"}
    assert factory.call_args_list[1].kwargs == {"device": "cpu", "compute_type": "int8"}
    assert "CUDA DLL missing" in caplog.text
    assert "loaded on CPU" in caplog.text


def test_model_load_failure_is_controlled(monkeypatch):
    factory = Mock(side_effect=RuntimeError("out of memory"))
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=factory))
    monkeypatch.setattr(asr, "_preload_cublas", lambda: None)
    monkeypatch.setattr(asr, "_model", None)
    with pytest.raises(asr.ASRError, match="could not load on CUDA or CPU"):
        asr._get_model()


@pytest.mark.parametrize("deferred", [False, True])
def test_transcribe_backend_failure_is_controlled(monkeypatch, deferred):
    def fail():
        yield from ()
        raise RuntimeError("CUDA inference failed")

    transcribe = Mock(return_value=(fail(), None)) if deferred else Mock(
        side_effect=RuntimeError("CUDA inference failed"))
    monkeypatch.setattr(asr, "_get_model", lambda: SimpleNamespace(transcribe=transcribe))
    with pytest.raises(asr.ASRError, match="Speech recognition failed"):
        asr.transcribe("recording.wav")


def test_transcribe_does_not_mask_programming_errors(monkeypatch):
    model = SimpleNamespace(transcribe=Mock(side_effect=TypeError("invalid invocation")))
    monkeypatch.setattr(asr, "_get_model", lambda: model)
    with pytest.raises(TypeError, match="invalid invocation"):
        asr.transcribe("recording.wav")
