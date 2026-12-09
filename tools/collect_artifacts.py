"""Copy explicitly selected local artifacts once per content hash; retain all sources."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path


def digest_file(path):
    digest=hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()


def collect(paths,destination):
    paths=[Path(p).expanduser().resolve(strict=True) for p in paths]
    if not paths:raise ValueError('At least one explicit source is required')
    if any(not stat.S_ISREG(p.stat().st_mode) for p in paths):raise ValueError('Sources must be regular files')
    destination=output_path(destination,[p.parent for p in paths])
    os.umask(0o077);destination.mkdir(parents=True,mode=0o700)
    copies=destination/'files';copies.mkdir(mode=0o700);records={}
    for path in paths:
        before=path.stat();digest=digest_file(path)
        record=records.get(digest)
        if record is None:
            # Original names and extensions stay in metadata, not executable copy names.
            target=copies/(digest+'.bin')
            with path.open('rb') as source,target.open('xb') as output:
                shutil.copyfileobj(source,output,1024*1024)
            target.chmod(0o600)
            if digest_file(target)!=digest:raise ValueError('Source changed while copying; incomplete run retained')
            record={'id':'SHA256-'+digest,'sha256':digest,'bytes':before.st_size,
                    'copy':str(target.relative_to(destination)),'sources':[]}
            records[digest]=record
        after=path.stat()
        if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or digest_file(path)!=digest:
            raise ValueError('Source changed during collection; incomplete run retained')
        record['sources'].append({'path':str(path),'name':path.name,'mtime_ns':after.st_mtime_ns})
    manifest={'source_occurrences':len(paths),'unique_files':len(records),'records':list(records.values()),
        'note':'Copies only; source files preserved. Stored .bin suffix does not sanitize file contents. Original extension/name in source metadata. Claims and version differences are not resolved automatically.'}
    (destination/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',nargs='+');parser.add_argument('--output',required=True)
    args=parser.parse_args();result=collect(args.inputs,args.output)
    print(f"Copied {result['unique_files']} unique artifacts; retained {result['source_occurrences']} source locations")


if __name__=='__main__':main()
