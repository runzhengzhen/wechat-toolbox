"""Find unverified Zstandard text candidates in explicit decrypted static snapshots."""
import argparse
import json
import mmap
import os
from pathlib import Path
import zstandard
if __package__:
    from .editorial_workspace import output_path
    from .export_raw import verified_snapshot, file_digest
else:
    from editorial_workspace import output_path
    from export_raw import verified_snapshot, file_digest

MAGIC=b'\x28\xb5\x2f\xfd'
MAX_INPUT=500_000
MAX_OUTPUT=2_000_000


def recover(snapshot, keywords):
    if not keywords or any(not value for value in keywords):
        raise ValueError('Explicit nonempty keywords are required')
    path=verified_snapshot(snapshot);digest=file_digest(path)
    candidates=[];offset=0;attempted=0;decoded=0;bounded_or_invalid=0
    with path.open('rb') as handle, mmap.mmap(handle.fileno(),0,access=mmap.ACCESS_READ) as data:
        while (offset:=data.find(MAGIC,offset))>=0:
            position=offset;offset+=len(MAGIC);attempted+=1
            chunk=data[position:position+MAX_INPUT]
            try:
                parameters=zstandard.get_frame_parameters(chunk)
                if parameters.content_size not in (zstandard.CONTENTSIZE_UNKNOWN,zstandard.CONTENTSIZE_ERROR) and parameters.content_size>MAX_OUTPUT:
                    bounded_or_invalid+=1;continue
                raw=zstandard.ZstdDecompressor(max_window_size=16*1024).decompress(
                    chunk,max_output_size=MAX_OUTPUT,allow_extra_data=True)
                text=raw.decode('utf-8',errors='replace');decoded+=1
            except (zstandard.ZstdError,ValueError):
                bounded_or_invalid+=1;continue
            hits=[word for word in keywords if word in text]
            if hits:
                candidates.append({'byte_offset':position,'text':text,'keyword_hits':hits,
                    'status':'unverified_frame_candidate','sender':None,'time':None,
                    'note':'May be stale/free-page data, duplicates or unrelated content. Not a recovered current message; no SQL row, sender or timestamp established.'})
    if file_digest(path)!=digest:raise ValueError('Snapshot changed during scanning')
    return {'source':str(path),'source_sha256':digest,'magic_candidates':attempted,
            'decoded_frames':decoded,'bounded_or_invalid':bounded_or_invalid,'items':candidates,
            'limits':{'input_per_candidate':MAX_INPUT,'output_per_candidate':MAX_OUTPUT}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot');parser.add_argument('--keyword',action='append',required=True)
    parser.add_argument('--output',required=True);args=parser.parse_args()
    path=verified_snapshot(args.snapshot);dest=output_path(args.output,[path.parent])
    result=recover(path,args.keyword)
    os.umask(0o077);dest.mkdir(parents=True,mode=0o700)
    (dest/'frame-candidates.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"Saved {len(result['items'])} unverified byte-frame candidates; output is private")


if __name__=='__main__':main()
