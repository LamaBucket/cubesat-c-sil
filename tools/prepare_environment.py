"""Normalize supplied SimInTech TXT exports without recomputing the environment."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

HEADER = 'time_abs_s,radius_m,rhat_o0_x,rhat_o0_y,rhat_o0_z,B_o0_x_T,B_o0_y_T,B_o0_z_T,sun_o0_x,sun_o0_y,sun_o0_z'
FILES = {'orbit': ('orbit_for_simintech.txt', 5), 'magnetic': ('magnetic_for_simintech.txt', 4), 'sun': ('sun_for_simintech.txt', 4)}

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def read_table(path, columns):
    a = np.loadtxt(path, ndmin=2)
    if len(a) < 2 or a.shape[1] != columns or not np.isfinite(a).all():
        raise ValueError(f'{path}: expected at least two rows of {columns} finite columns')
    if a[0, 0] != 0 or not (np.diff(a[:, 0]) > 0).all():
        raise ValueError(f'{path}: time must increase strictly from zero')
    return a

def convert(source, output, required_end=5680):
    source, output = Path(source).resolve(), Path(output).resolve()
    if output.exists() or output.with_suffix('.provenance.json').exists():
        raise FileExistsError(f'{output}: choose a new output; existing data are never overwritten')
    arrays = {key: read_table(source/name, columns) for key, (name, columns) in FILES.items()}
    end = min(a[-1, 0] for a in arrays.values())
    if required_end <= 0 or not np.isfinite(required_end) or end < required_end:
        raise ValueError(f'coverage ends at {end:g} s; required [0,{required_end:g}] s')
    orbit, magnetic, sun = (arrays[k] for k in ('orbit', 'magnetic', 'sun'))
    if (orbit[:, 1] <= 0).any():
        raise ValueError('orbit radius must be positive metres')
    for label, vectors in [('radial', orbit[:, 2:]), ('sun', sun[:, 1:])]:
        if (np.abs(np.linalg.norm(vectors, axis=1)-1) > 1e-6).any():
            raise ValueError(f'{label}: knots must be unit vectors within 1e-6')
        if (np.linalg.norm((vectors[1:]+vectors[:-1])*.5, axis=1) < .999).any():
            raise ValueError(f'{label}: interpolation chord below 0.999; source too sparse')
    bnorm = np.linalg.norm(magnetic[:, 1:], axis=1)
    if (bnorm <= 0).any() or (bnorm > 1e-3).any():
        raise ValueError('magnetic: expected nonzero field in tesla, <=1e-3 T; inspect units')
    # Retain ALL knots of ALL three source interpolants: no decimation and no extrapolation.
    times = np.unique(np.concatenate([a[a[:, 0] <= end, 0] for a in arrays.values()]+[np.array([end])]))
    values = np.column_stack([times]+[np.interp(times, a[:, 0], a[:, j]) for a in arrays.values() for j in range(1, a.shape[1])])
    for indices in [(2, 5), (8, 11)]:
        if (np.abs(np.linalg.norm(values[:, indices[0]:indices[1]], axis=1)-1) > 1e-6).any():
            raise ValueError('merged direction knots violate C unit tolerance; inspect source grids')
    provenance = {
        'environment_profile': 'original_tables', 'source_directory': source.relative_to(Path(__file__).resolve().parents[1]).as_posix() if source.is_relative_to(Path(__file__).resolve().parents[1]) else source.name,
        'coverage_s': [0, float(end)], 'rows': len(times),
        'columns': HEADER.split(','),
        'conversion': 'Union of all source time knots; independent piecewise linear interpolation; no normalization, no unit conversion, no extrapolation.',
        'frames': 'Fixed O0; columns verified against supplied export_orbit_simintech.m and export_magnetic_simintech.m.',
        'source_epoch_utc': '2025-01-01T00:00:00Z (declared by supplied export scripts)',
        'limitations': ['Prepared exports used as supplied; IGRF/SOFA computation not independently regenerated.', 'Sun export uses the approximate USNO formula and fixed epoch precession in export_orbit_simintech.m.'],
        'magnetic_norm_T': [float(bnorm.min()), float(bnorm.max())],
        'sources': {p.name: {'sha256': sha(p), 'bytes': p.stat().st_size} for p in sorted(source.iterdir()) if p.is_file()},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savetxt(output, values, delimiter=',', header=HEADER, comments='', fmt='%.17g')
    provenance['output_sha256'] = sha(output)
    output.with_suffix('.provenance.json').write_text(json.dumps(provenance, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'original_tables: {output}\n{len(times)} rows, [0,{end:g}] s; |B| {bnorm.min()*1e6:.3f}–{bnorm.max()*1e6:.3f} microtesla', flush=True)
    return output

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--required-end', type=float, default=5680)
    a = p.parse_args()
    try: convert(a.source, a.out, a.required_end)
    except (ValueError, OSError) as exc: p.exit(2, str(exc)+'\n')

if __name__ == '__main__': main()
