"""Проверенный доступ к одной серии; сырые файлы никогда не изменяются."""
from __future__ import annotations
from dataclasses import dataclass, field
import csv
import hashlib
import io
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_NAMES = ('telemetry.csv', 'metrics.csv', 'gyro_samples.csv', 'star_frames.csv', 'run_metadata.json')

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def read_numeric(path: Path, notes: list[str], required=False):
    if not path.exists():
        if required: raise ValueError(f'{path}: Нет данных - файл отсутствует')
        notes.append(f'Нет данных: отсутствует {path.name}.'); return None
    with path.open(encoding='utf-8-sig',newline='') as f: header=next(csv.reader(f),[])
    if not header or len(header)!=len(set(header)): raise ValueError(f'{path}: пустой/повторяющийся заголовок')
    if 'time_s' not in header: raise ValueError(f'{path}: отсутствует обязательный столбец time_s')
    df=pd.read_csv(path,encoding='utf-8-sig')
    if df.empty: raise ValueError(f'{path}: нет отсчётов')
    for column in df:
        try: df[column]=pd.to_numeric(df[column],errors='raise')
        except (ValueError,TypeError) as e: raise ValueError(f'{path}: столбец {column}: требуется число') from e
        if not np.isfinite(df[column].to_numpy(dtype=float)).all(): raise ValueError(f'{path}: столбец {column}: NaN/Inf')
    if not (np.diff(df.time_s)>0).all(): raise ValueError(f'{path}: время должно строго возрастать; строки не сортируются автоматически')
    for column in ['physical_valid','effective_valid','forced_dropout','used_by_filter','star_forced_dropout','unload_enabled']:
        if column in df and not df[column].isin([0,1]).all(): raise ValueError(f'{path}: {column}: только 0/1')
    schema=ROOT/'schemas/output_columns.csv'
    if schema.exists():
        expected=pd.read_csv(schema); known=set(expected.loc[expected.file==path.name,'column'])
        extra=set(df)-known
        if extra: notes.append(f'{path.name}: столбцы вне исходной схемы: {", ".join(sorted(extra))}.')
    return df

def read_metrics(path,notes):
    if not path.exists(): notes.append('Нет данных: metrics.csv; точные экстремумы C недоступны.'); return pd.DataFrame()
    df=pd.read_csv(path,keep_default_na=False)
    required={'metric','value','window_start_s','window_end_s','status','unit'}
    if not required<=set(df): raise ValueError(f'{path}: отсутствуют столбцы {sorted(required-set(df))}')
    for i,r in df.iterrows():
        if r['status']=='ok':
            try: value=float(r['value'])
            except ValueError as e: raise ValueError(f'{path}: строка {i+2}, value: требуется число') from e
            if not np.isfinite(value): raise ValueError(f'{path}: строка {i+2}, нечисловая метрика')
        elif r['status'] not in {'not_reached','not_applicable','invalid'}: raise ValueError(f'{path}: неизвестный статус {r["status"]}')
        if not np.isfinite([float(r['window_start_s']),float(r['window_end_s'])]).all():raise ValueError(f'{path}: некорректное окно')
    df['window_start_s']=df.window_start_s.astype(float);df['window_end_s']=df.window_end_s.astype(float)
    return df

@dataclass
class CaseData:
    cid: str
    folder: Path
    meta: dict
    spec: dict
    data: pd.DataFrame
    metrics: pd.DataFrame
    inputs: pd.DataFrame | None
    notes: list[str]=field(default_factory=list)
    _native: dict=field(default_factory=dict)
    @property
    def duration(self): return float(self.meta.get('duration_s',self.data.time_s.iloc[-1]))
    @property
    def title(self): return self.spec.get('title',self.meta.get('title',self.cid))
    @property
    def profile(self): return self.spec.get('analysis_profile',self.meta.get('analysis_profile','unknown'))
    def native(self,name):
        if name not in self._native:self._native[name]=read_numeric(self.folder/name,self.notes)
        return self._native[name]
    def official(self,key,start=0,end=None):
        end=self.duration if end is None else end
        if self.metrics.empty:return None,'missing'
        rows=self.metrics.loc[(self.metrics.metric==key)&np.isclose(self.metrics.window_start_s,start,atol=1e-8,rtol=0)&np.isclose(self.metrics.window_end_s,end,atol=1e-8,rtol=0)]
        if len(rows)>1:raise ValueError(f'{self.folder}: неоднозначная метрика {key} [{start},{end}]')
        if rows.empty:return None,'missing'
        r=rows.iloc[0];return (float(r['value']) if r['status']=='ok' else None),r['status']
    def scheduled_intervals(self):
        if self.inputs is None:return []
        records=self.inputs.to_dict('records');out=[]
        for i,r in enumerate(records):
            a=float(r['time_s']);b=float(records[i+1]['time_s']) if i+1<len(records) else self.duration
            if b<=a:continue
            active=[]
            for name,label in [('gyro_noise_scale','Шум гироскопа'),('star_noise_scale','Шум звёздного датчика')]:
                if name in r and float(r[name])!=1:active.append(f'{label} ×{float(r[name]):g}')
            if r.get('star_dropout',0):active.append('Потеря звёздных кадров')
            if any(r.get(f'disturbance_{x}_Nm',0) for x in 'xyz'):active.append('Внешний момент')
            if active:out.append((a,b,'; '.join(active)))
        return out
    def step_event(self):
        if self.inputs is None or 'ref_roll_deg' not in self.inputs:return None
        a=self.inputs
        ix=np.flatnonzero(np.abs(np.diff(a.ref_roll_deg.to_numpy(float)))>1e-9)
        if not len(ix):return None
        k=int(ix[0]+1);return float(a.time_s.iloc[k]),float(a.ref_roll_deg.iloc[k-1]),float(a.ref_roll_deg.iloc[k])

