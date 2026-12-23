// Deterministic, grid-based detail routing for the YAAR layouts. Input from route_input.py.
// Coordinates in 0.1 mm units internally. The DRC of record is KiCad on the resulting board.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <queue>
#include <set>
#include <sstream>
#include <string>
#include <vector>
using namespace std;

struct Item {
    string net, ref; int layer;
    double x,y,dx,dy,r;
    bool wired=false;
};
struct Net {string name; double width; bool plane;};
struct Spot {
    int f,d,i;
    bool operator<(const Spot &v)const{
        return f!=v.f?f>v.f:(d!=v.d?d<v.d:i>v.i);
    }
};
constexpr int INF=1000000000;
constexpr int ONE=100;                 // hundredths of one grid step, i.e. micrometres
constexpr int VIA=250;                 // radius in micrometres
constexpr int VIA_TOLL=3350;
constexpr int CLEAR=163;               // includes quantisation allowance
static int gid(double x) {return int(lround(x*10));}
static int um(double x) {return int(lround(x*1000));}

class Board {
public:
    int w=0,h=0,area=0;
    vector<Item> pads,tracks,vias,holes;
    vector<Net> sequence;
    vector<string> output;
    vector<int> cost,prev;
    vector<uint8_t> heading;
    vector<uint16_t> clearance,viaGap;
    vector<uint8_t> goal;
    vector<int> tree;
    size_t expanded=0;

