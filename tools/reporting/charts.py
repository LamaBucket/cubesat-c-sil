"""Крупные тематические рисунки; не более трёх согласованных панелей."""
from __future__ import annotations
import os
from pathlib import Path
os.environ.setdefault('MPLCONFIGDIR',str(Path(__file__).resolve().parents[2]/'.mplconfig'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from .data import compatible
from .analysis import number, config_number

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.alpha':.22,'svg.fonttype':'none'})
COLORS=['#236b9e','#d17b27','#388863']

def figure(title,labels):
    n=len(labels);fig,axs=plt.subplots(n,1,figsize=(11.6,3.8 if n==1 else 6.1 if n==2 else 8),sharex=True,squeeze=False)
    axes=list(axs[:,0]);fig.suptitle(title,fontsize=15,fontweight='bold',x=.08,ha='left')
    for ax,label in zip(axes,labels):ax.set_ylabel(label)
    axes[-1].set_xlabel('Локальное время опыта, с');return fig,axes

def line(ax,df,column,label,**kwargs):
    if df is None or column not in df:
        ax._missing_series=getattr(ax,'_missing_series',[])+[(column,label)]
        return False
    ax.plot(df.time_s,df[column],label=label,lw=1,**kwargs);return True

def mark(axes,c):
    for ax in axes:
        for a,b,label in c.scheduled_intervals():ax.axvspan(a,b,color='#c86d53',alpha=.09,label=label,gid='event')
        event=c.step_event()
        if event:ax.axvline(event[0],color='#5e6570',ls='--',lw=1,label=f'Смена задания в {number(event[0])} с',gid='event')

def save(fig,axes,c,out,name,caption):
    for ax in axes:
        for column,label in getattr(ax,'_missing_series',[]):
            message=f'Нет данных для линии «{label}»: отсутствует {column}.'
            if message not in c.notes:c.notes.append(message)
    counts=[sum(a.get_gid()!='event' and 'предел' not in a.get_label().lower() for a in ax.lines)+len(ax.collections) for ax in axes]
    if not any(counts):plt.close(fig);c.notes.append('Нет данных для рисунка «'+str(fig._suptitle.get_text())+'».');return None
    for ax,n in zip(axes,counts):
        if not n:ax.text(.5,.5,'Нет данных',transform=ax.transAxes,ha='center',va='center')
        handles,labels=ax.get_legend_handles_labels();dedup=dict(zip(labels,handles))
        if dedup:ax.legend(dedup.values(),dedup.keys(),loc='best',fontsize=8,ncol=1 if len(dedup)<4 else 2)
        if isinstance(ax.yaxis.get_major_formatter(),matplotlib.ticker.ScalarFormatter):
            ax.ticklabel_format(axis='y',style='sci',scilimits=(-3,4),useMathText=True)
    fig.text(.08,.015,'Модель: reference_simintech · Среда: '+c.meta['environment_profile'],fontsize=8,color='#596775')
    fig.tight_layout(rect=(0,.035,1,.95));out.mkdir(parents=True,exist_ok=True)
    p=out/(name+'.png');fig.savefig(p,dpi=250);fig.savefig(p.with_suffix('.svg'));plt.close(fig)
    return {'path':p,'svg':p.with_suffix('.svg'),'caption':caption,'title':fig._suptitle.get_text()}

def orientation(c,out,three=False):
    angles=['roll','pitch','yaw'] if three else ['roll'];names=['Крен X','Тангаж Y','Рыскание Z']
    fig,axes=figure('Задание, истинная ориентация и оценка MEKF',[names[i]+', °' for i in range(len(angles))])
    for ax,angle in zip(axes,angles):
        for stem,label,color,style in [('ref','Задание','#24323e','--'),('true','Истинная ориентация',COLORS[0],'-'),('est','Оценка MEKF',COLORS[1],':')]:line(ax,c.data,f'{stem}_{angle}_deg',label,color=color,ls=style)
    mark(axes,c)
    return save(fig,axes,c,out,'orientation','Углы заданы относительно движущейся надирной системы. Ступень задания не означает скачок фактической ориентации. В B01 отклонение 10° от надира является командой.')

def accuracy(c,out):
    fig,axes=figure('Ошибки камеры и оценки ориентации',['Угол камеры, °','Ошибка MEKF, °'])
    line(axes[0],c.data,'camera_to_command_deg','Ошибка относительно текущей команды',color=COLORS[0])
    line(axes[0],c.data,'camera_to_nadir_deg','Абсолютная ошибка относительно надира',color=COLORS[1])
    line(axes[1],c.data,'estimation_error_deg','Ошибка оценки MEKF',color=COLORS[2]);mark(axes,c)
    return save(fig,axes,c,out,'accuracy','Ошибка камеры относительно команды и угол к надиру показаны раздельными линиями. MEKF имеет отдельный масштаб. Точные экстремумы приведены из metrics.csv, а не с этого рисунка.')

def wheels(c,out,x_only=False):
    fig,axes=figure('Моменты и ресурс маховиков',['Крутящий момент ротора, Н·м','Накопленный момент, Н·м·с'])
    for i,axis in enumerate('x' if x_only else 'xyz'):
        line(axes[0],c.data,f'u_req_{axis}_Nm','Запрошенный момент '+axis.upper(),color=COLORS[i],ls='--',alpha=.75)
        line(axes[0],c.data,f'u_actual_{axis}_Nm','Фактический момент '+axis.upper(),color=COLORS[i])
        line(axes[1],c.data,f'h_true_{axis}_Nms','Накопленный момент '+axis.upper(),color=COLORS[i])
    for ax in axes:ax.relim();ax.autoscale_view()
    limit=config_number(c,'wheel_momentum_limit');torque=config_number(c,'wheel_torque_limit')
    for ax,lim in [(axes[0],torque),(axes[1],limit)]:
        if lim:
            low,high=ax.get_ylim()
            # Draw capacity only when the plot actually approaches it; retain a useful scale.
            if max(abs(low),abs(high))>.75*lim:
                ax.axhline(lim,color='gray',ls=':',label='Положительный предел прибора');ax.axhline(-lim,color='gray',ls=':',label='Отрицательный предел прибора')
    mark(axes,c)
    peaks=[c.official(f'u_actual_{axis}_max_abs_Nm')[0] for axis in 'xyz'];known=[x for x in peaks if x is not None]
    caption='Масштаб выбран по данным. max(abs(u)) по полной сетке C: '+(number(max(known))+' Н·м.' if known else 'Нет данных.')
    caption+=' Положительный момент ротора действует на корпус с противоположным знаком. Предел момента '+(number(torque)+' Н·м' if torque else 'не указан')+'; предел накопленного момента '+(number(limit)+' Н·м·с.' if limit else 'не указан.')
    return save(fig,axes,c,out,'wheels',caption)

def wheel_momentum(c,out):
    fig,axes=figure('Кинетический момент маховиков по всем осям',[f'Кинетический момент {axis}\nН·м·с' for axis in 'XYZ'])
    limit=config_number(c,'wheel_momentum_limit')
    for i,(ax,axis) in enumerate(zip(axes,'xyz')):
        column=f'h_true_{axis}_Nms'
        line(ax,c.data,column,'Кинетический момент маховика '+axis.upper(),color=COLORS[i])
        if column in c.data:
            low,high=ax.get_ylim()
            # Keep each component readable; show nearby signed limits without
            # forcing small Y/Z variations onto the scale of a preloaded X wheel.
            if limit is not None and limit>0:
                for signed in [-limit,limit]:
                    if low<=signed<=high:ax.axhline(signed,color='gray',ls=':',label='Предел кинетического момента')
            if np.count_nonzero(c.data[column].to_numpy(float))==0:
                ax.set_yticks([0]);ax.text(.5,.7,'Зарегистрированный кинетический момент равен 0',transform=ax.transAxes,ha='center',fontsize=9)
    mark(axes,c)
    caption='Одинаковый выход для всех опытов: hX(t), hY(t), hZ(t) из telemetry.csv. Каждая компонента показана отдельно в осях корпуса, в Н·м·с, с собственным масштабом; ось времени общая. Знак компоненты сохранён.'
    caption+=' Предел каждой компоненты: '+(number(limit)+' Н·м·с; пунктир показан, если предел попадает в выбранный диапазон.' if limit is not None else 'Нет данных.')
    return save(fig,axes,c,out,'wheel_momentum',caption)

def velocity(c,out):
    fig,axes=figure('Гашение закрутки и сопровождение заданной скорости',[f'Скорость {x}, рад/с' for x in 'XYZ'])
    for ax,x in zip(axes,'xyz'):
        line(ax,c.data,f'omega_true_{x}_rad_s','Истинная угловая скорость',color=COLORS[0]);line(ax,c.data,f'omega_ref_body_true_{x}_rad_s','Заданная угловая скорость',color=COLORS[1],ls='--')
    mark(axes,c);return save(fig,axes,c,out,'velocity','Три компоненты сравниваются с соответствующими заданными скоростями в истинных корпусных осях. При орбитальном сопровождении заданная скорость не равна нулю.')

def gyro(c,out):
    native=c.native('gyro_samples.csv');fig,axes=figure('Гироскоп: короткое окно изменения шума',['Угловая скорость X, рад/с'])
    if native is not None:
        for column,label,color in [('omega_true_x_rad_s','Истинная угловая скорость',COLORS[0]),('omega_measured_x_rad_s','Измеренная скорость',COLORS[1]),('pre_noise_average_x_rad_s','Усреднённая скорость до шума',COLORS[2])]:line(axes[0],native,column,label,color=color,alpha=.8)
    intervals=c.scheduled_intervals();start=intervals[0][0] if intervals else float(c.data.time_s.iloc[0]);axes[0].set_xlim(max(0,start-2),start+2);mark(axes,c)
    return save(fig,axes,c,out,'gyro','Показаны все нативные отсчёты гироскопа, а не удерживаемые копии из telemetry.csv. Период гироскопа 8 мс, прогноз MEKF - 1 мс. Разность измерения и истины включает FIR, шум и квантование.')

def comparison(c,base,out):
    if base is None or not compatible(c,base)[0]:c.notes.append('Нет сопоставимых данных B00 для рисунка сравнения.');return None
    fig,axes=figure('Сравнение ошибки MEKF с номинальным режимом',['Ошибка оценки MEKF, °'])
    line(axes[0],base.data,'estimation_error_deg','B00: номинальный режим',color=COLORS[0]);line(axes[0],c.data,'estimation_error_deg',c.cid+': опыт с воздействием',color=COLORS[1]);mark(axes,c)
    intervals=c.scheduled_intervals()
    if intervals:
        a,b,_=intervals[0];axes[0].set_xlim(max(0,a-50),min(c.duration,b+50))
    return save(fig,axes,c,out,'comparison','Сопоставимые временные оси и одинаковый seed. RMS внутри интервала воздействия взят из точных метрик C. Один seed не позволяет сделать вывод о статистической значимости различий.')

def star_error(c,base,out):
    frames=c.native('star_frames.csv');fig,axes=figure('Ошибка звёздного измерения и ошибка MEKF',['Угловая ошибка, °'])
    if frames is not None and 'measurement_error_deg' in frames:axes[0].scatter(frames.time_s,frames.measurement_error_deg,s=9,label='Ошибка звёздного измерения, все кадры',color=COLORS[1],alpha=.8)
    line(axes[0],c.data,'estimation_error_deg','Ошибка оценки MEKF',color=COLORS[2])
    if base is not None and compatible(c,base)[0]:
        bf=base.native('star_frames.csv')
        if bf is not None and 'measurement_error_deg' in bf:axes[0].scatter(bf.time_s,bf.measurement_error_deg,s=6,label='B00: ошибка звёздного измерения',color=COLORS[0],alpha=.6)
    intervals=c.scheduled_intervals()
    if intervals:axes[0].set_xlim(intervals[0][0],intervals[0][1])
    mark(axes,c);return save(fig,axes,c,out,'star_error','Каждая точка - новый плановый кадр 2 Гц. Между кадрами MEKF продолжает прогноз по гироскопу; ошибка измерения и ошибка оценки фильтра различаются. Недопущенные кадры сохраняются как диагностические данные.')

def star_events(c,out):
    frames=c.native('star_frames.csv');fig,axes=figure('Нативные события звёздного датчика',['Состояния плановых кадров'])
    labels=[('physical_valid','Физически пригодный кадр'),('forced_dropout','Принудительный запрет кадров'),('effective_valid','Кадр допущен к фильтру'),('used_by_filter','Кадр использован MEKF')]
    for i,(column,label) in enumerate(labels):
        if frames is not None and column in frames:
            axes[0].plot(frames.time_s,frames[column]+i*1.35,lw=.6,alpha=.5,color=COLORS[i%3]);axes[0].scatter(frames.time_s,frames[column]+i*1.35,s=5,label=label,color=COLORS[i%3])
    axes[0].set_yticks([.5+i*1.35 for i in range(4)],['Пригодность','Запрет','Допуск','Принятие']);mark(axes,c)
    return save(fig,axes,c,out,'star_events','Каждый маркер относится к отдельному плановому кадру star_frames.csv. Сумма прореженного star_new не используется. Принятие фильтром является событием одного такта; строки разнесены по высоте для читаемости.')

def disturbance(c,out):
    fig,axes=figure('Фактически зарегистрированный внешний момент',['Момент на корпусе X, Н·м'])
    if 'Mtest_x_Nm' in c.data:axes[0].step(c.data.time_s,c.data.Mtest_x_Nm,where='post',label='Приложенный внешний момент X',color=COLORS[0])
    mark(axes,c);return save(fig,axes,c,out,'disturbance','Это физический момент Mtest в осях корпуса по telemetry.csv. Входной CSV задаёт расписание; фактическая регистрация показана отдельно.')

def external_moments(c,out):
    fig,axes=figure('Внешние моменты, действующие на корпус',['Гравитационно-градиентный\nмомент, Н·м','Магнитный момент\nкатушек, Н·м','Дополнительный тестовый\nмомент, Н·м'])
    for ax,stem,label in zip(axes,['Mgg','Mmag','Mtest'],['Гравитационно-градиентный момент','Магнитный момент катушек','Тестовый момент']):
        for i,x in enumerate('xyz'):
            line(ax,c.data,f'{stem}_{x}_Nm',label+' '+x.upper(),color=COLORS[i],ls=['-','--',':'][i])
        columns=[f'{stem}_{x}_Nm' for x in 'xyz']
        if set(columns)<=set(c.data) and np.count_nonzero(c.data[columns].to_numpy(float))==0:
            ax.set_yticks([0]);ax.text(.5,.7,'Все зарегистрированные компоненты равны 0 Н·м',transform=ax.transAxes,ha='center',fontsize=9)
    mark(axes,c)
    return save(fig,axes,c,out,'external_moments','Три физических внешних момента показаны раздельно, каждый со своим масштабом. Компоненты X/Y/Z записаны в осях корпуса. Mmag — управляемое воздействие катушек, Mtest — испытательное воздействие. Момент −u_actual от маховиков является внутренним обменом и показан отдельно в графиках маховиков. Линии получены из прореженной telemetry.csv.')

def unloading(c,pair,out,camera=False):
    if pair is None or not compatible(c,pair)[0]:c.notes.append('Нет сопоставимого парного прогона разгрузки.');return None
    fig,axes=figure('Разгрузка: ошибка камеры обоих прогонов' if camera else 'Разгрузка: накопленный момент обоих прогонов',['Ошибка камеры к надиру, °' if camera else 'Норма накопленного момента, Н·м·с'])
    for current in [c,pair]:line(axes[0],current.data,'camera_to_nadir_deg' if camera else 'h_norm_Nms','Разгрузка включена' if current.cid.endswith('_ON') else 'Разгрузка выключена',color=COLORS[1] if current.cid.endswith('_ON') else COLORS[0],ls='-' if current.cid.endswith('_ON') else '--')
    if camera:axes[0].axhline(1,color='#a45b51',ls=':',label='Проектный предел ошибки камеры 1°')
    return save(fig,axes,c,out,'unloading_camera' if camera else 'unloading_momentum','Сравнение выполнено на одной временной оси. '+('Предел ошибки камеры проверяется по точному максимуму C, не по прореженной линии.' if camera else 'Сравнивается полная норма, поскольку компоненты h меняются при вращении корпуса. Снижение нормы сопоставляется с ошибкой наведения.'))

def make_charts(section,all_cases,out):
    c=section['case'];base=all_cases.get(c.spec.get('comparison_case','B00'));actions=[]
    if c.cid=='B00':actions=[lambda:orientation(c,out,True),lambda:accuracy(c,out),lambda:wheels(c,out)]
    elif c.cid=='B01':actions=[lambda:orientation(c,out),lambda:accuracy(c,out),lambda:wheels(c,out,True)]
    elif c.cid=='B02':actions=[lambda:velocity(c,out),lambda:accuracy(c,out),lambda:wheels(c,out)]
    elif c.cid=='B03':actions=[lambda:gyro(c,out),lambda:comparison(c,base,out),lambda:wheels(c,out)]
    elif c.cid=='B04':actions=[lambda:star_error(c,base,out),lambda:comparison(c,base,out),lambda:orientation(c,out)]
    elif c.cid=='B05':actions=[lambda:star_events(c,out),lambda:comparison(c,base,out),lambda:orientation(c,out)]
    elif c.cid=='B06':actions=[lambda:disturbance(c,out),lambda:orientation(c,out),lambda:wheels(c,out,True),lambda:accuracy(c,out)]
    elif c.cid.startswith('B07'):actions=[lambda:unloading(c,all_cases.get('B07_OFF' if c.cid.endswith('_ON') else 'B07_ON'),out),lambda:unloading(c,all_cases.get('B07_OFF' if c.cid.endswith('_ON') else 'B07_ON'),out,True)]
    else:actions=[lambda:orientation(c,out),lambda:accuracy(c,out)]
    actions.append(lambda:wheel_momentum(c,out))
    if any(f'{stem}_{x}_Nm' in c.data for stem in ['Mgg','Mmag','Mtest'] for x in 'xyz'):
        actions.append(lambda:external_moments(c,out))
    section['figures']=[r for action in actions if (r:=action()) is not None]
