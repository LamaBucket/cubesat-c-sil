#include "adcs.h"
#include <math.h>
Quat guidance(double t,double n,Vec3 offset,Quat *nadir){*nadir=(Quat){cos(n*t/2),0,0,-sin(n*t/2)};return qmul(*nadir,qeuler(offset));}
Vec3 controller(const CoreConfig *p,Quat q,Vec3 gyro,Quat ref,Vec3 *omega_ref){
    Quat e=qmul(qconj(qnormalize(ref)),qnormalize(q));
    Vec3 a=vscale(V3(e.x,e.y,e.z),e.w<0?-2:2);
    *omega_ref=unrotate(q,V3(0,0,-p->n));Vec3 u;
    for(int i=0;i<3;i++)u.v[i]=p->kp.v[i]*a.v[i]+p->kd.v[i]*(gyro.v[i]-omega_ref->v[i]);return u;
}
Vec3 magnetic_unloader(const CoreConfig *p,Vec3 B,Vec3 h,bool enable){
    double b2=dot(B,B);Vec3 m={{0}};
    if(enable&&b2>p->min_b2){m=vscale(cross(h,B),p->unload_gain/b2);for(int i=0;i<3;i++)m.v[i]=clamp(m.v[i],-p->dipole_limit,p->dipole_limit);}return m;
}