    int loc(int x,int y,int z) const {return z*area+y*w+x;}
    int X(int i) const{return i%w;}
    int Y(int i) const{return i%area/w;}
    int Z(int i) const{return i/area;}
    int center(const Item &p)const{return loc(gid(p.x),gid(p.y),max(0,p.layer));}
    void parse(istream &stream) {
        string l;
        while(getline(stream,l)) {
            if(l.empty()||l[0]=='#')continue;
            istringstream s(l);
            char c; s>>c;
            Item a{}; Net n{};
            switch(c) {
            case 'B':s>>a.x>>a.y;w=gid(a.x)+1;h=gid(a.y)+1;area=w*h;break;
            case 'P':s>>a.ref>>a.layer>>a.x>>a.y>>a.dx>>a.dy>>a.net>>a.wired;pads.push_back(a);break;
            case 'K':s>>a.x>>a.y>>a.dx>>a.dy;
                a.dx-=a.x;a.dy-=a.y;a.x+=a.dx/2;a.y+=a.dy/2;a.layer=-3;holes.push_back(a);break;
            case 'O':s>>a.x>>a.y>>a.r;a.layer=-3;holes.push_back(a);break;
            case 'T':s>>a.net>>a.layer>>a.r>>a.x>>a.y>>a.dx>>a.dy;
                a.r*=.5;tracks.push_back(a);output.push_back(l);break;
            case 'V':s>>a.net>>a.x>>a.y;vias.push_back(a);output.push_back(l);break;
            case 'N':s>>n.name>>n.width>>n.plane;sequence.push_back(n);break;
            default:throw runtime_error(l);
            }
            if(s.fail())throw runtime_error(l);
        }
        assert(area>0);
        clearance.resize(3*area);
        viaGap.resize(area);
        cost.resize(3*area);
        prev.resize(3*area);
        heading.resize(3*area);
        goal.resize(3*area);
    }
    // Incoming (gap) is free copper distance in um; viaThreshold includes the margin to the object.
    void mark(int i,int z,int gap,int viaThreshold,bool same) {
        if(!same){
            if(z<0){for(int k=0;k<3;k++)if(clearance[i+k*area]>gap)clearance[i+k*area]=max(0,gap);}
            else if(clearance[i+z*area]>gap)clearance[i+z*area]=max(0,gap);
        }
        if(gap<viaThreshold)viaGap[i]=0;
        else if(gap-viaThreshold+1<viaGap[i])viaGap[i]=gap-viaThreshold+1;
    }
    void rectangle(const Item &p,bool same) {
        int x0=max(0,gid(p.x-.5*p.dx-p.r)-11),x1=min(w-1,gid(p.x+.5*p.dx+p.r)+11);
        int y0=max(0,gid(p.y-.5*p.dy-p.r)-11),y1=min(h-1,gid(p.y+.5*p.dy+p.r)+11);
        int vt=VIA+(same?132:CLEAR);
        int bias=(p.layer==-2?60:(p.layer==-3?5:0));
        for(int y=y0;y<=y1;y++){
            double dy=max(0.,abs(.1*y-p.y)-.5*p.dy);
            for(int x=x0;x<=x1;x++){
                double dx=max(0.,abs(.1*x-p.x)-.5*p.dx);
                int d=um(sqrt(dx*dx+dy*dy)-p.r)-bias;
                mark(y*w+x,p.layer,d,vt,same);
            }
        }
    }
    void viaBlock(const Item &v,bool same) {
        int cx=gid(v.x),cy=gid(v.y);
        for(int y=max(0,cy-12);y<=min(h-1,cy+12);y++)
        for(int x=max(0,cx-12);x<=min(w-1,cx+12);x++) {
            int gap=int(sqrt((y-cy)*(y-cy)+(x-cx)*(x-cx))*ONE+.5)-VIA;
            mark(y*w+x,-1,gap,VIA+(same?75:CLEAR),same);
        }
    }
    void traceBlock(const Item &t) {
        int x0=gid(t.x),y0=gid(t.y),x1=gid(t.dx),y1=gid(t.dy);
        int rad=um(t.r);
        double dx=x1-x0,dy=y1-y0;
        double n=dx*dx+dy*dy;
        if(!n)return;
        for(int y=max(0,min(y0,y1)-12);y<=min(h-1,max(y0,y1)+12);y++) {
            int lo=max(0,min(x0,x1)-12),hi=min(w-1,max(x0,x1)+12);
            if(dy&&dx){
                int xc=x0+int((y-y0)*dx/dy);
                lo=max(lo,xc-17);hi=min(hi,xc+17);
            }
            for(int x=lo;x<=hi;x++){
                double u=clamp(((x-x0)*dx+(y-y0)*dy)/n,0.,1.);
                double a=x-x0-u*dx,b=y-y0-u*dy;
                int d=int(sqrt(a*a+b*b)*ONE+.5)-rad;
                mark(y*w+x,t.layer,d,VIA+CLEAR,false);
            }
        }
    }
    void addBranch(int i) {
        if(!goal[i]) {tree.push_back(i);goal[i]=1;}
    }
    void existingTrack(const Item &t) {
        int x=gid(t.x),y=gid(t.y),x1=gid(t.dx),y1=gid(t.dy);
        int d=max(abs(x1-x),abs(y1-y));if(!d)return;
        for(int j=0;j<=d;j++)addBranch(loc(x+(x1-x)*j/d,y+(y1-y)*j/d,t.layer));
    }
    void prepare(const Net &net) {
        tree.clear();fill(goal.begin(),goal.end(),0);
        fill(clearance.begin(),clearance.end(),1200);fill(viaGap.begin(),viaGap.end(),950);
        for(int i=0;i<area;i++){
            int x=i%w,y=i/w,d=min({x,y,w-1-x,h-1-y});
            if(d<14)mark(i,-1,ONE*d-170,VIA+CLEAR,false);
        }
        for(auto &p:holes)rectangle(p,false);
        for(auto &p:pads)rectangle(p,p.net==net.name);
        for(auto &v:vias){
            bool same=v.net==net.name;
            viaBlock(v,same);
            if(!same)continue;
            int source=(net.name=="LIGHT_EN")?0:-1;
            // Keep the dense LP5030 escape face free, even if mounted on B.
            if(net.name.size()==3 && net.name[0]=='L' && isdigit(net.name[1]))
                for(const auto &t:tracks)if(t.net==net.name){source=t.layer;break;}
            for(int z=0;z<3;z++)if(z!=source)addBranch(center(v)+z*area);
        }
        for(auto &t:tracks) {
            if(t.net!=net.name)traceBlock(t);
            else if(net.name=="LIGHT_EN" || (net.name.size()==3 && net.name[0]=='L' && isdigit(net.name[1]))) {
                if(!tree.empty())continue;
                addBranch(loc(gid(t.dx),gid(t.dy),t.layer));
            }
            else existingTrack(t);
        }
    }
    int estimate(int i,int to)const{
        int dx=abs(X(i)-X(to)),dy=abs(Y(i)-Y(to));
        return max(dx,dy)*100+min(dx,dy)*41+(Z(i)!=Z(to)?VIA_TOLL:0);
    }
    // Grow a minimum-cost local fanout to a plane, or connect the existing tree to a pad.
    vector<int> path(int pad,double width,bool plane) {
        const int radius=um(width*.5),minGap=radius+CLEAR;
        const array<int,8> ds{1,w+1,w,w-1,-1,-w-1,-w,1-w};
        priority_queue<Spot> q;
        fill(cost.begin(),cost.end(),INF);
        auto offer=[&](int i,int d,int from,int dir) {
            cost[i]=d;prev[i]=from;heading[i]=uint8_t(dir);
            int e=plane?0:estimate(i,pad);
            q.push({d+e+e/14,d,i});
        };
        if(clearance[pad]<minGap)return {};
        if(plane)offer(pad,0,-1,8);
        else for(int i:tree)if(clearance[i]>=minGap)offer(i,0,-1,8);
        int end=-1,best=INF;
        while(!q.empty()) {
            Spot t=q.top();q.pop();
            int i=t.i,d=t.d;
            if(d!=cost[i])continue;
            if(d>=best)break;
            ++expanded;
            int s=i%area,z=i/area;
            if(plane) {
                if(goal[i]) {best=d;end=i;break;}
                if(viaGap[s]){
                    // Favour sharing an existing stub over a second via in the same neighbourhood.
                    int c=d+920+max(0,170-int(viaGap[s]))*2;
                    if(c<best){best=c;end=i;}
                }
                if(d>15000)break;
            }else if(i==pad) {end=i;break;}
            int dir=heading[i];
            for(int j=0;j<8;j++) {
                int k=i+ds[j];
                if(clearance[k]<minGap||cost[k]<=d+99)continue;
                int turn=dir==8?0:min(abs(j-dir),8-abs(j-dir));
                if(turn>2)continue;
                int add=(j%2?141:100)+(turn==1?110:turn==2?460:0);
                if(z==1)add+=9;
                int margin=int(clearance[k])-minGap;
                if(margin<175)add+=(175-margin)/6;
                if(cost[k]>d+add)offer(k,d+add,i,j);
            }
            if(!plane&&viaGap[s]&&dir!=9){
                for(int j=0;j<3;j++)if(j!=z) {
                    int k=s+j*area;
                    int a=VIA_TOLL+max(0,170-int(viaGap[s]))*2;
                    if(cost[k]>d+a&&clearance[k]>=minGap)offer(k,d+a,i,9);
                }
            }
        }
        vector<int> p;
        for(int i=end;i>=0;i=prev[i])p.push_back(i);
        reverse(p.begin(),p.end());
        return p;
    }
    void putVia(const string &name,int i){
        if(!viaGap[i%area])throw runtime_error("via conflict "+name);
        Item v{name,"",-1,.1*X(i),.1*Y(i),0,0,0};
        vias.push_back(v);
        viaBlock(v,true);
        ostringstream s;
        s<<"V "<<name<<" "<<v.x<<" "<<v.y;
        output.push_back(s.str());
        for(int k=0;k<3;k++)addBranch(i%area+k*area);
    }
    void emit(const Net &n,double width,const vector<int> &p){
        if(p.empty())return;
        if(n.plane&&!goal[p.back()])putVia(n.name,p.back());
        int a=0;
        for(int j=1;j<(int)p.size();j++){
            int i=p[j-1],k=p[j];
            if(Z(i)!=Z(k)){
                putVia(n.name,k);
                a=j;continue;
            }
            if(j+1<(int)p.size()&&p[j+1]-k==k-i)continue;
            Item t{n.name,"",Z(k),.1*X(p[a]),.1*Y(p[a]),.1*X(k),.1*Y(k),.5*width};
            tracks.push_back(t);
            ostringstream s;
            s<<"T "<<n.name<<" "<<Z(k)<<" "<<width<<" "<<t.x<<" "<<t.y<<" "<<t.dx<<" "<<t.dy;
            output.push_back(s.str());
            a=j;
        }
        for(int i:p)addBranch(i);
    }

