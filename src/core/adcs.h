#ifndef ADCS_H
#define ADCS_H
#include "math3d.h"
#include <stdint.h>
/* SI, scalar-first Hamilton, body -> O0. No plant state or HAL dependency. */
typedef struct {Vec3 kp,kd,R;double n,dt,p0,qd,unload_gain,dipole_limit,min_b2;} CoreConfig;
typedef struct {Quat q;Mat3 P;} Mekf;
typedef struct {Mekf filter;uint64_t last_star_sequence;bool have_star;} Adcs;
typedef struct {Vec3 value;double time_s;uint64_t sequence;bool valid,is_new;} VectorMeasurement;
typedef struct {Quat value;double time_s;uint64_t sequence;bool valid,is_new;} StarMeasurement;
typedef struct {double time_s;VectorMeasurement gyro,B_body,h;StarMeasurement star;Vec3 offset_deg;bool unload_enabled;} AdcsInput;
typedef struct {Quat q_hat,q_ref,q_nadir;Mat3 P;Vec3 omega_ref_body,u_req,m_cmd;bool star_used,invalid_input;} AdcsOutput;
void mekf_init(Mekf *s,const CoreConfig *p,Quat q);
bool mekf_correct(Mekf *s,const CoreConfig *p,Quat star);
void mekf_predict(Mekf *s,const CoreConfig *p,Vec3 gyro);
Quat guidance(double time_s,double n,Vec3 offset,Quat *nadir);
Vec3 controller(const CoreConfig *p,Quat q,Vec3 gyro,Quat ref,Vec3 *omega_ref);
Vec3 magnetic_unloader(const CoreConfig *p,Vec3 B,Vec3 h,bool enable);
void adcs_init(Adcs *s,const CoreConfig *p,Quat q);
/* Correct current time; output current estimate and commands. Call predict once
   afterwards, unless at terminal tick, to prepare next time's prior. */
void adcs_step(Adcs *s,const CoreConfig *p,const AdcsInput *in,AdcsOutput *out);
void adcs_predict(Adcs *s,const CoreConfig *p,Vec3 gyro);
#endif
