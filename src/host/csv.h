#ifndef CSV_H
#define CSV_H
#include <stdio.h>
#include <stdint.h>
typedef struct {char *path;char **header;char ***row;int cols,rows;} Csv;
void fail(const char *fmt,...);
void csv_error(const Csv *c,int row,const char *column,const char *reason);
Csv csv_read(const char *path,const char *expected_header);
void csv_free(Csv *c);
int csv_col(const Csv *c,const char *name);
const char *csv_get(const Csv *c,int row,const char *name);
double csv_number(const Csv *c,int row,const char *name);
int64_t tick_value(double seconds,const char *context);
void path_join(char *out,size_t cap,const char *root,const char *relative);
void mkdirs(const char *path);
int path_exists(const char *path);
void absolute_path(char *out,size_t cap,const char *path);
FILE *open_write(const char *dir,const char *file);
void csv_text(FILE *f,const char *s);
#endif
