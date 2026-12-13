"""Начальные условия и физические моменты: снимки запуска и наблюдаемые CSV."""
from __future__ import annotations
import csv
import io
import numpy as np
from .analysis import config_number, number

ROTOR_NOTE = ('Угловая скорость корпуса ω и скорость вращения ротора Ω — разные величины. '
              'В этой модели маховики представлены накопленным кинетическим моментом h. '
              'Отдельные состояния Ω и осевые моменты инерции роторов Jрот не заданы; '
              'скорости роторов в рад/с или об/мин: Нет данных. Из h их без Jрот не восстановить.')
MOMENT_NOTE = ('Во всех компонентах используются оси корпуса. Уравнение: '
               'J·dω/dt = Mgg + Mmag + Mtest − u_actual − ω×(Jω+h). '
               'Mgg — гравитационно-градиентный момент; Mmag = m×B — управляемый внешний момент катушек; '
               'Mtest — дополнительное воздействие из CSV. Маховики действуют на корпус моментом −u_actual; '
               'это внутренний обмен кинетическим моментом. Гироскопическое слагаемое не является отдельным внешним воздействием. '
               'Аэродинамический момент, давление солнечного излучения и остаточный магнитный диполь в текущую C-модель не включены.')
SAMPLED_NOTE = ('Максимумы внешних моментов ниже рассчитаны по сохранённой telemetry.csv, включая конечный отсчёт. '
                'Это экстремумы прореженного журнала, не точные экстремумы сетки 1 мс: таких метрик в metrics.csv C пока нет. '
                'Промежуточный пик может быть выше; пропуски столбцов обозначаются «Нет данных».')

def vector_text(values):
    return '['+'; '.join(number(v) for v in values)+']'

def snapshot_initial(c):
    profile=c.meta.get('initial_profile')
    for item in c.meta.get('inputs',[]):
        text=item.get('content','')
        if text.startswith('profile,q_true_w,'):
            matches=[r for r in csv.DictReader(io.StringIO(text)) if r.get('profile')==profile]
            if len(matches)==1:return matches[0]
    return {}

def finite_value(row,key):
    try:
        value=float(row[key])
        return value if np.isfinite(value) else None
    except (ValueError,TypeError,KeyError):return None

