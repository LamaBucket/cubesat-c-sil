"""HTML и ReportLab PDF: развитие предоставленного прототипа cubesat_report.py."""
from __future__ import annotations
import html
import os
from pathlib import Path
from .definitions import CASES,INPUT_NAMES
from .analysis import number,STATUS
from .context import initial_table,moment_table

def esc(s):return html.escape(str(s),quote=True)
def environment_note(profile):
    if profile=='analytic_demo':
        description='analytic_demo — синтетическое дипольное поле и постоянное направление Солнца, а не исходная среда IGRF/SOFA.'
    else:
        description='original_tables — загруженные таблицы орбиты, магнитного поля и Солнца в осях O0; линейная интерполяция без перехода к analytic_demo. Происхождение и хэш таблицы указаны в run_metadata.json. Расчёты IGRF/SOFA не регенерировались независимо; точность среды ограничена предоставленными экспортами.'
    return description+' Результаты одного seed не доказывают статистической значимости. SIL не подтверждает драйверы и сроки исполнения STM32.'
def relative(path,out):return Path(os.path.relpath(path,out)).as_posix()
def goal(c):
    if c.spec.get('goal'):return c.spec['goal']
    if c.cid=='B01':
        event=c.step_event()
        return (f'В {number(event[0])} с меняем команду крена с {number(event[1])}° на {number(event[2])}° относительно надира; измеряем переходный процесс.' if event else 'Проверяем переход на новую уставку. Нет данных о самой ступени.')
    dynamic={'B03':'Проверяем реакцию MEKF и управления на усиление шума гироскопа.','B04':'Проверяем реакцию MEKF на ухудшение звёздного измерения.','B05':'Проверяем прогноз фильтра при запрете звёздных коррекций и восстановление после него.','B06':'Проверяем реакцию корпуса и маховиков на дополнительный физический момент.','B07_OFF':'Контрольный прогон без магнитной разгрузки для оценки её вклада.','B07_ON':'Проверяем уменьшение накопленного момента при включённой разгрузке и изменение ошибки наведения.'}
    return dynamic.get(c.cid,CASES.get(c.cid,('', 'Цель в manifest не указана; показаны доступные наблюдения.'))[1])
def schedule(c):
    if c.inputs is None:return [('Нет данных','Расписание воздействий отсутствует')]
    rows=[];prev=None
    for r in c.inputs.to_dict('records'):
        changes=[]
        for k,v in r.items():
            if k=='time_s':continue
            if prev is not None and float(v)==float(prev[k]):continue
            if prev is None and float(v)==0 and k not in ('star_dropout','unload_enabled'):continue
            changes.append(INPUT_NAMES.get(k,k)+' = '+number(float(v)))
        if changes:rows.append((number(float(r['time_s']))+' с','; '.join(changes)))
        prev=r
    return rows

def key_indicators(section):
    c=section['case'];items=section['indicators']
    common={'attitude_command_error_max_deg','camera_to_nadir_max_deg','camera_to_command_max_deg','estimation_error_rms_deg'}
    special={
        'B00':{'u_actual_x_max_abs_Nm','u_actual_y_max_abs_Nm','u_actual_z_max_abs_Nm'},
        'B01':{'rise_10_90_s','overshoot_pct','settling_roll_2pct_s','signed_roll_error_mean_deg','last_roll_error_deg'},
        'B02':{'omega_initial_norm','omega_final_norm','rate_below_star_limit_s','settling_camera_0p5deg_s','omega_final_reference_error'},
        'B03':{'baseline_estimation_error_rms_deg'},'B04':{'baseline_estimation_error_rms_deg','star_measurement_rms_event'},
        'B05':{'baseline_estimation_error_rms_deg','star_used_during_dropout','first_accepted_star_delay_after_dropout_s'},
        'B06':{'camera_to_command_rms_deg','baseline_camera_to_command_rms_deg','settling_command_0p5deg_s'},
        'B07_ON':{'h_initial_norm_Nms','h_final_norm_Nms','unload_reduction_pct'},
        'B07_OFF':{'h_initial_norm_Nms','h_final_norm_Nms','unload_reduction_pct'}}
    return [i for i in items if i.key in common|special.get(c.cid,set()) or (i.key=='estimation_error_rms_deg' and i.start>0) or (c.cid=='B02' and i.key.startswith(('omega_initial_','omega_final_')))]