    int route(const Net &net) {
        prepare(net);
        vector<Item> ends;
        for(auto &p:pads)if(!p.wired&&p.net==net.name){
            if(p.layer<0)continue;
            ends.push_back(p);
        }
        if(!net.plane&&tree.empty()) {
            addBranch(center(ends.front()));ends.erase(ends.begin());
        }
        int failed=0;
        while(!ends.empty()) {
            int k=0;
            if(!net.plane){
                int best=INF;
                for(int j=0;j<(int)ends.size();j++){
                    int p=center(ends[j]);
                    for(int i:tree){
                        int d=estimate(p,i);
                        if(d<best){best=d;k=j;}
                    }
                }
            }
            auto p=ends[k];ends.erase(ends.begin()+k);
            double width=net.width;
            if(net.plane)width=min(width,max(.15,min(p.dx,p.dy)-.03));
            auto a=path(center(p),width,net.plane);
            if(a.empty()&&width>.15) {
                width=net.plane?.15:.2;
                a=path(center(p),width,net.plane);
                if(!a.empty())cerr<<"neck "<<net.name<<" "<<p.ref<<" "<<width<<"\n";
            }
            if(a.empty()){
                cerr<<"NO ROUTE "<<net.name<<" "<<p.ref<<" at "<<p.x<<" "<<p.y
                    <<" tree "<<tree.size()<<" room "<<clearance[center(p)]<<"\n";
                ++failed;continue;
            }
            if(net.plane&&a.size()>40)cerr<<"long stub "<<net.name<<" "<<p.ref<<" "<<a.size()<<"\n";
            emit(net,width,a);
        }
        return failed;
    }
};

int main(int argc,char** argv) {
    if(argc<3){cerr<<"usage: router input output [first nets ...]\n";return 1;}
    ifstream input(argv[1]);Board b;b.parse(input);
    map<string,int> first;
    for(int i=3;i<argc;i++)first[argv[i]]=i;
    auto rank=[&](const Net &n){return first.count(n.name)?first.at(n.name):argc;};
    stable_sort(b.sequence.begin(),b.sequence.end(),[&](auto &u,auto &v){return rank(u)<rank(v);});
    int failures=0;
    for(auto &n:b.sequence)failures+=b.route(n);
    cerr<<failures<<" failed, "<<b.tracks.size()<<" segments, "<<b.vias.size()
        <<" vias, "<<b.expanded<<" search nodes\n";
    ofstream f(argv[2]);
    for(auto &s:b.output)f<<s<<'\n';
    return failures?2:0;
}
