"""Portable build/run orchestration; all model computations live in C."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from common import ROOT, latest_run

def execute(args):
    print('+', ' '.join(map(str,args)), flush=True)
    subprocess.run(list(map(str,args)),cwd=ROOT,check=True)

def cmake_program():
    near=Path(sys.executable).parent/('cmake.exe' if os.name=='nt' else 'cmake')
    return str(near) if near.exists() else shutil.which('cmake') or 'cmake'

def executable(build=ROOT/'build',name='cubesat_sim'):
    suffix='.exe' if os.name=='nt' else ''
    for path in [build/(name+suffix),build/'Release'/(name+suffix),build/'Debug'/(name+suffix)]:
        if path.exists():return path
    raise FileNotFoundError(f'{name} not found in {build}')

def build():
    execute([cmake_program(),'-S','.', '-B','build','-DCMAKE_BUILD_TYPE=Release'])
    execute([cmake_program(),'--build','build','--config','Release','--parallel'])

def unit_tests():execute([cmake_program(),'-E','chdir','build',str(Path(cmake_program()).with_name('ctest.exe' if os.name=='nt' else 'ctest')),'-C','Release','--output-on-failure'])

def run_cases(case,env,environment_csv=None):
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    out=ROOT/'results'/f'{stamp}_{env}'
    args=[executable(),'--data-root',ROOT,'--environment',env,'--out',out]
    args+=['--case',case] if case else ['--all']
    if environment_csv:args+=['--environment-csv',environment_csv]
    execute(args)
    (ROOT/'results/latest_run.json').write_text(json.dumps({'path':str(out.relative_to(ROOT))},indent=2)+'\n')
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['build','run','experiments','plots','report','test','summary','report-test'])
    p.add_argument('--case');p.add_argument('--environment',default='analytic_demo');p.add_argument('--environment-csv');p.add_argument('--run');p.add_argument('--out');p.add_argument('--seeds')
    a=p.parse_args()
    if a.action in {'run','experiments'} and a.environment=='original_tables' and not a.environment_csv:p.error('original_tables требует --environment-csv с подготовленной таблицей')
    if a.action in {'run','experiments'} and a.environment=='analytic_demo' and a.environment_csv:p.error('--environment-csv предназначен для original_tables')
    if a.action in {'build','run','experiments','test'}:build()
    if a.action in {'test','report-test'}:
        execute([sys.executable,'-m','unittest','discover','-s','tests','-p','test_reporting.py','-v'])
    if a.action=='report-test':return
    if a.action=='test':
        execute([sys.executable,'-m','unittest','discover','-s','tests','-p','test_environment.py','-v'])
        unit_tests()
        from audit_sources import audit
        audit()
        cmd=[sys.executable,'tests/integration.py','--binary',executable()]
        if a.run:cmd+=['--suite',a.run]
        execute(cmd);return
    if a.action=='build':return
    if a.action in {'run','experiments'}:
        if a.seeds:
            if a.action!='experiments':p.error('--seeds применяется к experiments')
            run_seed_series(a.seeds,a.environment,a.case,a.environment_csv)
        else:run_cases(a.case if a.action=='experiments' else (a.case or 'B01'),a.environment,a.environment_csv)
        return
    from reporting.cubesat_report import build as build_report
    out=build_report(a.run,a.out,a.case)
    (ROOT/'reports/latest_report.json').write_text(json.dumps({'path':str(out.relative_to(ROOT)) if out.is_relative_to(ROOT) else str(out)},indent=2)+'\n')

def run_seed_series(seeds,env,case=None,environment_csv=None):
    import csv
    values=[int(x.strip()) for x in seeds.split(',')]
    if not values or len(set(values))!=len(values) or any(x<0 or x>2**53-1 for x in values):raise ValueError('Нужны разные целые seed от 0 до 2^53-1')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    parent=ROOT/'results'/('seeds_'+stamp);parent.mkdir(parents=True)
    with (ROOT/'experiments/cases.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f));columns=list(rows[0])
    completed=[]
    for seed in values:
        path=parent/f'cases_seed_{seed}.csv'
        with path.open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=columns,lineterminator='\n');w.writeheader();w.writerows([{**row,'seed':seed} for row in rows])
        out=parent/f'seed_{seed}';cmd=[executable(),'--data-root',ROOT,'--cases',path,'--environment',env,'--out',out]+(['--case',case] if case else ['--all'])
        if environment_csv:cmd+=['--environment-csv',environment_csv]
        execute(cmd);completed.append({'seed':seed,'path':str(out.relative_to(ROOT))})
    (parent/'seed_series.json').write_text(json.dumps({'runs':completed,'note':'Independent seed runs; no significance claim or environment mixing'},indent=2)+'\n')
    (ROOT/'results/latest_run.json').write_text(json.dumps({'path':completed[-1]['path']},indent=2)+'\n')
    print('Серия seed:',parent,'; latest_run указывает последний seed. Отчёт каждого seed строится через RUN=...',flush=True)

if __name__=='__main__':main()
