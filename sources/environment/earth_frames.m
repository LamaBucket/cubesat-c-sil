function frames = earth_frames(utc, eop)
%EARTH_FRAMES Earth orientation for a UTC calendar instant.
%   frames = earth_frames([year month day hour minute second], eop)
%   eop = read_eop('finals2000A.all') is loaded once outside the model loop.
%
%   Requires sofa_time.mex and sofa_frames_eop.mex on the Octave/MATLAB path.
%   Input UTC may be a row or column vector; fractional seconds are allowed.
%   No network access, compilation, or EOP file read is done in this function.
%
%   Returned matrices act on coordinate COLUMN vectors:
%     frames.C_I_from_E : ITRS -> GCRS (Earth-fixed -> quasi-inertial)
%     frames.C_E_from_I : GCRS -> ITRS
%     frames.Q         : CIRS -> GCRS
%     frames.R         : TIRS -> CIRS
%     frames.W         : ITRS -> TIRS
%     C_I_from_E = Q * R * W; C_E_from_I = C_I_from_E.'
%
%   frames.time contains two-part UTC, TAI, TT and UT1 dates from SOFA.
%   frames.eop contains interpolated xp,yp,dX,dY (rad), dut1 (s), and
%   bracket metadata. frames.mjd_utc is the UTC quasi-MJD used for lookup.
%
%   Daily EOP interpolation is linear in elapsed TAI. UT1-TAI, rather than
%   discontinuous UT1-UTC, is interpolated across UTC leap seconds.
%   No extrapolation or interpolation across missing daily rows is allowed.
%   Subdaily EOP tide/libration models are outside this implementation.

    if nargin ~= 2 || ~isstruct(eop) || numel(eop) ~= 1
        error('earth_frames:inputs', ...
            'Use frames = earth_frames(utc, eop), with eop from read_eop.');
    end
    required = {'mjd', 'xp', 'yp', 'dut1', 'dx', 'dy'};
    if ~all(isfield(eop, required)) || numel(eop.mjd) < 2
        error('earth_frames:eop', 'Supply the EOP structure returned by read_eop.');
    end
    n = numel(eop.mjd);
    for k = 1:numel(required)
        if numel(eop.(required{k})) ~= n
            error('earth_frames:eop', 'All EOP data columns must have equal lengths.');
        end
    end

    % Validate UTC and obtain precise two-part dates. Temporary DUT1=0
    % does not affect the UTC, TAI or TT outputs used at this stage.
    initial_time = sofa_time(utc, 0.0);
    utc = utc(:).';
    mjd = (initial_time.utc1 - 2400000.5) + initial_time.utc2;
    if mjd < eop.mjd(1) || mjd > eop.mjd(end)
        error('earth_frames:range', ...
            'UTC MJD %.10f is outside the complete EOP interval %.1f to %.1f.', ...
            mjd, eop.mjd(1), eop.mjd(end));
    end

    left = find(eop.mjd <= mjd, 1, 'last');
    if left == n
        left = n - 1;
    end
    right = left + 1;
    daily_mjd = [eop.mjd(left), eop.mjd(right)];
    if abs(diff(daily_mjd) - 1) > 1e-8 || ...
            any(abs(daily_mjd - round(daily_mjd)) > 1e-8)
        error('earth_frames:gap', ...
            'The requested UTC instant requires two consecutive daily EOP records.');
    end

    data = [reshape(eop.xp([left right]), [], 1), ...
            reshape(eop.yp([left right]), [], 1), ...
            reshape(eop.dut1([left right]), [], 1), ...
            reshape(eop.dx([left right]), [], 1), ...
            reshape(eop.dy([left right]), [], 1)];
    if ~all(isfinite(data(:)))
        error('earth_frames:missing', 'The bracketing EOP records are incomplete.');
    end

    % EOP rows are tabulated at UTC midnights. datevec here only formats
    % the integer civil dates; SOFA performs the actual time conversions.
    mjd_epoch = datenum(1858, 11, 17);
    utc_left = datevec(mjd_epoch + daily_mjd(1));
    utc_right = datevec(mjd_epoch + daily_mjd(2));
    time_left = sofa_time(utc_left, data(1, 3));
    time_right = sofa_time(utc_right, data(2, 3));

    span_s = date_difference_seconds(time_right.tai1, time_right.tai2, ...
                                     time_left.tai1, time_left.tai2);
    elapsed_s = date_difference_seconds(initial_time.tai1, initial_time.tai2, ...
                                        time_left.tai1, time_left.tai2);
    weight = elapsed_s / span_s;
    if ~isfinite(weight) || span_s <= 0 || weight < -1e-10 || weight > 1 + 1e-10
        error('earth_frames:time', 'UTC and EOP interpolation bounds are inconsistent.');
    end
    weight = min(1, max(0, weight));

    interpolated = data(1, :) + weight * (data(2, :) - data(1, :));

    ut1_minus_tai_left = date_difference_seconds( ...
        time_left.ut11, time_left.ut12, time_left.tai1, time_left.tai2);
    ut1_minus_tai_right = date_difference_seconds( ...
        time_right.ut11, time_right.ut12, time_right.tai1, time_right.tai2);
    ut1_minus_tai = ut1_minus_tai_left + ...
        weight * (ut1_minus_tai_right - ut1_minus_tai_left);

    % TAI-UTC is piecewise constant over a UTC day in the post-1972 data.
    % At midnight the quasi-JD and calendar-day representations coincide.
    utc_midnight = utc;
    utc_midnight(4:6) = 0;
    midnight_time = sofa_time(utc_midnight, 0.0);
    tai_minus_utc = date_difference_seconds( ...
        midnight_time.tai1, midnight_time.tai2, ...
        midnight_time.utc1, midnight_time.utc2);
    interpolated(3) = ut1_minus_tai + tai_minus_utc;

    instant = sofa_time(utc, interpolated(3));
    [C2I, R_era, RPOM, C2T] = sofa_frames_eop( ...
        instant.tt1, instant.tt2, instant.ut11, instant.ut12, ...
        interpolated(1), interpolated(2), interpolated(4), interpolated(5));

    frames = struct();
    frames.utc = utc;
    frames.mjd_utc = mjd;
    frames.time = instant;
    frames.eop = struct('xp', interpolated(1), 'yp', interpolated(2), ...
                        'dut1', interpolated(3), 'dX', interpolated(4), ...
                        'dY', interpolated(5), 'mjd_bracket', daily_mjd, ...
                        'weight', weight);
    if isfield(eop, 'source')
        frames.eop.source_bracket = eop.source([left right]);
    end
    if isfield(eop, 'predicted')
        used = [left right];
        if weight == 0
            used = left;
        elseif weight == 1
            used = right;
        end
        frames.eop.predicted = any(eop.predicted(used));
    end
    frames.Q = C2I.';
    frames.R = R_era.';
    frames.W = RPOM.';
    frames.C_I_from_E = C2T.';
    frames.C_E_from_I = C2T;
end

function seconds = date_difference_seconds(a1, a2, b1, b2)
% Retain precision by differencing the two date parts separately.
    seconds = ((a1 - b1) + (a2 - b2)) * 86400;
end

%!test
%! % A positive UTC leap second must not produce a spurious UT1 jump.
%! e = struct();
%! e.mjd = (datenum(2016,12,30) - datenum(1858,11,17) + (0:3)).';
%! e.xp = zeros(4,1); e.yp = zeros(4,1);
%! e.dx = zeros(4,1); e.dy = zeros(4,1);
%! e.dut1 = [-0.4; -0.4; 0.6; 0.6];
%! a = earth_frames([2016 12 31 23 59 60], e);
%! b = earth_frames([2017 1 1 0 0 0], e);
%! delta = ((b.time.ut11-a.time.ut11) + (b.time.ut12-a.time.ut12))*86400;
%! assert(abs(delta-1) < 1e-8);
%! assert(abs(a.eop.dut1+0.4) < 1e-10);
%! assert(abs(b.eop.dut1-0.6) < 1e-10);
%! assert(norm(a.C_I_from_E - a.Q*a.R*a.W, 'fro') < 1e-12);
