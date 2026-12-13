"""Package one completed SIL run with exact inputs, raw outputs and portable reports."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import html
import io
import json
import os
from pathlib import Path
import platform
import shutil
import zipfile
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
RAW_ROLES = {
    'telemetry.csv': 'Основной выход: истина, задание, MEKF, скорости корпуса, h, моменты, состояния ограничителей; локальное и абсолютное время.',
    'gyro_samples.csv': 'Нативные отсчёты гироскопа, период 0,008 с: истина, FIR, шум, bias, измеренная скорость. Это скорость корпуса, не роторов.',
    'star_frames.csv': 'Нативные звёздные кадры, период 0,5 с: кватернионы, ошибки, пригодность, запрет и фактическое принятие MEKF.',
    'metrics.csv': 'Точные показатели C на сетке 0,001 с: экстремумы, RMS, интервалы, длительности ограничений и статусы.',
    'run_metadata.json': 'Паспорт фактического запуска: среда, seed, шаги, компилятор, хэши и снимки входных CSV. Исторические абсолютные пути сохранены.',
    'environment.csv': 'Выход для аудита среды, сетка 1 с. Это sampled-представление, не полный входной файл среды.',
    'suite.json': 'Исходный журнал завершения всей серии и время работы на ПК.',
    'input_environment.csv': 'Точная копия использованного входного CSV среды; хэш совпадает с metadata каждого кейса.',
    'input_environment.provenance.json': 'Происхождение и хэши TXT-источников нормализованной среды.',
}
PLOT_ROLES = {
    'orientation': 'Задание, истинная ориентация и оценка MEKF', 'accuracy': 'Ошибка камеры к команде, угол к надиру и ошибка MEKF',
    'wheels': 'Запрошенный и фактический крутящий момент, ресурс маховиков', 'wheel_momentum': 'Кинетический момент маховиков hX(t), hY(t), hZ(t), Н·м·с',
    'velocity': 'Три компоненты угловой скорости корпуса и задания', 'gyro': 'Короткое окно нативных измерений гироскопа',
    'comparison': 'Сравнение ошибки MEKF с B00', 'star_error': 'Ошибки звёздного измерения и MEKF', 'star_events': 'Нативные события звёздных кадров',
    'disturbance': 'Фактически приложенный испытательный момент Mtest', 'external_moments': 'Внешние моменты Mgg, Mmag, Mtest по осям корпуса',
    'unloading_momentum': 'Норма кинетического момента: разгрузка включена и выключена', 'unloading_camera': 'Ошибка камеры: разгрузка включена и выключена',
}
REPORT_ROLES = {
    'report.html': 'Основной интерактивный отчёт: раскрывающиеся разделы девяти опытов, НУ, воздействия, показатели и графики.',
    'report.pdf': 'Постраничный отчёт для чтения и печати, все опыты и графики.',
    'summary.csv': 'Главные показатели каждого опыта; пустые значения не являются нулями.',
    'metrics_details.csv': 'Все показатели отчёта, их источники, окна, единицы и статусы.',
    'initial_conditions.csv': 'НУ до прогрева и фактическое состояние при начале локальной записи, отдельно по осям.',
    'external_moments.csv': 'Максимумы внешних моментов по сохранённой телеметрии; это не точные пики полной сетки C.',
    'diagnostics.json': 'Наблюдения, критерии, диагностика, ограничения и контекст НУ для каждого кейса.',
    'report_manifest.json': 'Исходный паспорт отчёта, включая хэши сырых файлов и профиль среды.',
    'technical_appendix.html': 'Ссылки на сырые CSV и сохранённые первичные диагностические рисунки.',
}

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def resolve_pointer(value, pointer):
    if value:return Path(value).expanduser().resolve()
    p=Path(json.loads((ROOT/pointer).read_text(encoding='utf-8'))['path'])
    return p if p.is_absolute() else ROOT/p

def input_relative(path):
    p=Path(path)
    if p.is_absolute():
        try:p=p.relative_to(ROOT)
        except ValueError:
            parts=p.parts;indices=[i for i,x in enumerate(parts) if x in {'configs','experiments','schemas','sources'}]
            if not indices:raise ValueError('Не удаётся сопоставить вход: '+str(path))
            p=Path(*parts[indices[-1]:])
    if p.is_absolute() or '..' in p.parts or p.parts[0] not in {'configs','experiments','schemas','sources'}:
        raise ValueError('Недопустимый путь входа: '+str(path))
    return p

def csv_bytes(rows, columns=None):
    f=io.StringIO(newline='');w=csv.DictWriter(f,fieldnames=columns or list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    return f.getvalue().encode('utf-8')

def describe_input(rel):
    name=rel.name
    if rel.parts[:2]==('experiments','inputs'):return 'Полный сценарий воздействий: уставка, Mtest, шумы, bias, запрет кадров и enable разгрузки; локальное время опыта.'
    return {
        'cases.csv': 'План опытов: названия, НУ, seed, длительность, прогрев, шаги и контрольные пары. Фактическая среда переопределена CLI в original_tables.',
        'initial_states.csv': 'Заданные НУ перед прогревом: q, оценка q, скорость корпуса, h маховиков и фактический момент роторов.',
        'reference_simintech.csv': 'Физические параметры, коэффициенты управления, ограничения, частоты и ковариации исходного профиля SimInTech.',
        'host_policy.csv': 'Правила численного стенда, решатель, периоды, критерии и численные допуски.',
        'analytic_demo.csv': 'Служебный профиль, прочитанный загрузчиком; НЕ активная среда этой серии original_tables.',
        'output_columns.csv': 'Словарь каждого столбца выходных CSV: тип, единица и русское описание.',
        'environment_columns.csv': 'Схема нормализованного входа среды.',
        'source_manifest.csv': 'Размеры и SHA256 исходных XPRT и документации.',
        'satellite_model.csv': 'Фактический вход original_tables: радиус, направление радиуса, магнитное поле и Солнце в O0; все исходные временные узлы.',
    }.get(name,'Входной файл, зафиксированный в metadata запуска.')

def validate_html_links(root,pending=()):
    checked=0
    class Links(HTMLParser):
        def __init__(self,path):super().__init__();self.path=path
        def handle_starttag(self,tag,attrs):
            nonlocal checked
            for key,value in attrs:
                if key not in {'src','href'} or not value or value.startswith(('#','http:','https:','mailto:','data:')):continue
                target=(self.path.parent/unquote(value.split('#')[0].split('?')[0])).resolve()
                if not target.is_relative_to(root.resolve()) or (not target.exists() and target.relative_to(root.resolve()).as_posix() not in pending):raise ValueError(f'Непереносимая ссылка {self.path}: {value}')
                checked+=1
    for path in root.rglob('*.html'):Links(path).feed(path.read_text(encoding='utf-8'))
    return checked

def verify(path):
    """Check every packaged payload digest, also forcing ZIP CRC validation on read."""
    path=Path(path)
    if path.is_dir():
        rows=(path/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()
        for row in rows:
            digest,name=row.split('  ',1)
            target=(path/name).resolve()
            if not target.is_relative_to(path.resolve()) or sha(target)!=digest:raise ValueError('SHA256 не совпадает: '+name)
        checked={r.split('  ',1)[1] for r in rows}
        actual={p.relative_to(path).as_posix() for p in path.rglob('*') if p.is_file()}-{'SHA256SUMS.txt'}
        if checked!=actual:raise ValueError('Неполный список контрольных сумм')
        return {'files_checked':len(rows),'local_links_checked':validate_html_links(path)}
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)):raise ValueError('Повторяющиеся имена в ZIP')
        checks=[n for n in names if n.endswith('/SHA256SUMS.txt')]
        if len(checks)!=1:raise ValueError('Неоднозначный корень ZIP')
        prefix=checks[0][:-len('SHA256SUMS.txt')]
        rows=z.read(checks[0]).decode('utf-8').splitlines();expected={checks[0]}
        for row in rows:
            digest,relative=row.split('  ',1);name=prefix+relative
            if '..' in Path(relative).parts or Path(relative).is_absolute():raise ValueError('Недопустимый путь ZIP')
            h=hashlib.sha256()
            with z.open(name) as f:
                for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
            if h.hexdigest()!=digest:raise ValueError('ZIP SHA256 не совпадает: '+relative)
            expected.add(name)
        if set(names)!=expected:raise ValueError('ZIP содержит файлы вне каталога контрольных сумм')
        return {'files_checked':len(rows),'zip_crc_and_sha256':'passed'}

def export(run, report, out=None,resume=False):
    run,report=Path(run).resolve(),Path(report).resolve()
    suite=json.loads((run/'suite.json').read_text());ids=suite['completed']
    if not ids or suite.get('failed') or suite.get('status')=='failed':raise ValueError('Нужна полностью завершённая серия')
    metadata={cid:json.loads((run/cid/'run_metadata.json').read_text()) for cid in ids}
    envs={m['environment_profile'] for m in metadata.values()}
    if len(envs)!=1:raise ValueError('Нельзя смешивать среды')
    environment=envs.pop();rm=json.loads((report/'report_manifest.json').read_text())
    if set(rm['case_ids'])!=set(ids) or rm['environment_profile']!=environment:raise ValueError('Отчёт не соответствует полной серии')
    if Path(rm['run']).name!=run.name:raise ValueError('Отчёт относится к другой серии')
    for original,digest in rm['raw_sha256'].items():
        relative=Path(original).relative_to(Path(rm['run']))
        if sha(run/relative)!=digest:raise ValueError('Сырые данные изменены после отчёта: '+str(relative))
    out=Path(out).resolve() if out else ROOT/'exports'/('CubeSat_Run_'+run.name)
    archive=out.with_suffix('.zip')
    if archive.exists() or (out.exists() and not resume):raise FileExistsError('Экспорт уже существует; укажите новый --out: '+str(out))
    if resume and (not (out/'README_EXPORT_RU.md').exists() or (out/'SHA256SUMS.txt').exists()):raise ValueError('--resume применяется только к незавершённому каталогу этого экспортёра')
    if out.is_relative_to(run) or out.is_relative_to(report):raise ValueError('Экспорт не может находиться внутри исходных результатов')
    out.mkdir(parents=True,exist_ok=resume);files={};input_map=[];source_digests={}
    def register(rel,role,category,cid=''):
        p=out/rel;files[Path(rel).as_posix()]={'Категория':category,'Опыт':cid,'Назначение':role,'Размер, байт':p.stat().st_size,'SHA256':sha(p)}
    def copy(source,rel,role,category,cid=''):
        source=Path(source);rel=Path(rel)
        if source.is_symlink():raise ValueError('Symlink не включается в экспорт: '+str(source))
        target=out/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target);register(rel,role,category,cid)
        source_digests[source]=files[rel.as_posix()]['SHA256']
    def put(rel,data,role,category='Описание экспорта',cid=''):
        p=out/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data.encode('utf-8') if isinstance(data,str) else data);register(rel,role,category,cid)
    result_rel=Path('results')/run.name;report_rel=Path('reports')/run.name/'all'
    for p in sorted(run.rglob('*')):
        if p.is_file() and p.name!='.DS_Store':
            rel=p.relative_to(run);cid=rel.parts[0] if rel.parts[0] in ids else ''
            copy(p,result_rel/rel,RAW_ROLES.get(p.name,'Дополнительный исходный файл завершённой серии.'),'Сырые выходы C',cid)
    print('Скопированы сырые выходы всех',len(ids),'кейсов',flush=True)
    # Restore EXACT historical input bytes, even if the working configuration has changed.
    for cid,m in metadata.items():
        for item in m['inputs']:
            rel=input_relative(item['path']);digest=item['sha256']
            if rel.as_posix() in files:
                if files[rel.as_posix()]['SHA256']!=digest:raise ValueError('Разные входы по одному пути: '+str(rel))
            elif 'content' in item:
                data=item['content'].encode('utf-8')
                if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Снимок входа не совпадает с хэшем: '+str(rel))
                put(rel,data,describe_input(rel),'Входные данные')
            else:
                candidates=[run/'input_environment.csv',ROOT/rel,Path(item['path'])]
                found=next((p for p in candidates if p.is_file() and sha(p)==digest),None)
                if found is None:raise ValueError('Не найден точный вход: '+str(rel))
                copy(found,rel,describe_input(rel),'Входные данные')
            input_map.append({'Опыт':cid,'Исходный путь в metadata':item['path'],'Путь в экспорте':rel.as_posix(),'SHA256':digest,'Снимок в metadata':'да' if 'content' in item else 'нет; найден по SHA256'})
    for p in sorted(report.rglob('*')):
        if p.is_file() and p.name!='.DS_Store':
            rel=p.relative_to(report);cid=rel.parts[0] if rel.parts[0] in ids else ''
            role=PLOT_ROLES.get(p.stem,'График опыта')+'; '+p.suffix[1:].upper() if p.suffix in {'.png','.svg'} else REPORT_ROLES.get(p.name,'Сопроводительный файл отчёта.')
            copy(p,report_rel/rel,role,'Графики' if p.suffix in {'.png','.svg'} else 'Отчёт и сводки',cid)
    # Technical appendix may reference a historical plots/ directory beside the raw cases.
    if (run/'plots').exists():
        for p in (run/'plots').rglob('*'):
            if p.is_file() and not (result_rel/p.relative_to(run)).as_posix() in files:copy(p,result_rel/p.relative_to(run),'Первичный диагностический график','Техническое приложение')
    # Source tree, build files and tooling are small; include them for a genuine replay.
    for folder in ['src','tools','tests','docs','sources']:
        for p in sorted((ROOT/folder).rglob('*')):
            if p.is_file() and p.name!='.DS_Store' and '__pycache__' not in p.parts:
                rel=p.relative_to(ROOT)
                if rel.as_posix() in files:continue
                role={'src':'Исходный код C общего ядра и компьютерных моделей.','tools':'Python-инструменты сборки, запуска, единой отчётности и экспорта.','tests':'Автоматические проверки C, CSV, среды и отчётности.','docs':'Документация проекта и свидетельства проверок; исторические записи датированы.','sources':'Исходные XPRT и документация для трассировки модели.'}[folder]
                copy(p,rel,role,'Воспроизведение и документация')
    for name in ['CMakeLists.txt','Makefile','requirements.txt','run_all.ps1','README.md']:
        copy(ROOT/name,name,'Сборка, зависимости и команды проекта.','Воспроизведение и документация')
    # Check that the included C implementation really is the one recorded by the C runner.
    code=sorted((p.relative_to(ROOT).as_posix(),sha(p)) for p in (ROOT/'src').rglob('*') if p.is_file() and p.suffix in {'.c','.h','.inc'})
    all_digest=hashlib.sha256(''.join(f'{name}:{digest}\n' for name,digest in code).encode()).hexdigest()
    core_digest=hashlib.sha256(''.join(f'{name}:{digest}\n' for name,digest in code if name.startswith('src/core/')).encode()).hexdigest()
    for m in metadata.values():
        if all_digest!=m['all_c_source_sha256'] or core_digest!=m['core_source_sha256']:raise ValueError('Текущий C-код отличается от исходников запуска')
    for row in csv.DictReader((out/'sources/source_manifest.csv').open(encoding='utf-8-sig')):
        source=out/row['path']
        if source.stat().st_size!=int(row['size_bytes']) or sha(source)!=row['sha256']:raise ValueError('Исходный XPRT/документ отличается от manifest: '+row['path'])
    for name in ['cubesat_sim','libadcs_core.a','source_manifest.txt']:
        if (ROOT/'build'/name).is_file():copy(ROOT/'build'/name,Path('bin')/(platform.system().lower()+'_'+platform.machine())/name,'Готовая сборка только для указанной ОС/архитектуры; на другой платформе собрать CMake.','Воспроизведение и документация')
    provenance=run/'input_environment.provenance.json'
    if provenance.exists():
        origin=json.loads(provenance.read_text());folder=Path(origin['source_directory'])
        if not folder.is_absolute():folder=ROOT/folder
        if not folder.exists():folder=ROOT/'sources/environment'
        for name,item in origin['sources'].items():
            # Include the tables, generating source and coefficients; unrelated DOCX/MEX are not simulation inputs.
            if Path(name).suffix.lower() not in {'.txt','.m','.c','.all'}:continue
            p=folder/name
            if not p.is_file() or sha(p)!=item['sha256']:raise ValueError('Изменён источник среды: '+str(p))
            copy(p,Path('sources/environment')/name,'Предоставленный источник среды/экспорта; расчёты MATLAB/Octave независимо не регенерировались.','Источники среды')
        copy(provenance,'experiments/environment/satellite_model.provenance.json','Хэши и описание преобразования предоставленных таблиц среды.','Входные данные')
    put('results/latest_run.json',json.dumps({'path':result_rel.as_posix()},indent=2)+'\n','Переносимый указатель на включённую серию.')
    put('reports/latest_report.json',json.dumps({'path':report_rel.as_posix()},indent=2)+'\n','Переносимый указатель на включённый отчёт.')
    put('INPUT_PROVENANCE.csv',csv_bytes(input_map),'Сопоставление исторических путей, точных входов пакета и SHA256 по каждому кейсу.')
    specs={r['case_id']:r for r in csv.DictReader((out/'experiments/cases.csv').open(encoding='utf-8-sig'))}
    case_index=[];case_cards=[]
    for cid,m in metadata.items():
        spec=specs[cid];raw=result_rel/cid;plots=report_rel/cid;input_path=spec['inputs_csv']
        case_index.append({'Опыт':cid,'Название':m['title'],'Фактическая среда':environment,'Профиль НУ':m['initial_profile'],'Прогрев, с':m['warmup_s'],'Длительность, с':m['duration_s'],'Seed':m['seed'],'Вход воздействий':input_path,'Сырые выходы':raw.as_posix(),'Графики':plots.as_posix(),'Раздел отчёта':report_rel.as_posix()+'/report.html#'+cid,'Контрольный опыт':spec['comparison_case']})
        diagram_paths=sorted((out/plots).glob('*.png'))
        diagrams='\n'.join(f'- [{PLOT_ROLES.get(p.stem,p.stem)}]({os.path.relpath(p,out/raw)}) · [SVG]({os.path.relpath(p.with_suffix(".svg"),out/raw)})' for p in diagram_paths)
        description=f'''# {cid} — {m['title']}

Среда: **{environment}**. Seed: {m['seed']}. Профиль НУ: `{m['initial_profile']}`. Прогрев: {m['warmup_s']:g} с; локальная длительность опыта: {m['duration_s']:g} с.

Вход воздействий: [{input_path}]({os.path.relpath(out/input_path,out/raw)}). Параметры и заданные НУ находятся в configs/ и experiments/initial_states.csv в корне пакета; их точные снимки также сохранены в run_metadata.json.

## Файлы в этой папке

'''+ '\n'.join(f'- `{name}` — {role}' for name,role in RAW_ROLES.items() if (out/raw/name).exists())+f'''

## Графики этого опыта

{diagrams}

[Открыть раздел общего HTML-отчёта]({os.path.relpath(out/report_rel/'report.html',out/raw)}#{cid}). Компоненты h измеряются в Н·м·с; скорость корпуса — в рад/с; крутящие моменты — в Н·м. Скорости роторов в об/мин модель отдельно не хранит.

Этот README создан при экспорте. Исходные CSV и JSON в папке сохранены побайтно.
'''
        put(raw/'README_RU.md',description,'Описание входа, выходных файлов и графиков этого опыта.','Описание опыта',cid)
        put(plots/'README_RU.md',f'# Графики {cid} — {m["title"]}\n\n'+ '\n'.join(f'- `{p.name}` / `{p.stem}.svg` — {PLOT_ROLES.get(p.stem,p.stem)}.' for p in diagram_paths)+'\n\nPNG — готовый рисунок; SVG — векторная версия. Оба формата относятся к тем же CSV.\n','Подписи рисунков данного опыта.','Описание опыта',cid)
        plot_links=''.join(f'<li><a href="{html.escape((plots/p.name).as_posix())}">{html.escape(PLOT_ROLES.get(p.stem,p.stem))} — PNG</a> · <a href="{html.escape((plots/p.with_suffix(".svg").name).as_posix())}">SVG</a></li>' for p in diagram_paths)
        output_links=''.join(f'<li><a href="{(raw/name).as_posix()}">{name}</a> — {html.escape(RAW_ROLES[name])}</li>' for name in RAW_ROLES if (out/raw/name).exists())
        case_cards.append(f'<details><summary>{cid} · {html.escape(m["title"])}</summary><p>НУ: {m["initial_profile"]}; прогрев {m["warmup_s"]:g} с; опыт {m["duration_s"]:g} с; seed {m["seed"]}.</p><p><a href="{input_path}">Вход воздействий</a> · <a href="{report_rel.as_posix()}/report.html#{cid}">Раздел основного отчёта</a></p><h3>Выходные файлы</h3><ul>{output_links}</ul><h3>Графики</h3><ul>{plot_links}</ul></details>')
    put('CASE_INDEX.csv',csv_bytes(case_index),'Каталог всех опытов: НУ, длительности, фактическая среда, вход, выходы, рисунки и контрольная пара.')
    schema=list(csv.DictReader((out/'schemas/output_columns.csv').open(encoding='utf-8-sig')))
    glossary=['# Словарь столбцов выходных CSV','', 'Источник — сохранённая схема запуска schemas/output_columns.csv. Имена столбцов не переводятся, чтобы их можно было найти в CSV.','']
    for filename in dict.fromkeys(r['file'] for r in schema):
        glossary += ['## '+filename,'','| Столбец | Единица | Что означает |','|---|---|---|']
        glossary += ['| '+r['column']+' | '+r['unit']+' | '+r['meaning'].replace('|','\\|')+' |' for r in schema if r['file']==filename]
        glossary.append('')
    put('COLUMNS_RU.md','\n'.join(glossary)+'\n','Русский словарь всех столбцов выходных CSV, с единицами.')
    replay='''# Повторный запуск после распаковки

Команды выполняются из корня этого пакета. Для просмотра готовых результатов ничего устанавливать не нужно: открыть START_HERE.html или reports/.../all/report.html.

## macOS / Linux

```bash
make setup
make experiments ENV=original_tables ENV_CSV=experiments/environment/satellite_model.csv
make report
```

Включённый bin/darwin_arm64/cubesat_sim можно использовать на совместимой macOS arm64 без пересборки C:

```bash
./bin/darwin_arm64/cubesat_sim --data-root . --all --environment original_tables --environment-csv experiments/environment/satellite_model.csv --out results/replay_manual
```

Каталог results/replay_manual должен отсутствовать. C CLI не меняет latest_run автоматически; для него затем явно указать `make report RUN=results/replay_manual`. Команда make experiments создаёт новый каталог с timestamp и обновляет указатель автоматически.

## Windows PowerShell

```powershell
.\\run_all.ps1 -Action setup
.\\run_all.ps1 -Action experiments -Environment original_tables -EnvironmentCsv experiments/environment/satellite_model.csv
.\\run_all.ps1 -Action report
```

Нужны C11-компилятор и Python; CMake и Python-зависимости описаны в requirements.txt. Поставляемая macOS-сборка не предназначена для Windows. Фактическая проверка на Windows не выполнялась.

## Повторное построение отчёта по включённым CSV

После make setup: `make report` или `make report CASE=B07_ON`. Повторное моделирование для этого не нужно. Сырые CSV не перезаписываются.

Фактическая среда включённой серии — original_tables, хотя исходный cases.csv содержит дефолт analytic_demo. Поэтому при новом моделировании обязательно явно указать ENV=original_tables и ENV_CSV. configs/analytic_demo.csv включён как сохранённый служебный вход загрузчика; синтетическая среда в этих результатах не использовалась.

## Контроль целостности

```bash
python3 tools/export_run.py --verify .
```

Проверяются SHA256 всех файлов и переносимость локальных HTML-ссылок. Для проверки ZIP без распаковки: `python3 tools/export_run.py --verify /путь/к/архиву.zip`.
'''
    put('REPLAY_RU.md',replay,'Команды повторной сборки, моделирования, отчётности и проверки целостности.')
    readme=f'''# Экспорт CubeSat C SIL — последний завершённый ран

**Серия:** {run.name}. **Фактическая среда:** {environment}. **Завершено:** {len(ids)} прогонов; незавершённых нет. Экспорт создан {datetime.now(timezone.utc).isoformat()}.

Начните с **START_HERE.html**. Главный отчёт: `{report_rel}/report.html`; PDF: `{report_rel}/report.pdf`. HTML содержит раскрывающиеся разделы опытов. Готовые отчёты и рисунки открываются без Python и без сети.

## Что где находится

| Каталог / файл | Назначение |
|---|---|
| experiments/inputs/Bxx.csv | Поданные входные воздействия каждого опыта |
| experiments/cases.csv | Названия, seed, длительности, шаги, профили НУ и контрольные пары |
| experiments/initial_states.csv | Заданные НУ перед прогревом |
| configs/ | Параметры модели, управления и численного стенда |
| experiments/environment/satellite_model.csv | Точный вход original_tables, хэш совпадает с metadata |
| sources/environment/ | Предоставленные TXT среды, коэффициенты и исходные export-скрипты |
| results/{run.name}/Bxx/ | Исходные выходы C, без прореживания при экспорте; README_RU.md объясняет каждый файл |
| reports/{run.name}/all/Bxx/ | Графики конкретного опыта: PNG и SVG, подписи в README_RU.md |
| reports/{run.name}/all/ | HTML, PDF, summary.csv, metrics_details.csv, initial_conditions.csv, external_moments.csv |
| schemas/ и COLUMNS_RU.md | Имена столбцов, типы, единицы и русские объяснения |
| CASE_INDEX.csv | Сводный каталог девяти опытов и путей к их входам/выходам/графикам |
| FILE_INDEX.csv | Каталог файлов: назначение, категория, опыт, размер и SHA256 |
| INPUT_PROVENANCE.csv | Исторический путь входа → переносимый путь в пакете, с хэшами |
| src/, tools/, tests/, CMakeLists.txt, Makefile, run_all.ps1 | Исходники и средства воспроизведения |
| bin/ | Готовая сборка только для указанной ОС/архитектуры |
| sources/, docs/ | Исходные XPRT, документация и описание отличий модели |
| REPLAY_RU.md | Команды повторного запуска и проверки целостности |
| SHA256SUMS.txt | Контрольные суммы всех файлов, кроме самого списка |

## Как читать результаты

`time_s` — локальное время опыта, `time_abs_s` — время среды с учётом прогрева. У B00/B01/B03–B06 локальный старт следует после 300 с прогрева. Заданные НУ и состояние начала записи различаются; оба приведены в отчёте.

Углы измеряются в градусах, скорость корпуса — в рад/с, крутящие моменты — в Н·м, кинетический момент h — в Н·м·с. h не является скоростью вращения ротора. Отдельных об/мин роторов в этой модели нет.

Внешние моменты: Mgg (гравитационно-градиентный), Mmag (управляемый момент катушек), Mtest (тестовый момент). Воздействие маховиков на корпус — −u_actual. В B06 Mtest X=0,0001 Н·м на [200;230) с локального времени.

Точные экстремумы C находятся в metrics.csv на сетке 1 мс. Телеметрия прорежена при исходном логировании (0,01 с короткие кейсы, 0,1 с B07); экспорт не добавляет прореживания. Для кадров и отсчётов используйте нативные star_frames.csv/gyro_samples.csv, не сумму прореженных флагов.

Среда original_tables импортирована из предоставленных TXT. Экспорты IGRF/SOFA независимо не регенерировались; солнечный экспорт использует приближённую формулу исходного скрипта. Результаты не смешаны с analytic_demo. Исходный cases.csv сохраняет дефолт analytic_demo; фактически выполненное CLI-переопределение отражено в run_metadata.json. В REPLAY_RU.md указаны правильные команды.

Сырые CSV/JSON, отчёт и исходные входные снимки сохранены побайтно. Исторические абсолютные пути в metadata, suite.json, документации и исходном report_manifest.json намеренно не переписаны; для навигации и запуска используйте относительные пути пакета и INPUT_PROVENANCE.csv. C-код проверен на совпадение агрегированных хэшей с запуском; Python-отчётность включена в актуальной версии экспорта. Полное совпадение floating-point результатов между разными компиляторами/платформами не заявляется.

В FILE_INDEX.csv не включены сам каталог и SHA256SUMS.txt, чтобы избежать самоссылочных хэшей; SHA256 самого каталога присутствует в SHA256SUMS.txt. Посторонний DOCX об RC-цепи, неиспользованные MEX, локальные .venv/build-кэши и другие серии не включены.
'''
    put('README_EXPORT_RU.md',readme,'Главная русская инструкция: состав пакета, единицы, НУ, моменты и ограничения.')
    landing=f'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Экспорт CubeSat — {run.name}</title><style>body{{font:16px/1.6 Arial,sans-serif;color:#172131;background:#f3f5f8;max-width:1100px;margin:auto;padding:24px}}header,section,details{{background:white;border:1px solid #dfe5ec;border-radius:12px;padding:22px;margin:18px 0}}h1{{line-height:1.25;color:#152a42}}a{{color:#236b9e}}summary{{cursor:pointer;font-size:1.12em;font-weight:bold}}.primary{{display:inline-block;background:#19426b;color:white;padding:10px 18px;border-radius:7px;text-decoration:none;margin:5px}}li{{margin:7px 0}}code{{background:#edf1f6;padding:2px 5px}}</style></head><body><header><h1>CubeSat C SIL<br>Экспорт последней завершённой серии</h1><p>{run.name}<br>Среда: <b>{environment}</b> · {len(ids)} прогонов · входы и сырые выходы без изменений</p><p><a class="primary" href="{report_rel}/report.html">Открыть основной отчёт</a><a class="primary" href="{report_rel}/report.pdf">Открыть PDF</a></p><p>Это навигатор по пакету. Численные выводы и графики находятся в едином основном отчёте.</p></header><section><h2>Сначала откройте</h2><ul><li><a href="README_EXPORT_RU.md">Русская инструкция: что чем является</a></li><li><a href="{report_rel}/summary.csv">Сводная таблица показателей</a></li><li><a href="{report_rel}/initial_conditions.csv">Начальные условия по всем осям</a> · <a href="{report_rel}/external_moments.csv">Внешние моменты</a></li><li><a href="CASE_INDEX.csv">Каталог опытов</a> · <a href="FILE_INDEX.csv">Каталог всех файлов и назначений</a></li><li><a href="COLUMNS_RU.md">Словарь столбцов и единиц</a></li><li><a href="REPLAY_RU.md">Команды повторного запуска</a> · <a href="SHA256SUMS.txt">Контрольные суммы</a></li></ul></section><section><h2>Входные файлы</h2><ul><li><a href="experiments/cases.csv">План опытов</a></li><li><a href="experiments/initial_states.csv">Заданные НУ перед прогревом</a></li><li><a href="configs/reference_simintech.csv">Параметры C-модели и управления</a></li><li><a href="configs/host_policy.csv">Численная политика стенда</a></li><li><a href="experiments/environment/satellite_model.csv">Точная входная таблица original_tables</a></li><li><a href="INPUT_PROVENANCE.csv">Происхождение всех входов и хэши</a></li></ul></section><h2>По каждому опыту</h2><p>Раскройте нужный опыт: внутри подписаны вход, выходные CSV и каждый график.</p>{''.join(case_cards)}</body></html>'''
    put('START_HERE.html',landing,'Стартовая страница: подписанные входы, выходы, отчёт и рисунки по каждому опыту.')
    links=validate_html_links(out,pending={'FILE_INDEX.csv','SHA256SUMS.txt'})
    for source,digest in source_digests.items():
        if sha(source)!=digest:raise ValueError('Исходник изменился во время экспорта: '+str(source))
    export_manifest={'run_id':run.name,'environment_profile':environment,'case_ids':ids,'created_utc':datetime.now(timezone.utc).isoformat(),
        'all_c_source_sha256':all_digest,'core_source_sha256':core_digest,'raw_output_files_unchanged':True,'exact_input_hashes_verified':True,
        'report_raw_hashes_verified':True,'local_html_links_checked':links,'figures_png':sum(1 for p in (out/report_rel).glob('*/*.png')),
        'scope':'Only this completed series; no resimulation. Current unified reports, historical raw data and exact input snapshots.',
        'preserved_historical_paths':'metadata/suite/report_manifest/documents retain historical paths; INPUT_PROVENANCE.csv maps inputs to portable paths.'}
    put('export_manifest.json',json.dumps(export_manifest,ensure_ascii=False,indent=2)+'\n','Паспорт экспорта и выполненные проверки.')
    put('FILE_INDEX.csv',csv_bytes([{'Путь':name,**row} for name,row in sorted(files.items())]),'Каталог файлов с русскими назначениями.')
    (out/'SHA256SUMS.txt').write_text(''.join(row['SHA256']+'  '+name+'\n' for name,row in sorted(files.items())),encoding='utf-8')
    directory_check=verify(out);print('Каталог проверен:',directory_check,flush=True)
    payload=sorted(p for p in out.rglob('*') if p.is_file())
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for i,p in enumerate(payload):
            z.write(p,Path(out.name)/p.relative_to(out))
            if i%50==0:print(f'ZIP: {i+1}/{len(payload)} файлов',flush=True)
    print('Проверяю SHA256 и CRC каждого файла внутри ZIP...',flush=True)
    zip_check=verify(archive);digest=sha(archive)
    archive.with_suffix('.zip.sha256').write_text(digest+'  '+archive.name+'\n',encoding='utf-8')
    receipt={'status':'passed','archive':str(archive),'bytes':archive.stat().st_size,'sha256':digest,'directory':str(out),
             'directory_check':directory_check,'archive_check':zip_check,'case_count':len(ids),'figures_png':export_manifest['figures_png']}
    archive.with_suffix('.verification.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (out.parent/'latest_export.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt,ensure_ascii=False,indent=2),flush=True)
    return archive

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run');p.add_argument('--report');p.add_argument('--out');p.add_argument('--verify');p.add_argument('--resume',action='store_true')
    a=p.parse_args()
    if a.verify:print(json.dumps(verify(a.verify),ensure_ascii=False,indent=2));return
    run=resolve_pointer(a.run,'results/latest_run.json')
    report=Path(a.report).resolve() if a.report else ROOT/'reports'/run.name/'all'
    export(run,report,a.out,a.resume)

if __name__=='__main__':main()
