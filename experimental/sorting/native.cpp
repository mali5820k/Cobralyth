// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (sort-libstdcxx): Installed libstdc++ std::sort templates; no Clyth translation
// See ExternalLicenses.json for revisions, original notices and license texts.
// Independent benchmark driver. std::sort is the installed libstdc++ introsort.
#include <algorithm>
#include <array>
#include <bit>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <stdexcept>
#include <string_view>
#include <type_traits>
#include <vector>
#ifdef HANDLE_CONTROL
extern "C" void handle_sort(const void**,size_t,unsigned,unsigned);
#endif
extern "C" void rust_sort(void*,size_t,unsigned,unsigned);
extern "C" void quadsort_prim(void*,size_t,size_t);
extern "C" void quadsort_size(void*,size_t,size_t,int(*)(const void*,const void*));
#ifdef ALLOCATION_AUDIT
extern "C" void audit_start();
extern "C" void audit_finish();
#endif
struct Row { int32_t key; uint32_t id; uint64_t payload[2]; };
struct Text { const unsigned char* bytes; uint32_t len,id; };
static_assert(sizeof(Row)==24 && sizeof(Text)==16);
static int compare(const Row& a,const Row& b) { return (a.key>b.key)-(a.key<b.key); }
static int compare(const Text& a,const Text& b) {
    int c=std::memcmp(a.bytes,b.bytes,std::min(a.len,b.len));
    return c ? c : (a.len>b.len)-(a.len<b.len);
}
template<class T> static int indirect(const void* a,const void* b) {
    const T *x,*y;
    std::memcpy(&x,a,sizeof(x)); std::memcpy(&y,b,sizeof(y));
    return compare(*x,*y);
}
static std::vector<int32_t> read_file(const char* name) {
    std::ifstream f(name,std::ios::binary|std::ios::ate);
    if (!f || f.tellg()<=0 || f.tellg()%4) throw std::runtime_error(name);
    std::vector<int32_t> v(static_cast<size_t>(f.tellg())/4);
    f.seekg(0); if (!f.read(reinterpret_cast<char*>(v.data()),v.size()*4)) throw std::runtime_error(name);
    return v;
}
template<class T> void run(const std::vector<T>& input,const std::vector<int32_t>& expected,
                           const std::vector<int32_t>& keys,unsigned kind,unsigned mode,int repeats) {
    for(int i=0;i<repeats;i++) {
        auto a=input;
#ifdef HANDLE_CONTROL
        std::vector<const void*> handles;
        for(const auto& item:input) handles.push_back(&item);
#endif
#ifdef ALLOCATION_AUDIT
        audit_start();
#endif
        auto start=std::chrono::steady_clock::now();
#ifdef HANDLE_CONTROL
        handle_sort(handles.data(),handles.size(),kind,mode);
#else
        if(mode<3) rust_sort(a.data(),a.size(),kind,mode);
        else if(mode==3) {
            if constexpr(std::is_same_v<T,int32_t>) quadsort_prim(a.data(),a.size(),4);
            else quadsort_size(a.data(),a.size(),sizeof(T),indirect<T>);
        } else {
            if constexpr(std::is_same_v<T,int32_t>) std::sort(a.begin(),a.end());
            else std::sort(a.begin(),a.end(),[](auto& x,auto& y){return compare(x,y)<0;});
        }
#endif
        auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-start).count();
#ifdef ALLOCATION_AUDIT
        audit_finish();
#endif
#ifdef HANDLE_CONTROL
        for(size_t j=0;j<handles.size();++j) a[j]=*static_cast<const T*>(handles[j]);
#endif
        std::vector<bool> seen(a.size());
        for(size_t j=0;j<a.size();j++) {
            if constexpr(std::is_same_v<T,int32_t>) {
                if(a[j]!=expected[j]) throw std::runtime_error("integer mismatch");
            } else {
                auto id=a[j].id;
                if(id>=a.size() || seen[id] || keys[id]!=expected[j] ||
                   std::memcmp(&input[id],&a[j],sizeof(T))) throw std::runtime_error("payload mismatch");
                seen[id]=true;
                if(j && (compare(a[j-1],a[j])>0 ||
                    ((mode==0 || mode==1 || mode==3) && expected[j-1]==expected[j] && a[j-1].id>=id)))
                    throw std::runtime_error("order mismatch");
            }
        }
        std::printf("%lld\n",static_cast<long long>(ns));
    }
}
int main(int argc,char** argv) {
    if(argc!=4)return 2;
    auto keys=read_file("keys.bin"), expected=read_file("expected.bin");
    if(keys.size()!=expected.size())return 2;
    int kind=std::stoi(argv[1]),mode=std::stoi(argv[2]), reps=std::stoi(argv[3]);
    if(kind==0) run(keys,expected,keys,kind,mode,reps);
    else if(kind==1) {
        std::vector<Row> rows;
        for(size_t i=0;i<keys.size();i++) rows.push_back({keys[i],uint32_t(i),{~uint64_t(i),uint64_t(i)*937}});
        run(rows,expected,keys,kind,mode,reps);
    } else {
        std::vector<std::array<unsigned char,16>> bytes(keys.size());
        std::vector<Text> text;
        for(size_t i=0;i<keys.size();i++) {
            uint32_t k=std::bit_cast<uint32_t>(keys[i])^0x80000000u;
            auto& s=bytes[i]; s[0]='a'; s[1]=0; s[2]='k';
            for(int j=0;j<4;j++) s[3+j]=k>>(24-j*8);
            text.push_back({s.data(),7+(k%9),uint32_t(i)});
        }
        run(text,expected,keys,kind,mode,reps);
    }
}
