#include "adcs.h"
static Mat3 symmetric(Mat3 a){return mscale(madd(a,transpose(a)),0.5);}
void mekf_init(Mekf *s,const CoreConfig *p,Quat q){s->q=qnormalize(q);s->P=mscale(identity(),p->p0);}
bool mekf_correct(Mekf *s,const CoreConfig *p,Quat star){
    Mat3 R={0},inv;for(int i=0;i<3;i++)R.a[i][i]=p->R.v[i];
    if(!inverse_spd(madd(s->P,R),&inv))return false;
    Quat e=qmul(qconj(s->q),qnormalize(star));
    Vec3 residual=vscale(V3(e.x,e.y,e.z),e.w<0?-2:2);
    Mat3 K=mmul(s->P,inv);Vec3 delta=mvec(K,residual);
    s->q=qnormalize(qmul(s->q,qsmall(delta)));
    Mat3 A=madd(identity(),mscale(K,-1));
    Mat3 joseph=madd(mmul(mmul(A,s->P),transpose(A)),mmul(mmul(K,R),transpose(K)));
    Mat3 G=madd(identity(),mscale(skew(delta),-0.5));
    s->P=symmetric(mmul(mmul(G,joseph),transpose(G)));return true;
}
void mekf_predict(Mekf *s,const CoreConfig *p,Vec3 gyro){
    s->q=qnormalize(qmul(s->q,qsmall(vscale(gyro,p->dt))));
    Mat3 f=mscale(skew(gyro),-p->dt);
    Mat3 phi=madd(madd(identity(),f),mscale(mmul(f,f),0.5));
    s->P=symmetric(madd(mmul(mmul(phi,s->P),transpose(phi)),mscale(identity(),p->qd)));
}
