"""Python wrapper around the TinyASR C library (include/tinyasr.h). Run setup.sh first to build it."""
import ctypes, json
from pathlib import Path
import numpy as np

BUILD = Path(__file__).resolve().parent / "build"
P, S = ctypes.c_void_p, ctypes.c_char_p


class TinyASR:
    """Whole-file recognition on CPU. Audio: mono float32, 16 kHz, in [-1, 1]."""

    def __init__(self, lang="ar-DZ", model=BUILD / "ar.tzf", vad=BUILD / "silero_vad.onnx", beam=4, threads=4):
        lib = self.lib = ctypes.CDLL(str(BUILD / "libtinyasr.so"))
        for name, res, args in [
            ("tinyasr_load_file", P, [S, S, ctypes.c_char_p, ctypes.c_size_t]),
            ("tinyasr_set_threads", None, [P, ctypes.c_uint32]),
            ("tinyasr_lang_count", ctypes.c_uint32, [P]),
            ("tinyasr_lang", S, [P, ctypes.c_uint32]),
            ("tinyasr_file_new", P, [P, S, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]),
            ("tinyasr_file_push", None, [P, ctypes.POINTER(ctypes.c_float), ctypes.c_size_t]),
            ("tinyasr_file_finish", None, [P]),
            ("tinyasr_file_next", S, [P]),
            ("tinyasr_file_free", None, [P]),
            ("tinyasr_free", None, [P]),
        ]:
            fn = getattr(lib, name)
            fn.restype, fn.argtypes = res, args
        self.err = ctypes.create_string_buffer(512)
        self.m = lib.tinyasr_load_file(str(model).encode(), str(vad).encode(), self.err, len(self.err))
        if not self.m:
            raise RuntimeError(f"tinyasr_load_file: {self.err.value.decode()}")
        lib.tinyasr_set_threads(self.m, threads)
        self.langs = [lib.tinyasr_lang(self.m, i).decode() for i in range(lib.tinyasr_lang_count(self.m))]
        self.lang, self.beam = lang.encode(), beam

    def transcribe(self, wav):
        lib = self.lib
        f = lib.tinyasr_file_new(self.m, self.lang, self.beam, self.err, len(self.err))
        if not f:
            raise RuntimeError(f"tinyasr_file_new: {self.err.value.decode()} (model has {self.langs})")
        try:
            pcm = np.ascontiguousarray(wav, dtype=np.float32)
            lib.tinyasr_file_push(f, pcm.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), len(pcm))
            lib.tinyasr_file_finish(f)
            pieces = []
            while (out := lib.tinyasr_file_next(f)) is not None:
                pieces += [p["text"] for p in json.loads(out)]
            return " ".join(pieces)
        finally:
            lib.tinyasr_file_free(f)

    def close(self):
        self.lib.tinyasr_free(self.m)
        self.m = None
