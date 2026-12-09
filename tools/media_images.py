"""Decode explicit local image files. Keys must be supplied; never inspect accounts."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess

if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path

V2 = b"\x07\x08V2\x08\x07"
SIGNATURES = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a", b"RIFF", b"wxgf")
MAX_BYTES = 64 * 1024 * 1024


def known(data):
    return data.startswith(SIGNATURES)


def decode(data, aes_key=None, xor_key=None):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Image is empty or exceeds 64 MiB")
    if known(data):
        return data, "plain"
    if data.startswith(V2):
        if len(data) < 15 or aes_key is None or xor_key is None:
            raise ValueError("V2 requires a 16-byte AES key and an explicit XOR byte")
        if len(aes_key) != 16 or not 0 <= xor_key <= 255:
            raise ValueError("Invalid key size or XOR byte")
        from Crypto.Cipher import AES
        from Crypto.Util.Padding import unpad
        clear_count, xor_count = struct.unpack_from("<II", data, 6)
        encrypted_count = (clear_count // 16 + 1) * 16 if clear_count else 0
        if 15 + encrypted_count > len(data):
            raise ValueError("Truncated V2 AES block")
        tail = data[15 + encrypted_count:]
        if xor_count > len(tail):
            raise ValueError("Truncated V2 XOR tail")
        head = unpad(AES.new(aes_key, AES.MODE_ECB).decrypt(data[15:15+encrypted_count]), 16) if clear_count else b""
        if len(head) != clear_count:
            raise ValueError("V2 clear length mismatch")
        result = head + (tail[:-xor_count] if xor_count else tail)
        if xor_count:
            result += bytes(b ^ xor_key for b in tail[-xor_count:])
        if not known(result):
            raise ValueError("Decoded image signature was not recognized")
        return result, "v2"
    candidates = []
    for sig in SIGNATURES:
        key = data[0] ^ sig[0]
        if bytes(b ^ key for b in data[:len(sig)]) == sig:
            candidates.append((bytes(b ^ key for b in data), key))
    if not candidates:
        raise ValueError("Unsupported image format or incorrect key")
    return candidates[0][0], "legacy-xor"


def to_image(data, ffmpeg=None):
    from PIL import Image
    if data.startswith(b"wxgf"):
        if not ffmpeg:
            raise ValueError("WXGF/HEVC needs an explicit --ffmpeg executable")
        start = re.search(b"\x00\x00\x00\x01\x40|\x00\x00\x01\x40", data)
        if not start:
            raise ValueError("No supported HEVC stream found")
        result = subprocess.run([ffmpeg, "-v", "error", "-threads", "1", "-f", "hevc", "-i", "pipe:0",
                                 "-frames:v", "1", "-threads", "1", "-f", "image2pipe", "-vcodec", "png", "pipe:1"],
                                input=data[start.start():], capture_output=True, timeout=60, check=True)
        data = result.stdout
    im = Image.open(io.BytesIO(data))
    im.load()
    return im.convert("RGBA")


def contact_sheet(paths, destination):
    from PIL import Image, ImageDraw, ImageOps
    canvas = Image.new("RGB", (960, 340 * ((len(paths)+2)//3)), "white")
    draw = ImageDraw.Draw(canvas)
    for i, path in enumerate(paths):
        with Image.open(path) as original:
            thumb = ImageOps.contain(original.convert("RGB"), (304, 302))
        x, y = (i % 3)*320, (i//3)*340
        canvas.paste(thumb, (x+(320-thumb.width)//2, y+28))
        draw.text((x+8, y+8), f"#{int(path.stem)}", fill="black")
    canvas.save(destination)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="+")
    p.add_argument("--output", required=True)
    p.add_argument("--key-file", help="Private file containing exactly 16 raw AES key bytes")
    p.add_argument("--xor-key", type=int)
    p.add_argument("--ffmpeg")
    p.add_argument("--contact-sheet", action="store_true")
    args = p.parse_args()
    paths = [Path(v).expanduser().resolve(strict=True) for v in args.inputs]
    destination = output_path(args.output, [q.parent for q in paths])
    key = Path(args.key_file).expanduser().read_bytes() if args.key_file else None
    os.umask(0o077)
    destination.mkdir(parents=True, mode=0o700)
    manifest, ready = [], []
    for number, path in enumerate(paths, 1):
        record = {"index": number, "source": str(path), "status": "failed"}
        try:
            if path.stat().st_size > MAX_BYTES:
                raise ValueError("Input exceeds 64 MiB")
            data = path.read_bytes()
            record["source_sha256"] = hashlib.sha256(data).hexdigest()
            decoded, method = decode(data, key, args.xor_key)
            im = to_image(decoded, args.ffmpeg)
            target = destination / f"{number:05d}.png"
            im.save(target)
            ready.append(target)
            record.update(status="decoded", method=method, file=target.name, size=list(im.size),
                          output_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                          first_frame_only=True)
        except Exception as exc:
            # Never print a key, input content or a subprocess command.
            record["error"] = type(exc).__name__ if not isinstance(exc, ValueError) else str(exc)
        manifest.append(record)
    if args.contact_sheet:
        for start in range(0, len(ready), 12):
            contact_sheet(ready[start:start+12], destination / f"sheet-{start//12+1:03d}.jpg")
    (destination/"manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"Decoded {len(ready)}/{len(paths)} images; output is private local data")
    return 0 if len(ready) == len(paths) else 1


if __name__ == "__main__":
    raise SystemExit(main())
