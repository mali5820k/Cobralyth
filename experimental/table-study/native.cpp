// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (tables-unordered-dense): v4.8.1 map/set unchanged; build-only dependency
// Provenance (tables-boost-unordered): boost::unordered_flat_map/set native controls
// Provenance (tables-emilib2): emilib2::HashMap and HashSet (emihmap2.hpp/emihset2.hpp); build-only native controls
// See ExternalLicenses.json for revisions, original notices and license texts.
// Benchmark client. The selected upstream headers are external controls.
#include <cassert>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#if PROVIDER == 1
#include <boost/unordered/unordered_flat_map.hpp>
#include <boost/unordered/unordered_flat_set.hpp>
using Map = boost::unordered_flat_map<int32_t,int32_t>;
using Set = boost::unordered_flat_set<int32_t>;
#elif PROVIDER == 2
#include "unordered_dense.h"
using Map = ankerl::unordered_dense::map<int32_t,int32_t>;
using Set = ankerl::unordered_dense::set<int32_t>;
#elif PROVIDER == 3
#include <emilib/emihmap2.hpp>
using Map = emilib2::HashMap<int32_t,int32_t>;
#elif PROVIDER == 4
#include <emilib/emihset2.hpp>
using Set = emilib2::HashSet<int32_t>;
#else
using Map = std::unordered_map<int32_t,int32_t>;
using Set = std::unordered_set<int32_t>;
#endif
int main() {
    std::ifstream f("keys.bin",std::ios::binary|std::ios::ate);
    auto bytes=f.tellg();
    if(bytes<=0 || bytes%8!=0) return 1;
    std::vector<int32_t> keys(static_cast<size_t>(bytes)/4);
    f.seekg(0); if(!f.read(reinterpret_cast<char*>(keys.data()),bytes)) return 1;
    const int n=static_cast<int>(keys.size()/2);
    auto now=[] {return std::chrono::steady_clock::now();};
    std::vector<int64_t> durations;
    auto timed=[&](auto&& op) {
        auto start=now(); op();
        durations.push_back(std::chrono::duration_cast<std::chrono::nanoseconds>(now()-start).count());
    };
#if PROVIDER != 4
    Map map; int64_t sum=0; int misses=0, removed=0;
    timed([&]{for(int i=0;i<n;++i)map.insert_or_assign(keys[i],i);});
    timed([&]{for(int i=0;i<n;++i)map.insert_or_assign(keys[i],i+1);});
    timed([&]{for(int i=0;i<n;++i){auto it=map.find(keys[i]); if(it==map.end()) {std::cerr<<"missing hit at "<<i<<" key "<<keys[i]<<"\n";std::exit(2);} sum+=it->second;}});
    timed([&]{for(int i=0;i<n;++i)misses+=map.find(keys[n+i])==map.end();});
    if(map.size()!=size_t(n)||misses!=n||sum!=int64_t(n)*(n+1)/2){std::cerr<<"size "<<map.size()<<" hitsum "<<sum<<" misses "<<misses<<" n "<<n<<"\n";return 2;}
    for(int i=0;i<n;++i)if(map.find(keys[i])->second!=i+1)return 3;
    timed([&]{for(int i=0;i<n;++i)removed+=map.erase(keys[i]);});
    if(!map.empty()||removed!=n)return 4;
#endif
#if PROVIDER != 3
    Set set; int added=0,hits=0,absent=0,erased=0;
    timed([&]{for(int i=0;i<n;++i)added+=set.insert(keys[i]).second;});
    timed([&]{for(int i=0;i<n;++i)hits+=set.find(keys[i])!=set.end();});
    timed([&]{for(int i=0;i<n;++i)absent+=set.find(keys[i+n])==set.end();});
    timed([&]{for(int i=0;i<n;++i)erased+=set.erase(keys[i]);});
    if(!set.empty()||added!=n||hits!=n||absent!=n||erased!=n)return 5;
#endif
    for(auto ns:durations)std::cout<<ns<<' '<<n<<'\n';
}
