function eop = read_eop(filename)
%READ_EOP Read IERS finals2000A.all for subsequent SOFA calculations.
%   eop = read_eop('finals2000A.all')
%
%   Fixed-width format specification:
%   https://maia.usno.navy.mil/ser7/readme.finals2000A
%
%   Outputs are column vectors:
%     mjd       UTC Modified Julian Date, days
%     xp, yp    polar motion, radians
%     dut1      UT1-UTC, seconds
%     dx, dy    celestial pole offsets, radians
%     source    'B' if all five Bulletin B values are present; else 'A'
%     predicted true if any selected Bulletin A value is flagged P
%
%   Rows without a complete finite set of five EOP values are skipped.
%   No missing value is replaced with zero. No interpolation is done here.
%   Leap seconds and UTC -> TT/UT1 conversion are separate operations.

    if nargin ~= 1 || ~ischar(filename)
        error('read_eop:filename', 'Supply one filename as a character string.');
    end

    [fid, message] = fopen(filename, 'r');
    if fid < 0
        error('read_eop:open', 'Cannot open %s: %s', filename, message);
    end
    close_file = onCleanup(@() fclose(fid));

    capacity = 30000;
    values = zeros(capacity, 6);
    source = cell(capacity, 1);
    predicted = false(capacity, 1);
    count = 0;

    while true
        line = fgetl(fid);
        if ~ischar(line)
            break;
        end
        if length(line) < 15
            continue;
        end
        if length(line) < 185
            line(end+1:185) = ' ';
        end

        mjd = str2double(line(8:15));
        if ~isfinite(mjd)
            continue;
        end

        % Bulletin B: xp, yp (arcsec), UT1-UTC (s), dX, dY (mas).
        selected = [str2double(line(135:144)), ...
                    str2double(line(145:154)), ...
                    str2double(line(155:165)), ...
                    str2double(line(166:175)), ...
                    str2double(line(176:185))];
        selected_source = 'B';
        selected_prediction = false;

        if ~all(isfinite(selected))
            % Bulletin A, with its observation/prediction flags preserved.
            selected = [str2double(line(19:27)), ...
                        str2double(line(38:46)), ...
                        str2double(line(59:68)), ...
                        str2double(line(98:106)), ...
                        str2double(line(117:125))];
            selected_source = 'A';
            flags = line([17, 58, 96]);
            if ~all(flags == 'I' | flags == 'P')
                continue;
            end
            selected_prediction = any(flags == 'P');
        end

        if ~all(isfinite(selected))
            continue;
        end

        count = count + 1;
        if count > capacity
            capacity = 2 * capacity;
            values(capacity, 6) = 0;
            source{capacity, 1} = [];
            predicted(capacity, 1) = false;
        end
        values(count, :) = [mjd, selected];
        source{count} = selected_source;
        predicted(count) = selected_prediction;
    end

    if count < 2
        error('read_eop:empty', ...
            'Fewer than two complete EOP rows found. Check the downloaded file.');
    end
    values = values(1:count, :);
    if any(diff(values(:, 1)) <= 0)
        error('read_eop:order', 'MJD values must be strictly increasing.');
    end

    arcsec_to_rad = pi / (180 * 3600);
    mas_to_rad = arcsec_to_rad / 1000;

    eop = struct();
    eop.mjd = values(:, 1);
    eop.xp = values(:, 2) * arcsec_to_rad;
    eop.yp = values(:, 3) * arcsec_to_rad;
    eop.dut1 = values(:, 4);
    eop.dx = values(:, 5) * mas_to_rad;
    eop.dy = values(:, 6) * mas_to_rad;
    eop.source = source(1:count);
    eop.predicted = predicted(1:count);
end
