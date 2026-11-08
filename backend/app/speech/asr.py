import ctypes
import importlib.util
import logging
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

logger = logging.getLogger(__name__)

# Default is large-v3, not kotoba-whisper: every kotoba *-faster CT2 release
# ships alignment_heads copied from the large-v3 teacher, referencing decoder
# layers the distilled model lacks; word_timestamps=True then corrupts the
# heap (segfault) on CPU and CUDA alike (verified 2026-07-23). Override with
# ASR_MODEL if a fixed checkpoint appears.
MODEL_ID = os.environ.get("ASR_MODEL", "large-v3")
_model = None
# transcribe() runs in run_in_threadpool, so two concurrent first requests
# could otherwise both load a multi-GB model.
_model_lock = threading.Lock()
# Windows removes search paths when these handles are closed or collected.
_dll_directory_handles = []
_cuda_libraries = []


class ASRError(Exception):
    pass


def _ffmpeg_executable():
    executable = shutil.which("ffmpeg")
    if executable:
        return executable
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError, OSError) as error:
        raise ASRError(
            "FFmpeg is unavailable. Run 'uv sync --frozen' in backend to install "
            "the bundled executable, or install FFmpeg on PATH.") from error


def to_wav16k(src, dst):
    executable = _ffmpeg_executable()
    try:
        proc = subprocess.run(
            [executable, "-y", "-i", str(src), "-ar", "16000", "-ac", "1", str(dst)],
            capture_output=True, timeout=20)
    except subprocess.TimeoutExpired as error:
        raise ASRError("FFmpeg timed out while converting audio; try a shorter recording.") from error
    except OSError as error:
        raise ASRError(
            "FFmpeg could not be started. Run 'uv sync --frozen' in backend or "
            "check the FFmpeg executable on PATH.") from error
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace")[-300:].strip()
        raise ASRError(f"FFmpeg could not convert the recording: {detail}")
    return dst


def _preload_cublas():
    # pip's CUDA wheels are outside the default loader search paths. Register
    # their Windows bin directory, or preload the Linux libraries globally.
    try:
        spec = importlib.util.find_spec("nvidia.cublas")
        if spec is None:
            logger.debug("No pip cuBLAS package found; using the system CUDA runtime.")
            return
        for root in spec.submodule_search_locations or []:
            if sys.platform == "win32":
                lib_dir = Path(root) / "bin"
                if not lib_dir.is_dir():
                    continue
                _dll_directory_handles.append(os.add_dll_directory(str(lib_dir)))
                patterns = ("cublasLt64_*.dll", "cublas64_*.dll")
                options = {}
            else:
                lib_dir = Path(root) / "lib"
                patterns = ("libcublasLt.so.*", "libcublas.so.*")
                options = {"mode": ctypes.RTLD_GLOBAL}
            for pattern in patterns:
                library = next(iter(sorted(lib_dir.glob(pattern))), None)
                if library is not None:
                    _cuda_libraries.append(ctypes.CDLL(str(library), **options))
    except (ImportError, OSError) as error:
        logger.warning("Could not preload pip cuBLAS libraries: %s. Trying system CUDA.", error)


def _get_model():
    global _model
    with _model_lock:
        if _model is None:
            _preload_cublas()
            try:
                from faster_whisper import WhisperModel
            except (ImportError, OSError) as error:
                raise ASRError(
                    "Speech recognition dependencies could not load. "
                    "Run 'uv sync --frozen' in backend.") from error
            try:
                _model = WhisperModel(MODEL_ID, device="cuda", compute_type="float16")
                logger.info("Speech recognition model %s loaded on CUDA (float16).", MODEL_ID)
            except (RuntimeError, OSError, ValueError) as error:
                logger.warning("CUDA speech recognition unavailable: %s. Falling back to CPU.", error)
                try:
                    _model = WhisperModel(MODEL_ID, device="cpu", compute_type="int8")
                except (RuntimeError, OSError, ValueError) as cpu_error:
                    logger.error("CPU speech recognition also failed: %s", cpu_error)
                    raise ASRError(
                        "Speech recognition could not load on CUDA or CPU. "
                        "Check the server logs, ASR_MODEL, and available memory.") from cpu_error
                logger.info("Speech recognition model %s loaded on CPU (int8).", MODEL_ID)
    return _model


def transcribe(wav_path):
    words, texts, logprobs = [], [], []
    try:
        segments, _info = _get_model().transcribe(
            str(wav_path), language="ja", word_timestamps=True)
        # faster-whisper runs inference lazily, when segments is iterated.
        for seg in segments:
            texts.append(seg.text)
            logprobs.append(seg.avg_logprob)
            for w in seg.words or []:
                words.append({"w": w.word, "start": round(w.start, 3),
                              "end": round(w.end, 3)})
    except (RuntimeError, OSError) as error:
        logger.exception("Speech recognition inference failed.")
        raise ASRError("Speech recognition failed; check the server logs and GPU memory.") from error
    text = "".join(texts).strip()
    low_confidence = (not text) or (logprobs and
                                    sum(logprobs) / len(logprobs) < -1.0)
    return {"text": text, "words": words, "low_confidence": bool(low_confidence)}
