"""Verify or explicitly rebuild the byte-exact v6 manifest; no medical acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.cfff_eval import v6_dataset as ds
from src.cfff_eval import v6_runtime as rt
DATA=Path(__file__).resolve().parents[2]/'data/benchmark'
def verify_manifest(data_dir):
    root=Path(data_dir).resolve()
    manifest,_=ds.checked_directory(root,rt.sha256((root/'MANIFEST.json').read_bytes()))
    print(rt.canonical({'status':'manifest_verified','files':len(manifest),'sha256':rt.sha256((root/'MANIFEST.json').read_bytes())}))
    return 0
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=DATA)
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--rebuild',action='store_true',help='explicitly rebuild; invalidates any accepted manifest hash')
    args=parser.parse_args()
    if args.rebuild:
        root=args.data.resolve()
        files=ds.directory_files(root)-{'MANIFEST.json'}
        rt.require(set(ds.RECORD_FILES)<=files,'Missing v6 records')
        manifest={n:rt.sha256((root/n).read_bytes()) for n in sorted(files)}
        records=[ds.records((root/n).read_bytes()) for n in ds.RECORD_FILES]
        ds.validate_records(*records,manifest)
        rt.atomic_json(root/'MANIFEST.json',manifest)
    return verify_manifest(args.data)
if __name__=='__main__': sys.exit(main())
