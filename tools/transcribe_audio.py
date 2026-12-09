"""Transcribe explicit WAV files using an already downloaded local MLX Whisper model."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import wave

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
        audio = np.frombuffer(stream.readframes(frames), dtype="<i2").astype(np.float32) / 32768
    if channels == 2:
        audio = audio.reshape(-1, 2).mean(axis=1)
    if rate != 16000:
        divisor = math.gcd(rate, 16000)
        audio = resample_poly(audio, 16000//divisor, rate//divisor).astype(np.float32)
    return audio


def model_digest(model):
    digest = hashlib.sha256()
    for path in sorted(model.rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(model)).encode())
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024*1024), b""):
                    digest.update(chunk)
    return digest.hexdigest()


def cache_key(path, fingerprint, language, prompt):
    return hashlib.sha256((hashlib.sha256(path.read_bytes()).hexdigest()+fingerprint+language+prompt).encode()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="+")
    p.add_argument("--model", required=True, help="Existing local model directory; no hub identifier")
    p.add_argument("--language", default="zh")
    p.add_argument("--prompt", default="")
    p.add_argument("--output", required=True)
    p.add_argument("--resume", help="An existing transcript JSON to reuse when file, model and settings match")
    args = p.parse_args()
    model = Path(args.model).expanduser().resolve(strict=True)
    if not model.is_dir() or not (model/"config.json").is_file() or not any(model.glob("weights.*")):
        p.error("--model must contain config.json and local weights")
    paths = [Path(v).expanduser().resolve(strict=True) for v in args.inputs]
    destination = output_path(args.output, [model, *[q.parent for q in paths]])
    fingerprint = model_digest(model)
    cache = {}
    if args.resume:
        old = json.loads(Path(args.resume).read_text())
        cache = {r["cache_key"]: r for r in old["items"] if r.get("status") == "machine_transcribed"}
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import mlx_whisper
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
