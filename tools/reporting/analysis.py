"""Одна модель отчёта для HTML/PDF/CSV; физика здесь не рассчитывается."""
from __future__ import annotations
from dataclasses import dataclass, asdict
import math
import numpy as np
from .data import CaseData, compatible

STATUS={'ok':'Доступно','not_reached':'Не достигнуто','missing':'Нет данных','not_applicable':'Не применимо','invalid':'Некорректные данные'}
@dataclass
class Indicator:
    key:str
    label:str
    value:float|None
    unit:str
    status:str='ok'
    source:str='C: metrics.csv, сетка 1 мс'
    start:float=0
    end:float=0
    comment:str=''
    def display(self):
        if self.value is None:return STATUS.get(self.status,self.status)
        return number(self.value)+((' '+self.unit) if self.unit else '')

def number(v):
    if v is None or not np.isfinite(v):return 'Нет данных'
    return f'{v:.6g}'.replace('.',',')

def stat(data,column,mode='rms',start=None,end=None):
    if data is None or column not in data:return None
    d=data
    if start is not None:d=d[d.time_s>=start]
    if end is not None:d=d[d.time_s<end]
    a=d[column].to_numpy(float)
    if not len(a):return None
    return float(np.sqrt(np.mean(a*a)) if mode=='rms' else np.max(np.abs(a)) if mode=='maxabs' else np.mean(a) if mode=='mean' else np.max(a))

def config_number(c,name,default=None):
    import csv,io
    for item in c.meta.get('inputs',[]):
        text=item.get('content','')
        if text.startswith('parameter,value,unit,provenance'):
            for r in csv.DictReader(io.StringIO(text)):
                if r['parameter']==name:
                    try:return float(r['value'])
                    except ValueError:return default
    return default

