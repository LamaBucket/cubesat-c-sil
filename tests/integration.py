"""Executable integration checks using independent invariants and malformed inputs."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import numpy as np
from common import ROOT, DATA_ROOT, numeric, metrics, metadata, metric_value, cases_in, schema

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def write_csv(path,header,rows,encoding='utf-8'):
    with path.open('w',encoding=encoding,newline='') as f:
        w=csv.writer(f);w.writerow(header);w.writerows(rows)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--binary',type=Path,required=True);parser.add_argument('--suite',type=Path);args=parser.parse_args();binary=args.binary.resolve()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ');out=ROOT/'results'/('validation_'+stamp);out.mkdir(parents=True)
    evidence={'passed':[],'convergence':{},'directory':str(out)}
    def passed(name):evidence['passed'].append(name);print('PASS',name,flush=True)
    def execute(extra,success=True):
        command=[str(binary),'--data-root',str(DATA_ROOT)]+list(map(str,extra));r=subprocess.run(command,cwd=ROOT,capture_output=True,text=True)
        with (out/'commands.log').open('a') as f:f.write(json.dumps(command,ensure_ascii=False)+'\n'+r.stdout+r.stderr+'\n')
        if (r.returncode==0)!=success:raise AssertionError(f'Unexpected return {r.returncode}: {r.stdout}\n{r.stderr}')
        return r
    cases=list(csv.DictReader((DATA_ROOT/'experiments/cases.csv').open(encoding='utf-8')))
    header=list(cases[0]);input_header=next(csv.reader((DATA_ROOT/'experiments/inputs/B00.csv').open()))
    base_input=[0,0,0,0,0,0,0,1,1,0,0,0,0,1]
    inp=out/'input with spaces.csv';write_csv(inp,input_header,[base_input,[1]+base_input[1:]],encoding='utf-8-sig')
    case=cases[0].copy();case.update(case_id='test',title='CSV, "quoted" title',warmup_s='0.016',duration_s='1',log_period_s='.01',inputs_csv=str(inp))
    manifest=out/'cases.csv';write_csv(manifest,header,[list(case.values())],encoding='utf-8-sig')
    def small(name,extra=(),success=True):return execute(['--cases',manifest,'--case','test','--environment','analytic_demo','--out',out/name,*extra],success)
    small('repeat1');small('repeat2');small('log_sparse',['--log-period','.02'])
    for file in ['telemetry.csv','gyro_samples.csv','star_frames.csv','metrics.csv']:
        if sha(out/'repeat1/test'/file)!=sha(out/'repeat2/test'/file):raise AssertionError('not deterministic '+file)
    for file in ['gyro_samples.csv','star_frames.csv','metrics.csv']:
        if sha(out/'repeat1/test'/file)!=sha(out/'log_sparse/test'/file):raise AssertionError('logging changes model '+file)
    passed('bit-identical four numeric CSV on repeat; log period does not change native samples or full-grid metrics')
    t=numeric(out/'repeat1/test/telemetry.csv');g=numeric(out/'repeat1/test/gyro_samples.csv');s=numeric(out/'repeat1/test/star_frames.csv')
    assert len(g['time_s'])==126 and len(s['time_s'])==2 and abs(s['time_s'][0]-.484)<1e-12
    assert metadata(out/'repeat1/test')['title']=='CSV, "quoted" title'
    for item in metadata(out/'repeat1/test')['inputs']:
        assert item['sha256']==sha(item['path'])
    passed('BOM, CRLF, RFC4180 quoted comma/quotes, paths with spaces, checkpoint phase and SHA256 provenance')
    small('repeat1',success=False)
    bads={
        'unknown_column':(input_header+['unexpected'],[base_input+[0]]),
        'duplicate_column':(input_header+[input_header[0]],[base_input+[0]]),
        'missing_column':(input_header[:-1],[base_input[:-1]]),
        'nan':(input_header,[[0,'NaN']+base_input[2:]]),
        'unordered':(input_header,[base_input,[.5]+base_input[1:],[.4]+base_input[1:]]),
        'duplicate_time':(input_header,[base_input,base_input]),
        'missing_zero':(input_header,[[.1]+base_input[1:]]),
        'off_grid':(input_header,[base_input,[.0001]+base_input[1:]]),
        'past_duration':(input_header,[base_input,[2]+base_input[1:]]),
        'negative_scale':(input_header,[base_input[:7]+[-1]+base_input[8:]]),
        'bad_boolean':(input_header,[base_input[:-1]+[2]])}
    for name,(h,rr) in bads.items():
        write_csv(inp,h,rr);result=small(name,success=False)
        assert str(inp) in result.stderr and 'line' in result.stderr and 'column' in result.stderr, result.stderr
    write_csv(inp,input_header,[base_input,[1]+base_input[1:]])
    passed('malformed CSV: unknown/duplicate/missing fields, NaN, unordered/duplicate/off-grid/out-of-window time, missing zero, scale and boolean')
    small('missing_original',['--environment','original_tables'],success=False)
    env=out/'original.csv';eh=['time_abs_s','radius_m','rhat_o0_x','rhat_o0_y','rhat_o0_z','B_o0_x_T','B_o0_y_T','B_o0_z_T','sun_o0_x','sun_o0_y','sun_o0_z']
    er=[[0,6878136.3,0,1,0,0,0,25e-6,1,0,0],[2,6878136.3,0,1,0,0,0,25e-6,1,0,0]];write_csv(env,eh,er)
    small('original_ok',['--environment','original_tables','--environment-csv',env]);assert metadata(out/'original_ok/test')['environment_profile']=='original_tables'
    er[1][0]=1;write_csv(env,eh,er);small('coverage',['--environment','original_tables','--environment-csv',env],success=False)
    er[1][0]=2;er[1][2]=3;write_csv(env,eh,er);small('direction',['--environment','original_tables','--environment-csv',env],success=False)
    er[1][2]=0;er[1][3]=-1;write_csv(env,eh,er);small('bad_chord',['--environment','original_tables','--environment-csv',env],success=False)
    passed('original_tables explicit loading, no fallback, absolute warmup coverage, invalid direction and chord rejection; overwrite guard')
    # Parameters must actually drive C, with malformed physical profiles rejected.
    model_path=out/'model.csv';reference=list(csv.reader((DATA_ROOT/'configs/reference_simintech.csv').open()))
    changed=[r[:] for r in reference]
    for row in changed:
        if row[0]=='J_11':row[1]='-1'
    write_csv(model_path,changed[0],changed[1:]);case['model_config']=str(model_path);write_csv(manifest,header,[list(case.values())]);small('bad_inertia',success=False)
    changed=[r[:] for r in reference];changed[1][0]='unknown_parameter';write_csv(model_path,changed[0],changed[1:]);small('unknown_parameter',success=False)
    changed=[r[:] for r in reference];changed[1][2]='grams';write_csv(model_path,changed[0],changed[1:]);small('wrong_units',success=False)
    case['model_config']=cases[0]['model_config'];write_csv(manifest,header,[list(case.values())]);small('euler',['--solver','euler']);passed('positive-definite inertia and profile units/keys validation; diagnostic Euler executable')
    # Verify original source files have never been changed.
    for r in csv.DictReader((DATA_ROOT/'sources/source_manifest.csv').open(encoding='utf-8')):
        p=DATA_ROOT/r['path'];assert sha(p)==r['sha256'] and p.stat().st_size==int(r['size_bytes'])
    passed('all registered original model sources match supplied size and SHA256 manifest')
    suite=args.suite.resolve() if args.suite else None
    for name in ['B01','B06']:
        if suite and (suite/name).exists():coarse=suite/name
        else:
            coarse_root=out/(name+'_1ms');execute(['--case',name,'--environment','analytic_demo','--out',coarse_root]);coarse=coarse_root/name
        half_root=out/(name+'_0p5ms');execute(['--case',name,'--environment','analytic_demo','--plant-substep','.0005','--out',half_root]);half=half_root/name
        aa,bb=metrics(coarse),metrics(half);deltas={}
        for key in ['attitude_command_error_rms_deg','attitude_command_error_max_deg','estimation_error_rms_deg']:
            av=metric_value(aa,key,0,500);bv=metric_value(bb,key,0,500);delta=bv-av;assert abs(delta)<.001,(name,key,delta);deltas[key]={'one_ms':av,'half_ms':bv,'difference':delta}
        av=next(r['value'] for r in aa if r['metric']=='settling_command_0p5deg_s');bv=next(r['value'] for r in bb if r['metric']=='settling_command_0p5deg_s');assert abs(av-bv)<.01;deltas['settling_command_0p5deg_s']={'one_ms':av,'half_ms':bv,'difference':bv-av}
        g1=numeric(coarse/'gyro_samples.csv');g2=numeric(half/'gyro_samples.csv');assert np.array_equal(g1['sequence'],g2['sequence'])
        for axis in 'xyz':assert np.array_equal(g1[f'noise_z_{axis}'],g2[f'noise_z_{axis}'])
        evidence['convergence'][name]=deltas
    passed('B01 and B06 physical substep 1/0.5 ms convergence with unchanged digital ticks, Q/R and RNG; delta angle metrics <0.001 deg, settling <0.01 s')
    if suite:
        for case_dir in cases_in(suite):
            m=metadata(case_dir);d=numeric(case_dir/'telemetry.csv');rr=metrics(case_dir);g=numeric(case_dir/'gyro_samples.csv');s=numeric(case_dir/'star_frames.csv')
            first=round(m['warmup_s']*1000);last=round((m['warmup_s']+m['duration_s'])*1000)
            assert len(g['time_s'])==last//8-(first+7)//8+1
            assert len(s['time_s'])==last//500-(first+499)//500+1
            assert d['time_s'][-1]==m['duration_s']
            assert s['used_by_filter'].sum()==metric_value(rr,'star_used_frames',0,m['duration_s'])
            assert np.all(s['used_by_filter']<=s['effective_valid'])
            assert np.all(s['effective_valid']==s['physical_valid']*(1-s['forced_dropout']))
            for axis in 'xyz':
                assert np.max(np.abs(d[f'h_true_{axis}_Nms']))<=.050005
                assert np.max(np.abs(d[f'u_actual_{axis}_Nm']))<=.008+1e-10
            for item in m['inputs']:assert sha(item['path'])==item['sha256']
        passed('complete suite: exact native event counts, terminal time, valid/used truth table, wheel limits, schema/time/finiteness and input hashes')
        base=numeric(suite/'B00/gyro_samples.csv');star0=numeric(suite/'B00/star_frames.csv')
        for name in ['B03','B04','B05','B06']:
            other=numeric(suite/name/'gyro_samples.csv');star=numeric(suite/name/'star_frames.csv')
            for axis in 'xyz':
                assert np.array_equal(base[f'noise_z_{axis}'],other[f'noise_z_{axis}'])
                assert np.array_equal(star0[f'noise_z_{axis}'],star[f'noise_z_{axis}'])
        s=numeric(suite/'B05/star_frames.csv');mask=(s['time_s']>=200)&(s['time_s']<300);assert not s['used_by_filter'][mask].any()
        passed('paired base noise remains identical in full experiments; dropout never corrects filter')
        reference=numeric(suite/'B00/telemetry.csv')
        for name,event in [('B01',100),('B03',200),('B04',200),('B05',200),('B06',200)]:
            other=numeric(suite/name/'telemetry.csv');mask=reference['time_s']<event
            for key in reference:assert np.array_equal(reference[key][mask],other[key][mask]),(name,key)
            assert metadata(suite/name)['checkpoint_reused']
        passed('complete checkpoint branching gives exactly identical telemetry in all five pairs before their first event')
    evidence['status']='passed';(out/'validation.json').write_text(json.dumps(evidence,indent=2)+'\n')
    if suite:(suite/'validation.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print('Validation evidence:',out,flush=True)

if __name__=='__main__':main()
