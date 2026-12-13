#include "scheduler.h"
#include <string.h>
#include <math.h>
void simulation_init(Simulation *s,const Model *m,Initial init,uint64_t seed){memset(s,0,sizeof(*s));s->plant=(Plant){init.q,init.omega,init.h,init.u,1};sensors_init(&s->sensors,init.omega,seed);adcs_init(&s->adcs,&m->core,init.qhat);}
Telemetry simulation_tick(Simulation *s,const Model *m,const Environment *env,Input u,int64_t local,AdcsOutput *o){EnvironmentValue e=environment_at(env,s->tick*.001);sensors_step(&s->sensors,m,&s->plant,e,u,s->tick);AdcsInput in=sensors_input(&s->sensors,&s->plant,e,u,s->tick);adcs_step(&s->adcs,&m->core,&in,o);if(o->invalid_input)fail("invalid gyro at absolute tick %lld",(long long)s->tick);PlantObservation obs=plant_observe(m,&s->plant,e,o->u_req,o->m_cmd);return telemetry_make(&s->plant,&s->sensors,o,&in,obs,e,u,local,s->tick);}
void simulation_advance(Simulation *s,const Model *m,const Environment *env,Input u,const AdcsOutput *o,int substeps,bool use_euler,double tolerance){
    adcs_predict(&s->adcs,&m->core,s->sensors.gyro.value);
    plant_advance(&s->plant,m,env,s->tick*.001,o->u_req,o->m_cmd,u.disturbance,substeps,use_euler,true);s->tick++;
    double qn=qnorm(s->plant.q),en=qnorm(s->adcs.filter.q);if(!isfinite(qn)||fabs(qn-1)>1e-8||!isfinite(en)||fabs(en-1)>1e-8||!isfinite(s->plant.norm_before)||fabs(s->plant.norm_before-1)>.001)fail("quaternion numerical failure at tick %lld",(long long)s->tick);
    for(int i=0;i<3;i++){if(!isfinite(s->plant.omega.v[i])||!isfinite(s->plant.h.v[i])||!isfinite(s->plant.u.v[i]))fail("nonfinite physical state at tick %lld",(long long)s->tick);if(fabs(s->plant.h.v[i])>m->h_limit+tolerance)fail("wheel capacity exceeded at tick %lld axis %d: %.17g (try smaller plant substep)",(long long)s->tick,i,s->plant.h.v[i]);if(fabs(s->plant.u.v[i])>m->torque_limit+1e-10)fail("actual wheel torque exceeds bound");}
}
