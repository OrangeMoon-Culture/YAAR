/* Geometric 3-D screen for the 90 degree PMMA light pipes. mm. No wave optics.
   Compile with c++ -O3 -std=c++17. One profile plus parameters per line on stdin.
   The unpolarized Fresnel remainder stays in the prism; no artificial reflectors.
   The stop includes any remaining grazing power, reported separately. */
#include <algorithm>
#include <array>
#include <iomanip>
#include <iostream>
#include <cmath>
#include <stdexcept>

namespace {
const double pi=std::acos(-1.), tiny=1e-8;
struct Vec {
  double x,y,z;
  Vec operator+(Vec v)const{return {x+v.x,y+v.y,z+v.z};}
  Vec operator-(Vec v)const{return {x-v.x,y-v.y,z-v.z};}
  Vec operator*(double v)const{return {x*v,y*v,z*v};}
  double dot(Vec v) const{return x*v.x+y*v.y+z*v.z;}
  double det(Vec v) const{return x*v.z-z*v.x;}
  Vec unit()const{return *this*(1/std::sqrt(dot(*this)));}
};
void check(bool b){if(!b)throw std::runtime_error("optical ray invariant");}
struct Surface {
  Vec a,b,normal;
  void from(Vec p,Vec q){
    a=p;b=q;
    Vec w=q-p;
    normal=Vec{-w.z,0,w.x}.unit();
  }
  double hit(Vec p,Vec d)const{
    if(d.dot(normal)<=1e-12)return 1e9;
    Vec v=b-a,w=a-p;
    double det=d.det(v),f=w.det(d)/det;
    if(f < -1e-10||f>1.0000000001)return 1e9;
    double t=w.det(v)/det;
    return t>1e-11?t:1e9;
  }
};
struct Interface{double fraction,cosine;};
Interface spec(double n,double m,double c){
  check(c>=0&&c<=1+1e-10);
  double q=1-(n/m)*(n/m)*std::max(0.,1-c*c);
  if(q<=0)return {1,0};  // total internal reflection
  double b=std::sqrt(q),s=(n*c-m*b)/(n*c+m*b),p=(m*c-n*b)/(m*c+n*b);
  return {(s*s+p*p)*.5,b};
}
struct Guide {
  std::array<Surface,7> faces;
  double half,n,glue,seat,scatter,decay;
  double source_x,source_y,source_z,cone;
  double coupled=0,usable=0,front=0,onaxis=0,escaped=0,retained=0;
  double bounces=0,pcb=0,rim=0;
  void trace(Vec d){
    Vec p{source_x,source_y,source_z};
    check(d.x>0);
    // Absorbing PCB from z=-1.20 onward to x=0. Count the rejected solid angle.
    if(source_x<=0&&source_z-d.z*source_x/d.x>=-1.20){pcb+=1;return;}
    p=p+d*((faces[6].a.x-p.x)/d.x);
    if(std::abs(p.y)>half||p.z>faces[6].b.z||p.z<faces[6].a.z)return;
    auto enter=spec(1,n,d.x);
    double w=1-enter.fraction;
    coupled+=w;
    d={enter.cosine,d.y/n,d.z/n};
    for(int k=0;k<80 && w>tiny;k++){
      double ty=std::abs(d.y)<1e-12?1e9:(std::copysign(half,d.y)-p.y)/d.y;
      Vec normal{0,std::copysign(1.,d.y),0};
      int side=7;double t=ty;
      for(int j=0;j<7;j++){
        double u=faces[j].hit(p,d);
        if(u<t){t=u;side=j;normal=faces[j].normal;}
      }
      check(t>=-1e-9&&t<100);
      p=p+d*t;
      double cosin=d.dot(normal);
      auto ex=spec(n,side==1?glue:(side==5?seat:1.),cosin);
      double old=w;
      w*=std::exp(-decay*t);
      double out=w*(1-ex.fraction);
      if(side==3&&out>0){
        // Propagate to the front guard. Assume an absorbing rectangular
        // throat also on the side facing the cover (conservative).
        double k=(p.z+10.57)*n/ex.cosine;
        double x=p.x+k*d.x,y=p.y+k*d.y;
        if(x<1.64||x>4.61||std::abs(y)>2.40){rim+=out;out=0;}
        front+=out;
        if(ex.cosine>=.70710678118655)usable+=out;
        if(ex.cosine>=std::cos(pi/6))onaxis+=out;
      }
      w*=ex.fraction*(1-scatter);
      escaped+=old-w-(side==3?out:0.);
      bounces+=w;
      d=d-normal*(2*cosin);
    }
    retained+=w;
  }
  void trial(int count){
    check(count>=4096&&cone>0&&cone<90&&n>1&&glue>=1&&glue<=n&&seat>=1&&seat<=n&&
          scatter>=0&&scatter<1&&decay>=0);
    // Stratify cos(theta) under I proportional to cos(theta)^power.
    double power=-std::log(2.)/std::log(std::cos(pi*cone/180));
    double az=.5;
    for(int i=0;i<count;i++){
      double x=std::pow((i+.5)/count,1/(power+1)),radius=std::sqrt(1-x*x);
      trace({x,radius*std::cos(az*2*pi),radius*std::sin(az*2*pi)});
      az+=.6180339887498948482;
      if(az>=1)az-=1;
    }
    check(std::abs(escaped+retained+front-coupled)<count*1e-8);
    for(double v:{coupled,front,usable,onaxis,escaped,retained,bounces,pcb,rim}) std::cout<<v/count<<" ";
    std::cout<<"\n";
  }
};
void tests(){
  const double n=1.491;
  auto a=spec(1,n,1),b=spec(n,1,1);
  check(std::abs(a.fraction-std::pow((1-n)/(1+n),2))<1e-14);
  check(a.fraction==b.fraction&&spec(n,1,std::sqrt(.5)).fraction==1);
  check(spec(n,1,.8).fraction<1&&spec(n,n,.6).fraction<1e-12);
  Surface s;
  s.from({1,0,0},{3,0,-2});
  check(s.hit({0,0,-1},{1,0,0})==2&&s.hit({0,0,-3},{1,0,0})>1e5);
  Vec r=Vec{1,0,0}-s.normal*(2*s.normal.x);
  check(std::abs(r.z+1)<1e-14&&std::abs(r.x)<1e-14);
}
}
int main(){
  tests();
  int count;
  std::cout<<std::setprecision(12);
  while(std::cin>>count){
    Guide q;std::array<Vec,7> pts{};
    std::cin>>q.half>>q.n>>q.glue>>q.seat>>q.scatter>>q.decay>>
        q.source_x>>q.source_y>>q.source_z>>q.cone;
    for(auto &v:pts)std::cin>>v.x>>v.z;
    check(bool(std::cin));
    for(int i=0;i<7;i++)q.faces[i].from(pts[i],pts[(i+1)%7]);
    check(q.faces[6].normal.x==-1&&q.faces[3].normal.z==-1);
    if(q.faces[1].normal.z>=std::sqrt(.5)-1e-8&&q.faces[1].normal.z<.727&&q.glue==1&&q.n>1.42){
      auto central=q;
      central.source_y=0;central.source_z=-1.55;
      central.trace({1,0,0});
      check(central.front>.60||central.scatter>.1||central.decay>.02);
    }
    q.trial(count);
  }
}
