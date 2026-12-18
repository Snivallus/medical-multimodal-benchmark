"""Recompute a single identity-bound v6 run offline; never calls a model."""
import argparse
from collections import defaultdict
from pathlib import Path
import sys

from . import v6_dataset as ds
from . import v6_execution as ex
from . import v6_runtime as rt
from . import v6_uncertainty as uncertainty

def analyze_saved(dataset_root, digest, run, *, samples=10000, seed=20261218):
    # Reopen the same native path representation used by RunStore on Windows.
    run=rt.io_path(run)
    document=ex.strict_json(ex.contained_file(run,'run_manifest.json').read_bytes())
    spec=document['identity']
    rt.validate_spec(spec)
    rt.require(document['identity_sha256']==rt.fingerprint(spec) and run.name==rt.fingerprint(spec) and
               run.parent.name==spec['experiment_id'],'Foreign run directory')
    modes=defaultdict(set)
    for task in spec['tasks']: modes[task['task']].add(task['mode'])
    caps={t['preprocessing']['max_pixels'] for t in spec['tasks']}
    rt.require(len(caps)==1,'Mixed preprocessing conditions')
    data=ds.load_dataset(dataset_root,digest,modes={k:sorted(v) for k,v in modes.items()},
                         preprocessing={'max_pixels':caps.pop()})
    with ex.run_lock(run.parent.parent,spec):
        rt.require(ex.strict_json(ex.contained_file(run,'run_manifest.json').read_bytes())==document,
                   'Run changed while opening report')
        documents={}
        validator=object.__new__(rt.RunStore)
        validator.spec=spec
        validator.sha=rt.fingerprint(spec)
        validator.tasks={t['key']:t for t in spec['tasks']}
        validator.document=document
        validator.rows={}
        for repeat in range(1,spec['repeats']+1):
            name=f'r{repeat}/results.json'
            if (run/name).exists():
                documents[repeat]=ex.strict_json(ex.contained_file(run,name).read_bytes())
            saved=documents.get(repeat,{'identity_sha256':validator.sha,'rows':{}})
            rt.require(saved.get('identity_sha256')==validator.sha and isinstance(saved.get('rows'),dict),
                       'Foreign saved results')
            validator.rows[repeat]=saved['rows']
            for key,row in saved['rows'].items(): validator._validate_row(repeat,key,row)
        validator._check_saved_checkpoints()
        analysis=ds.analyze(data,spec,documents,samples=samples,seed=seed)
        synthetic=spec['model']['endpoint_id']=='offline-simulation'
        return {**analysis,'schema':'v6-saved-report-1','synthetic_only':synthetic,
                'formal_model_evaluation':not synthetic,'model':dict(spec['model'])}

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,required=True)
    parser.add_argument('--manifest-sha256',required=True)
    parser.add_argument('--run',type=Path,required=True,help='one identity directory containing run_manifest.json')
    parser.add_argument('--bootstrap-samples',type=int,default=uncertainty.DEFAULT_SAMPLES)
    parser.add_argument('--bootstrap-seed',type=int,default=uncertainty.DEFAULT_SEED)
    args=parser.parse_args(argv)
    try:
        result=analyze_saved(args.dataset,args.manifest_sha256,args.run,
                             samples=args.bootstrap_samples,seed=args.bootstrap_seed)
        print(rt.canonical(result))
        return 0 if result['complete'] else 2
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,RecursionError):
        print(rt.canonical({'status':'invalid_dataset_or_run'}),file=sys.stderr)
        return 1

if __name__=='__main__': sys.exit(main())