def window(i):return f'[{number(i.start)}; {number(i.end)}'+(')' if (i.start,i.end) in [(150,200),(200,300),(200,230)] else ']')+' с'
def readme_measurements(c):
    gyro=c.meta.get('gyro_period_s');star=c.meta.get('star_period_s');core=c.meta.get('core_period_s')
    return ('Истинная и заданная ориентация, оценка MEKF, скорости, моменты маховиков и камеры регистрируются в telemetry.csv. '
            'Гироскоп: '+(number(gyro)+' с' if gyro else 'Нет данных о периоде')+'; звёздные кадры: '+(number(star)+' с' if star else 'Нет данных о периоде')+'; прогноз MEKF: '+(number(core)+' с' if core else 'Нет данных о периоде')+'. '
            'Пригодность и принятие звёздных кадров оцениваются по нативным событиям. Экстремумы и RMS C рассчитаны на полной вычислительной сетке.')

def write_appendix(sections,out):
    blocks=[];linked=set();old_dirs=set()
    for s in sections:
        c=s['case'];files=[]
        for name in ['telemetry.csv','metrics.csv','gyro_samples.csv','star_frames.csv','run_metadata.json']:
            if (c.folder/name).exists():files.append(f'<a href="{esc(relative(c.folder/name,out))}">{esc(name)}</a>')
        old=c.folder.parent/'plots';charts=[]
        old_dirs.add(old)
        if old.exists():
            for p in sorted(old.glob(c.cid+'*.png')):
                charts.append(f'<li><a href="{esc(relative(p,out))}">{esc(p.stem)}</a></li>');linked.add(p)
        blocks.append(f'<h2>{esc(c.cid)}</h2><p>{" · ".join(files)}</p><ul>{"".join(charts)}</ul>')
    remaining=[p for folder in old_dirs for p in sorted(folder.glob('*.png')) if p not in linked]
    if remaining:blocks.append('<h2>Общие первичные графики сравнения</h2><ul>'+''.join(f'<li><a href="{esc(relative(p,out))}">{esc(p.stem)}</a></li>' for p in remaining)+'</ul>')
    text='<!doctype html><html lang="ru"><meta charset="utf-8"><title>Техническое приложение CubeSat</title><style>body{font:16px sans-serif;max-width:1100px;margin:40px auto;line-height:1.6}a{color:#236b9e}</style><h1>Техническое приложение</h1><p>Первичные диагностические графики сохранены без изменения. Их прежние подписи и плотная компоновка оставлены для трассировки. Основной отчёт использует новые русскоязычные рисунки.</p><p><a href="metrics_details.csv">Все показатели отчёта с источниками и статусами</a> · <a href="initial_conditions.csv">Начальные условия</a> · <a href="external_moments.csv">Внешние моменты</a></p>'+''.join(blocks)+'</html>'
    (out/'technical_appendix.html').write_text(text,encoding='utf-8')

