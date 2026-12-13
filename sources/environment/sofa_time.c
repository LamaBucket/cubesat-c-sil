/*
 * User-written Octave/MATLAB MEX interface to unmodified IAU SOFA.
 * Call: time = sofa_time([year month day hour minute second], dut1)
 * Input calendar is UTC; dut1 = UT1-UTC in seconds.
 * Output fields are two-part dates; retain the parts separately for SOFA.
 * UTC parts are quasi-Julian Dates, with SOFA leap-second conventions.
 * No time zone conversion or EOP interpolation is performed here.
 */

#include "mex.h"
#include "sofa.h"
#include <math.h>

void mexFunction(int nlhs, mxArray *plhs[],
                 int nrhs, const mxArray *prhs[])
{
    const char *names[] = {"utc1", "utc2", "tai1", "tai2", "tt1", "tt2",
                           "ut11", "ut12"};
    double date[6], dut1, output[8];
    const double *calendar;
    int i, status, dubious = 0;

    if (nrhs != 2 || nlhs != 1) {
        mexErrMsgTxt("Use time = sofa_time([year month day hour minute second], dut1).");
    }
    if (!mxIsDouble(prhs[0]) || mxIsComplex(prhs[0]) ||
        mxIsSparse(prhs[0]) || mxGetNumberOfElements(prhs[0]) != 6 ||
        mxGetNumberOfDimensions(prhs[0]) != 2 ||
        (mxGetM(prhs[0]) != 1 && mxGetN(prhs[0]) != 1)) {
        mexErrMsgTxt("UTC must be a real double vector of six calendar fields.");
    }
    calendar = mxGetPr(prhs[0]);
    for (i = 0; i < 6; ++i) {
        date[i] = calendar[i];
        if (!isfinite(date[i])) {
            mexErrMsgTxt("UTC calendar fields must be finite.");
        }
        if (i < 5 && floor(date[i]) != date[i]) {
            mexErrMsgTxt("Year through minute must be integers; seconds may be fractional.");
        }
    }
    if (date[0] < -4799 || date[0] > 9999 ||
        date[1] < 1 || date[1] > 12 ||
        date[2] < 1 || date[2] > 31 ||
        date[3] < 0 || date[3] > 23 ||
        date[4] < 0 || date[4] > 59 ||
        date[5] < 0 || date[5] >= 61) {
        mexErrMsgTxt("UTC calendar fields are outside the supported ranges.");
    }
    if (!mxIsDouble(prhs[1]) || mxIsComplex(prhs[1]) ||
        mxIsSparse(prhs[1]) || mxGetNumberOfElements(prhs[1]) != 1) {
        mexErrMsgTxt("dut1 must be one real double scalar in seconds.");
    }
    dut1 = mxGetScalar(prhs[1]);
    if (!isfinite(dut1)) {
        mexErrMsgTxt("dut1 must be finite.");
    }

    status = iauDtf2d("UTC", (int)date[0], (int)date[1], (int)date[2],
                       (int)date[3], (int)date[4], date[5],
                       &output[0], &output[1]);
    if (status < 0 || status >= 2) {
        mexErrMsgIdAndTxt("sofa_time:calendar", "SOFA rejected the UTC date/time (status %d).", status);
    }
    dubious = (status > 0);

    status = iauUtctai(output[0], output[1], &output[2], &output[3]);
    if (status < 0) {
        mexErrMsgTxt("SOFA could not convert UTC to TAI.");
    }
    dubious = dubious || (status > 0);

    status = iauTaitt(output[2], output[3], &output[4], &output[5]);
    if (status != 0) {
        mexErrMsgTxt("SOFA could not convert TAI to TT.");
    }

    status = iauUtcut1(output[0], output[1], dut1, &output[6], &output[7]);
    if (status < 0) {
        mexErrMsgTxt("SOFA could not convert UTC to UT1.");
    }
    dubious = dubious || (status > 0);

    if (dubious) {
        mexWarnMsgIdAndTxt("sofa_time:dubiousYear", "SOFA reports a dubious UTC year; check its leap-second table for this date.");
    }

    plhs[0] = mxCreateStructMatrix(1, 1, 8, names);
    for (i = 0; i < 8; ++i) {
        mxSetField(plhs[0], 0, names[i], mxCreateDoubleScalar(output[i]));
    }
}
