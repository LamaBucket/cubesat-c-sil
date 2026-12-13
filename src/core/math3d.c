#include "math3d.h"
#include <math.h>
double clamp(double x,double lo,double hi){return fmax(lo,fmin(x,hi));}
Vec3 vadd(Vec3 a,Vec3 b){for(int i=0;i<3;i++)a.v[i]+=b.v[i];return a;}
Vec3 vsub(Vec3 a,Vec3 b){return vadd(a,vscale(b,-1));}
Vec3 vscale(Vec3 a,double s){for(int i=0;i<3;i++)a.v[i]*=s;return a;}
double dot(Vec3 a,Vec3 b){return a.v[0]*b.v[0]+a.v[1]*b.v[1]+a.v[2]*b.v[2];}
double norm(Vec3 a){return sqrt(dot(a,a));}
Vec3 cross(Vec3 a,Vec3 b){return V3(a.v[1]*b.v[2]-a.v[2]*b.v[1],a.v[2]*b.v[0]-a.v[0]*b.v[2],a.v[0]*b.v[1]-a.v[1]*b.v[0]);}
Quat qmul(Quat a,Quat b){return (Quat){a.w*b.w-a.x*b.x-a.y*b.y-a.z*b.z,a.w*b.x+a.x*b.w+a.y*b.z-a.z*b.y,a.w*b.y-a.x*b.z+a.y*b.w+a.z*b.x,a.w*b.z+a.x*b.y-a.y*b.x+a.z*b.w};}
Quat qconj(Quat a){return (Quat){a.w,-a.x,-a.y,-a.z};}
double qnorm(Quat a){return sqrt(a.w*a.w+a.x*a.x+a.y*a.y+a.z*a.z);}
Quat qnormalize(Quat a){double s=qnorm(a);return (Quat){a.w/s,a.x/s,a.y/s,a.z/s};}
Quat qsmall(Vec3 a){return qnormalize((Quat){1,a.v[0]/2,a.v[1]/2,a.v[2]/2});}
Quat qeuler(Vec3 d){double x=d.v[0]/DEG/2,y=d.v[1]/DEG/2,z=d.v[2]/DEG/2;return qmul(qmul((Quat){cos(z),0,0,sin(z)},(Quat){cos(y),0,sin(y),0}),(Quat){cos(x),sin(x),0,0});}
Vec3 euler(Quat q){q=qnormalize(q);return vscale(V3(atan2(2*(q.w*q.x+q.y*q.z),1-2*(q.x*q.x+q.y*q.y)),asin(clamp(2*(q.w*q.y-q.z*q.x),-1,1)),atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))),DEG);}
Vec3 rotate(Quat q,Vec3 v){q=qnormalize(q);Vec3 u=V3(q.x,q.y,q.z),t=vscale(cross(u,v),2);return vadd(v,vadd(vscale(t,q.w),cross(u,t)));}
Vec3 unrotate(Quat q,Vec3 v){return rotate(qconj(q),v);}
double qangle(Quat a,Quat b){Quat d=qmul(qconj(qnormalize(a)),qnormalize(b));return 2*atan2(norm(V3(d.x,d.y,d.z)),fabs(d.w))*DEG;}
double vangle(Vec3 a,Vec3 b){return atan2(norm(cross(a,b)),dot(a,b))*DEG;}
Mat3 identity(void){Mat3 a={{{1,0,0},{0,1,0},{0,0,1}}};return a;}
Mat3 transpose(Mat3 a){Mat3 b;for(int i=0;i<3;i++)for(int j=0;j<3;j++)b.a[i][j]=a.a[j][i];return b;}
Mat3 mmul(Mat3 a,Mat3 b){Mat3 c={0};for(int i=0;i<3;i++)for(int j=0;j<3;j++)for(int k=0;k<3;k++)c.a[i][j]+=a.a[i][k]*b.a[k][j];return c;}
Mat3 madd(Mat3 a,Mat3 b){for(int i=0;i<3;i++)for(int j=0;j<3;j++)a.a[i][j]+=b.a[i][j];return a;}
Mat3 mscale(Mat3 a,double s){for(int i=0;i<3;i++)for(int j=0;j<3;j++)a.a[i][j]*=s;return a;}
Mat3 skew(Vec3 v){double x=v.v[0],y=v.v[1],z=v.v[2];return (Mat3){{{0,-z,y},{z,0,-x},{-y,x,0}}};}
Vec3 mvec(Mat3 a,Vec3 v){Vec3 b={{0}};for(int i=0;i<3;i++)for(int j=0;j<3;j++)b.v[i]+=a.a[i][j]*v.v[j];return b;}
bool cholesky(Mat3 a,Mat3 *l){*l=(Mat3){0};for(int i=0;i<3;i++)for(int j=0;j<=i;j++){double s=a.a[i][j];for(int k=0;k<j;k++)s-=l->a[i][k]*l->a[j][k];if(i==j){if(!(s>0)||!isfinite(s))return false;l->a[i][j]=sqrt(s);}else l->a[i][j]=s/l->a[j][j];}return true;}
bool inverse_spd(Mat3 a,Mat3 *inv){Mat3 l;if(!cholesky(a,&l))return false;*inv=(Mat3){0};for(int c=0;c<3;c++){double y[3]={0},x[3]={0};for(int i=0;i<3;i++){double s=(i==c);for(int k=0;k<i;k++)s-=l.a[i][k]*y[k];y[i]=s/l.a[i][i];}for(int i=2;i>=0;i--){double s=y[i];for(int k=i+1;k<3;k++)s-=l.a[k][i]*x[k];x[i]=s/l.a[i][i];}for(int i=0;i<3;i++)inv->a[i][c]=x[i];}return true;}