def report_context(c):
    initial=snapshot_initial(c)
    first=c.data.iloc[0] if np.isclose(c.data.time_s.iloc[0],0,rtol=0,atol=1e-9) else {}
    limit=config_number(c,'wheel_momentum_limit')
    specs=[
        ('q_true','Истинная ориентация q [w;x;y;z]','1',[f'q_true_{x}' for x in ['w','x','y','z']],[f'q_true_{x}' for x in ['w','x','y','z']]),
        ('q_hat','Оценка MEKF q [w;x;y;z]','1',[f'q_hat_{x}' for x in ['w','x','y','z']],[f'q_hat_{x}' for x in ['w','x','y','z']]),
        ('omega_body','Угловая скорость корпуса [X;Y;Z]','рад/с',[f'omega_{x}_rad_s' for x in 'xyz'],[f'omega_true_{x}_rad_s' for x in 'xyz']),
        ('h','Накопленный момент маховиков [X;Y;Z]','Н·м·с',[f'h_{x}_Nms' for x in 'xyz'],[f'h_true_{x}_Nms' for x in 'xyz']),
        ('u_actual','Фактический момент роторов [X;Y;Z]','Н·м',[f'u_actual_{x}_Nm' for x in 'xyz'],[f'u_actual_{x}_Nm' for x in 'xyz']),
    ]
    rows=[]
    for key,label,unit,configured,observed in specs:
        rows.append({'key':key,'label':label,'unit':unit,'configured':[finite_value(initial,k) for k in configured],
                     'observed':[finite_value(first,k) for k in observed],
                     'configured_source':'Снимок experiments/initial_states.csv в run_metadata.json',
                     'observed_source':'telemetry.csv: первый такт локального t=0, после обработки цифровых событий'})
    h=next(r for r in rows if r['key']=='h')
    ratios={name:[100*abs(v)/limit if v is not None and limit is not None and limit>0 else None for v in h[name]] for name in ['configured','observed']}
    rows.append({'key':'h_capacity_pct','label':'Заполнение ресурса |hᵢ|/Hmax [X;Y;Z]','unit':'%',**ratios,
                 'configured_source':'НУ h и предел из снимка конфигурации запуска','observed_source':'telemetry.csv при t=0 и предел из снимка конфигурации запуска'})
    covariance=config_number(c,'mekf_initial_covariance_diagonal')
    rows.append({'key':'P_diagonal','label':'Диагональ ковариации MEKF [XX;YY;ZZ]','unit':'рад²',
                 'configured':[covariance]*3,'observed':[finite_value(first,f'P_{x}{x}_rad2') for x in 'xyz'],
                 'configured_source':'Снимок конфигурации запуска, mekf_initial_covariance_diagonal',
                 'observed_source':'telemetry.csv при t=0 после коррекции'})
    moments=[]
    for key,label in [('Mgg','Гравитационно-градиентный момент'),('Mmag','Магнитный момент катушек'),('Mtest','Дополнительный тестовый момент'),('Mexternal','Суммарный внешний момент')]:
        if key=='Mexternal':
            columns=[f'{stem}_{x}_Nm' for stem in ['Mgg','Mmag','Mtest'] for x in 'xyz']
            vectors=sum(c.data[[f'{stem}_{x}_Nm' for x in 'xyz']].to_numpy(float) for stem in ['Mgg','Mmag','Mtest']) if set(columns)<=set(c.data) else None
        else:
            columns=[f'{key}_{x}_Nm' for x in 'xyz']
            vectors=c.data[columns].to_numpy(float) if set(columns)<=set(c.data) else None
        moments.append({'key':key,'label':label,'max_abs_xyz':np.max(np.abs(vectors),axis=0).tolist() if vectors is not None else [None]*3,
                        'max_norm':float(np.max(np.linalg.norm(vectors,axis=1))) if vectors is not None else None,
                        'source':('Сумма Mgg+Mmag+Mtest по одинаковым отсчётам ' if key=='Mexternal' else '')+'telemetry.csv, сохранённая сетка',
                        'unit':'Н·м','status':'ok' if vectors is not None else 'missing'})
    return {'profile':c.meta.get('initial_profile','Нет данных'),'warmup_s':c.meta.get('warmup_s'),
            'time_abs_s':finite_value(first,'time_abs_s'),'wheel_h_limit_Nms':limit,'initial_rows':rows,'moments':moments,
            'initial_note':'Левая колонка — заданные НУ перед любым прогревом. Правая — реально зарегистрированное начало локального опыта. При прогреве это разные состояния. Оценка MEKF справа включает коррекцию на первом такте записи.',
            'rotor_note':ROTOR_NOTE,'moment_note':MOMENT_NOTE,'sampled_note':SAMPLED_NOTE}

def initial_table(context):
    return [[r['label']+', '+r['unit'],vector_text(r['configured']),vector_text(r['observed'])] for r in context['initial_rows']]

def moment_table(context):
    return [[r['label'],vector_text(r['max_abs_xyz']),number(r['max_norm'])] for r in context['moments']]

def export_context(sections,out):
    initial=[];moments=[]
    for section in sections:
        cid=section['case'].cid;context=section['context']
        for r in context['initial_rows']:
            for stage in ['configured','observed']:
                components=['w','x','y','z'] if len(r[stage])==4 else ['x','y','z']
                for component,value in zip(components,r[stage]):
                    initial.append({'case_id':cid,'initial_profile':context['profile'],'stage':stage,'time_abs_s':0 if stage=='configured' else context['time_abs_s'],
                                    'key':r['key'],'label':r['label'],'component':component,'value':value,'unit':r['unit'],
                                    'status':'ok' if value is not None else 'missing','source':r[stage+'_source']})
        for r in context['moments']:
            for component,value in zip(['x','y','z','norm'],r['max_abs_xyz']+[r['max_norm']]):
                moments.append({'case_id':cid,'moment':r['key'],'label':r['label'],'statistic':'max_norm' if component=='norm' else 'max_abs',
                                'component':component,'value':value,'unit':r['unit'],'status':r['status'],'source':r['source'],
                                'window_start_s':float(section['case'].data.time_s.iloc[0]),'window_end_s':section['case'].duration})
    for name,rows in [('initial_conditions.csv',initial),('external_moments.csv',moments)]:
        with (out/name).open('w',encoding='utf-8',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(rows)
