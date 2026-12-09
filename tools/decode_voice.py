import sys,wave,json
from pathlib import Path
import os
os.umask(0o077)
if len(sys.argv)!=2: raise SystemExit("Usage: decode_voice.py PRIVATE_WORK_DIR")
import pilk
R=Path(sys.argv[1]).expanduser().resolve()
if Path(__file__).resolve().parents[1] in (R,*R.parents): raise SystemExit("Output must be outside this repository")
for f in (R/'audio').glob('*.silk'):
 p=f.with_suffix('.pcm');pilk.decode(str(f),str(p))
 with wave.open(str(f.with_suffix('.wav')),'wb') as w:
  w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(p.read_bytes())
print('decoded',len(list((R/'audio').glob('*.wav'))))
