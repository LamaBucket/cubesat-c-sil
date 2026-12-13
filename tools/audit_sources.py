"""Read supplied XML directly (actual nested pages only), preserving raw evidence."""
from __future__ import annotations
import csv
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT

def decode(s):
    if not s:return ''
    return ''.join(t[1:-1] if t.startswith('`') else chr(int(t[1:]))
                   for t in re.findall(r'`[^`]*`|#\d+',s)) or s

def read_model(path):
    root=ET.parse(path).getroot();blocks=[]
    def page(p,prefix=''):
        for o in p.findall('object'):
            name=decode(o.findtext('name'));full=prefix+'/'+name
            data={decode(x.findtext('name')):decode(x.findtext('value')) for x in o.findall('./visual_props/data')}
            custom={x.tag:decode(x.text) if len(x)==0 else ET.tostring(x,encoding='unicode') for x in o.findall('./custom_props/*')}
            blocks.append({'block':full,'class':decode(o.findtext('class_name')),'script':data.get('Script',''),'custom':custom})
            for sub in o.findall('page'):page(sub,full)
    for p in root.findall('./project/page'):page(p)
    return blocks

def audit():
    files=[]
    for r in csv.DictReader((DATA/'sources/source_manifest.csv').open(encoding='utf-8')):
        p=DATA/r['path'];actual=hashlib.sha256(p.read_bytes()).hexdigest()
        if p.stat().st_size!=int(r['size_bytes']) or actual!=r['sha256']:raise ValueError(f'Original source changed: {p}')
        files.append({'path':r['path'],'sha256':actual,'size':p.stat().st_size})
    models={p.name:read_model(p) for p in sorted((DATA/'sources').glob('*.xprt'))}
    scripts={b['block']:b['script'] for b in models['Spacecraft.xprt'] if b['script']}
    required={'/Macro_16/Macro_1/LangBlock_0':['cross(w, H)'],
              '/Macro_18/LangBlock_0':['0.00324','0.00417','0.00138','0.03455','0.04444','0.01469','0.001106783615'],
              '/Macro_17/LangBlock_0':['0.05','Tmotor*u_motor'],
              '/Macro_20/LangBlock_1':['1.0e-4','1.0e-20'],
              '/Macro_23/LangBlock_0':['5.8761e-10','7.1100e-8','reset_map'],
              '/Macro_23/LangBlock_1':['6.8539e-13','0.001','0.5*(f_dt*f_dt)']}
    for block,values in required.items():
        if block not in scripts:raise ValueError('Missing actual model script '+block)
        for value in values:
            if value not in scripts[block]:raise ValueError(f'{block}: missing {value}')
    result={'status':'passed','sources':files,'models':models}
    audit_dir=ROOT/'build/audit';audit_dir.mkdir(parents=True,exist_ok=True)
    (audit_dir/'source_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    text=[]
    for name,blocks in models.items():
        text.append('# '+name)
        for b in blocks:
            if b['script']:text.append('\n## '+b['block']+'\n'+b['script'])
    (audit_dir/'xprt_scripts_audited.txt').write_text('\n'.join(text),encoding='utf-8')
    print(f'PASS source audit: {len(files)} SHA256 checks and actual XML script formulas',flush=True)
    return result

if __name__=='__main__':audit()
