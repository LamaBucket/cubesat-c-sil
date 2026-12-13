#!/usr/bin/env python3
"""Единый русскоязычный HTML/PDF-отчёт. Адаптация приложенного прототипа."""
from __future__ import annotations
import argparse
from dataclasses import asdict
import csv
import json
from pathlib import Path
import sys
if __package__ in (None,''):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]));__package__='reporting'
from .data import ROOT,load_series,resolve_run,RAW_NAMES,sha
from .analysis import analyze,number
from .charts import make_charts
from .render import render_html,render_pdf,write_appendix
from .context import report_context,export_context

def build(results=None,out=None,case_id=None,want_pdf=True,project_root=ROOT,cases_csv=None):
    run=resolve_run(results)
    if (run/'telemetry.csv').exists() and case_id is None:
        case_id=json.loads((run/'run_metadata.json').read_text(encoding='utf-8-sig'))['case_id']
    cases=load_series(run,case_id,project_root,cases_csv)
    if (run/'telemetry.csv').exists():run=run.parent
    selected=[cases[case_id]] if case_id else list(cases.values())
    out=Path(out).resolve() if out else project_root/'reports'/run.name/(case_id if case_id else 'all')
    if out==run or any(out==c.folder for c in cases.values()):raise ValueError('Каталог отчёта не может совпадать с каталогом сырых данных')
    out.mkdir(parents=True,exist_ok=True)
    before={str(c.folder/name):sha(c.folder/name) for c in cases.values() for name in RAW_NAMES if (c.folder/name).exists()}
    sections=[]
    for c in selected:
        print('Отчёт:',c.cid,c.title,flush=True);section=analyze(c,cases);section['context']=report_context(c);make_charts(section,cases,out/c.cid);sections.append(section)
    overview=[];summary=[];details=[]
    for section in sections:
        c=section['case'];get=lambda key:c.official(key)[0]
        overview.append([c.cid,number(get('attitude_command_error_max_deg')),number(get('estimation_error_rms_deg')),number(get('camera_to_nadir_max_deg')),number(get('h_final_norm_Nms'))])
        row={'Опыт':c.cid,'Название':c.title,'Среда':c.meta['environment_profile'],'Начальное число ГСЧ':c.meta.get('seed'),'Длительность, с':c.duration,'Профиль НУ':section['context']['profile'],'Прогрев, с':c.meta.get('warmup_s'),'Абсолютное время начала записи, с':section['context']['time_abs_s']}
        for item in section['indicators']:
            details.append({'case_id':c.cid,**asdict(item)})
        fields=[('Максимальная ошибка команды, °','attitude_command_error_max_deg'),('RMS полной ошибки команды, °','attitude_command_error_rms_deg'),('Максимальная ошибка камеры к команде, °','camera_to_command_max_deg'),('Максимальная ошибка камеры к надиру, °','camera_to_nadir_max_deg'),('RMS MEKF за весь опыт, °','estimation_error_rms_deg'),('Начальная норма h, Н·м·с','h_initial_norm_Nms'),('Конечная норма h, Н·м·с','h_final_norm_Nms'),('Снижение нормы h, %','unload_reduction_pct'),('Нарастание 10–90%, с','rise_10_90_s'),('Перерегулирование, %','overshoot_pct'),('Установление крена в ±2%, с','settling_roll_2pct_s'),('Средняя конечная ошибка крена, °','signed_roll_error_mean_deg'),('Установление камеры в 0,5°, с','settling_camera_0p5deg_s'),('Начальная норма скорости, рад/с','omega_initial_norm'),('Конечная норма скорости, рад/с','omega_final_norm'),('Первое снижение скорости до 3°/с, с','rate_below_star_limit_s'),('Кадров принято при отключении','star_used_during_dropout'),('Возобновление звёздных коррекций, с','first_accepted_star_delay_after_dropout_s'),('Возврат после снятия момента, с','settling_command_0p5deg_s')]
        for label,key in fields:
            candidates=[i for i in section['indicators'] if i.key==key]
            row[label]=candidates[0].value if candidates else None
        for a,b,label,key in [(150,200,'RMS MEKF до воздействия, °','estimation_error_rms_deg'),(200,300,'RMS MEKF при воздействии, °','estimation_error_rms_deg'),(400,500,'RMS MEKF после восстановления, °','estimation_error_rms_deg'),(200,300,'RMS MEKF B00 на том же окне, °','baseline_estimation_error_rms_deg')]:
            candidates=[i for i in section['indicators'] if i.key==key and i.start==a and i.end==b]
            row[label]=candidates[0].value if candidates else None
        peaks=[i.value for i in section['indicators'] if i.key in [f'u_actual_{x}_max_abs_Nm' for x in 'xyz']]
        row['Максимум |u_actual| среди осей, Н·м']=max(peaks) if len(peaks)==3 and all(v is not None for v in peaks) else None
        row['Недоступные или недостигнутые показатели']='; '.join(i.label+': '+i.display() for i in section['indicators'] if i.value is None)
        summary.append(row)
    keys=list(dict.fromkeys(k for row in summary for k in row))
    with (out/'summary.csv').open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=keys,lineterminator='\n');w.writeheader();w.writerows(summary)
    with (out/'metrics_details.csv').open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=list(details[0]),lineterminator='\n');w.writeheader();w.writerows(details)
    export_context(sections,out)
    write_appendix(sections,out);page=render_html(sections,out,run,overview);pdf=render_pdf(sections,out,run,overview) if want_pdf else None
    for path,digest in before.items():
        if sha(path)!=digest:raise RuntimeError('Сырой файл изменён при построении отчёта: '+path)
    manifest={'run':str(run),'environment_profile':selected[0].meta['environment_profile'],'case_ids':[c.cid for c in selected],'raw_sha256':before,'raw_files_unchanged':True,'figure_counts':{s['case'].cid:len(s['figures']) for s in sections},'generator':'tools/reporting/cubesat_report.py','derived_metrics_resolution':'telemetry log period; exact C metrics preferred','notes':{s['case'].cid:s['case'].notes for s in sections}}
    diagnostics={s['case'].cid:{k:s[k] for k in ['observations','criteria','diagnostics','limitations','context']} for s in sections}
    (out/'diagnostics.json').write_text(json.dumps(diagnostics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out/'report_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('HTML:',page,flush=True)
    if pdf:print('PDF:',pdf,flush=True)
    print('Сводная таблица:',out/'summary.csv',flush=True)
    return out

def main():
    p=argparse.ArgumentParser(description='Отчёт CubeSat по одной завершённой серии')
    p.add_argument('--results','--run',type=Path);p.add_argument('--out',type=Path);p.add_argument('--case');p.add_argument('--cases',type=Path);p.add_argument('--no-pdf',action='store_true');a=p.parse_args()
    try:build(a.results,a.out,a.case,not a.no_pdf,cases_csv=a.cases)
    except (ValueError,OSError) as exc:p.exit(2,'Ошибка отчёта: '+str(exc)+'\n')
if __name__=='__main__':main()
