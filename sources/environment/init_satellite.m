% Начальная настройка проекта спутника.
% Сохранить этот файл в satellite_model.
% Запуск из командного окна: init_satellite
%
% В той же папке должны находиться:
% read_eop.m, earth_frames.m, sofa_time.mex, sofa_frames_eop.mex,
% finals2000A.all.

project_dir = fileparts(mfilename('fullpath'));
addpath(project_dir, '-begin');

% Начальный момент: [год месяц день часы минуты секунды], шкала UTC.
utc0 = [2025 1 1 0 0 0];

% Таблица читается один раз при запуске проекта.
eop_file = fullfile(project_dir, 'finals2000A.all');
eop = read_eop(eop_file);

% Начальная ориентация Земли относительно небесной системы.
frames = earth_frames(utc0, eop);

fprintf('UTC: %04d-%02d-%02d %02d:%02d:%06.3f\n', utc0);
fprintf('Параметры ориентации Земли и матрицы рассчитаны.\n');
fprintf('Матрица ITRS -> GCRS: frames.C_I_from_E\n');
disp(frames.C_I_from_E);

% Доступные переменные:
% utc0                 начальная календарная дата UTC
% eop                  таблица EOP для последующих вызовов
% frames.time          UTC, TAI, TT и UT1 в двухчастном представлении
% frames.eop           параметры EOP для utc0
% frames.Q/R/W         матрицы IERS для направления ITRS -> GCRS
% frames.C_I_from_E    земная -> небесная
% frames.C_E_from_I    небесная -> земная
