/*
 * User-written MEX interface to unmodified IAU SOFA C routines.
 *
 * [C2I,R,RPOM,C2T,Cnominal] = sofa_frames_eop(...
 *     tt1,tt2,ut11,ut12,xp,yp,dX,dY)
 *
 * All eight inputs must be finite real double scalars.
 * TT and UT1 are two-part Julian Dates referring to the same instant.
 * xp, yp, dX, dY are in radians. The celestial pole offsets must refer
 * to the adopted IAU 2006/2000A model.
 *
 * C2I: GCRS -> CIRS, with dX,dY applied.
 * R: CIRS -> TIRS, from ERA(UT1).
 * RPOM: TIRS -> ITRS, from xp,yp and s'(TT).
 * C2T: GCRS -> ITRS = RPOM * R * C2I.
 * Optional fifth output Cnominal: iauC2t06a result with the SAME time,
 * xp and yp, but WITHOUT celestial pole offsets dX,dY.
 * Thus Cnominal is a baseline, not a reference that should equal C2T
 * when nonzero celestial pole corrections are supplied.
 *
 * Following the SOFA Earth Attitude cookbook, s is computed from the
 * nominal model before adding the observed dX,dY to X,Y.
 * Subdaily EOP tidal/libration corrections are not calculated here.
 * All matrices act on coordinate column vectors.
 */

#include "mex.h"
#include "sofa.h"
#include <math.h>

static mxArray *matrix_output(const double matrix[3][3])
{
    mxArray *output = mxCreateDoubleMatrix(3, 3, mxREAL);
    double *data = mxGetPr(output);
    int row, col;

    for (col = 0; col < 3; ++col) {
        for (row = 0; row < 3; ++row) {
            data[row + 3 * col] = matrix[row][col];
        }
    }
    return output;
}

void mexFunction(int nlhs, mxArray *plhs[],
                 int nrhs, const mxArray *prhs[])
{
    double input[8], x, y, s, era, sp;
    double c2i[3][3], r[3][3], rpom[3][3], c2t[3][3], nominal[3][3];
    int i;

    if (nrhs != 8 || nlhs < 1 || nlhs > 5) {
        mexErrMsgTxt("Use [C2I,R,RPOM,C2T] = sofa_frames_eop(tt1,tt2,ut11,ut12,xp,yp,dX,dY). Optional fifth output: Cnominal without dX,dY.");
    }
    for (i = 0; i < 8; ++i) {
        if (!mxIsDouble(prhs[i]) || mxIsComplex(prhs[i]) ||
            mxIsSparse(prhs[i]) || mxGetNumberOfElements(prhs[i]) != 1) {
            mexErrMsgTxt("All eight inputs must be real double scalars.");
        }
        input[i] = mxGetScalar(prhs[i]);
        if (!isfinite(input[i])) {
            mexErrMsgTxt("All inputs must be finite.");
        }
    }

    iauXys06a(input[0], input[1], &x, &y, &s);
    x += input[6];
    y += input[7];
    if (x * x + y * y >= 1.0) {
        mexErrMsgTxt("Corrected CIP coordinates must satisfy X^2 + Y^2 < 1.");
    }
    iauC2ixys(x, y, s, c2i);

    era = iauEra00(input[2], input[3]);
    iauIr(r);
    iauRz(era, r);

    sp = iauSp00(input[0], input[1]);
    iauPom00(input[4], input[5], sp, rpom);
    iauC2tcio(c2i, era, rpom, c2t);

    plhs[0] = matrix_output(c2i);
    if (nlhs > 1) plhs[1] = matrix_output(r);
    if (nlhs > 2) plhs[2] = matrix_output(rpom);
    if (nlhs > 3) plhs[3] = matrix_output(c2t);
    if (nlhs > 4) {
        iauC2t06a(input[0], input[1], input[2], input[3],
                  input[4], input[5], nominal);
        plhs[4] = matrix_output(nominal);
    }
}
