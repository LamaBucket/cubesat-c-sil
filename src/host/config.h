#ifndef CONFIG_H
#define CONFIG_H
#include "csv.h"
#include "adcs.h"
typedef struct {CoreConfig core;Mat3 J,Jinv;double mu,torque_limit,h_limit,motor_tau,gyro_sigma,quant,star_rate2,star_cos;Vec3 star_sigma;} Model;
typedef struct {double radius,n,inclination,field;Vec3 sun;double export_period;} Demo;
typedef struct {char solver[16];double band,remaining,h_tolerance;} Policy;
typedef struct {double time_s;int64_t tick;Vec3 ref,disturbance,bias;double gyro_scale,star_scale;bool dropout,unload;} Input;
typedef struct {Input *data;int count;} Inputs;
typedef struct {char id[128],analysis[64],title[512],model_path[1024],env[64],initial[128],input_path[1024],comparison[128];int64_t warmup,duration,log_ticks;int substeps;uint64_t seed;} Case;
typedef struct {Quat q,qhat;Vec3 omega,h,u;} Initial;
void load_model(const char *path,Model *m);
void load_demo(const char *path,Demo *d);
void load_policy(const char *path,Policy *p);
Case load_case(const Csv *c,int row);
Initial load_initial(const Csv *c,const char *profile,const Model *m);
Inputs load_inputs(const char *path,int64_t duration);
Input nominal_input(void);
int substep_count(double s);
#endif
