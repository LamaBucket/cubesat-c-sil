function orbit0 = circular_orbit_state(height_m, inclination_deg, raan_deg, u_deg)
%CIRCULAR_ORBIT_STATE Initial GCRS state of a two-body circular orbit.
%   orbit0 = circular_orbit_state(height_m, inclination_deg, raan_deg, u_deg)
%
%   height_m is a radius offset above the adopted reference sphere,
%   not a constant geodetic height above the oblate Earth ellipsoid.
%   inclination_deg is measured from the GCRS XY plane, in [0,180].
%   raan_deg is the ascending-node longitude from GCRS +X toward +Y.
%   u_deg is argument of latitude, from the ascending node in flight direction.
%   All three angles are given in DEGREES.
%
%   For an equatorial orbit the ascending node is geometrically undefined;
%   raan_deg and u_deg then simply parameterize the in-plane position.
%   The function returns an instantaneous initial state, not a propagation.
%   It does not prescribe the spacecraft body's orientation or spin.
%
%   Adopted constants (WGS84 values also used by US NRL):
%   reference_radius_m = 6378137; mu = 3.986004418e14 m^3/s^2.
%   https://github.com/USNavalResearchLaboratory/TrackerComponentLibrary/blob/master/Physical_Values/Constants.m

    if nargin ~= 4
        error('circular_orbit_state:inputs', ...
            'Use circular_orbit_state(height_m, inclination_deg, raan_deg, u_deg).');
    end
    inputs = {height_m, inclination_deg, raan_deg, u_deg};
    for k = 1:4
        value = inputs{k};
        if ~isnumeric(value) || ~isreal(value) || ~isscalar(value) || ~isfinite(value)
            error('circular_orbit_state:inputs', 'All inputs must be real finite numeric scalars.');
        end
    end
    height_m = double(height_m);
    inclination_deg = double(inclination_deg);
    raan_deg = mod(double(raan_deg), 360);
    u_deg = mod(double(u_deg), 360);
    if height_m < 0 || inclination_deg < 0 || inclination_deg > 180
        error('circular_orbit_state:range', ...
            'Height must be nonnegative; inclination must lie between 0 and 180 degrees.');
    end

    reference_radius_m = 6378137.0;
    mu = 3.986004418e14;
    radius_m = reference_radius_m + height_m;
    speed_mps = sqrt(mu / radius_m);
    period_s = 2 * pi * radius_m / speed_mps;

    cO = cosd(raan_deg); sO = sind(raan_deg);
    ci = cosd(inclination_deg); si = sind(inclination_deg);
    cu = cosd(u_deg); su = sind(u_deg);

    % GCRS directions of the ascending node and the in-plane perpendicular.
    p_I = [cO; sO; 0];
    q_I = [-sO * ci; cO * ci; si];

    orbit0 = struct();
    orbit0.r_I = radius_m * (cu * p_I + su * q_I);
    orbit0.v_I = speed_mps * (-su * p_I + cu * q_I);
    orbit0.height_m = height_m;
    orbit0.inclination_deg = inclination_deg;
    orbit0.raan_deg = raan_deg;
    orbit0.argument_of_latitude_deg = u_deg;
    orbit0.radius_m = radius_m;
    orbit0.speed_mps = speed_mps;
    orbit0.period_s = period_s;
    orbit0.reference_radius_m = reference_radius_m;
    orbit0.mu = mu;
end

%!test
%! % Prograde equatorial state: position +X, velocity +Y.
%! o = circular_orbit_state(500e3, 0, 0, 0);
%! assert(norm(o.r_I/o.radius_m - [1;0;0]) < 1e-14);
%! assert(norm(o.v_I/o.speed_mps - [0;1;0]) < 1e-14);

%!test
%! % Polar state: position +X, velocity +Z.
%! o = circular_orbit_state(500e3, 90, 0, 0);
%! assert(norm(o.r_I/o.radius_m - [1;0;0]) < 1e-14);
%! assert(norm(o.v_I/o.speed_mps - [0;0;1]) < 1e-14);

%!test
%! % General orientation must have the specified orbital normal and energy.
%! o = circular_orbit_state(500e3, 47, 123, 64);
%! h = cross(o.r_I, o.v_I); h = h/norm(h);
%! expected = [sind(123)*sind(47); -cosd(123)*sind(47); cosd(47)];
%! assert(norm(h-expected) < 1e-12);
%! assert(abs(dot(o.r_I,o.v_I))/(o.radius_m*o.speed_mps) < 1e-12);
%! energy = dot(o.v_I,o.v_I)/2 - o.mu/norm(o.r_I);
%! assert(abs(energy + o.mu/(2*o.radius_m))/(o.mu/o.radius_m) < 1e-12);