def render_html(sections,out,run,overview):
    # Card/TOC/figure structure and Russian captions follow the supplied prototype.
    css='''
    :root{font-family:Arial,"DejaVu Sans",sans-serif;color:#172131;background:#f3f5f8}*{box-sizing:border-box}
    body{margin:0;line-height:1.6}header{background:#152a42;color:#fff;padding:36px max(5vw,24px)}header p{max-width:1100px;color:#d9e3ed}
    main{max-width:1180px;margin:auto;padding:20px}section{background:white;border:1px solid #dfe5ec;border-radius:12px;padding:26px;margin:24px 0}
    nav a{display:inline-block;margin:5px 8px 5px 0;background:#eef3f8;color:#19426b;padding:7px 12px;border-radius:7px;text-decoration:none}
    h1{line-height:1.25}h2{border-bottom:1px solid #d7dce5;padding-bottom:10px}h3{margin-bottom:6px}a{color:#236b9e}
    table{width:100%;border-collapse:collapse;font-size:.92rem}td,th{padding:10px;border-bottom:1px solid #e7eaf0;text-align:left;vertical-align:top}th{background:#f1f5fa}
    .table-scroll{overflow:auto}.source{font-size:.8rem;color:#5d6876}.figure{margin:28px 0}.figure img{width:100%;height:auto;border:1px solid #e6eaf0;border-radius:8px}
    figcaption{color:#475262;font-size:.92rem;padding:8px 2px}.notice{padding:12px 16px;border-left:3px solid #5b8295;background:#edf5f8;margin:10px 0}.limitation{background:#fff9e9;border-color:#bd8f47}
    .pill{background:#edf4fc;color:#23486d;padding:5px 8px;border-radius:6px}.small{font-size:.88rem}.muted{color:#5d6876}
    .case-report{background:white;border:1px solid #dfe5ec;border-radius:12px;margin:14px 0;scroll-margin-top:16px}
    .case-report>summary{cursor:pointer;padding:18px 24px;font-weight:bold;font-size:1.15rem;color:#19426b;list-style-position:inside}
    .case-report>summary:hover{background:#f1f5fa;border-radius:12px}.case-report>summary:focus-visible{outline:3px solid #236b9e;outline-offset:3px}
    .case-report[open]>summary{border-bottom:1px solid #dfe5ec}.case-content{padding:4px 26px 26px}
    .report-controls{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0}button{font:inherit;cursor:pointer;background:white;border:1px solid #b9c9d8;border-radius:7px;padding:8px 14px;color:#19426b}
    @media(max-width:700px){main{padding:8px}section{padding:14px}.case-report>summary{padding:16px}.case-content{padding:4px 14px 14px}td,th{padding:6px}}
    @media print{body{background:white}header{color:black;background:white}section,.case-report{border:0}.case-report>.case-content{display:block!important}.report-controls{display:none}figure{break-inside:avoid}}
    '''
    nav=''.join(f'<a href="#{esc(s["case"].cid)}">{esc(s["case"].cid)} · {esc(s["case"].title)}</a>' for s in sections)
    rows=''.join('<tr>'+''.join(f'<td>{esc(v)}</td>' for v in row)+'</tr>' for row in overview)
    blocks=[]
    for s in sections:
        c=s['case'];items=key_indicators(s)
        context=s['context']
        def table_rows(values):return ''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in row)+'</tr>' for row in values)
        setup=f'''<h3>Начальные условия и состояние при начале опыта</h3>
        <p>Профиль НУ: {esc(context['profile'])}. Прогрев: {number(context['warmup_s'])} с. Начало записи: t=0 с, t_abs={number(context['time_abs_s'])} с. Предел каждой компоненты h: {number(context['wheel_h_limit_Nms'])} Н·м·с.</p>
        <p class="small">{esc(context['initial_note'])}</p><div class="table-scroll"><table><tr><th>Величина</th><th>Заданные НУ, t_abs=0</th><th>Фактическое начало записи, t=0</th></tr>{table_rows(initial_table(context))}</table></div>
        <p class="source">Источники: сохранённый снимок initial_states.csv и конфигурации в run_metadata.json; первый отсчёт telemetry.csv. Заполнение ресурса в процентах не означает срабатывание ограничителя.</p><p class="notice limitation">{esc(context['rotor_note'])}</p>
        <h3>Какие внешние моменты действуют</h3><p class="small">{esc(context['moment_note'])}</p>
        <table><tr><th>Механизм</th><th>max |Mx|; max |My|; max |Mz|, Н·м</th><th>max нормы, Н·м</th></tr>{table_rows(moment_table(context))}</table>
        <p class="source">{esc(context['sampled_note'])}</p><p class="small"><a href="initial_conditions.csv">Все НУ в CSV</a> · <a href="external_moments.csv">Таблица внешних моментов CSV</a></p>'''
        ir=''.join(f'<tr><td>{esc(i.label)}</td><td>{esc(i.display())}</td><td>{esc(window(i))}</td><td class="source">{esc(i.source)}{("; "+esc(i.comment)) if i.comment else ""}</td></tr>' for i in items)
        events=''.join(f'<tr><td>{esc(t)}</td><td>{esc(v)}</td></tr>' for t,v in schedule(c))
        def paragraphs(values,kind='notice'):return ''.join(f'<p class="{kind}">{esc(v)}</p>' for v in values)
        figs=''.join(f'<figure class="figure"><img loading="lazy" src="{esc(relative(f["path"],out))}" alt="{esc(f["title"])}"><figcaption>{esc(f["caption"])} <a href="{esc(relative(f["svg"],out))}">Векторный SVG</a></figcaption></figure>' for f in s['figures'])
        blocks.append(f'''<details class="case-report" id="case-{esc(c.cid)}" data-case="{esc(c.cid)}"><summary>{esc(c.cid)} · {esc(c.title)}</summary><div class="case-content" id="{esc(c.cid)}"><p>{esc(goal(c))}</p>
        <p class="small"><span class="pill">Среда: {esc(c.meta['environment_profile'])}</span> Начальное число ГСЧ: {esc(c.meta.get('seed','Нет данных'))}; длительность {number(c.duration)} с; прогрев {number(c.meta.get('warmup_s'))} с.</p>
        <h3>Поданные входы и время воздействия</h3><table><tr><th>Время</th><th>Изменения полного входа</th></tr>{events}</table>
        {setup}<h3>Какие данные измерялись</h3><p class="small">{esc(readme_measurements(c))}</p>
        <h3>Числовые показатели и их происхождение</h3><div class="table-scroll"><table><tr><th>Показатель</th><th>Значение / статус</th><th>Окно</th><th>Источник</th></tr>{ir}</table></div>
        <h3>Наблюдения по фактическим значениям</h3>{paragraphs(s['observations'] or ['Нет данных для числового вывода.'])}
        <h3>Критерии и соответствие</h3>{paragraphs(s['criteria'] or ['Документированный критерий приёмки этого опыта не задан.'])}
        {figs}<h3>Диагностика регистрации и ресурсов</h3>{paragraphs(s['diagnostics'])}
        <h3>Ограничения интерпретации</h3>{paragraphs(s['limitations']+c.notes,'notice limitation')}<p><a href="#contents">К оглавлению</a></p></div></details>''')
    env=sections[0]['case'].meta['environment_profile']
    script='''
    const cases = Array.from(document.querySelectorAll('details.case-report'));
    function openLinkedCase() {
      let id;
      try { id = decodeURIComponent(location.hash.slice(1)); } catch (_) { return; }
      const target = document.getElementById(id);
      const selected = target && target.closest('details.case-report');
      if (!selected) return;
      cases.forEach(item => { item.open = item === selected; });
      selected.scrollIntoView({block: 'start'});
    }
    document.addEventListener('click', event => {
      const link = event.target.closest('a[href^="#"]');
      if (link && link.hash === location.hash) openLinkedCase();
    });
    window.addEventListener('hashchange', openLinkedCase);
    document.getElementById('expand-cases').addEventListener('click', () => cases.forEach(item => { item.open = true; }));
    document.getElementById('collapse-cases').addEventListener('click', () => cases.forEach(item => { item.open = false; }));
    let beforePrint = [];
    window.addEventListener('beforeprint', () => {
      beforePrint = cases.map(item => item.open);
      cases.forEach(item => { item.open = true; });
    });
    window.addEventListener('afterprint', () => cases.forEach((item, index) => { item.open = beforePrint[index] || false; }));
    openLinkedCase();
    '''
    doc=f'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CubeSat C SIL · отчёт</title><style>{css}</style></head>
    <body><header><h1>CubeSat 6U<br>Отчёт по системе ориентации</h1><p>Серия {esc(run.name)} · Среда: {esc(env)}. Наблюдения, критерии соответствия и ограничения приведены раздельно.</p><p>CSV сохранены без изменений. HTML и PDF построены из одной модели показателей и пояснений.</p></header><main>
    <section id="contents"><h2>Оглавление</h2><nav>{nav}</nav><p><a href="report.pdf">Скачать PDF</a> · <a href="summary.csv">Сводная таблица CSV</a> · <a href="technical_appendix.html">Техническое приложение</a></p>
    <h2>Сводка серии</h2><p class="small">Максимумы и RMS ниже взяты из metrics.csv C за весь опыт, включая переходные процессы. «Нет данных» не заменяется нулём.</p><div class="table-scroll"><table><tr><th>Опыт</th><th>Макс. ошибка команды, °</th><th>RMS MEKF, °</th><th>Макс. ошибка камеры к надиру, °</th><th>Конечная норма h, Н·м·с</th></tr>{rows}</table></div>
    <p class="notice limitation">{esc(environment_note(env))}</p></section>
    <h2>Опыты</h2><p class="muted">Нажмите на название опыта, чтобы раскрыть НУ, показатели и графики. Во всех опытах есть график кинетического момента маховиков по осям X, Y, Z.</p>
    <div class="report-controls"><button id="expand-cases" type="button">Развернуть все опыты</button><button id="collapse-cases" type="button">Свернуть все опыты</button></div>
    {''.join(blocks)}</main><script>{script}</script></body></html>'''
    path=out/'report.html';path.write_text(doc,encoding='utf-8');return path

def render_pdf(sections,out,run,overview):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase import pdfmetrics
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak,KeepTogether
    import matplotlib
    fonts=Path(matplotlib.get_data_path())/'fonts/ttf'
    pdfmetrics.registerFont(TTFont('Satellite',str(fonts/'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('SatelliteBold',str(fonts/'DejaVuSans-Bold.ttf')))
    pdfmetrics.registerFontFamily('Satellite',normal='Satellite',bold='SatelliteBold',italic='Satellite',boldItalic='SatelliteBold')
    styles=getSampleStyleSheet()
    for name in ['Normal','BodyText','Heading1','Heading2','Heading3']:styles[name].fontName='Satellite'
    styles.add(ParagraphStyle('TitleRU',fontName='SatelliteBold',fontSize=24,leading=30,spaceAfter=18,textColor=colors.HexColor('#152a42')))
    styles.add(ParagraphStyle('SectionRU',fontName='SatelliteBold',fontSize=16,leading=21,spaceAfter=12))
    styles.add(ParagraphStyle('LabelRU',fontName='SatelliteBold',fontSize=11,leading=15,spaceBefore=8,spaceAfter=5,keepWithNext=True))
    styles.add(ParagraphStyle('BodyRU',fontName='Satellite',fontSize=9,leading=13,spaceAfter=6))
    styles.add(ParagraphStyle('SmallRU',fontName='Satellite',fontSize=7.6,leading=10.6,spaceAfter=3))
    width=178*mm
    class Doc(SimpleDocTemplate):
        def afterFlowable(self,flowable):
            if isinstance(flowable,Paragraph) and getattr(flowable,'case_id',None):
                self.canv.bookmarkPage(flowable.case_id);self.canv.addOutlineEntry(flowable.getPlainText(),flowable.case_id,0)
    doc=Doc(str(out/'report.pdf'),pagesize=A4,leftMargin=16*mm,rightMargin=16*mm,topMargin=17*mm,bottomMargin=17*mm,title='CubeSat 6U - отчёт по системе ориентации',author='CubeSat C SIL')
    p=lambda text,style='BodyRU':Paragraph(esc(text),styles[style])
    def table(rows,widths,header=False):
        t=Table([[p(str(x),'SmallRU') for x in row] for row in rows],colWidths=widths,repeatRows=1 if header else 0,hAlign='LEFT')
        cmds=[('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.25,colors.HexColor('#dce2e8')),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]
        if header:cmds.append(('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eaf0f6')))
        t.setStyle(TableStyle(cmds));return t
    story=[p('CubeSat 6U\nСистема ориентации','TitleRU'),p('Фактические результаты C SIL','SectionRU'),p('Серия: '+run.name),p('Среда: '+sections[0]['case'].meta['environment_profile']),p('Автоматический отчёт по завершённым прогонам. Истинное состояние, задание, измерения и оценка MEKF разделены. Физическая модель C не изменялась.'),Spacer(1,8*mm),p('Оглавление','LabelRU')]
    for s in sections:
        c=s['case'];story.append(Paragraph(f'<link href="#{esc(c.cid)}" color="#236b9e">{esc(c.cid+" · "+c.title)}</link>',styles['BodyRU']))
    story.extend([Spacer(1,7*mm),p('Как читать показатели','LabelRU'),p('Экстремумы и RMS C рассчитаны на полной сетке. Новые показатели перехода, рассчитанные по telemetry.csv, отмечены как оценки с разрешением журнала. «Не достигнуто» и «Нет данных» не подменяются положительным результатом.'),p(environment_note(sections[0]['case'].meta['environment_profile'])),PageBreak(),p('Сводка девяти прогонов' if len(sections)==9 else 'Сводка выбранных прогонов','SectionRU')])
    story.append(table([['Опыт','Макс. ошибка команды, °','RMS MEKF, °','Макс. камера к надиру, °','Конечная норма h, Н·м·с']]+overview,[21*mm,40*mm,35*mm,42*mm,40*mm],True))
    story.extend([Spacer(1,7*mm),p('Числа относятся ко всей длительности опыта, включая переходные процессы. В B01 отклонение 10° от надира задано командой и не является само по себе ошибкой выполнения манёвра.'),p('Полные числовые показатели и источники: summary.csv и metrics_details.csv. Первичные диагностические графики доступны через technical_appendix.html рядом с HTML-отчётом.')])
    for s in sections:
        c=s['case'];story.append(PageBreak());heading=p(c.cid+' · '+c.title,'SectionRU');heading.case_id=c.cid;story.append(heading)
        story.extend([p(goal(c)),p(f'Среда: {c.meta["environment_profile"]}; начальное число ГСЧ {c.meta.get("seed","Нет данных")}; длительность {number(c.duration)} с; прогрев {number(c.meta.get("warmup_s"))} с.','SmallRU'),p('Поданные входы и время воздействия','LabelRU')])
        for t,change in schedule(c):story.append(p(t+' - '+change,'SmallRU'))
        story.extend([p('Какие данные измерялись','LabelRU'),p(readme_measurements(c),'SmallRU'),p('Главные числовые показатели','LabelRU')])
        rows=[['Показатель','Значение / статус','Окно, с']]+[[i.label,i.display(),window(i)] for i in key_indicators(s)]
        story.append(table(rows,[102*mm,43*mm,33*mm],True))
        story.append(p('Источники: показатели C - metrics.csv, сетка 1 мс; установление ±2% и начальные/конечные скорости - telemetry.csv; количество кадров - нативный star_frames.csv. Подробное происхождение каждого значения сохранено в metrics_details.csv.','SmallRU'))
        for title,values in [('Наблюдения',s['observations']),('Критерии и соответствие',s['criteria'])]:
            story.append(p(title,'LabelRU'))
            for text in values or ['Документированный критерий приёмки не задан.']:story.append(p(text,'SmallRU'))
        context=s['context']
        story.extend([PageBreak(),p(c.cid+' · Начальные условия и внешние моменты','SectionRU'),
                      p(f'Профиль НУ: {context["profile"]}; прогрев {number(context["warmup_s"])} с; начало записи t=0, t_abs={number(context["time_abs_s"])} с. Предел каждой компоненты h: {number(context["wheel_h_limit_Nms"])} Н·м·с.','SmallRU'),
                      p(context['initial_note'],'SmallRU'),table([['Величина','Заданные НУ, t_abs=0','Начало записи, t=0']]+initial_table(context),[68*mm,55*mm,55*mm],True),
                      p('Источники: снимки initial_states.csv и конфигурации в run_metadata.json; первый отсчёт telemetry.csv. Заполнение ресурса не означает срабатывание ограничителя.','SmallRU'),
                      p(context['rotor_note'],'SmallRU'),p('Какие внешние моменты действуют','LabelRU'),p(context['moment_note'],'SmallRU'),
                      table([['Механизм','max |Mx|; max |My|; max |Mz|, Н·м','max нормы, Н·м']]+moment_table(context),[65*mm,78*mm,35*mm],True),
                      p(context['sampled_note'],'SmallRU'),p('Полные таблицы: initial_conditions.csv и external_moments.csv рядом с HTML/PDF.','SmallRU'),PageBreak()])
        for f in s['figures']:
            if Path(f['path']).stem=='external_moments':story.append(PageBreak())
            chart_width=166*mm if c.cid=='B05' else width
            im=Image(str(f['path']));im.drawWidth=chart_width;im.drawHeight=min(chart_width*im.imageHeight/im.imageWidth,175*mm)
            # Keep aspect ratio if a tall multi-panel image needs a page of its own.
            im.drawWidth=im.drawHeight*im.imageWidth/im.imageHeight
            story.append(KeepTogether([Spacer(1,3*mm),im,p(f['caption'],'SmallRU')]))
        for title,values in [('Диагностика регистрации и ресурсов',s['diagnostics']),('Ограничения интерпретации',s['limitations']+c.notes)]:
            story.append(p(title,'LabelRU'))
            for text in values:story.append(p(text,'SmallRU'))
    def footer(canvas,document):
        canvas.saveState();canvas.setFont('Satellite',7);canvas.setFillColor(colors.HexColor('#5d6876'));canvas.drawString(16*mm,10*mm,'CubeSat C SIL · '+sections[0]['case'].meta['environment_profile']);canvas.drawRightString(194*mm,10*mm,f'Страница {document.page}');canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer);return out/'report.pdf'
