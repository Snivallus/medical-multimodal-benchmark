"""Validate the public v6 artifact, audit coverage and unchanged G1 proof offline."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.cfff_eval import v6_dataset as ds
from src.cfff_eval import v6_runtime as rt

DATA = Path(__file__).resolve().parents[2] / 'data/benchmark'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read_rows(data, name):
    return ds.records((Path(data)/name).read_bytes())

def check(data=DATA, expected_manifest_sha256=None):
    data=Path(data).resolve()
    # A local consistency check. Evaluation additionally requires an independently
    # supplied accepted digest and never trusts this on-disk digest by itself.
    manifest_hash=expected_manifest_sha256 or digest(data/'MANIFEST.json')
    manifest, raw=ds.checked_directory(data,manifest_hash)
    items,conflicts,sources=(ds.records(raw[n]) for n in ds.RECORD_FILES)
    ds.validate_records(items,conflicts,sources,manifest)
    for name in {i for r in items+conflicts for i in r['images']}:
        rt.encode_image(data,name,rt.image_settings())
    proof=json.loads((data/'audits/g1_unchanged.json').read_bytes())
    rt.require(proof['g1_changed'] is False,'First set changed')
    expected={'items.jsonl','sources.jsonl'} | {i for r in items for i in r['images']}
    rt.require(set(proof['files']) == expected and all(manifest.get(n)==h for n,h in proof['files'].items()),
               'G1 byte proof differs from shipped artifacts')
    first=read_rows(data,'audits/first_set.jsonl')
    rt.require(len(first)==len(items) and {r['item_id'] for r in first}=={r['item_id'] for r in items},
               'First-set audit coverage')
    first_map={r['item_id']:r for r in first}
    for r in items:
        a=first_map[r['item_id']]
        rt.require(a['source_url']==r['source_url'] and a['case_idx']==r['source_case_idx'] and
                   a['expert_adjudicated'] is False and a['blind_reviews'] and
                   set(a['blind_reviews'][-1]['selected'])==set(r['correct_ids']), 'First-set review/gold mismatch')
        rt.require({im['file'] for im in a['images']}==set(r['images']) and
                   all(manifest[im['file']]==im['output_sha256'] for im in a['images']), 'Image audit mismatch')
    archive_root=data.parent/('staged_crawl' if data.name=='staged_benchmark' else 'crawl')
    archive_meta=json.loads((data/'audits/source_archive.json').read_bytes())
    rt.require(digest(archive_root/'sources.jsonl')==archive_meta['sha256'],'Source extract archive changed')
    archive=read_rows(archive_root,'sources.jsonl')
    rt.require(len(archive)==len(sources)==archive_meta['records'],'Source archive coverage')
    by_source={r['case_idx']:r for r in archive}
    rt.require(len(by_source)==len(archive),'Duplicate source archive')
    for r in items:
        ar=by_source[r['source_case_idx']]
        rt.require(ar['source_url']==r['source_url'] and ar['clinical_text']==r['stem'] and
                   ar['archive_kind']=='reviewed_deidentified_extract' and
                   ar['evidence']==first_map[r['item_id']]['evidence'],'Source extract mismatch')
    scope=json.loads((data/'audits/review_scope.json').read_bytes())
    rt.require(scope['expert_adjudicated'] is False and
               isinstance(scope.get('formal_model_evaluation_started'), bool),
               'Overstated review/evaluation')
    rt.require(scope['second_set_records']==len(conflicts),'Second-set record count')
    ledger=read_rows(data,'audits/dispositions.jsonl')
    public=[r for r in ledger if 'case_idx' in r]
    opaque=[r for r in ledger if 'internal_id' in r]
    private=[r for r in opaque if r['reason']=='privacy']
    rt.require(len(public)+len(opaque)==len(ledger) and
               len({r['case_idx'] for r in public})==len(public) and
               len({r['internal_id'] for r in opaque})==len(opaque), 'Disposition IDs')
    for row in private:
        rt.require(set(row)=={'internal_id','state','risk_category','reason','basis'} and
                   row['state']=='excluded' and row['reason']=='privacy' and
                   row['internal_id'].startswith('excluded-') and
                   not any(x in json.dumps(row) for x in ('http','case_')), 'Private exclusion identity leak')
    disposition={r['case_idx']:r for r in public}
    used={r['source_case_idx'] for r in items}
    for r in conflicts:
        used.update((r['text_source_case_idx'],r['image_source_case_idx']))
    rt.require(all(i in disposition and disposition[i]['state']=='candidate' for i in used),
               'Unqualified source in current locked-G1-only release')
    for r in ledger:
        if 'case_idx' in r: ds.source_url(r['source_url'])
        if r['state'] in ('not_reviewed_budget','reserved_for_second_set'):
            rt.require(r['medically_reviewed'] is False and r['supplementary_qualified'] is False,
                       'Administrative disposition misrepresented')
            rt.require(set(r)=={'internal_id','state','reason','medically_reviewed','supplementary_qualified','basis'},
                       'Administrative source mapping must stay local')
    blind=read_rows(data,'audits/second_set_blind.jsonl')
    rt.require(len(blind)==scope['second_set_blind_calls'] and all(b['conflict_ids'] for b in blind),
               'Historical blind-review coverage')
    self_reviews=read_rows(data,'audits/second_set_self_reviews.jsonl')
    self_by_id=defaultdict(list)
    for review in self_reviews:
        self_by_id[review['conflict_id']].append(review)
    rt.require(len(self_reviews)==len(self_by_id),'Duplicate second-set self-review row')
    legacy_reviewed=new_self_reviewed=0
    for r in conflicts:
        matches=[b for b in blind if r['conflict_id'] in b['conflict_ids'] and b['version']!='initial_superseded']
        if matches:
            legacy_reviewed+=1
            latest=matches[-1]['audit']
            result=latest.get('result',latest)
            rt.require(latest.get('fork_turns')=='none' and result.get('label')==r['label'],
                       'Legacy second-set blind-review mismatch')
            continue
        own=self_by_id.get(r['conflict_id'],[])
        rt.require(own,'Missing per-record review')
        for review in own:
            rt.require(review['review_mode']=='same_constructor_single_self_review_not_blind' and
                       review['independent_blind_review_performed'] is False and
                       review['single_self_review_performed'] is True and
                       review['self_review']['actor']=='same_constructor' and
                       review['self_review']['formal_blind_review_performed'] is False and
                       review['label']==r['label'], 'New second-set self-review mismatch')
        new_self_reviewed+=1
    rt.require(legacy_reviewed==scope['second_set_independently_reviewed_records'],
               'Legacy independent-review count mismatch')
    rt.require(new_self_reviewed==scope['second_set_new_self_reviewed_records']==
               len(conflicts)-legacy_reviewed, 'New self-review count mismatch')
    rt.require(scope['second_set_new_records_independent_blind_review']==0 and
               set(self_by_id)=={r['conflict_id'] for r in conflicts}-{r['conflict_id'] for r in conflicts if any(
                   b['version']!='initial_superseded' and r['conflict_id'] in b['conflict_ids'] for b in blind)},
               'New-record review mode overstated')
    grouped=defaultdict(list)
    for r in conflicts:
        if r.get('pair_id') is not None: grouped[r['pair_id']].append(r)
    group_audits=read_rows(data,'audits/second_set_groups.jsonl')
    reviewed={k for b in group_audits for k in b['review'].get('groups',{})}
    rt.require(set(grouped)<=reviewed,'Missing group review')
    return dict(status='public_v6_verified',dataset_version='v6',items=len(items),images=len(expected)-2,
        conflicts=len(conflicts),groups=len(grouped),standalone=sum(r.get('pair_id') is None for r in conflicts),
        labels=dict(Counter(r['label'] for r in conflicts)),source_url_coverage=1.0,
        dispositions=len(ledger),privacy_exclusions=len(private),g1_copied_files=len(expected),
        manifest_sha256=manifest_hash,expert_adjudicated=False,
        model_evaluation_run=scope['formal_model_evaluation_started'])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=DATA)
    parser.add_argument('--manifest-sha256')
    args=parser.parse_args()
    print(rt.canonical(check(args.data,args.manifest_sha256)))

if __name__=='__main__': main()
