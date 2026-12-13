function export_magnetic_simintech()
  % Run from Octave with export_magnetic_simintech.
  % Input time zero: 2025-01-01 00:00:00 UTC (IERS exporter default).
  folder = fileparts(mfilename('fullpath'));
  addpath(folder);
  iers = load(fullfile(folder, 'iers_matrices_for_simintech.txt'));
  assert(columns(iers) == 19 && rows(iers) > 1 && all(isfinite(iers(:))), ...
         'Expected an IERS table with 19 finite columns.');
  t = iers(:,1);
  assert(t(1) == 0 && all(diff(t) > 0) && t(end) < 365*86400, ...
         'Expected increasing times from zero, within 2025.');

  coeff_file = fullfile(folder, 'igrf14coeffs.txt');
  if ~exist(coeff_file, 'file')
    error('Save the official NOAA igrf14coeffs.txt next to this script.');
  end
  [g, h, g_sv, h_sv] = read_igrf14(coeff_file);

  % Same circular orbit and axes as export_orbit_simintech.m.
  mu = 3.986004415e14;
  radius = 6378136.3 + 500e3;
  inc = 0.4974188368;
  raan = 0;
  u0 = 0;
  mean_motion = sqrt(mu/radius^3);
  p = [cos(raan); sin(raan); 0];
  s = [-sin(raan)*cos(inc); cos(raan)*cos(inc); sin(inc)];
  r0 = radius*(cos(u0)*p + sin(u0)*s);
  v0 = radius*mean_motion*(-sin(u0)*p + cos(u0)*s);
  initial_frame = orbital_frames(r0, v0);
  C_O0_from_I = initial_frame.C_I_from_O.';

  schmidt = zeros(14);
  for n = 1:13
    for m = 0:n
      schmidt(n+1,m+1) = sqrt((1+(m>0))*factorial(n-m)/factorial(n+m));
    end
  end

  result = zeros(rows(iers), 4);
  result(:,1) = t;
  for k = 1:rows(iers)
    C_I_from_E = reshape(iers(k,2:10), 3, 3).';
    C_E_from_I = reshape(iers(k,11:19), 3, 3).';
    assert(norm(C_E_from_I-C_I_from_E.', 'fro') < 1e-10 ...
           && norm(C_I_from_E*C_E_from_I-eye(3), 'fro') < 1e-10 ...
           && abs(det(C_I_from_E)-1) < 1e-10, 'Invalid IERS rotation.');
    phase = mean_motion*t(k);
    r_I = cos(phase)*r0 + sin(phase)*v0/mean_motion;
    r_E = C_E_from_I*r_I;
    years = t(k)/(365*86400);
    B_E_nT = igrf_field(r_E, g+years*g_sv, h+years*h_sv, schmidt);
    result(k,2:4) = (1e-9*C_O0_from_I*C_I_from_E*B_E_nT).';
  end

  magnitude = sqrt(sum(result(:,2:4).^2, 2));
  assert(all(isfinite(magnitude)) && all(magnitude > 0), 'Invalid field.');
  output = fullfile(folder, 'magnetic_for_simintech.txt');
  [fid, message] = fopen(output, 'wt');
  if fid < 0
    error('%s', message);
  end
  unwind_protect
    fprintf(fid, '%.6f %.16e %.16e %.16e\n', result.');
  unwind_protect_cleanup
    close_status = fclose(fid);
  end_unwind_protect
  assert(close_status == 0, 'Could not finish writing the magnetic table.');
  fprintf('Saved %d rows, %.1f to %.1f s\n%s\n', rows(result), t(1), t(end), output);
  fprintf('|B|: %.2f to %.2f microtesla\n', 1e6*min(magnitude), 1e6*max(magnitude));
end

function [g, h, g_sv, h_sv] = read_igrf14(filename)
  raw = regexp(fileread(filename), '\r?\n', 'split');
  g = nan(14); h = nan(14); g_sv = zeros(14); h_sv = zeros(14);
  epoch_column = [];
  sv_column = [];
  for k = 1:numel(raw)
    tokens = strsplit(strtrim(raw{k}));
    if strcmp(tokens{1}, 'g/h')
      epoch_column = find(strcmp(tokens, '2025.0'), 1);
      sv_column = find(strcmp(tokens, '2025-30'), 1);
    elseif any(strcmp(tokens{1}, {'g','h'}))
      assert(~isempty(epoch_column) && ~isempty(sv_column) && ...
             numel(tokens) >= max(epoch_column, sv_column), 'Invalid IGRF-14 header or row.');
      n = str2double(tokens{2});
      m = str2double(tokens{3});
      value = str2double(tokens{epoch_column});
      rate = str2double(tokens{sv_column});
      assert(n >= 1 && n <= 13 && m >= 0 && m <= n && ...
             isfinite(value) && isfinite(rate), 'Invalid IGRF-14 coefficient.');
      if strcmp(tokens{1}, 'g')
        g(n+1,m+1) = value; g_sv(n+1,m+1) = rate;
      else
        h(n+1,m+1) = value; h_sv(n+1,m+1) = rate;
      end
    end
  end
  h(:,1) = 0;
  for n = 1:13
    assert(all(isfinite(g(n+1,1:n+1))) && all(isfinite(h(n+1,1:n+1))), ...
           'Incomplete IGRF-14 coefficients.');
  end
end

function B = igrf_field(r_E, g, h, schmidt)
  % Geocentric spherical basis. P has no Condon-Shortley phase.
  radius = norm(r_E);
  horizontal = hypot(r_E(1), r_E(2));
  sin_theta = horizontal/radius;
  cos_theta = r_E(3)/radius;
  assert(sin_theta > 1e-10, 'This evaluator requires a nonpolar orbit position.');
  phi = atan2(r_E(2), r_E(1));
  P = zeros(14); dP = zeros(14);
  P(1,1) = 1;
  Br = 0; Bt = 0; Bp = 0;
  ratio = 6371200/radius;

  for n = 1:13
    for m = 0:n
      if m == n
        P(n+1,m+1) = (2*n-1)*sin_theta*P(n,m);
        dP(n+1,m+1) = (2*n-1)*(cos_theta*P(n,m)+sin_theta*dP(n,m));
      else
        P(n+1,m+1) = (2*n-1)*cos_theta*P(n,m+1);
        dP(n+1,m+1) = (2*n-1)*(-sin_theta*P(n,m+1)+cos_theta*dP(n,m+1));
        if n >= m+2
          P(n+1,m+1) = P(n+1,m+1)-(n+m-1)*P(n-1,m+1);
          dP(n+1,m+1) = dP(n+1,m+1)-(n+m-1)*dP(n-1,m+1);
        end
        P(n+1,m+1) = P(n+1,m+1)/(n-m);
        dP(n+1,m+1) = dP(n+1,m+1)/(n-m);
      end
      cosine = cos(m*phi);
      sine = sin(m*phi);
      gc = g(n+1,m+1);
      hc = h(n+1,m+1);
      weight = ratio^(n+2)*schmidt(n+1,m+1);
      harmonic = gc*cosine+hc*sine;
      Br = Br + (n+1)*weight*harmonic*P(n+1,m+1);
      Bt = Bt - weight*harmonic*dP(n+1,m+1);
      Bp = Bp + weight*m*(gc*sine-hc*cosine)*P(n+1,m+1)/sin_theta;
    end
  end
  e_r = r_E/radius;
  e_theta = [cos_theta*cos(phi); cos_theta*sin(phi); -sin_theta];
  e_phi = [-sin(phi); cos(phi); 0];
  B = Br*e_r + Bt*e_theta + Bp*e_phi;
end
