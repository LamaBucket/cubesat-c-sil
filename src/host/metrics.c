#include "metrics.h"
#include <string.h>
#include <math.h>
#include <float.h>
static void window(Metrics *s,double a,double b,bool inclusive){if(b<=a)return;MetricWindow *w=s->w+s->count++;memset(w,0,sizeof(*w));w->start=a;w->end=b;w->include_end=inclusive;}
void metrics_init(Metrics *s,const Case *c,const Inputs *inputs,const Model *m,const Policy *p){
    memset(s,0,sizeof(*s));s->duration=c->duration*.001;s->band=p->band;s->remaining=p->remaining;s->event=-1;s->last_bad=s->last_camera_bad=-1;s->rise10=s->rise90=s->first_star=-1;s->dropout_end=-1;s->min_cholesky=DBL_MAX;
    s->is_step=!strcmp(c->analysis,"reference_step");s->is_detumble=!strcmp(c->analysis,"detumble");s->is_dropout=!strcmp(c->analysis,"star_dropout");
    for(int i=1;i<inputs->count;i++){Input a=inputs->data[i-1],b=inputs->data[i];if(s->is_step&&norm(vsub(a.ref,b.ref))>0&&s->event<0)s->event=b.time_s;
        if(!strcmp(c->analysis,"external_torque")&&norm(a.disturbance)>0&&norm(b.disturbance)==0)s->event=b.time_s;
        if(a.dropout&&!b.dropout)s->dropout_end=b.time_s;
    }
    if(s->is_detumble)s->event=0;
    window(s,0,s->duration,true);
    if(!strcmp(c->analysis,"unloading")){double orbit=2*PI/m->core.n;if(orbit<=s->duration)window(s,0,orbit,true);}
    else {window(s,400,fmin(500,s->duration),true);
        /* Same baseline windows on every short case permit exact paired
           comparisons from full-grid C statistics, including B00. */
        if(s->duration>=300){window(s,150,200,false);window(s,200,300,false);window(s,200,230,false);window(s,230,s->duration,true);window(s,0,100,false);}
    }
}
void metrics_update(Metrics *s,const Telemetry *t,const AdcsOutput *o){double time=t->v[0];
    for(int j=0;j<TELEMETRY_COUNT;j++)if(!isfinite(t->v[j]))fail("nonfinite state t=%.17g column %d",time,j+1);
    Mat3 l;if(!cholesky(o->P,&l))fail("covariance not positive definite at %.17g",time);
    for(int i=0;i<3;i++){s->min_cholesky=fmin(s->min_cholesky,l.a[i][i]);for(int j=0;j<3;j++)s->max_asym=fmax(s->max_asym,fabs(o->P.a[i][j]-o->P.a[j][i]));}
    for(int k=0;k<s->count;k++){MetricWindow *w=s->w+k;if(time<w->start||(w->include_end?time>w->end:time>=w->end))continue;
        if(!w->count)w->hstart=t->v[73];w->hend=t->v[73];w->count++;
        for(int i=0;i<4;i++){double a=t->v[74+i];w->sum[i]+=a*a;w->max[i]=fmax(w->max[i],a);}
        double v2=0;for(int i=0;i<3;i++){double a=t->v[28+i]-t->v[34+i];w->velsum[i]+=a*a;v2+=a*a;w->reqmax[i]=fmax(w->reqmax[i],fabs(t->v[40+i]));w->actualmax[i]=fmax(w->actualmax[i],fabs(t->v[46+i]));w->hmax[i]=fmax(w->hmax[i],fabs(t->v[49+i]));double dt=fmax(0,fmin(.001,w->end-time));w->torque_time[i]+=dt*t->v[90+i];w->blocked_time[i]+=dt*t->v[93+i];}
        w->velmax=fmax(w->velmax,sqrt(v2));w->rollsum+=t->v[6]-t->v[3];w->normdev=fmax(w->normdev,fabs(t->v[80]-1));
        if(t->v[82]){w->frames++;w->physical+=(uint64_t)t->v[83];w->effective+=(uint64_t)t->v[84];w->used+=(uint64_t)t->v[86];}
    }
    if(s->is_dropout&&s->dropout_end>=0&&time>=s->dropout_end&&s->first_star<0&&o->star_used){s->first_star=time;s->event=time;}
    if(s->event>=0&&time>=s->event){if(t->v[74]>s->band)s->last_bad=time;if(t->v[77]>s->band)s->last_camera_bad=time;}
    if(s->is_step&&s->event>=0&&time>=s->event){double roll=t->v[6];if(s->rise10<0&&roll>=1)s->rise10=time;if(s->rise10>=0&&s->rise90<0&&roll>=9)s->rise90=time;s->overshoot=fmax(s->overshoot,100*fmax(0,roll-10)/10);for(int i=0;i<2;i++)s->crossmax[i]=fmax(s->crossmax[i],fabs(t->v[7+i]));}
}
static void result(FILE *f,const Case *c,const char *key,double v,const char *unit,double a,double b,const char *status,const char *comment){csv_text(f,c->id);fputc(',',f);csv_text(f,key);if(isfinite(v))fprintf(f,",%.17g,",v);else fprintf(f,",,");csv_text(f,unit);fprintf(f,",%.17g,%.17g,",a,b);csv_text(f,status);fputc(',',f);csv_text(f,comment);fputc('\n',f);}
void metrics_write(const Metrics *s,const Case *c,const char *out){FILE *f=open_write(out,"metrics.csv");fprintf(f,METRICS_HEADER "\n");char key[128];const char *axes[]={"x","y","z"},*err[]={"attitude_command_error","estimation_error","camera_to_command","camera_to_nadir"};
    for(int k=0;k<s->count;k++){const MetricWindow *w=s->w+k;double a=w->start,b=w->end;if(!w->count)continue;
#define RES(key,value,unit) result(f,c,key,value,unit,a,b,"ok","full 1 ms grid; sample statistics; window boundary per contract")
        for(int i=0;i<4;i++){snprintf(key,sizeof(key),"%s_max_deg",err[i]);RES(key,w->max[i],"deg");snprintf(key,sizeof(key),"%s_rms_deg",err[i]);RES(key,sqrt(w->sum[i]/w->count),"deg");}
        RES("omega_error_norm_max_rad_s",w->velmax,"rad/s");
        for(int i=0;i<3;i++){snprintf(key,sizeof(key),"omega_error_%s_rms_rad_s",axes[i]);RES(key,sqrt(w->velsum[i]/w->count),"rad/s");snprintf(key,sizeof(key),"u_req_%s_max_abs_Nm",axes[i]);RES(key,w->reqmax[i],"N*m");snprintf(key,sizeof(key),"u_actual_%s_max_abs_Nm",axes[i]);RES(key,w->actualmax[i],"N*m");snprintf(key,sizeof(key),"h_%s_max_abs_Nms",axes[i]);RES(key,w->hmax[i],"N*m*s");snprintf(key,sizeof(key),"torque_limited_%s_time_s",axes[i]);RES(key,w->torque_time[i],"s");snprintf(key,sizeof(key),"momentum_blocked_%s_time_s",axes[i]);RES(key,w->blocked_time[i],"s");}
        RES("h_initial_norm_Nms",w->hstart,"N*m*s");RES("h_final_norm_Nms",w->hend,"N*m*s");if(w->hstart>0)RES("unload_reduction_pct",100*(w->hstart-w->hend)/w->hstart,"percent");
        RES("star_planned_frames",(double)w->frames,"count");RES("star_physical_frames",(double)w->physical,"count");RES("star_effective_frames",(double)w->effective,"count");RES("star_used_frames",(double)w->used,"count");RES("quaternion_max_norm_deviation",w->normdev,"1");RES("signed_roll_error_mean_deg",w->rollsum/w->count,"deg");RES("grid_samples",(double)w->count,"count");
#undef RES
    }
    result(f,c,"covariance_max_asymmetry",s->max_asym,"rad^2",0,s->duration,"ok","symmetry checked every tick");result(f,c,"covariance_min_cholesky_diagonal",s->min_cholesky,"rad",0,s->duration,"ok","positive Cholesky at every tick implies positive eigenvalues; no floors");
    if(s->event>=0){double start=fmax(s->event,s->last_bad+.001);bool reached=s->duration-start>=s->remaining;result(f,c,"settling_command_0p5deg_s",reached?start-s->event:NAN,"s",s->event,s->duration,reached?"ok":"not_reached","relative to event; no later violation; >=30s observation");}
    if(s->is_detumble){double start=fmax(0,s->last_camera_bad+.001);bool reached=s->duration-start>=s->remaining;result(f,c,"settling_camera_0p5deg_s",reached?start:NAN,"s",0,s->duration,reached?"ok":"not_reached","finite window settling from start");}
    if(s->is_step){result(f,c,"rise_10_90_s",s->rise90>=0?s->rise90-s->rise10:NAN,"s",s->event,s->duration,s->rise90>=0?"ok":"not_reached","1deg then 9deg true roll crossings");result(f,c,"overshoot_pct",s->overshoot,"percent",s->event,s->duration,"ok","above 10deg command");for(int i=0;i<2;i++)result(f,c,i?"cross_yaw_max_deg":"cross_pitch_max_deg",s->crossmax[i],"deg",s->event,s->duration,"ok","true relative Euler angles");}
    if(s->is_dropout){result(f,c,"first_accepted_star_delay_after_dropout_s",s->first_star>=0?s->first_star-s->dropout_end:NAN,"s",s->dropout_end,s->duration,s->first_star>=0?"ok":"not_reached","first actually accepted new frame");if(s->event<0)result(f,c,"settling_command_0p5deg_s",NAN,"s",s->dropout_end,s->duration,"not_reached","no accepted frame after dropout");}
    if(fclose(f))fail("metrics.csv write failed");
}
