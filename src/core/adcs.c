#include "adcs.h"
#include <math.h>
#include <string.h>
void adcs_init(Adcs *s,const CoreConfig *p,Quat q){memset(s,0,sizeof(*s));mekf_init(&s->filter,p,q);}
static bool vector_ok(VectorMeasurement m,double t){if(!m.valid||!isfinite(m.time_s)||m.time_s>t+1e-10)return false;for(int i=0;i<3;i++)if(!isfinite(m.value.v[i]))return false;return true;}
void adcs_step(Adcs *s,const CoreConfig *p,const AdcsInput *in,AdcsOutput *out){
    memset(out,0,sizeof(*out));
    bool new_frame=in->star.is_new&&(!s->have_star||in->star.sequence>s->last_star_sequence);
    if(new_frame){s->last_star_sequence=in->star.sequence;s->have_star=true;
        if(in->star.valid&&isfinite(in->star.time_s)&&in->star.time_s<=in->time_s+1e-10&&isfinite(qnorm(in->star.value))&&qnorm(in->star.value)>0)
            out->star_used=mekf_correct(&s->filter,p,in->star.value);
    }
    out->q_hat=s->filter.q;out->P=s->filter.P;
    out->q_ref=guidance(in->time_s,p->n,in->offset_deg,&out->q_nadir);
    out->invalid_input=!vector_ok(in->gyro,in->time_s);
    if(!out->invalid_input)out->u_req=controller(p,out->q_hat,in->gyro.value,out->q_ref,&out->omega_ref_body);
    bool valid=vector_ok(in->B_body,in->time_s)&&vector_ok(in->h,in->time_s);
    out->m_cmd=magnetic_unloader(p,in->B_body.value,in->h.value,valid&&in->unload_enabled);
}
void adcs_predict(Adcs *s,const CoreConfig *p,Vec3 gyro){mekf_predict(&s->filter,p,gyro);}
