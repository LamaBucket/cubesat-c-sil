#ifndef METRICS_H
#define METRICS_H
#include "logger.h"
#define MAX_WINDOWS 8
typedef struct {double start,end,sum[4],max[4],velsum[3],velmax,reqmax[3],actualmax[3],hmax[3],torque_time[3],blocked_time[3],hstart,hend,rollsum,normdev;uint64_t count,frames,physical,effective,used;bool include_end;} MetricWindow;
typedef struct {MetricWindow w[MAX_WINDOWS];int count;double event,last_bad,last_camera_bad,rise10,rise90,overshoot,crossmax[2],first_star,dropout_end,max_asym,min_cholesky;bool is_step,is_detumble,is_dropout;double duration,band,remaining;} Metrics;
void metrics_init(Metrics *s,const Case *c,const Inputs *inputs,const Model *m,const Policy *p);
void metrics_update(Metrics *s,const Telemetry *t,const AdcsOutput *o);
void metrics_write(const Metrics *s,const Case *c,const char *out);
#endif
