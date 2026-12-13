#include "sensors.h"
#include <string.h>
#include <math.h>
static uint64_t splitmix(Rng *r){uint64_t z=(r->state+=UINT64_C(0x9e3779b97f4a7c15));z=(z^(z>>30))*UINT64_C(0xbf58476d1ce4e5b9);z=(z^(z>>27))*UINT64_C(0x94d049bb133111eb);return z^(z>>31);}
static double uniform(Rng *r){return ((double)(splitmix(r)>>11)+.5)*0x1p-53;}
double rng_normal(Rng *r){double a=uniform(r),b=uniform(r);return sqrt(-2*log(a))*cos(2*PI*b);}
void sensors_init(Sensors *s,Vec3 w,uint64_t seed){memset(s,0,sizeof(*s));for(int i=0;i<8;i++)s->fir[i]=w;Rng master={seed};for(int i=0;i<6;i++)s->rng[i].state=splitmix(&master);s->gyro.value=w;s->star.value=Q_ID;}
void sensors_step(Sensors *s,const Model *m,const Plant *p,EnvironmentValue env,Input u,int64_t tick){
    s->fir[s->index]=p->omega;s->index=(s->index+1)%8;s->average=V3(0,0,0);for(int i=0;i<8;i++)s->average=vadd(s->average,vscale(s->fir[i],.125));
    s->gyro_new=tick%8==0;s->star_new=tick%500==0;
    if(s->gyro_new){for(int i=0;i<3;i++){s->gyro_z.v[i]=rng_normal(&s->rng[i]);s->gyro_sigma.v[i]=m->gyro_sigma*u.gyro_scale;double v=s->average.v[i]+u.bias.v[i]+s->gyro_sigma.v[i]*s->gyro_z.v[i];s->gyro.value.v[i]=m->quant*round(v/m->quant);}s->gyro.time_s=tick*.001;s->gyro.sequence=(uint64_t)(tick/8);s->gyro.valid=true;}
    s->gyro.is_new=s->gyro_new;
    if(s->star_new){Vec3 noise;for(int i=0;i<3;i++){s->star_z.v[i]=rng_normal(&s->rng[3+i]);s->star_sigma.v[i]=m->star_sigma.v[i]*u.star_scale;noise.v[i]=s->star_sigma.v[i]*s->star_z.v[i];}s->star.value=qnormalize(qmul(p->q,qsmall(noise)));Vec3 bore=rotate(p->q,V3(0,0,1));s->physical_valid=dot(p->omega,p->omega)<=m->star_rate2&&dot(bore,env.sun)/norm(env.sun)<=m->star_cos;s->star.sequence=(uint64_t)(tick/500);s->star.time_s=tick*.001;}
    s->star.valid=s->physical_valid&&!u.dropout;s->star.is_new=s->star_new;
}
AdcsInput sensors_input(const Sensors *s,const Plant *p,EnvironmentValue env,Input u,int64_t tick){
    AdcsInput i={0};i.time_s=tick*.001;i.gyro=s->gyro;i.star=s->star;i.offset_deg=u.ref;i.unload_enabled=u.unload;
    i.B_body=(VectorMeasurement){unrotate(p->q,env.B),i.time_s,(uint64_t)tick,true,true};
    i.h=(VectorMeasurement){p->h,i.time_s,(uint64_t)tick,true,true};return i;
}
