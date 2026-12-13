#ifndef SENSORS_H
#define SENSORS_H
#include "plant.h"
typedef struct {uint64_t state;} Rng;
typedef struct {Vec3 fir[8];int index;Rng rng[6];VectorMeasurement gyro;StarMeasurement star;Vec3 average,gyro_z,gyro_sigma,star_z,star_sigma;bool physical_valid,gyro_new,star_new;} Sensors;
void sensors_init(Sensors *s,Vec3 initial_omega,uint64_t seed);
double rng_normal(Rng *r);
void sensors_step(Sensors *s,const Model *m,const Plant *p,EnvironmentValue env,Input u,int64_t tick);
/* Explicit reference_ideal adapters; never embedded in adcs_core. */
AdcsInput sensors_input(const Sensors *s,const Plant *p,EnvironmentValue env,Input u,int64_t tick);
#endif
