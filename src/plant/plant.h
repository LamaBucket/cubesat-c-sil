#ifndef PLANT_H
#define PLANT_H
#include "environment.h"
typedef struct {Quat q;Vec3 omega,h,u;double norm_before;} Plant;
typedef struct {Vec3 cmd;bool torque_limited[3],momentum_blocked[3];} WheelCommand;
typedef struct {Vec3 B_body,Mgg,Mmag;WheelCommand wheel;} PlantObservation;
WheelCommand reaction_wheels(const Model *m,const Plant *s,Vec3 request);
PlantObservation plant_observe(const Model *m,const Plant *s,EnvironmentValue env,Vec3 request,Vec3 dipole);
void plant_advance(Plant *s,const Model *m,const Environment *env,double t,Vec3 request,Vec3 dipole,Vec3 disturbance,int substeps,bool use_euler,bool external);
Vec3 plant_inertial_momentum(const Plant *s,const Model *m);
#endif
