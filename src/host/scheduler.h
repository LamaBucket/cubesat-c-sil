#ifndef SCHEDULER_H
#define SCHEDULER_H
#include "metrics.h"
typedef struct {Plant plant;Sensors sensors;Adcs adcs;int64_t tick;} Simulation;
void simulation_init(Simulation *s,const Model *m,Initial initial,uint64_t seed);
Telemetry simulation_tick(Simulation *s,const Model *m,const Environment *env,Input u,int64_t local,AdcsOutput *o);
void simulation_advance(Simulation *s,const Model *m,const Environment *env,Input u,const AdcsOutput *o,int substeps,bool use_euler,double h_tolerance);
#endif
