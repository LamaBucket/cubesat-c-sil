#include "csv.h"
#include <stdlib.h>
#include <stdbool.h>
#include <string.h>
#include <stdarg.h>
#include <math.h>
#include <errno.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <direct.h>
#define getcwd _getcwd
#define MKDIR(p) _mkdir(p)
#else
#include <unistd.h>
#define MKDIR(p) mkdir(p,0777)
#endif
void fail(const char *fmt,...){va_list a;va_start(a,fmt);fprintf(stderr,"ERROR: ");vfprintf(stderr,fmt,a);va_end(a);fputc('\n',stderr);exit(2);}
void csv_error(const Csv *c,int r,const char *col,const char *why){fail("%s: line %d, column '%s': %s",c->path,r+2,col,why);}
static void *alloc(size_t n){void *p=calloc(1,n);if(!p)fail("out of memory");return p;}
static char *copy(const char *s){char *p=alloc(strlen(s)+1);strcpy(p,s);return p;}
/* RFC4180 records, including quoted commas, escaped quotes and embedded newlines. */
static char **record(FILE *f,int *n,const char *path){
    int c=fgetc(f);if(c==EOF)return NULL;ungetc(c,f);
    char **fields=NULL;*n=0;
    for(;;){size_t cap=128,len=0;char *s=alloc(cap);bool quoted=false,closed=false;
        c=fgetc(f);if(c=='"'){quoted=true;c=fgetc(f);}
        for(;;){if(c==EOF){if(quoted&&!closed)fail("%s: unterminated quoted field",path);break;}
            if(quoted&&!closed){if(c=='"'){int next=fgetc(f);if(next=='"'){c='"';}else{closed=true;c=next;continue;}}}
            else {if(c==','||c=='\n'||c=='\r')break;if(closed)fail("%s: character after closing quote",path);if(c=='"')fail("%s: quote in unquoted field",path);}
            if(len+2>cap){cap*=2;s=realloc(s,cap);if(!s)fail("out of memory");}s[len++]=(char)c;c=fgetc(f);
        }
        s[len]=0;fields=realloc(fields,(size_t)(*n+1)*sizeof(*fields));if(!fields)fail("out of memory");fields[(*n)++]=s;
        if(c==',')continue;if(c=='\r'){c=fgetc(f);if(c!='\n'&&c!=EOF)ungetc(c,f);}break;
    }return fields;
}
Csv csv_read(const char *path,const char *expected){
    Csv c={0};c.path=copy(path);FILE *f=fopen(path,"rb");if(!f)fail("%s: %s",path,strerror(errno));
    unsigned char bom[3];size_t n=fread(bom,1,3,f);if(n!=3||memcmp(bom,"\xef\xbb\xbf",3))rewind(f);
    c.header=record(f,&c.cols,path);if(!c.header)fail("%s: empty CSV",path);
    for(int i=0;i<c.cols;i++)for(int j=0;j<i;j++)if(!strcmp(c.header[i],c.header[j]))csv_error(&c,-1,c.header[i],"duplicate column");
    if(expected){char *e=copy(expected),*start=e;int count=0;for(char *p=e;;p++){if(*p==','||!*p){char end=*p;*p=0;csv_col(&c,start);count++;if(!end)break;start=p+1;}}
        if(count!=c.cols)csv_error(&c,-1,"header","unknown columns / wrong column count");free(e);}
    for(;;){int cols=0;char **r=record(f,&cols,path);if(!r)break;if(cols!=c.cols)csv_error(&c,c.rows,"record","wrong number of fields");c.row=realloc(c.row,(size_t)(c.rows+1)*sizeof(*c.row));if(!c.row)fail("out of memory");c.row[c.rows++]=r;}
    if(ferror(f))fail("%s: read failed",path);fclose(f);return c;
}
void csv_free(Csv *c){for(int i=0;i<c->rows;i++){for(int j=0;j<c->cols;j++)free(c->row[i][j]);free(c->row[i]);}for(int i=0;i<c->cols;i++)free(c->header[i]);free(c->header);free(c->row);free(c->path);memset(c,0,sizeof(*c));}
int csv_col(const Csv *c,const char *name){for(int i=0;i<c->cols;i++)if(!strcmp(c->header[i],name))return i;csv_error(c,-1,name,"missing required column");return -1;}
const char *csv_get(const Csv *c,int r,const char *name){return c->row[r][csv_col(c,name)];}
double csv_number(const Csv *c,int r,const char *name){const char *s=csv_get(c,r,name);char *end;errno=0;double v=strtod(s,&end);if(end==s||*end||errno||!isfinite(v))csv_error(c,r,name,"expected finite number");return v;}
int64_t tick_value(double s,const char *ctx){if(!isfinite(s)||s<0||s>1e10||fabs(s*1000-round(s*1000))>1e-6)fail("%s: time must be nonnegative and on 1 ms grid",ctx);return (int64_t)llround(s*1000);}
void path_join(char *out,size_t cap,const char *root,const char *rel){int n;if(rel[0]=='/'||(strlen(rel)>1&&rel[1]==':'))n=snprintf(out,cap,"%s",rel);else n=snprintf(out,cap,"%s/%s",root,rel);if(n<0||(size_t)n>=cap)fail("path too long");}
int path_exists(const char *p){struct stat s;return stat(p,&s)==0;}
void mkdirs(const char *p){char b[4096];if(strlen(p)>=sizeof(b))fail("path too long");strcpy(b,p);for(char *s=b+1;*s;s++)if(*s=='/'||*s=='\\'){char saved=*s;*s=0;if(!path_exists(b)&&MKDIR(b)&&errno!=EEXIST)fail("mkdir %s: %s",b,strerror(errno));*s=saved;}if(!path_exists(b)&&MKDIR(b)&&errno!=EEXIST)fail("mkdir %s: %s",b,strerror(errno));}
void absolute_path(char *out,size_t cap,const char *p){char cwd[4096];if(!getcwd(cwd,sizeof(cwd)))fail("getcwd failed");path_join(out,cap,cwd,p);}
FILE *open_write(const char *dir,const char *file){char path[4096];path_join(path,sizeof(path),dir,file);FILE *f=fopen(path,"wb");if(!f)fail("%s: %s",path,strerror(errno));return f;}
void csv_text(FILE *f,const char *s){fputc('"',f);for(;*s;s++){if(*s=='"')fputc('"',f);fputc(*s,f);}fputc('"',f);}
