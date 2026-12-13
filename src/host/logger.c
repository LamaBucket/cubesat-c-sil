#include "logger.h"
#include <math.h>
static void put3(double *d,Vec3 v){for(int i=0;i<3;i++)d[i]=v.v[i];}
static void putq(double *d,Quat q){d[0]=q.w;d[1]=q.x;d[2]=q.y;d[3]=q.z;}
static void numeric_row(FILE *f,const double *v,int n){for(int i=0;i<n;i++){if(!isfinite(v[i]))fail("nonfinite CSV field %d",i+1);fprintf(f,i?",%.17g":"%.17g",v[i]);}fputc('\n',f);if(ferror(f))fail("CSV write failed");}
Telemetry telemetry_make(const Plant *p,const Sensors *s,const AdcsOutput *o,const AdcsInput *in,PlantObservation phys,EnvironmentValue env,Input u,int64_t local,int64_t tick){
    Telemetry t={{0}};double *v=t.v;v[0]=local*.001;v[1]=tick*.001;v[2]=(double)tick;
    put3(v+3,u.ref);put3(v+6,euler(qmul(qconj(o->q_nadir),p->q)));put3(v+9,euler(qmul(qconj(o->q_nadir),o->q_hat)));
    putq(v+12,p->q);putq(v+16,o->q_hat);putq(v+20,o->q_ref);putq(v+24,o->q_nadir);
    put3(v+28,p->omega);put3(v+31,s->gyro.value);
    /* omega_ref_est rotated to O0 yields the common guidance angular velocity;
       observer transforms it into the true body frame. */
    put3(v+34,unrotate(p->q,rotate(o->q_hat,o->omega_ref_body)));put3(v+37,o->omega_ref_body);
    put3(v+40,o->u_req);put3(v+43,phys.wheel.cmd);put3(v+46,p->u);put3(v+49,p->h);put3(v+52,in->h.value);
    put3(v+55,u.disturbance);put3(v+58,phys.Mgg);put3(v+61,phys.Mmag);put3(v+64,o->m_cmd);put3(v+67,phys.B_body);put3(v+70,in->B_body.value);
    v[73]=norm(p->h);v[74]=qangle(o->q_ref,p->q);v[75]=qangle(o->q_hat,p->q);
    Vec3 cam=rotate(p->q,V3(0,-1,0));v[76]=vangle(cam,rotate(o->q_ref,V3(0,-1,0)));v[77]=vangle(cam,vscale(env.rhat,-1));
    v[78]=u.gyro_scale;v[79]=u.star_scale;v[80]=p->norm_before;v[81]=s->gyro_new;v[82]=s->star_new;v[83]=s->physical_valid;v[84]=s->star.valid;v[85]=u.dropout;v[86]=o->star_used;v[87]=u.unload;v[88]=(double)s->gyro.sequence;v[89]=(double)s->star.sequence;
    for(int i=0;i<3;i++){v[90+i]=phys.wheel.torque_limited[i];v[93+i]=phys.wheel.momentum_blocked[i];v[96+i]=o->P.a[i][i];}return t;
}
void logger_open(Logger *l,const char *out){l->telemetry=open_write(out,"telemetry.csv");l->gyro=open_write(out,"gyro_samples.csv");l->star=open_write(out,"star_frames.csv");fprintf(l->telemetry,TELEMETRY_HEADER "\n");fprintf(l->gyro,GYRO_HEADER "\n");fprintf(l->star,STAR_HEADER "\n");}
void logger_telemetry(Logger *l,const Telemetry *t){numeric_row(l->telemetry,t->v,TELEMETRY_COUNT);}
void logger_write(Logger *l,const Telemetry *t,const Plant *p,const Sensors *s,const AdcsOutput *o,Input u){
    double v[STAR_COUNT]={t->v[0],t->v[1],0};
    if(s->gyro_new){v[2]=(double)s->gyro.sequence;put3(v+3,p->omega);put3(v+6,s->average);put3(v+9,u.bias);put3(v+12,s->gyro_sigma);put3(v+15,s->gyro_z);put3(v+18,s->gyro.value);numeric_row(l->gyro,v,GYRO_COUNT);}
    if(s->star_new){v[2]=(double)s->star.sequence;putq(v+3,p->q);putq(v+7,s->star.value);putq(v+11,o->q_hat);put3(v+15,s->star_sigma);put3(v+18,s->star_z);v[21]=s->physical_valid;v[22]=u.dropout;v[23]=s->star.valid;v[24]=o->star_used;v[25]=qangle(p->q,s->star.value);v[26]=t->v[75];numeric_row(l->star,v,STAR_COUNT);}
}
void logger_close(Logger *l){if(fclose(l->telemetry)|fclose(l->gyro)|fclose(l->star))fail("CSV close failed (disk full?)");}
