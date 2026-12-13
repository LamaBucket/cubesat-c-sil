#ifndef PROVENANCE_H
#define PROVENANCE_H
#include "config.h"
#include <time.h>
void sha256_file(const char *path,char hex[65]);
void json_string(FILE *f,const char *s);
void write_metadata(const char *out,const char *root,const char *cases_path,const char *environment_path,const Case *c,const char *solver,const char *environment,time_t start,time_t finish,double elapsed,bool reused);
#endif
