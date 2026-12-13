function frames = coordinate_frames(utc, eop, r_I, v_I, q)
%COORDINATE_FRAMES All twelve directed rotations between four project frames.
%   frames = coordinate_frames(utc, eop, r_I, v_I, q)
%
%   I: GCRS, geocentric quasi-inertial.
%   E: ITRS, geocentric Earth-fixed.
%   O: satellite-centred orbital, +Y radial outward, +Z opposite r x v,
%      +X along the transverse velocity.
%   S: satellite-centred body, camera direction [0;-1;0].
%
%   utc: UTC calendar vector [year month day hour minute second].
%   eop: preloaded structure returned by read_eop.
%   r_I, v_I: geocentric position (m) and velocity (m/s) in GCRS.
%   q: body-to-GCRS quaternion [q1;q2;q3;q4], scalar q4 last.
%
%   Naming: C_A_from_B maps COLUMN-vector components from B to A.
%   These are orientation matrices for vector components. Transforming point
%   coordinates between geocentric and satellite-centred origins also needs
%   translation. Differentiated position coordinates also need frame-rate terms.
%
%   This function evaluates instantaneous transforms; it does not integrate
%   an orbit, attitude, angular velocity or actuator states.

    if nargin ~= 5
        error('coordinate_frames:inputs', ...
            'Use coordinate_frames(utc, eop, r_I, v_I, q).');
    end
    earth = earth_frames(utc, eop);
    orbital = orbital_frames(r_I, v_I);
    body = body_frames(q);

    frames = struct();
    frames.earth = earth;
    frames.orbital = orbital;
    frames.body = body;

    % Three base pairs and their inverse rotations.
    frames.C_I_from_E = earth.C_I_from_E;
    frames.C_E_from_I = earth.C_E_from_I;
    frames.C_I_from_O = orbital.C_I_from_O;
    frames.C_O_from_I = orbital.C_O_from_I;
    frames.C_I_from_S = body.C_I_from_S;
    frames.C_S_from_I = body.C_S_from_I;

    % Remaining three pairs, composed through the common GCRS basis.
    frames.C_O_from_E = frames.C_O_from_I * frames.C_I_from_E;
    frames.C_E_from_O = frames.C_E_from_I * frames.C_I_from_O;
    frames.C_S_from_E = frames.C_S_from_I * frames.C_I_from_E;
    frames.C_E_from_S = frames.C_E_from_I * frames.C_I_from_S;
    frames.C_S_from_O = frames.C_S_from_I * frames.C_I_from_O;
    frames.C_O_from_S = frames.C_O_from_I * frames.C_I_from_S;

    frames.camera_I = body.camera_I;
    frames.camera_E = frames.C_E_from_I * body.camera_I;
    frames.camera_O = frames.C_O_from_I * body.camera_I;
end

%!test
%! % A known polar-orbit alignment makes the camera point at Earth's centre.
%! e = struct();
%! e.mjd = (60676:60677).'; e.xp = zeros(2,1); e.yp = zeros(2,1);
%! e.dut1 = [0.1;0.1]; e.dx = zeros(2,1); e.dy = zeros(2,1);
%! o = circular_orbit_state(500e3, 90, 0, 0);
%! f = coordinate_frames([2025 1 1 0 0 0], e, o.r_I, o.v_I, [-.5;-.5;-.5;.5]);
%! assert(norm(f.C_S_from_O-eye(3), 'fro') < 1e-12);
%! assert(norm(f.camera_I + o.r_I/norm(o.r_I)) < 1e-12);
%! assert(norm(f.camera_O - [0;-1;0]) < 1e-12);
%! % A physically closed E -> O -> S -> E rotation must restore any vector.
%! a = [1;2;3];
%! b = f.C_E_from_S * f.C_S_from_O * f.C_O_from_E * a;
%! assert(norm(b-a)/norm(a) < 1e-12);

%!test
%! % Actual body attitude must remain independent of the desired orbital frame.
%! e = struct();
%! e.mjd = (60676:60677).'; e.xp = zeros(2,1); e.yp = zeros(2,1);
%! e.dut1 = [0.1;0.1]; e.dx = zeros(2,1); e.dy = zeros(2,1);
%! o = circular_orbit_state(500e3, 90, 0, 0);
%! f = coordinate_frames([2025 1 1 0 0 0], e, o.r_I, o.v_I, [0;0;0;1]);
%! assert(norm(f.C_I_from_S-eye(3), 'fro') < 1e-12);
%! assert(norm(f.C_S_from_O-eye(3), 'fro') > 0.1);
%! assert(norm(f.C_S_from_O - [0 1 0;0 0 1;1 0 0], 'fro') < 1e-12);
