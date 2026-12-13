% Экспорт круговой орбиты из библиотеки satellite_model в таблицу SimInTech.
% Сохраните этот скрипт рядом с orbital_frames.m.

project_dir = fileparts(mfilename('fullpath'));
addpath(project_dir, '-begin');

mu = 3.986004415e14;     % м^3/с^2, из таблицы параметров ВКР.
R_ref = 6378136.3;       % м, из таблицы параметров ВКР.
height_m = 500e3;        % м.
inclination_rad = 0.4974188368; % 28.5 градуса.
raan_rad = 0;            % рад.
u0_rad = 0;              % рад.
t_end = 5680;             % Продолжительность моделирования, с.
dt = 0.1;              % Шаг таблицы, с.

% Строим начальное состояние с параметрами ВКР, без встроенных констант
% circular_orbit_state.m (в нём заданы другие mu и опорный радиус).
radius_m = R_ref + height_m;
n = sqrt(mu / radius_m^3);
p_I = [cos(raan_rad); sin(raan_rad); 0];
s_I = [-sin(raan_rad)*cos(inclination_rad); ...
        cos(raan_rad)*cos(inclination_rad); sin(inclination_rad)];
r_I0 = radius_m * (cos(u0_rad)*p_I + sin(u0_rad)*s_I);
v_I0 = radius_m*n * (-sin(u0_rad)*p_I + cos(u0_rad)*s_I);

orbital0 = orbital_frames(r_I0, v_I0);
C_I_from_O0 = orbital0.C_I_from_O;

filename = fullfile(project_dir, 'orbit_for_simintech.txt');
fid = fopen(filename, 'w');
if fid < 0
    error('Не удалось создать файл: %s', filename);
end

for t = 0:dt:t_end
    theta = n * t;
    r_I = r_I0 * cos(theta) + v_I0 / n * sin(theta);
    v_I = -n * r_I0 * sin(theta) + v_I0 * cos(theta);

    orbital = orbital_frames(r_I, v_I);
    e_r_O0 = C_I_from_O0.' * orbital.eY_I;

    % Формат: t, R [м], компоненты радиального направления в O0.
    fprintf(fid, '%.6f %.15g %.15g %.15g %.15g\n', ...
        t, norm(r_I), e_r_O0(1), e_r_O0(2), e_r_O0(3));
end

fclose(fid);
fprintf('Создан файл: %s\n', filename);
fprintf('r0 = %.1f м, v0 = %.8f м/с, n = %.12f рад/с\n', ...
    radius_m, norm(v_I0), n);
fprintf('Число строк: %d\n', numel(0:dt:t_end));

% Должна совпадать с эпохой орбитального прогона и экспорта IERS.
epoch_utc = [2025, 1, 1, 0, 0, 0];

t_sun = 0:dt:t_end;
D0 = datenum(epoch_utc) - datenum([2000, 1, 1, 12, 0, 0]);
D = D0 + t_sun / 86400;

% Приближённое геоцентрическое положение Солнца по USNO.
g = mod(357.529 + 0.98560028 * D, 360);
L = mod(280.459 + 0.98564736 * D ...
        + 1.915 * sind(g) + 0.020 * sind(2*g), 360);
eps_deg = 23.439 - 0.00000036 * D;
distance_m = 149597870700 * ...
             (1.00014 - 0.01671 * cosd(g) - 0.00014 * cosd(2*g));

r_sun_date = [distance_m .* cosd(L);
              distance_m .* cosd(eps_deg) .* sind(L);
              distance_m .* sind(eps_deg) .* sind(L)];

% Прецессия J2000 -> оси даты. Для одного витка берём матрицу на t = 0.
T = D0 / 36525;
zeta = (2306.2181*T + 0.30188*T^2 + 0.017998*T^3) / 3600;
theta_p = (2004.3109*T - 0.42665*T^2 - 0.041833*T^3) / 3600;
z_p = (2306.2181*T + 1.09468*T^2 + 0.018203*T^3) / 3600;

Rz = @(a) [cosd(a), -sind(a), 0; sind(a), cosd(a), 0; 0, 0, 1];
Ry = @(a) [cosd(a), 0, sind(a); 0, 1, 0; -sind(a), 0, cosd(a)];
C_date_from_J2000 = Rz(z_p) * Ry(-theta_p) * Rz(zeta);
r_sun_I = C_date_from_J2000.' * r_sun_date;

% Положение спутника на той же сетке, что и в орбитальном файле.
r_sat_I = r_I0 * cos(n*t_sun) + (v_I0/n) * sin(n*t_sun);

% Вектор от спутника к Солнцу в неподвижных осях O0.
sun_o0 = C_I_from_O0.' * (r_sun_I - r_sat_I);
sun_o0 = bsxfun(@rdivide, sun_o0, sqrt(sum(sun_o0.^2, 1)));

sun_path = fullfile(project_dir, 'sun_for_simintech.txt');
sun_fid = fopen(sun_path, 'w');
if sun_fid < 0
    error('Не удалось открыть файл: %s', sun_path);
end
fprintf(sun_fid, '%.6f %.15g %.15g %.15g\n', [t_sun; sun_o0]);
fclose(sun_fid);
fprintf('Создан файл: %s\n', sun_path);
