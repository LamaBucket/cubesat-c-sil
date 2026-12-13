#ifndef LOGGER_H
#define LOGGER_H
#include "sensors.h"
#include "schema.h"
#include "columns.h"
typedef struct {FILE *telemetry,*gyro,*star;} Logger;
typedef struct {double v[TELEMETRY_COUNT];} Telemetry;
Telemetry telemetry_make(const Plant *p,const Sensors *s,const AdcsOutput *o,const AdcsInput *in,PlantObservation phys,EnvironmentValue env,Input u,int64_t local,int64_t tick);
void logger_open(Logger *l,const char *out);
void logger_write(Logger *l,const Telemetry *t,const Plant *p,const Sensors *s,const AdcsOutput *o,Input u);
void logger_telemetry(Logger *l,const Telemetry *t);
void logger_close(Logger *l);
#endif