def analyze(c:CaseData,all_cases):
    indicators=[];observations=[];criteria=[];diagnostics=[];limitations=[]
    def official(key,label,unit,start=0,end=None):
        end=c.duration if end is None else end;v,status=c.official(key,start,end)
        item=Indicator(key,label,v,unit,status,start=start,end=end);indicators.append(item);return item
    def sampled(key,label,value,unit,status=None,comment='',start=0,end=None,source=None):
        item=Indicator(key,label,value,unit,status or ('ok' if value is not None else 'missing'),source or 'Оценка по сохранённой телеметрии',start,c.duration if end is None else end,comment);indicators.append(item);return item
    cmd=official('attitude_command_error_max_deg','Максимальная ошибка относительно команды','°')
    official('attitude_command_error_rms_deg','RMS полной ошибки относительно команды','°')
    cam=official('camera_to_nadir_max_deg','Максимальная ошибка камеры к надиру','°')
    official('camera_to_command_max_deg','Максимальная ошибка камеры относительно команды','°')
    official('estimation_error_rms_deg','RMS ошибки оценки MEKF','°')
    for axis in 'xyz':official(f'u_actual_{axis}_max_abs_Nm',f'max(abs(u)): фактический момент {axis.upper()}','Н·м')
    h0=official('h_initial_norm_Nms','Начальная норма накопленного момента','Н·м·с')
    h1=official('h_final_norm_Nms','Конечная норма накопленного момента','Н·м·с')
    d=c.data
    if c.cid=='B00':
        observations.append(f'За весь номинальный участок полная ошибка команды не превышала {cmd.display()}, ошибка камеры к надиру - {cam.display()}.')
        peaks=[i.value for i in indicators if i.key.startswith('u_actual_') and i.value is not None]
        if peaks:observations.append(f'Моменты не равны нулю: точный максимум среди осей {number(max(peaks))} Н·м. Автомасштаб показывает фактический диапазон.')
        criteria.append('Для B00 отдельный критерий приёмки не задан. Это наблюдение номинального режима, а не доказательство устойчивости ко всем возмущениям.')
    if c.cid=='B01':
        event=c.step_event()
        if event and all(k in d for k in ['true_roll_deg','ref_roll_deg']):
            t0,before,target=event;step=target-before
            official('rise_10_90_s','Время нарастания крена, 10–90%','с',t0,c.duration)
            official('overshoot_pct','Перерегулирование крена','%',t0,c.duration)
            a=d[d.time_s>=t0];err=np.abs(a.true_roll_deg.to_numpy(float)-target);bad=np.flatnonzero(err>.02*abs(step))
            idx=int(bad[-1]+1) if len(bad) else 0
            reached=idx<len(a) and c.duration-float(a.time_s.iloc[idx])>=30
            settling=float(a.time_s.iloc[idx]-t0) if reached else None
            cadence=float(np.max(np.diff(d.time_s))) if len(d)>1 else math.nan
            sampled('settling_roll_2pct_s',f'Установление крена в ±2% ступени (±{number(.02*abs(step))}°)',settling,'с','ok' if reached else 'not_reached',f'Нет последующих выходов; остаётся ≥30 с. Разрешение записи {cadence:g} с; это не метрика полной ошибки 0,5°.',t0)
            final=official('signed_roll_error_mean_deg','Средняя конечная ошибка крена на [400,500] с','°',400,500)
            if len(d):sampled('last_roll_error_deg','Ошибка крена в последнем отсчёте',float(d.true_roll_deg.iloc[-1]-target),'°',source='Конечное состояние telemetry.csv')
            observations.append(f'Команда изменилась с {number(before)}° на {number(target)}° в {number(t0)} с. Установление в ±2%: {number(settling)+" с" if reached else "Не достигнуто"}; средняя конечная ошибка: {final.display()}.')
            limitations.append('Установление в ±2% рассчитано по записанным отсчётам и имеет точность периода журнала; экстремум перерегулирования и нарастание взяты из C, когда доступны.')
        else:
            sampled('settling_roll_2pct_s','Установление крена в ±2% ступени',None,'с');observations.append('Нет данных для обнаружения ступени и оценки переходного процесса.')
        criteria.append('Полоса ±2% - определение показателя перехода, а не документированный предел времени приёмки. Не подменять её полосой 0,5° полной ошибки.')
        limitations.append('Камера отклоняется от надира по самой команде 10°. Выполнение манёвра оценивается относительно текущей команды, а не только направления на Землю.')
    if c.cid=='B02':
        cols=[f'omega_true_{x}_rad_s' for x in 'xyz'];refs=[f'omega_ref_body_true_{x}_rad_s' for x in 'xyz']
        if set(cols)<=set(d):
            w=d[cols].to_numpy(float);mag=np.linalg.norm(w,axis=1)
            for j,axis in enumerate('xyz'):
                sampled(f'omega_initial_{axis}',f'Начальная угловая скорость {axis.upper()}',float(w[0,j]),'рад/с',source='Начальное состояние telemetry.csv')
                sampled(f'omega_final_{axis}',f'Конечная угловая скорость {axis.upper()}',float(w[-1,j]),'рад/с',source='Конечное состояние telemetry.csv')
            sampled('omega_initial_norm','Начальная норма скорости',float(mag[0]),'рад/с');sampled('omega_final_norm','Конечная норма скорости',float(mag[-1]),'рад/с')
            rate2=config_number(c,'star_max_rate_squared')
            if rate2 is not None:
                ix=np.flatnonzero(mag<=math.sqrt(rate2));value=float(d.time_s.iloc[ix[0]]) if len(ix) else None
                sampled('rate_below_star_limit_s','Первое снижение скорости до порога сопровождения звёздного датчика (3°/с)',value,'с','ok' if value is not None else 'not_reached')
                observations.append(f'Норма скорости уменьшилась с {number(mag[0])} до {number(mag[-1])} рад/с; первое снижение до 3°/с: {number(value)} с.')
            if set(refs)<=set(d):sampled('omega_final_reference_error','Конечная норма ошибки скорости относительно задания',float(np.linalg.norm(w[-1]-d[refs].to_numpy(float)[-1])),'рад/с')
        settling=official('settling_camera_0p5deg_s','Установление камеры в допуске 0,5°','с')
        criteria.append(f'Документированная цель: ошибка камеры ≤0,5° с установлением ≤150 с. Измерено {settling.display()}; '+('цель выполнена в этом прогоне.' if settling.value is not None and settling.value<=150 else 'Не достигнуто или Нет данных.'))
        limitations.append('Начальная ориентация известна. Порог 3°/с относится к пригодности звёздного датчика; он не заменяет критерий наведения. Заданная скорость сопровождения ненулевая.')
    baseline=all_cases.get(c.spec.get('comparison_case','B00'))
    if c.cid in ['B03','B04','B05','B06']:
        intervals=c.scheduled_intervals();start,end=(intervals[0][:2] if intervals else (None,None))
        if start is None:limitations.append('Нет данных о временном интервале воздействия; оконное сравнение не рассчитано.')
        else:
            key='estimation_error_rms_deg' if c.cid!='B06' else 'camera_to_command_rms_deg'
            item=official(key,'RMS ошибки на интервале воздействия','°',start,end)
            if baseline:
                ok,why=compatible(c,baseline)
                if ok:
                    base,status=baseline.official(key,start,end)
                    indicators.append(Indicator('baseline_'+key,'RMS той же ошибки B00 на том же интервале',base,'°',status,start=start,end=end))
                    observations.append(f'На [{number(start)},{number(end)}) с RMS: {item.display()}; в B00: {number(base)}°. Разность: {number(item.value-base) if item.value is not None and base is not None else "Нет данных"}°.')
                else:limitations.append('Сравнение с B00 недопустимо: различаются '+', '.join(why)+'.')
            else:limitations.append('Нет данных контрольного прогона для парного сравнения.')
            if c.cid=='B04':
                frames=c.native('star_frames.csv');e=stat(frames,'measurement_error_deg',start=start,end=end)
                sampled('star_measurement_rms_event','RMS ошибки звёздного измерения на воздействии',e,'°',start=start,end=end,source='Все плановые нативные кадры star_frames.csv, 2 Гц')
                if e is not None:observations.append(f'RMS ошибки самого звёздного измерения на воздействии {number(e)}°; это отличается от ошибки MEKF.')
            if c.cid=='B05':
                for a,b,label in [(150,200,'до отключения'),(200,300,'во время отключения'),(400,500,'после восстановления')]:official('estimation_error_rms_deg','RMS MEKF '+label,'°',a,b)
                frames=c.native('star_frames.csv')
                if frames is not None and {'used_by_filter','forced_dropout'}<=set(frames):
                    mask=(frames.time_s>=start)&(frames.time_s<end);used=float(frames.loc[mask,'used_by_filter'].sum())
                    sampled('star_used_during_dropout','Принято звёздных кадров во время отключения',used,'кадров',start=start,end=end,source='Сумма событий used_by_filter по нативным кадрам')
                    after=frames[(frames.time_s>=end)&(frames.used_by_filter==1)];delay=float(after.time_s.iloc[0]-end) if len(after) else None
                    sampled('first_accepted_star_delay_after_dropout_s','Задержка первого принятого кадра после отключения',delay,'с','ok' if delay is not None else 'not_reached',start=end,source='Нативные события star_frames.csv')
                    observations.append(f'Во время отключения принято {number(used)} кадров; задержка возобновления {number(delay)} с.')
                    criteria.append('Проверка логики dropout: принято 0 кадров на интервале принудительного запрета. '+('Условие выполнено.' if used==0 else 'Условие нарушено.'))
                else:sampled('star_used_during_dropout','Принято кадров во время отключения',None,'кадров')
            if c.cid=='B06':
                official('settling_command_0p5deg_s','Восстановление полной ошибки в 0,5° после снятия момента','с',end,c.duration)
                observations.append('Дополнительный момент приложен к корпусу. Его знак и длительность показаны по зарегистрированному Mtest; момент ротора действует на корпус с противоположным знаком.')
        limitations.append('Один seed не доказывает статистическую значимость отличий. Q/R в этой серии неизменны.')
        if c.cid in ['B03','B04']:criteria.append('Предел допустимого ухудшения для этого опыта не задан; сравнение с B00 является наблюдением.')
    if c.cid.startswith('B07'):
        reduction=official('unload_reduction_pct','Снижение нормы накопленного момента за 5680 с','%')
        pair=all_cases.get('B07_OFF' if c.cid=='B07_ON' else 'B07_ON')
        if pair:
            ok,why=compatible(c,pair)
            if not ok:limitations.append('Парное сравнение разгрузки недопустимо: '+', '.join(why))
            else:observations.append(f'В этом прогоне норма момента изменилась с {h0.display()} до {h1.display()}; снижение {reduction.display()}. Пара показана на общих осях.')
        else:limitations.append('Нет данных парного прогона; вклад разгрузки не выделен.')
        if c.cid=='B07_ON':criteria.append('Документированные цели: снижение ≥30%, максимальная ошибка камеры к надиру ≤1°. '+('Обе цели выполнены в данной среде.' if reduction.value is not None and reduction.value>=30 and cam.value is not None and cam.value<=1 else 'Цели не выполнены или Нет данных.'))
        else:criteria.append('Это контрольный прогон без разгрузки. Требование снижения ≥30% к нему не применяется.')
        limitations.append('5680 с - округлённая длительность, а не точно один период. Дополнительное окно 2π/n сохранено в точных метриках C. Вывод зависит от выбранного магнитного поля.')
    # Diagnostics distinguish observed resource pressure from a physical violation.
    req=[c.official(f'u_req_{x}_max_abs_Nm')[0] for x in 'xyz'];actual=[c.official(f'u_actual_{x}_max_abs_Nm')[0] for x in 'xyz']
    for axis,requested,acted in zip('xyz',req,actual):
        column=f'u_req_{axis}_Nm'
        if requested is not None and acted is not None and column in d and float(np.ptp(d[column]))>1e-9 and acted<requested*1e-3:
            diagnostics.append(f'Подозрительное состояние оси {axis.upper()}: команда меняется, фактический момент меньше 0,1% максимального запроса. Проверить привод и ограничения.')
    if all(v is not None for v in req+actual):
        if max(req)>1e-9 and max(actual)<max(req)*1e-3:diagnostics.append('Подозрительное состояние: запрос момента есть, но фактический момент меньше 0,1% максимального запроса. Проверить привод, ограничения и регистрацию.')
        else:diagnostics.append(f'Запрошенный / фактический максимумы момента: {number(max(req))} / {number(max(actual))} Н·м. Признак «команда есть, привод почти не действует» не обнаружен по максимумам.')
    else:diagnostics.append('Нет данных для проверки связи запрошенного и фактического момента по точным максимумам C.')
    qdev,status=c.official('quaternion_max_norm_deviation')
    if qdev is not None:diagnostics.append(f'Максимальное отклонение нормы quaternion до нормировки (C): {number(qdev)}. '+('Отклонение выше 10⁻⁶ требует проверки.' if qdev>1e-6 else 'Порог диагностики 10⁻⁶ не превышен.'))
    else:diagnostics.append('Нет данных о точном отклонении нормы quaternion до нормировки.')
    limit=config_number(c,'wheel_momentum_limit');peaks=[c.official(f'h_{x}_max_abs_Nms')[0] for x in 'xyz']
    if limit is not None and all(x is not None for x in peaks):
        peak=max(peaks);ratio=peak/limit
        diagnostics.append(f'Наибольшая компонента накопленного момента {number(peak)} Н·м·с ({number(100*ratio)}% предела). '+('Превышен физический предел.' if peak>limit+5e-6 else 'Близко к пределу (≥95%); это расход ресурса, не доказанное насыщение.' if ratio>=.95 else 'Приближение к пределу по критерию 95% не обнаружено.'))
    if all(k in d for k in ['true_roll_deg','true_pitch_deg','true_yaw_deg']):
        span=max(float(np.ptp(d[k])) for k in ['true_roll_deg','true_pitch_deg','true_yaw_deg'])
        causes=[]
        if c.step_event():causes.append('изменение задания')
        if c.scheduled_intervals():causes.append('зарегистрированные воздействия')
        if any(v is not None and v>1e-11 for v in actual):causes.append('действие маховиков')
        cols=[f'omega_true_{x}_rad_s' for x in 'xyz'];refs=[f'omega_ref_body_true_{x}_rad_s' for x in 'xyz']
        if set(cols+refs)<=set(d) and np.linalg.norm(d[cols].iloc[0].to_numpy(float)-d[refs].iloc[0].to_numpy(float))>1e-4:causes.append('начальная закрутка')
        if span>.1 and not causes:diagnostics.append('Ориентация меняется более чем на 0,1° без найденной причины в доступных каналах; проверить Mgg/Mmag и полноту регистрации.')
        elif span>.1:diagnostics.append('Изменение ориентации сопровождается: '+', '.join(causes)+'. Само по себе изменение quaternion не является ошибкой: надирная система вращается.')
    limitations.append('Истинные величины доступны только в компьютерной модели; это не измерения реального спутника. Среда: '+c.meta['environment_profile']+'.')
    return {'case':c,'indicators':indicators,'observations':observations,'criteria':criteria,'diagnostics':diagnostics,'limitations':limitations,'figures':[]}
