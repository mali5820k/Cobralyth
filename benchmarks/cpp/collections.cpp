#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <list>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

struct GroupHash { size_t operator()(int x) const {return x/16;} };
using Clock = std::chrono::steady_clock;
static std::string read_bytes(const char *name) {
    std::ifstream input(name,std::ios::binary);
    if (!input) throw std::runtime_error("could not open input");
    return {std::istreambuf_iterator<char>(input),std::istreambuf_iterator<char>()};
}
template <size_t N> void sample(int op, int seed) {
    std::array<int,N> a{};
    std::vector<int> v;
    std::list<int> l;
    std::unordered_map<int,int> m;
    std::unordered_set<int> s;
    auto key = [seed](size_t i) {return int((i*40503+seed)&(N-1));};
    std::array<std::string,2> text{std::string("ab\0x",4),std::string("ab\0y",4)};
    std::string needle("\0x",2);
    for (size_t i=0;i<N;++i) {
        if (op==4) m[key(i)]=0;
        if (op==5) s.insert(key(i));
        if (op==8) a[i]=key(i);
    }
    std::unordered_map<int,int,GroupHash> collisions;
    if(op==12) collisions.reserve(N);
    if(op==9 || op==15) for(size_t i=0;i<N;i++) a[i]=key(i);
    if(op==14) {
        std::vector<int> source(N);
        for(size_t i=0;i<N;i++) source[i]=key(i);
        size_t index=seed&(N-1); int sum=0;
        auto start=Clock::now();
        {
            auto owned=source; owned[index]=-1;
            for(size_t i=0;i<N;i++) sum+=(owned[i]==(i==index?-1:key(i)));
        }
        auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
        for(size_t i=0;i<N;i++) if(source[i]!=key(i)) throw std::runtime_error("copy independence");
        std::cout<<ns<<' '<<N<<' '<<sum<<'\n';return;
    }
    if(op==16){
        auto haystack=read_bytes("haystack.bin");
        std::array<std::string,2> needles{read_bytes("hit.bin"),read_bytes("miss.bin")};
        int64_t sum=0; auto start=Clock::now();
        for(size_t i=0;i<N;i++){
            int k=key(i); auto pos=haystack.find(needles[k&1],k&31);
            if(pos!=std::string::npos) sum+=1+pos;
        }
        auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
        std::cout<<ns<<' '<<N<<' '<<sum<<'\n';return;
    }
    std::array<int,N> copy; auto cursor=l.end();
    if(op==11) {l={-1,-2,-3};cursor=std::next(l.begin());}
    double real=seed;
    int64_t sum=0;
    auto start=Clock::now();
    switch(op) {
    case 1: for(size_t i=0;i<N;++i) a[key(i)]=int(i);
            for(size_t i=0;i<N;++i) sum+=a[key(i)]; break;
    case 2: for(size_t i=0;i<N;++i) v.push_back(key(i)); break;
    case 3: for(size_t i=0;i<N;++i) l.push_back(key(i)); break;
    case 4: for(size_t i=0;i<N;++i) m[key(i)]=int(i)+1; break;
    case 5: for(size_t i=0;i<N;++i) sum+=!s.contains(key(i)+N); break;
    case 6: for(size_t i=0;i<N;++i) {
        auto pos=text[key(i)&1].find(needle); sum+=pos==std::string::npos?0:pos+1;
    } break;
    case 7: sum=seed; for(size_t i=0;i<N;++i) sum=(sum*1664525+1013904223)%2147483647; break;
    case 8: std::sort(a.begin(),a.end()); break;
    case 9: case 15: copy=a; break;
    case 10: for(size_t i=0;i<N;++i) l.push_front(key(i)); break;
    case 11: for(size_t i=0;i<N;++i) {auto it=l.insert(cursor,key(i)); sum+=*it==key(i);l.erase(it);} break;
    case 12: for(size_t i=0;i<N;++i) collisions[key(i)]=i+1;break;
    case 13: for(size_t i=0;i<N;++i) real=(real+key(i))*0.5;break;
    default: throw std::invalid_argument("operation");
    }
    auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
    size_t j=0;
    if(op==2) for(auto x:v) sum+=x==key(j++);
    if(op==3) for(auto x:l) sum+=x==key(j++);
    if(op==4) for(size_t i=0;i<N;++i) sum+=m.at(key(i))==int(i)+1;
    if(op==8) for(size_t i=0;i<N;++i) sum+=a[i]==int(i);
    if(op==9 || op==15) {copy[0]=-1;for(size_t i=0;i<N;i++) sum+=(a[i]==key(i) && copy[i]==(i?key(i):-1));}
    if(op==10) for(auto x:l) sum+=x==key(N-1-j++);
    if(op==11 && (l.size()!=3 || *cursor!=-2)) throw std::runtime_error("cursor");
    if(op==12) for(size_t i=0;i<N;i++) sum+=collisions.at(key(i))==int(i)+1;
    if(op==13) sum=int64_t(real*1024);
    std::cout<<ns<<' '<<N*(1+(op==1 || op==11))<<' '<<sum<<'\n';
}
int main() {
    int op,n,seed,repeat;
    if(!(std::ifstream("case.input")>>op>>n>>seed>>repeat)) return 1;
    for(int i=0;i<repeat;++i) {
        if(n==1024) sample<1024>(op,seed);
        else if(n==16384) sample<16384>(op,seed); else return 2;
    }
}
