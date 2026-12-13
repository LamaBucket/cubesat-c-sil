function orbital = orbital_frames(r_I, v_I)
%ORBITAL_FRAMES Orbital axes in GCRS using the project's chosen convention.
%   orbital = orbital_frames(r_I, v_I)
%
%   r_I: satellite geocentric position in GCRS, metres.
%   v_I: derivative of that position in GCRS, metres/second.
%   Both inputs may be row or column vectors with three real finite values.
%
%   Orbital axes:
%     +Y_O: radial outward, along r_I.
%     +Z_O: opposite r_I x v_I.
%     +X_O: Y_O x Z_O, along the transverse component of velocity.
%   For a circular orbit +X_O is along the full velocity vector.
%
%   Outputs act on vector components written as COLUMN vectors:
%     C_I_from_O: orbital -> GCRS; columns are eX_I, eY_I, eZ_I.
%     C_O_from_I: GCRS -> orbital; transpose of C_I_from_O.
%   These matrices rotate vector components. Point coordinates also require
%   translation by the satellite position because the origins differ.
%   This function computes orientation only, not the orbital trajectory.

    if nargin ~= 2 || ~isnumeric(r_I) || ~isnumeric(v_I) || ...
            ~isreal(r_I) || ~isreal(v_I) || ...
            ~isvector(r_I) || ~isvector(v_I) || ...
            numel(r_I) ~= 3 || numel(v_I) ~= 3 || ...
            ~all(isfinite(r_I(:))) || ~all(isfinite(v_I(:)))
        error('orbital_frames:inputs', ...
            'Supply real finite three-component position and velocity vectors in GCRS.');
    end
    r_I = double(r_I(:));
    v_I = double(v_I(:));
    radius = norm(r_I);
    speed = norm(v_I);
    if radius == 0 || speed == 0 || ~isfinite(radius) || ~isfinite(speed)
        error('orbital_frames:zero', 'Position and velocity must have finite nonzero norms.');
    end

    eY_I = r_I / radius;
    % Normalizing before the cross product avoids large dimensional products.
    orbit_normal = cross(eY_I, v_I / speed);
    sine_angle = norm(orbit_normal);
    if sine_angle <= 1e-12
        error('orbital_frames:radial', ...
            'Position and velocity are parallel or nearly parallel; the orbital plane is undefined or ill-conditioned.');
    end
    eZ_I = -orbit_normal / sine_angle;
    eX_I = cross(eY_I, eZ_I);
    eX_I = eX_I / norm(eX_I);

    orbital = struct();
    orbital.eX_I = eX_I;
    orbital.eY_I = eY_I;
    orbital.eZ_I = eZ_I;
    orbital.C_I_from_O = [eX_I, eY_I, eZ_I];
    orbital.C_O_from_I = orbital.C_I_from_O.';
end

%!test
%! % Analytic axis directions: r along +X_I, v along +Y_I.
%! o = orbital_frames([7000000;0;0], [0;7500;0]);
%! expected = [0 1 0; 1 0 0; 0 0 -1];
%! assert(norm(o.C_I_from_O - expected, 'fro') < 1e-14);
%! assert(norm(o.C_O_from_I*[0;1;0] - [1;0;0]) < 1e-14);

%!test
%! % Adding radial velocity leaves the orbital axes unchanged.
%! o = orbital_frames([7000000;0;0], [1500;7500;0]);
%! expected = [0 1 0; 1 0 0; 0 0 -1];
%! assert(norm(o.C_I_from_O - expected, 'fro') < 1e-14);

%!test
%! % Reversing flight reverses X_O and Z_O, while Y_O stays outward.
%! o = orbital_frames([7000000;0;0], [0;-7500;0]);
%! expected = [0 1 0; -1 0 0; 0 0 1];
%! assert(norm(o.C_I_from_O - expected, 'fro') < 1e-14);
%! assert(abs(det(o.C_I_from_O) - 1) < 1e-14);
