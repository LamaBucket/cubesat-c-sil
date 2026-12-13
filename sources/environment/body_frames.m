function body = body_frames(orientation)
%BODY_FRAMES Body attitude relative to GCRS with scalar-last quaternions.
%   body = body_frames(q)
%       q = [q1;q2;q3;q4], vector part first, scalar q4 last.
%   body = body_frames(C_I_from_S)
%       Supply a proper 3x3 rotation matrix to initialize the quaternion.
%       For orbital alignment use orbital.C_I_from_O as this input.
%
%   Convention, using the Hamilton quaternion product:
%       (a_I,0) = q * (a_S,0) * inverse(q).
%   Output matrices act on coordinate COLUMN vectors:
%       a_I = body.C_I_from_S * a_S
%       a_S = body.C_S_from_I * a_I
%   The camera direction in body axes is [0;-1;0].
%
%   Quaternion inputs are normalized without changing their sign.
%   Matrix inputs return one initial quaternion with nonnegative q4.
%   No body dynamics or attitude control is integrated here.

    if nargin ~= 1 || ~isnumeric(orientation) || ~isreal(orientation) || ...
            ~all(isfinite(orientation(:)))
        error('body_frames:input', 'Supply a real finite quaternion vector or 3x3 rotation matrix.');
    end
    orientation = double(orientation);

    if isvector(orientation) && numel(orientation) == 4
        q = orientation(:);
    elseif isequal(size(orientation), [3 3])
        C = orientation;
        if norm(C.' * C - eye(3), 'fro') > 1e-10 || abs(det(C) - 1) > 1e-10
            error('body_frames:rotation', 'The matrix must be orthogonal with determinant +1.');
        end
        q = matrix_to_quaternion(C);
        if q(4) < 0
            q = -q;
        end
    else
        error('body_frames:shape', 'Expected a four-component vector or a 3x3 rotation matrix.');
    end

    scale = max(abs(q));
    if scale == 0
        error('body_frames:zero', 'A zero quaternion does not define an attitude.');
    end
    q = q / scale;
    q = q / norm(q);
    x = q(1); y = q(2); z = q(3); s = q(4);

    % The project's previously derived scalar-last quaternion matrix.
    C = [s*s+x*x-y*y-z*z, 2*(x*y-s*z),       2*(x*z+s*y); ...
         2*(x*y+s*z),       s*s-x*x+y*y-z*z, 2*(y*z-s*x); ...
         2*(x*z-s*y),       2*(y*z+s*x),     s*s-x*x-y*y+z*z];

    body = struct();
    body.q = q;
    body.C_I_from_S = C;
    body.C_S_from_I = C.';
    body.camera_I = C * [0;-1;0];
end

function q = matrix_to_quaternion(C)
% Choose a well-conditioned branch, including rotations close to 180 deg.
    if trace(C) > 0
        t = 2 * sqrt(1 + trace(C));
        q = [(C(3,2)-C(2,3))/t; ...
             (C(1,3)-C(3,1))/t; ...
             (C(2,1)-C(1,2))/t; t/4];
    else
        [~, index] = max(diag(C));
        if index == 1
            t = 2 * sqrt(1 + C(1,1) - C(2,2) - C(3,3));
            q = [t/4; (C(1,2)+C(2,1))/t; ...
                 (C(1,3)+C(3,1))/t; (C(3,2)-C(2,3))/t];
        elseif index == 2
            t = 2 * sqrt(1 + C(2,2) - C(1,1) - C(3,3));
            q = [(C(1,2)+C(2,1))/t; t/4; ...
                 (C(2,3)+C(3,2))/t; (C(1,3)-C(3,1))/t];
        else
            t = 2 * sqrt(1 + C(3,3) - C(1,1) - C(2,2));
            q = [(C(1,3)+C(3,1))/t; (C(2,3)+C(3,2))/t; ...
                 t/4; (C(2,1)-C(1,2))/t];
        end
    end
end

%!test
%! % A positive 90-degree body turn around inertial +Z takes body +X to +Y.
%! q = 7 * [0;0;sind(45);cosd(45)];
%! a = body_frames(q); b = body_frames(-q);
%! expected = [0 -1 0; 1 0 0; 0 0 1];
%! assert(norm(a.C_I_from_S-expected, 'fro') < 1e-12);
%! assert(norm(a.C_I_from_S-b.C_I_from_S, 'fro') < 1e-12);
%! assert(abs(norm(a.q)-1) < 1e-14);

%!test
%! % Initial orbital alignment for the selected polar-orbit state.
%! C = [0 1 0; 0 0 1; 1 0 0];
%! b = body_frames(C);
%! assert(norm(b.q-[-0.5;-0.5;-0.5;0.5]) < 1e-12);
%! assert(norm(b.C_I_from_S-C, 'fro') < 1e-12);
%! assert(norm(b.camera_I-[-1;0;0]) < 1e-12);

%!test
%! % The matrix-to-quaternion conversion must handle an exact 180-degree turn.
%! axis = [1;2;3]; axis = axis/norm(axis);
%! C = 2*(axis*axis.') - eye(3);
%! b = body_frames(C);
%! assert(norm(b.C_I_from_S-C, 'fro') < 1e-12);
