#include "environment.h"
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define ENV_HEADER "time_abs_s,radius_m,rhat_o0_x,rhat_o0_y,rhat_o0_z,B_o0_x_T,B_o0_y_T,B_o0_z_T,sun_o0_x,sun_o0_y,sun_o0_z"
static Vec3 vector(const Csv *c,int r,const char *x,const char *y,const char *z){return V3(csv_number(c,r,x),csv_number(c,r,y),csv_number(c,r,z));}
void environment_init(Environment *e,const char *profile,const Demo *d,const char *table,double end){
    memset(e,0,sizeof(*e));e->demo=*d;
    if(!strcmp(profile,"analytic_demo")){e->analytic=true;return;}
    if(strcmp(profile,"original_tables"))fail("environment_profile: unknown '%s'",profile);
    if(!table||!*table)fail("original_tables requires --environment-csv; original TXT tables are absent; no demo fallback");
    if(strlen(table)>=sizeof(e->table_path))fail("environment path too long");strcpy(e->table_path,table);
    Csv c=csv_read(table,ENV_HEADER);e->count=c.rows;e->rows=calloc((size_t)c.rows,sizeof(*e->rows));if(c.rows<2||!e->rows)csv_error(&c,0,"time_abs_s","at least two rows required");
    for(int r=0;r<c.rows;r++){EnvironmentRow *p=e->rows+r;p->t=csv_number(&c,r,"time_abs_s");if(p->t<0||(r&&p->t<=e->rows[r-1].t))csv_error(&c,r,"time_abs_s","strictly increasing nonnegative times required");p->value.radius=csv_number(&c,r,"radius_m");if(p->value.radius<=0)csv_error(&c,r,"radius_m","must be positive (metres)");
        p->value.rhat=vector(&c,r,"rhat_o0_x","rhat_o0_y","rhat_o0_z");p->value.B=vector(&c,r,"B_o0_x_T","B_o0_y_T","B_o0_z_T");p->value.sun=vector(&c,r,"sun_o0_x","sun_o0_y","sun_o0_z");
        if(fabs(norm(p->value.rhat)-1)>1e-6||fabs(norm(p->value.sun)-1)>1e-6)csv_error(&c,r,"direction","table knots must be unit vectors within 1e-6");
        if(r){EnvironmentValue a=e->rows[r-1].value; if(norm(vscale(vadd(a.rhat,p->value.rhat),.5))<.999||norm(vscale(vadd(a.sun,p->value.sun),.5))<.999)csv_error(&c,r,"direction","interpolation chord norm below 0.999; use denser valid data");}
    }
    if(e->rows[0].t>0||e->rows[e->count-1].t<end)csv_error(&c,c.rows-1,"time_abs_s","environment does not cover complete absolute run including warmup");csv_free(&c);
}
EnvironmentValue environment_at(const Environment *e,double t){
    if(e->analytic){const Demo *d=&e->demo;double phi=d->n*t;EnvironmentValue v;v.radius=d->radius;v.rhat=V3(sin(phi),cos(phi),0);Vec3 dipole=V3(sin(d->inclination),0,-cos(d->inclination));v.B=vscale(vsub(vscale(v.rhat,3*dot(v.rhat,dipole)),dipole),d->field);v.sun=d->sun;return v;}
    if(t<e->rows[0].t-1e-10||t>e->rows[e->count-1].t+1e-10)fail("%s: environment evaluation outside coverage at %.17g s",e->table_path,t);
    int lo=0,hi=e->count-1;while(hi-lo>1){int m=(lo+hi)/2;if(e->rows[m].t<=t)lo=m;else hi=m;}
    double f=(t-e->rows[lo].t)/(e->rows[hi].t-e->rows[lo].t);EnvironmentValue a=e->rows[lo].value,b=e->rows[hi].value,v;
    v.radius=a.radius+f*(b.radius-a.radius);v.rhat=vadd(vscale(a.rhat,1-f),vscale(b.rhat,f));v.sun=vadd(vscale(a.sun,1-f),vscale(b.sun,f));v.B=vadd(vscale(a.B,1-f),vscale(b.B,f));
    /* Preserve linear interpolated radial components for Mgg as original FromFile.
       Normalize directions only in angle/physical-valid operations. */
    return v;
}
void environment_export(const Environment *e,const char *out,double end){FILE *f=open_write(out,"environment.csv");fprintf(f,ENV_HEADER "\n");int n=(int)ceil(end);for(int k=0;k<=n;k++){double t=fmin(k,end);EnvironmentValue v=environment_at(e,t);fprintf(f,"%.17g,%.17g",t,v.radius);Vec3 vs[]={v.rhat,v.B,v.sun};for(int a=0;a<3;a++)for(int j=0;j<3;j++)fprintf(f,",%.17g",vs[a].v[j]);fputc('\n',f);}if(fclose(f))fail("environment.csv write failed");}
void environment_free(Environment *e){free(e->rows);}
