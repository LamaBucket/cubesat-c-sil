#include "scheduler.h"
#include "provenance.h"
#include <string.h>
#include <stdlib.h>
#include <locale.h>
#include <time.h>
#include <math.h>
#define CASE_HEADER "case_id,analysis_profile,title,model_config,environment_profile,initial_profile,warmup_s,duration_s,plant_substep_s,log_period_s,seed,inputs_csv,comparison_case"
#define INITIAL_HEADER "profile,q_true_w,q_true_x,q_true_y,q_true_z,q_hat_w,q_hat_x,q_hat_y,q_hat_z,omega_x_rad_s,omega_y_rad_s,omega_z_rad_s,h_x_Nms,h_y_Nms,h_z_Nms,u_actual_x_Nm,u_actual_y_Nm,u_actual_z_Nm"
typedef struct {Case key;Model model;Simulation state;char environment[64];bool euler,used;} Checkpoint;
static FILE *pending_suite;
static char pending_case[128];
static void unfinished_suite(void){if(pending_suite){fprintf(pending_suite,"],\"failed\":[");if(*pending_case)json_string(pending_suite,pending_case);fprintf(pending_suite,"],\"status\":\"failed\"}\n");fclose(pending_suite);}}
static double now(void){struct timespec t;timespec_get(&t,TIME_UTC);return (double)t.tv_sec+(double)t.tv_nsec*1e-9;}
static void usage(void){puts("CubeSat C SIL: shared adcs_core, 1ms scheduler\n"
"  --data-root PATH       handoff root (default ..)\n"
"  --cases CSV            relative to data-root (default experiments/cases.csv)\n"
"  --case ID | --all      select one or all cases\n"
"  --list-cases           list manifest\n"
"  --environment analytic_demo|original_tables\n"
"  --environment-csv CSV  normalized original table, relative to data-root\n"
"  --solver rk4|euler --plant-substep SECONDS --log-period SECONDS\n"
"  --out DIRECTORY       new directory, relative to working directory\n"
"  --overwrite           allow replacement of known output files in that directory\n"
"  --help\nOriginal tables never fall back to demo. Numerical/CSV failures return nonzero.");}
static double cli_number(const char *s,const char *name){char *end;double v=strtod(s,&end);if(end==s||*end||!isfinite(v))fail("%s: expected finite number",name);return v;}
int main(int argc,char **argv){
    setlocale(LC_NUMERIC,"C");setvbuf(stdout,NULL,_IONBF,0);
    const char *root="..",*cases_path="experiments/cases.csv",*id=NULL,*environment=NULL,*env_csv=NULL,*solver=NULL,*out_arg=NULL;bool all=false,list=false,overwrite=false;int substeps=0;int64_t log_ticks=0;
    for(int i=1;i<argc;i++){const char *a=argv[i];if(!strcmp(a,"--help")){usage();return 0;}if(!strcmp(a,"--all")){all=true;continue;}if(!strcmp(a,"--list-cases")){list=true;continue;}if(!strcmp(a,"--overwrite")){overwrite=true;continue;}if(i+1==argc)fail("%s: missing argument",a);const char *v=argv[++i];
        if(!strcmp(a,"--data-root"))root=v;else if(!strcmp(a,"--cases"))cases_path=v;else if(!strcmp(a,"--case"))id=v;else if(!strcmp(a,"--environment"))environment=v;else if(!strcmp(a,"--environment-csv"))env_csv=v;else if(!strcmp(a,"--solver"))solver=v;else if(!strcmp(a,"--out"))out_arg=v;else if(!strcmp(a,"--plant-substep"))substeps=substep_count(cli_number(v,a));else if(!strcmp(a,"--log-period")){log_ticks=tick_value(cli_number(v,a),a);if(!log_ticks)fail("--log-period must be >0");}else fail("unknown option %s",a);
    }
    if(solver&&strcmp(solver,"rk4")&&strcmp(solver,"euler"))fail("--solver must be rk4 or euler");
    char path[4096];path_join(path,sizeof(path),root,cases_path);Csv cases=csv_read(path,CASE_HEADER);if(!cases.rows)fail("empty cases manifest");
    Case *manifest=calloc((size_t)cases.rows,sizeof(Case));if(!manifest)fail("out of memory");
    int selected=0;for(int r=0;r<cases.rows;r++){manifest[r]=load_case(&cases,r);for(int j=0;j<r;j++)if(!strcmp(manifest[r].id,manifest[j].id))csv_error(&cases,r,"case_id","duplicate case");if(list)printf("%-10s %-16s %s\n",manifest[r].id,manifest[r].analysis,manifest[r].title);if(all||(id&&!strcmp(id,manifest[r].id)))selected++;}
    if(list){free(manifest);csv_free(&cases);return 0;}if((!all&&!id)||(all&&id)||!selected)fail("select exactly --case <existing ID> or --all (see --list-cases)");
    Policy policy;Demo demo;path_join(path,sizeof(path),root,"configs/host_policy.csv");load_policy(path,&policy);path_join(path,sizeof(path),root,"configs/analytic_demo.csv");load_demo(path,&demo);
    if(!solver)solver=policy.solver;bool euler_mode=!strcmp(solver,"euler");
    path_join(path,sizeof(path),root,"experiments/initial_states.csv");Csv initial=csv_read(path,INITIAL_HEADER);
    for(int r=0;r<initial.rows;r++)for(int j=0;j<r;j++)if(!strcmp(csv_get(&initial,r,"profile"),csv_get(&initial,j,"profile")))csv_error(&initial,r,"profile","duplicate profile");
    char out[4096],automatic[256];if(!out_arg){snprintf(automatic,sizeof(automatic),"results/run_%lld_%ld",(long long)time(NULL),(long)clock());out_arg=automatic;}absolute_path(out,sizeof(out),out_arg);if(path_exists(out)&&!overwrite)fail("output exists: %s; select new --out or explicitly --overwrite",out);mkdirs(out);
    Checkpoint *cache=calloc((size_t)selected,sizeof(*cache));if(!cache)fail("out of memory");int ncache=0;
    FILE *suite=open_write(out,"suite.json");pending_suite=suite;atexit(unfinished_suite);fprintf(suite,"{\"schema_version\":\"1.0\",\"run_directory\":");json_string(suite,out);fprintf(suite,",\"completed\":[");int completed=0;
    double suite_start=now();
    for(int r=0;r<cases.rows;r++){Case c=manifest[r];if(!all&&strcmp(c.id,id))continue;strcpy(pending_case,c.id);if(substeps)c.substeps=substeps;if(log_ticks)c.log_ticks=log_ticks;
        Model m;path_join(path,sizeof(path),root,c.model_path);load_model(path,&m);Initial init=load_initial(&initial,c.initial,&m);path_join(path,sizeof(path),root,c.input_path);Inputs inputs=load_inputs(path,c.duration);
        const char *env_mode=environment?environment:c.env;char table[4096]="";if(env_csv)path_join(table,sizeof(table),root,env_csv);Environment env;environment_init(&env,env_mode,&demo,*table?table:NULL,(c.warmup+c.duration)*.001);if(env.analytic&&fabs(demo.n-m.core.n)>1e-15)fail("analytic_demo orbit rate differs from guidance model rate");
        char dir[4096];path_join(dir,sizeof(dir),out,c.id);mkdirs(dir);environment_export(&env,dir,(c.warmup+c.duration)*.001);
        Simulation sim;simulation_init(&sim,&m,init,c.seed);bool reused=false;time_t started=time(NULL);double begin=now();
        printf("%s | %s | reference_simintech | %s | %s substep %.6g s\n",c.id,c.title,env_mode,solver,.001/c.substeps);
        for(int j=0;j<ncache;j++){Checkpoint *cp=cache+j;if(cp->key.warmup==c.warmup&&cp->key.seed==c.seed&&cp->key.substeps==c.substeps&&cp->euler==euler_mode&&!strcmp(cp->key.initial,c.initial)&&!strcmp(cp->key.model_path,c.model_path)&&!strcmp(cp->environment,env_mode)&&!memcmp(&cp->model,&m,sizeof(m))){sim=cp->state;reused=true;break;}}
        if(c.warmup&&!reused){printf("  warmup %.3f s: preparing full checkpoint before terminal events\n",c.warmup*.001);Input u=nominal_input();for(int64_t k=0;k<c.warmup;k++){AdcsOutput o;simulation_tick(&sim,&m,&env,u,k,&o);simulation_advance(&sim,&m,&env,u,&o,c.substeps,euler_mode,policy.h_tolerance);}Checkpoint *cp=cache+ncache++;cp->key=c;cp->model=m;cp->state=sim;strcpy(cp->environment,env_mode);cp->euler=euler_mode;}
        if(reused)puts("  cloned complete common checkpoint (FIR, RNG, holds, MEKF, phase, plant)");
        Logger logger;logger_open(&logger,dir);Metrics metrics;metrics_init(&metrics,&c,&inputs,&m,&policy);int input_index=0,next_percent=0;
        for(int64_t k=0;k<=c.duration;k++){while(input_index+1<inputs.count&&inputs.data[input_index+1].tick<=k)input_index++;Input u=inputs.data[input_index];AdcsOutput o;Telemetry t=simulation_tick(&sim,&m,&env,u,k,&o);metrics_update(&metrics,&t,&o);
            if(k%c.log_ticks==0||k==c.duration)logger_telemetry(&logger,&t);logger_write(&logger,&t,&sim.plant,&sim.sensors,&o,u);
            int percent=(int)(100*k/c.duration);if(percent>=next_percent){printf("  %3d%% t=%.3f / %.3f s\n",percent,k*.001,c.duration*.001);next_percent+=20;}
            if(k<c.duration)simulation_advance(&sim,&m,&env,u,&o,c.substeps,euler_mode,policy.h_tolerance);
        }
        logger_close(&logger);metrics_write(&metrics,&c,dir);double elapsed=now()-begin;write_metadata(dir,root,cases_path,*table?table:NULL,&c,solver,env_mode,started,time(NULL),elapsed,reused);
        printf("  DONE simulated %.3f s (+%.3f warmup); wall %.3f s; command RMS %.6g deg; camera max %.6g deg; h_end %.7g Nms\n  %s\n",c.duration*.001,c.warmup*.001,elapsed,sqrt(metrics.w[0].sum[0]/metrics.w[0].count),metrics.w[0].max[3],metrics.w[0].hend,dir);
        if(completed++)fputc(',',suite);json_string(suite,c.id);fflush(suite);free(inputs.data);environment_free(&env);
    }
    fprintf(suite,"],\"failed\":[],\"elapsed_wall_s\":%.17g}\n",now()-suite_start);pending_suite=NULL;if(fclose(suite))fail("suite write failed");printf("Completed %d runs: %s\n",completed,out);free(cache);free(manifest);csv_free(&cases);csv_free(&initial);return 0;
}
