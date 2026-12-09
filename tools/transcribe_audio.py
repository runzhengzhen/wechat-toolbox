"""Transcribe explicit WAV files using an already downloaded local MLX Whisper model."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import wave
import struct
import zipfile

if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path


def read_wav(path):
    import numpy as np
    from scipy.signal import resample_poly
    with wave.open(str(path), "rb") as stream:
        channels, width, rate, frames = stream.getnchannels(), stream.getsampwidth(), stream.getframerate(), stream.getnframes()
        if width != 2 or channels not in (1, 2) or rate < 8000 or rate > 192000 or frames > rate * 3600:
            raise ValueError("Expected mono/stereo 16-bit PCM WAV, 8–192 kHz, up to one hour")
        raw = stream.readframes(frames)
        if len(raw) != frames * width * channels or not raw:
            raise ValueError("WAV payload is empty or truncated")
        audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    if channels == 2:
        audio = audio.reshape(-1, 2).mean(axis=1)
    if rate != 16000:
        divisor = math.gcd(rate, 16000)
        audio = resample_poly(audio, 16000//divisor, rate//divisor).astype(np.float32)
    return audio


def validate_model(model):
    """Reject missing/truncated downloads before importing MLX or creating output."""
    if not model.is_dir() or not (model/"config.json").is_file():
        raise ValueError("Local model directory must contain config.json")
    try:
        config = json.loads((model/"config.json").read_text())
    except (ValueError, OSError) as exc:
        raise ValueError("Model config is unreadable or incomplete") from exc
    if not isinstance(config, dict) or not config:
        raise ValueError("Model config must be a nonempty JSON object")
    # Match MLX Whisper's weight-file precedence.
    safe, npz = model/"weights.safetensors", model/"weights.npz"
    if safe.is_file():
        try:
            size = safe.stat().st_size
            with safe.open("rb") as handle:
                prefix = handle.read(8)
                if len(prefix) != 8:raise ValueError("missing header")
                length = struct.unpack("<Q", prefix)[0]
                if length > 16*1024*1024 or length > size-8:raise ValueError("truncated header")
                header = json.loads(handle.read(length))
            tensors = [v for k,v in header.items() if k != "__metadata__"]
            if not tensors:raise ValueError("no tensors")
            for tensor in tensors:
                start, end = tensor["data_offsets"]
                if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start <= end <= size-8-length:
                    raise ValueError("truncated tensor")
        except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError("Local safetensors weights are incomplete or invalid") from exc
        return [model/"config.json", safe]
    if not npz.is_file():
        raise ValueError("Local model requires weights.npz or weights.safetensors; download fragments do not count")
    try:
        with zipfile.ZipFile(npz) as archive:
            if not archive.namelist() or archive.testzip() is not None:
                raise ValueError("invalid archive")
    except (OSError, zipfile.BadZipFile, ValueError) as exc:
        raise ValueError("Local NPZ model weights are incomplete or corrupt; finish the download first") from exc
    return [model/"config.json", npz]


def model_digest(model):
    digest = hashlib.sha256()
    for path in validate_model(model):
        if path.is_file():
            digest.update(str(path.relative_to(model)).encode())
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024*1024), b""):
                    digest.update(chunk)
    return digest.hexdigest()


def cache_key(path, fingerprint, language, prompt):
    return hashlib.sha256(json.dumps([hashlib.sha256(path.read_bytes()).hexdigest(), fingerprint, language, prompt], ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="+")
    p.add_argument("--model", required=True, help="Existing local model directory; no hub identifier")
    p.add_argument("--language", default="zh")
    p.add_argument("--prompt", default="")
    p.add_argument("--output", required=True)
    p.add_argument("--resume", help="An existing transcript JSON to reuse when file, model and settings match")
    args = p.parse_args()
    model = Path(args.model).expanduser().resolve()
    try:
        validate_model(model)
    except ValueError as exc:
        p.error(str(exc))
    paths = [Path(v).expanduser().resolve(strict=True) for v in args.inputs]
    destination = output_path(args.output, [model, *[q.parent for q in paths]])
    fingerprint = model_digest(model)
    cache = {}
    if args.resume:
        old = json.loads(Path(args.resume).read_text())
        cache = {r["cache_key"]: r for r in old["items"] if r.get("status") == "machine_transcribed"}
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        import mlx_whisper
    except (ImportError, OSError, RuntimeError) as exc:
        p.error("MLX Whisper is unavailable; check Apple Silicon/macOS, optional ASR dependencies and Metal device access")
    os.umask(0o077)
    destination.mkdir(parents=True, mode=0o700)
    records = []
    for path in paths:
        key = cache_key(path, fingerprint, args.language, args.prompt)
        row = {"source": str(path), "cache_key": key, "status": "failed"}
        try:
            if key in cache:
                row.update(cache[key], source=str(path), reused=True)
            else:
                result = mlx_whisper.transcribe(read_wav(path), path_or_hf_repo=str(model),
                    language=args.language, initial_prompt=args.prompt, temperature=0,
                    condition_on_previous_text=False, verbose=False)
                row.update(status="machine_transcribed", text=result["text"].strip(),
                           segments=result.get("segments", []), note="机器转写，未逐字人工核听")
        except Exception as exc:
            row["error"] = type(exc).__name__
        records.append(row)
        temp = destination/"transcripts.tmp"
        temp.write_text(json.dumps({"model_sha256": fingerprint, "language": args.language,
                                   "prompt": args.prompt, "items": records}, ensure_ascii=False, indent=2))
        temp.replace(destination/"transcripts.json")
        print(f"Processed {len(records)}/{len(paths)}: {row['status']}", flush=True)
    return int(any(row["status"] == "failed" for row in records))


if __name__ == "__main__":
    raise SystemExit(main())
