#ifndef ENVIRONMENT_H
#define ENVIRONMENT_H
#include "config.h"
typedef struct {double radius;Vec3 rhat,B,sun;} EnvironmentValue;
typedef struct {double t;EnvironmentValue value;} EnvironmentRow;
typedef struct {bool analytic;Demo demo;EnvironmentRow *rows;int count;char table_path[4096];} Environment;
void environment_init(Environment *e,const char *profile,const Demo *d,const char *table,double end);
EnvironmentValue environment_at(const Environment *e,double t);
void environment_export(const Environment *e,const char *out,double end);
void environment_free(Environment *e);
#endif
