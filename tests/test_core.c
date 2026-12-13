#include "scheduler.h"
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#define CHECK(x) do {if(!(x)){fprintf(stderr,"FAIL %s:%d: %s\n",__FILE__,__LINE__,#x);exit(1);}}while(0)
static Model model(const char *root){char path[4096];Model m;path_join(path,sizeof(path),root,"configs/reference_simintech.csv");load_model(path,&m);return m;}
static Environment environment(const char *root){char path[4096];Demo d;path_join(path,sizeof(path),root,"configs/analytic_demo.csv");load_demo(path,&d);Environment e;environment_init(&e,"analytic_demo",&d,NULL,10000);return e;}
static void math_and_control(Model m,Environment e){
    Quat q=qeuler(V3(13,-22,73));Vec3 v=V3(2,-3,4);CHECK(qangle(q,qmul(q,Q_ID))<1e-10);Quat neg={-q.w,-q.x,-q.y,-q.z};CHECK(qangle(q,neg)<1e-10);CHECK(norm(vsub(unrotate(q,rotate(q,v)),v))<1e-12);CHECK(qangle(qmul(qconj(q),q),Q_ID)<1e-10);
    for(int k=0;k<8;k++){Quat nadir,ref=guidance(k*211,m.core.n,V3(31,-13,23),&nadir);Vec3 wr,u=controller(&m.core,ref,unrotate(ref,V3(0,0,-m.core.n)),ref,&wr);CHECK(norm(u)<1e-16);CHECK(vangle(rotate(nadir,V3(0,-1,0)),vscale(environment_at(&e,k*211).rhat,-1))<1e-10);}
    Quat nadir,ref=guidance(323,m.core.n,V3(0,0,0),&nadir);Vec3 wr,omega=V3(.01,-.02,.03);Vec3 u=controller(&m.core,q,omega,ref,&wr);Quat er=qmul(qconj(ref),q);double sign=er.w<0?-1:1;Vec3 a=V3(er.x*sign,er.y*sign,er.z*sign);double ew=er.w*sign;
    Vec3 expected_wr=V3(-2*m.core.n*(a.v[0]*a.v[2]-ew*a.v[1]),-2*m.core.n*(a.v[1]*a.v[2]+ew*a.v[0]),-m.core.n*(1-2*(a.v[0]*a.v[0]+a.v[1]*a.v[1])));CHECK(norm(vsub(wr,expected_wr))<1e-17);for(int i=0;i<3;i++)CHECK(fabs(u.v[i]-(m.core.kp.v[i]*2*a.v[i]+m.core.kd.v[i]*(omega.v[i]-expected_wr.v[i])))<1e-15);
    puts("PASS quaternion conventions, camera nadir, arbitrary offset zero PD, original PD equivalence");
}
static double momentum_trial(Model m,Environment e,int substeps,bool use_euler){Plant p={Q_ID,V3(.2,.1,-.15),V3(.002,.003,.001),V3(0,0,0),1};Vec3 H=plant_inertial_momentum(&p,&m);for(int k=0;k<2000;k++)plant_advance(&p,&m,&e,k*.001,V3(.0003,-.0002,.0001),V3(0,0,0),V3(0,0,0),substeps,use_euler,false);return norm(vsub(H,plant_inertial_momentum(&p,&m)));}
static void physics(Model m,Environment e){
    Plant p={Q_ID,V3(0,0,0),V3(0,0,0),V3(0,0,0),1};plant_advance(&p,&m,&e,0,V3(.001,0,0),V3(0,0,0),V3(0,0,0),1,false,false);CHECK(p.h.v[0]>0);CHECK(p.omega.v[0]<0);CHECK(fabs(m.J.a[0][0]*p.omega.v[0]+p.h.v[0])<1e-15);
    double r1=momentum_trial(m,e,1,false),r2=momentum_trial(m,e,2,false),e1=momentum_trial(m,e,1,true),e2=momentum_trial(m,e,2,true);CHECK(r1<1e-12&&r2<1e-12);CHECK(e2<.6*e1);printf("PASS inertial momentum RK4 errors %.3g / %.3g; Euler convergence %.3g -> %.3g\n",r1,r2,e1,e2);
    p.h=V3(.05,-.05,0);p.u=V3(0,0,0);WheelCommand w=reaction_wheels(&m,&p,V3(.02,-.02,.02));CHECK(w.momentum_blocked[0]&&w.momentum_blocked[1]&&w.torque_limited[2]);CHECK(w.cmd.v[0]==0&&w.cmd.v[1]==0&&w.cmd.v[2]==.008);w=reaction_wheels(&m,&p,V3(-.001,.001,0));CHECK(w.cmd.v[0]<0&&w.cmd.v[1]>0);
    p.h=V3(.0499,0,0);p.u=V3(.007,0,0);for(int k=0;k<100;k++)plant_advance(&p,&m,&e,k*.001,V3(.008,0,0),V3(0,0,0),V3(0,0,0),4,false,false);CHECK(p.h.v[0]<=.050005);puts("PASS wheel torque limits, predictive capacity guard and recovery");
    Vec3 B=V3(2e-5,1e-5,3e-5),h=V3(.03,0,0),dip=magnetic_unloader(&m.core,B,h,true),torque=cross(dip,B);CHECK(fabs(dot(torque,B))<1e-25);CHECK(dot(torque,h)<0);CHECK(norm(magnetic_unloader(&m.core,B,h,false))==0);CHECK(norm(magnetic_unloader(&m.core,V3(0,0,0),h,true))==0);
    /* Perfect known state in this sign test only, isolate closed-loop unloading. */
    p=(Plant){Q_ID,V3(0,0,-m.core.n),V3(.049,0,0),V3(0,0,0),1};for(int k=0;k<100000;k++){EnvironmentValue ev=environment_at(&e,k*.001);Quat nadir,ref=guidance(k*.001,m.core.n,V3(0,0,0),&nadir);Vec3 wr,u=controller(&m.core,p.q,p.omega,ref,&wr);dip=magnetic_unloader(&m.core,unrotate(p.q,ev.B),p.h,true);plant_advance(&p,&m,&e,k*.001,u,dip,V3(0,0,0),1,false,true);}CHECK(norm(p.h)<.049);puts("PASS magnetic orthogonality, zero field/disabled guard, closed-loop momentum reduction");
}
static void filter_and_sensors(Model m,Environment e){
    Adcs a;adcs_init(&a,&m.core,Q_ID);AdcsInput in={0};in.gyro=(VectorMeasurement){V3(0,0,.01),0,0,true,true};in.star=(StarMeasurement){qeuler(V3(.01,.02,.03)),0,0,true,true};AdcsOutput o;adcs_step(&a,&m.core,&in,&o);CHECK(o.star_used);Mat3 P=o.P;Quat q=o.q_hat;adcs_step(&a,&m.core,&in,&o);CHECK(!o.star_used&&qangle(q,o.q_hat)<1e-10);CHECK(!memcmp(&P,&o.P,sizeof(P)));in.star.sequence=1;in.star.valid=false;adcs_step(&a,&m.core,&in,&o);CHECK(!o.star_used);for(int k=0;k<1000;k++)adcs_predict(&a,&m.core,in.gyro.value);CHECK(qangle(q,a.filter.q)>.5);Mat3 l;CHECK(cholesky(a.filter.P,&l));CHECK(fabs(qnorm(a.filter.q)-1)<1e-14);
    Sensors s1,s2;sensors_init(&s1,V3(.1,0,0),42);sensors_init(&s2,V3(.1,0,0),42);Plant p={Q_ID,V3(.1,0,0),V3(0,0,0),V3(0,0,0),1};Input u=nominal_input(),v=u;v.gyro_scale=v.star_scale=3;v.dropout=true;int gyro_count=0,star_count=0;
    for(int64_t k=0;k<=1000;k++){sensors_step(&s1,&m,&p,environment_at(&e,k*.001),u,k);sensors_step(&s2,&m,&p,environment_at(&e,k*.001),v,k);CHECK(!memcmp(s1.rng,s2.rng,sizeof(s1.rng)));CHECK(!memcmp(&s1.gyro_z,&s2.gyro_z,sizeof(Vec3)));CHECK(!memcmp(&s1.star_z,&s2.star_z,sizeof(Vec3)));gyro_count+=s1.gyro_new;star_count+=s1.star_new;}CHECK(gyro_count==126&&star_count==3);CHECK(fabs(s1.average.v[0]-.1)<1e-15);CHECK(!s1.physical_valid);CHECK(!s2.star.valid);puts("PASS new-frame-once, invalid frame, MEKF propagation/SPD, sensor counts, paired RNG, FIR initial history");
}
int main(int argc,char **argv){CHECK(argc==2);Model m=model(argv[1]);Environment e=environment(argv[1]);math_and_control(m,e);physics(m,e);filter_and_sensors(m,e);printf("state sizes: Adcs=%zu, Mekf=%zu, CoreConfig=%zu, Input=%zu, Output=%zu bytes\n",sizeof(Adcs),sizeof(Mekf),sizeof(CoreConfig),sizeof(AdcsInput),sizeof(AdcsOutput));environment_free(&e);return 0;}
