#ifndef MATH3D_H
#define MATH3D_H
#include <stdbool.h>
typedef struct { double v[3]; } Vec3;
typedef struct { double w,x,y,z; } Quat;
typedef struct { double a[3][3]; } Mat3;
#define V3(x,y,z) ((Vec3){{(x),(y),(z)}})
#define Q_ID ((Quat){1,0,0,0})
#define PI 3.14159265358979323846
#define DEG (180.0/PI)
double clamp(double x,double lo,double hi);
Vec3 vadd(Vec3 a,Vec3 b);
Vec3 vsub(Vec3 a,Vec3 b);
Vec3 vscale(Vec3 a,double s);
Vec3 cross(Vec3 a,Vec3 b);
double dot(Vec3 a,Vec3 b);
double norm(Vec3 a);
Quat qmul(Quat a,Quat b);
Quat qconj(Quat a);
double qnorm(Quat a);
Quat qnormalize(Quat a);
Quat qsmall(Vec3 angle);
Quat qeuler(Vec3 degrees);
Vec3 euler(Quat q);
Vec3 rotate(Quat q,Vec3 v);
Vec3 unrotate(Quat q,Vec3 v);
double qangle(Quat a,Quat b);
double vangle(Vec3 a,Vec3 b);
Mat3 identity(void);
Mat3 transpose(Mat3 a);
Mat3 mmul(Mat3 a,Mat3 b);
Mat3 madd(Mat3 a,Mat3 b);
Mat3 mscale(Mat3 a,double s);
Mat3 skew(Vec3 v);
Vec3 mvec(Mat3 a,Vec3 v);
bool cholesky(Mat3 a,Mat3 *l);
bool inverse_spd(Mat3 a,Mat3 *inv);
#endif
