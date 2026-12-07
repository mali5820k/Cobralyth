// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (tables-boost-unordered): Native Boost flat Map benchmark API client using shared 64-bit key inputs.
// See ExternalLicenses.json for revisions, original notices and license texts.
#include <chrono>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <unordered_map>
#include <vector>
#if PROVIDER
#include <boost/unordered/unordered_flat_map.hpp>
template<class K,class V> using Map=boost::unordered_flat_map<K,V>;
#else
template<class K,class V> using Map=std::unordered_map<K,V>;
#endif
using Clock=std::chrono::steady_clock;
struct Item { int64_t id; std::string bytes; };
void sample(const char* name, Clock::time_point start, int n, int count) {
    auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
    std::cout<<name<<' '<<elapsed<<' '<<n<<' '<<count<<'\n';
}
int main(){
    std::ifstream input("keys64.bin",std::ios::binary|std::ios::ate);
    if(!input || input.tellg()<=0 || input.tellg()%8!=0)return 1;
    int n=input.tellg()/8; input.seekg(0);std::vector<int64_t> keys(n);
    if(!input.read(reinterpret_cast<char*>(keys.data()),n*8))return 1;
    Map<int64_t,Item> m;m.reserve(n);Item item{0,std::string(32,'r')};item.bytes[12]=0;
    auto t=Clock::now();
    for(int i=0;i<n;++i){item.id=i;m.insert_or_assign(keys[i],item);}sample("insert",t,n,m.size());
    t=Clock::now();auto copy=m;sample("copy",t,n,copy.size());
    int hits=0;t=Clock::now();
    for(int i=0;i<n;++i){Item v=copy.at(keys[i]);hits+=v.id==i && v.bytes[12]==0;}sample("sequence",t,n,hits);
    hits=0;t=Clock::now();
    for(int i=0;i<n;++i){int idx=(int64_t(i)*40503)&(n-1);Item v=copy.at(keys[idx]);hits+=v.id==idx && v.bytes[12]==0;}sample("permutation",t,n,hits);
    t=Clock::now();for(int i=0;i<n;++i){item.id=n+i;copy.insert_or_assign(keys[i],item);}sample("replace",t,n,copy.size());
    Item detached=std::move(copy.at(keys[0]));copy.erase(keys[0]);detached.bytes[12]='x';
    if(detached.id!=n || m.at(keys[0]).bytes[12]!=0)return 2;
    hits=0;t=Clock::now();for(int i=1;i<n;++i)hits+=copy.erase(keys[i]);sample("erase",t,n-1,hits);
    return !copy.empty();
}
