"""Read and validate the C output contract before analysis; no dynamics here."""
from __future__ import annotations
import csv
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = ROOT

def latest_run(value=None):
    if value:
        return Path(value).resolve()
    stored = Path(json.loads((ROOT / 'results/latest_run.json').read_text())['path'])
    return stored if stored.is_absolute() else ROOT / stored

def schema(filename):
    with (DATA_ROOT / 'schemas/output_columns.csv').open(encoding='utf-8-sig', newline='') as f:
        return [r for r in csv.DictReader(f) if r['file'] == filename]

def numeric(path):
    path = Path(path)
    specs = schema(path.name)
    with path.open(encoding='utf-8', newline='') as f:
        header = next(csv.reader(f))
    expected = [r['column'] for r in specs]
    if header != expected:
        raise ValueError(f'{path}: wrong schema, expected {expected}')
    a = np.loadtxt(path, delimiter=',', skiprows=1, ndmin=2)
    if a.shape[1] != len(header) or not np.isfinite(a).all():
        raise ValueError(f'{path}: shape or nonfinite fields')
    if len(a) > 1 and not (np.diff(a[:, 0]) > 0).all():
        raise ValueError(f'{path}: time not strictly increasing')
    for i, r in enumerate(specs):
        if r['type'] == 'bool01' and not np.isin(a[:, i], [0, 1]).all():
            raise ValueError(f'{path}: {r["column"]} must be 0/1')
        if r['type'] == 'uint64' and not ((a[:, i] >= 0) & (a[:, i] == np.floor(a[:, i]))).all():
            raise ValueError(f'{path}: {r["column"]} invalid unsigned integer')
    return dict(zip(header, a.T))

def metadata(case):
    return json.loads((Path(case) / 'run_metadata.json').read_text(encoding='utf-8'))

def metrics(case):
    path = Path(case) / 'metrics.csv'
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != [r['column'] for r in schema('metrics.csv')]:
            raise ValueError(f'{path}: wrong metric schema')
        rows = list(reader)
    for r in rows:
        r['window_start_s'] = float(r['window_start_s'])
        r['window_end_s'] = float(r['window_end_s'])
        if r['status'] == 'ok':
            r['value'] = float(r['value'])
            if not np.isfinite(r['value']):
                raise ValueError(f'{path}: nonfinite metric')
        elif r['status'] in {'not_reached', 'not_applicable', 'invalid'} and r['value'] == '':
            r['value'] = None
        else:
            raise ValueError(f'{path}: invalid status/value {r}')
    return rows

def metric_value(rows, name, start=0, end=None):
    values = [r for r in rows if r['metric'] == name and r['window_start_s'] == start
              and (end is None or abs(r['window_end_s'] - end) < 1e-8)]
    return values[0]['value'] if values else None

def cases_in(run):
    suite = json.loads((Path(run) / 'suite.json').read_text())
    return [Path(run) / name for name in suite['completed']]
