#include "config.h"
#include <string.h>
#include <stdlib.h>
#include <math.h>
#include <ctype.h>
#include "model_keys.inc"
#include "demo_keys.inc"
#include "policy_keys.inc"
#define COUNT(a) ((int)(sizeof(a)/sizeof((a)[0])))
static Csv parameters(const char *path,const char **names,const char **units,int count){
    Csv c=csv_read(path,"parameter,value,unit,provenance");
    if(c.rows!=count)csv_error(&c,0,"parameter","missing or extra parameters");
    for(int r=0;r<c.rows;r++){const char *key=csv_get(&c,r,"parameter");int k=0;while(k<count&&strcmp(key,names[k]))k++;if(k==count)csv_error(&c,r,"parameter","unknown parameter");
        if(strcmp(csv_get(&c,r,"unit"),units[k]))csv_error(&c,r,"unit","unexpected units");
        for(int j=0;j<r;j++)if(!strcmp(csv_get(&c,j,"parameter"),key))csv_error(&c,r,"parameter","duplicate parameter");
    }return c;
}
static int par_row(const Csv *c,const char *key){for(int r=0;r<c->rows;r++)if(!strcmp(csv_get(c,r,"parameter"),key))return r;csv_error(c,0,key,"missing parameter");return -1;}
static double num(const Csv *c,const char *key){return csv_number(c,par_row(c,key),"value");}
static void exact(const Csv *c,const char *key,const char *v){if(strcmp(csv_get(c,par_row(c,key),"value"),v))csv_error(c,par_row(c,key),key,"unsupported policy value for this model version");}
static void fixed(const Csv *c,const char *key,double v){if(fabs(num(c,key)-v)>1e-14*fmax(1,fabs(v)))csv_error(c,par_row(c,key),key,"fixed rate/structure for this model version");}
static double positive(const Csv *c,const char *key){double v=num(c,key);if(!(v>0))csv_error(c,par_row(c,key),key,"must be positive");return v;}
static int64_t csv_ticks(const Csv *c,int r,const char *key){double s=csv_number(c,r,key);if(s<0||s>1e10||fabs(s*1000-round(s*1000))>1e-6)csv_error(c,r,key,"time must be nonnegative and on 1 ms grid");return tick_value(s,key);}
void load_model(const char *path,Model *m){
    memset(m,0,sizeof(*m));Csv c=parameters(path,model_names,model_units,COUNT(model_names));char key[80];
    for(int i=0;i<3;i++)for(int j=0;j<3;j++){snprintf(key,sizeof(key),"J_%d%d",i+1,j+1);m->J.a[i][j]=num(&c,key);}
    for(int i=0;i<3;i++)for(int j=0;j<3;j++)if(fabs(m->J.a[i][j]-m->J.a[j][i])>1e-14)csv_error(&c,0,"J","must be symmetric");
    if(!inverse_spd(m->J,&m->Jinv))csv_error(&c,0,"J","must be positive definite");
    const char *axis[]={"x","y","z"};for(int i=0;i<3;i++){
        snprintf(key,sizeof(key),"Kp_%s",axis[i]);m->core.kp.v[i]=positive(&c,key);
        snprintf(key,sizeof(key),"Kd_%s",axis[i]);m->core.kd.v[i]=positive(&c,key);
        snprintf(key,sizeof(key),"mekf_R_%s",axis[i]);m->core.R.v[i]=positive(&c,key);
        snprintf(key,sizeof(key),"star_sigma_%s",axis[i]);m->star_sigma.v[i]=positive(&c,key);
    }
    m->core.n=positive(&c,"orbit_rate");m->mu=positive(&c,"gravity_mu");
    m->torque_limit=positive(&c,"wheel_torque_limit");m->h_limit=positive(&c,"wheel_momentum_limit");m->motor_tau=positive(&c,"wheel_motor_time_constant");
    m->core.unload_gain=positive(&c,"magnetic_unload_gain");m->core.dipole_limit=positive(&c,"magnetic_dipole_limit");m->core.min_b2=positive(&c,"magnetic_min_field_squared");
    m->gyro_sigma=positive(&c,"gyro_noise_sigma");m->quant=positive(&c,"gyro_quantization_step");
    m->star_rate2=positive(&c,"star_max_rate_squared");m->star_cos=num(&c,"star_sun_cosine_max");if(fabs(m->star_cos)>1)csv_error(&c,0,"star_sun_cosine_max","outside [-1,1]");
    m->core.dt=positive(&c,"mekf_period");m->core.p0=positive(&c,"mekf_initial_covariance_diagonal");m->core.qd=positive(&c,"mekf_process_covariance_per_tick");
    fixed(&c,"mekf_period",.001);fixed(&c,"gyro_sample_period",.008);fixed(&c,"star_sample_period",.5);fixed(&c,"gyro_fir_taps",8);fixed(&c,"gyro_fir_coefficient",.125);fixed(&c,"gyro_fir_period",.001);csv_free(&c);
}
void load_demo(const char *path,Demo *d){Csv c=parameters(path,demo_names,demo_units,COUNT(demo_names));d->radius=positive(&c,"orbit_radius_m");d->n=positive(&c,"orbit_rate_rad_s");d->inclination=num(&c,"inclination_deg")/DEG;d->field=positive(&c,"dipole_field_scale_T");d->sun=V3(num(&c,"sun_o0_x"),num(&c,"sun_o0_y"),num(&c,"sun_o0_z"));if(fabs(norm(d->sun)-1)>1e-8)csv_error(&c,0,"sun_o0","must be unit length");exact(&c,"evaluation","analytic");d->export_period=positive(&c,"sampled_export_period_s");fixed(&c,"sampled_export_period_s",1);csv_free(&c);}
void load_policy(const char *path,Policy *p){Csv c=parameters(path,policy_names,policy_units,COUNT(policy_names));fixed(&c,"core_period_s",.001);fixed(&c,"controller_period_s",.001);fixed(&c,"unloader_period_s",.001);fixed(&c,"normalize_true_quaternion",1);exact(&c,"gyro_fir_initialization","initial_true_rate");exact(&c,"quantizer_half_tie","away_from_zero");exact(&c,"magnetic_input_profile","reference_ideal");const char *s=csv_get(&c,par_row(&c,"solver"),"value");if(strcmp(s,"rk4")&&strcmp(s,"euler"))csv_error(&c,0,"solver","expected rk4 or euler");strcpy(p->solver,s);p->band=positive(&c,"attitude_band_deg");p->remaining=positive(&c,"settling_min_remaining_s");p->h_tolerance=positive(&c,"wheel_momentum_numeric_tolerance");csv_free(&c);}
static void strfield(char *dst,size_t cap,const Csv *c,int r,const char *key){const char *s=csv_get(c,r,key);if(!*s||strlen(s)>=cap)csv_error(c,r,key,"empty or too long");strcpy(dst,s);}
int substep_count(double s){double n=.001/s;if(!isfinite(n)||n<1||n>1000||fabs(n-round(n))>1e-8)fail("plant_substep_s: must divide 0.001 s into 1..1000 substeps");return (int)llround(n);}
Case load_case(const Csv *c,int r){Case x={0};
#define STR(member,key) strfield(x.member,sizeof(x.member),c,r,key)
    STR(id,"case_id");STR(analysis,"analysis_profile");STR(title,"title");STR(model_path,"model_config");STR(env,"environment_profile");STR(initial,"initial_profile");STR(input_path,"inputs_csv");STR(comparison,"comparison_case");
#undef STR
    for(const char *p=x.id;*p;p++)if(!isalnum((unsigned char)*p)&&*p!='_'&&*p!='-')csv_error(c,r,"case_id","use letters digits underscore or hyphen");
    const char *known[]={"nominal","reference_step","detumble","gyro_noise","star_noise","star_dropout","external_torque","unloading"};bool found=false;for(int i=0;i<COUNT(known);i++)if(!strcmp(x.analysis,known[i]))found=true;if(!found)csv_error(c,r,"analysis_profile","unknown analysis profile");
    x.warmup=csv_ticks(c,r,"warmup_s");x.duration=csv_ticks(c,r,"duration_s");x.log_ticks=csv_ticks(c,r,"log_period_s");if(!x.duration||!x.log_ticks)csv_error(c,r,"duration_s/log_period_s","must be positive");x.substeps=substep_count(csv_number(c,r,"plant_substep_s"));double seed=csv_number(c,r,"seed");if(seed<0||seed>9007199254740991.0||floor(seed)!=seed)csv_error(c,r,"seed","expected integer <=2^53-1");x.seed=(uint64_t)seed;return x;
}
Initial load_initial(const Csv *c,const char *profile,const Model *m){int r=0;while(r<c->rows&&strcmp(csv_get(c,r,"profile"),profile))r++;if(r==c->rows)csv_error(c,0,"profile","initial profile not found");Initial s;double q[8];const char *qn[]={"q_true_w","q_true_x","q_true_y","q_true_z","q_hat_w","q_hat_x","q_hat_y","q_hat_z"};for(int i=0;i<8;i++)q[i]=csv_number(c,r,qn[i]);s.q=(Quat){q[0],q[1],q[2],q[3]};s.qhat=(Quat){q[4],q[5],q[6],q[7]};if(fabs(qnorm(s.q)-1)>1e-8||fabs(qnorm(s.qhat)-1)>1e-8)csv_error(c,r,"quaternion","must be unit length within 1e-8");s.q=qnormalize(s.q);s.qhat=qnormalize(s.qhat);
    const char *axis[]={"x","y","z"};char key[80];for(int i=0;i<3;i++){snprintf(key,sizeof(key),"omega_%s_rad_s",axis[i]);s.omega.v[i]=csv_number(c,r,key);snprintf(key,sizeof(key),"h_%s_Nms",axis[i]);s.h.v[i]=csv_number(c,r,key);snprintf(key,sizeof(key),"u_actual_%s_Nm",axis[i]);s.u.v[i]=csv_number(c,r,key);if(fabs(s.h.v[i])>m->h_limit||fabs(s.u.v[i])>m->torque_limit)csv_error(c,r,key,"initial wheel state exceeds limit");}return s;
}
Input nominal_input(void){Input u={0};u.gyro_scale=u.star_scale=1;u.unload=true;return u;}
Inputs load_inputs(const char *path,int64_t duration){Csv c=csv_read(path,"time_s,ref_roll_deg,ref_pitch_deg,ref_yaw_deg,disturbance_x_Nm,disturbance_y_Nm,disturbance_z_Nm,gyro_noise_scale,star_noise_scale,gyro_bias_x_rad_s,gyro_bias_y_rad_s,gyro_bias_z_rad_s,star_dropout,unload_enabled");Inputs inputs={calloc((size_t)c.rows,sizeof(Input)),c.rows};if(!inputs.data||!c.rows)csv_error(&c,0,"time_s","missing data");int64_t prev=-1;
    for(int r=0;r<c.rows;r++){Input *u=&inputs.data[r];u->time_s=csv_number(&c,r,"time_s");u->tick=csv_ticks(&c,r,"time_s");if(u->tick<=prev||u->tick>duration||(r==0&&u->tick!=0))csv_error(&c,r,"time_s","strictly increasing from zero and <= duration required");prev=u->tick;
        u->ref=V3(csv_number(&c,r,"ref_roll_deg"),csv_number(&c,r,"ref_pitch_deg"),csv_number(&c,r,"ref_yaw_deg"));
        u->disturbance=V3(csv_number(&c,r,"disturbance_x_Nm"),csv_number(&c,r,"disturbance_y_Nm"),csv_number(&c,r,"disturbance_z_Nm"));
        u->bias=V3(csv_number(&c,r,"gyro_bias_x_rad_s"),csv_number(&c,r,"gyro_bias_y_rad_s"),csv_number(&c,r,"gyro_bias_z_rad_s"));u->gyro_scale=csv_number(&c,r,"gyro_noise_scale");u->star_scale=csv_number(&c,r,"star_noise_scale");if(u->gyro_scale<0||u->star_scale<0)csv_error(&c,r,"noise_scale","must be nonnegative");double a=csv_number(&c,r,"star_dropout"),b=csv_number(&c,r,"unload_enabled");if((a!=0&&a!=1)||(b!=0&&b!=1))csv_error(&c,r,"boolean","only 0 or 1");u->dropout=a==1;u->unload=b==1;
    }csv_free(&c);return inputs;
}