def resolve_run(value=None):
    root=Path(value).expanduser().resolve() if value else ROOT/'results'
    if root.name=='latest_run.json':pointer=root
    elif (root/'latest_run.json').exists():pointer=root/'latest_run.json'
    else:return root
    stored=Path(json.loads(pointer.read_text())['path'])
    if stored.is_absolute():
        if stored.exists():return stored
        # A relocated project can recover a unique completed run by its immutable ID.
        local=ROOT/'results'/stored.name
        if local.exists():return local
        raise ValueError(f'{pointer}: указатель устарел, каталог {stored} отсутствует')
    for candidate in [ROOT/stored,pointer.parent/stored,pointer.parent.parent/stored]:
        if candidate.exists():return candidate.resolve()
    raise ValueError(f'{pointer}: каталог серии не найден: {stored}')

def input_data(meta,spec,root,notes):
    path=root/spec.get('inputs_csv','experiments/inputs/'+str(meta.get('case_id',''))+'.csv')
    snapshots=meta.get('inputs',[]);snapshot=None
    for item in snapshots:
        content=item.get('content','')
        if content.startswith('time_s,ref_roll_deg,'):snapshot=item;break
    if path.exists():
        if not snapshot or sha(path)==snapshot.get('sha256'):return pd.read_csv(path)
        notes.append('Текущий CSV воздействий изменён после запуска; подписи построены по сохранённому снимку run_metadata.json.')
    if snapshot:return pd.read_csv(io.StringIO(snapshot['content']))
    notes.append('Нет данных: расписание воздействий не найдено ни в проекте, ни в metadata.');return None

def load_series(run,case_id=None,project_root=ROOT,cases_csv=None):
    run=resolve_run(run)
    if (run/'telemetry.csv').exists():
        folders=[run]
        if (run.parent/'suite.json').exists():folders=[run.parent/c for c in json.loads((run.parent/'suite.json').read_text())['completed']]
    elif (run/'suite.json').exists():
        suite=json.loads((run/'suite.json').read_text());folders=[run/c for c in suite['completed']]
        if suite.get('failed'):raise ValueError(f'{run}: серия содержит неудавшиеся прогоны: {suite["failed"]}')
    else:
        folders=sorted({p.parent for p in run.glob('*/telemetry.csv')})
        if not folders:raise ValueError(f'{run}: завершённых прогонов нет; укажите одну серию или latest_run.json')
    manifest=Path(cases_csv) if cases_csv else project_root/'experiments/cases.csv'
    specs={r['case_id']:r for r in csv.DictReader(manifest.open(encoding='utf-8-sig'))} if manifest.exists() else {}
    found={}
    for folder in folders:
        mf=folder/'run_metadata.json'
        if not mf.exists():raise ValueError(f'{mf}: Нет данных; без metadata нельзя определить среду и происхождение')
        meta=json.loads(mf.read_text(encoding='utf-8-sig'));cid=meta.get('case_id',folder.name)
        if cid in found:raise ValueError(f'{run}: два прогона {cid}; запрещено выбирать первый молча')
        if not meta.get('environment_profile'):raise ValueError(f'{mf}: отсутствует environment_profile')
        notes=[];data=read_numeric(folder/'telemetry.csv',notes,True)
        if abs(data.time_s.iloc[-1]-float(meta.get('duration_s',data.time_s.iloc[-1])))>1e-7:raise ValueError(f'{folder}: неполная телеметрия, конечное время не совпадает с metadata')
        spec=specs.get(cid,{});found[cid]=CaseData(cid,folder,meta,spec,data,read_metrics(folder/'metrics.csv',notes),input_data(meta,spec,project_root,notes),notes)
    if len({c.meta['environment_profile'] for c in found.values()})!=1:raise ValueError('Нельзя объединять analytic_demo и original_tables в одном отчёте')
    if case_id and case_id not in found:raise ValueError(f'{run}: опыт {case_id} отсутствует')
    return dict(sorted(found.items()))

def compatible(a,b):
    keys=['environment_profile','seed','warmup_s','duration_s','solver','plant_substep_s','core_source_sha256','initial_profile']
    mismatches=[k for k in keys if a.meta.get(k)!=b.meta.get(k)]
    def snapshots(c):
        return {Path(x.get('path','')).name:x.get('sha256') for x in c.meta.get('inputs',[]) if x.get('content','').startswith('parameter,value,unit,provenance') or Path(x.get('path','')).name=='initial_states.csv'}
    if snapshots(a)!=snapshots(b):mismatches.append('снимки конфигураций / начальных условий')
    return not mismatches, mismatches
