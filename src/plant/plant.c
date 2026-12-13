#include "plant.h"
#include <math.h>
WheelCommand reaction_wheels(const Model *m,const Plant *s,Vec3 req){WheelCommand w={0};for(int i=0;i<3;i++){double lim=clamp(req.v[i],-m->torque_limit,m->torque_limit),guard=s->h.v[i]+m->motor_tau*s->u.v[i];w.torque_limited[i]=fabs(req.v[i])>m->torque_limit;w.momentum_blocked[i]=(guard>=m->h_limit&&lim>0)||(guard<=-m->h_limit&&lim<0);w.cmd.v[i]=w.momentum_blocked[i]?0:lim;}return w;}
PlantObservation plant_observe(const Model *m,const Plant *s,EnvironmentValue env,Vec3 request,Vec3 dipole){PlantObservation o;o.B_body=unrotate(s->q,env.B);Vec3 r=unrotate(s->q,env.rhat);o.Mgg=vscale(cross(r,mvec(m->J,r)),3*m->mu/(env.radius*env.radius*env.radius));o.Mmag=cross(dipole,o.B_body);o.wheel=reaction_wheels(m,s,request);return o;}
typedef struct {Quat q;Vec3 omega,h,u;} Derivative;
static Derivative derivative(const Plant *s,const Model *m,const Environment *e,double t,Vec3 request,Vec3 dipole,Vec3 disturbance,bool external){
    Derivative d;PlantObservation o=plant_observe(m,s,environment_at(e,t),request,dipole);
    Vec3 moment=external?vadd(vadd(o.Mgg,o.Mmag),disturbance):V3(0,0,0);
    d.omega=mvec(m->Jinv,vsub(vsub(moment,s->u),cross(s->omega,vadd(mvec(m->J,s->omega),s->h))));
    d.h=s->u;d.u=vscale(vsub(o.wheel.cmd,s->u),1/m->motor_tau);
    Quat q=qmul(s->q,(Quat){0,s->omega.v[0],s->omega.v[1],s->omega.v[2]});d.q=(Quat){q.w/2,q.x/2,q.y/2,q.z/2};return d;
}
static Plant add(Plant a,Derivative b,double h){a.q.w+=h*b.q.w;a.q.x+=h*b.q.x;a.q.y+=h*b.q.y;a.q.z+=h*b.q.z;a.omega=vadd(a.omega,vscale(b.omega,h));a.h=vadd(a.h,vscale(b.h,h));a.u=vadd(a.u,vscale(b.u,h));return a;}
void plant_advance(Plant *s,const Model *m,const Environment *env,double t,Vec3 request,Vec3 dipole,Vec3 disturbance,int substeps,bool use_euler,bool external){
    double dt=.001/substeps;for(int k=0;k<substeps;k++){double ts=t+k*dt;Plant a=*s;Derivative d1=derivative(&a,m,env,ts,request,dipole,disturbance,external);
        if(use_euler)*s=add(a,d1,dt);else {Plant b=add(a,d1,dt/2);Derivative d2=derivative(&b,m,env,ts+dt/2,request,dipole,disturbance,external);b=add(a,d2,dt/2);Derivative d3=derivative(&b,m,env,ts+dt/2,request,dipole,disturbance,external);b=add(a,d3,dt);Derivative d4=derivative(&b,m,env,ts+dt,request,dipole,disturbance,external);*s=add(add(add(add(a,d1,dt/6),d2,dt/3),d3,dt/3),d4,dt/6);}
    }
    s->norm_before=qnorm(s->q);s->q=qnormalize(s->q);
}
Vec3 plant_inertial_momentum(const Plant *s,const Model *m){return rotate(s->q,vadd(mvec(m->J,s->omega),s->h));}
