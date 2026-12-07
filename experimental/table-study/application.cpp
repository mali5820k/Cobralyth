// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (tables-boost-unordered): Native Boost flat Map/Set benchmark API client; it contains no translated Boost implementation.
// See ExternalLicenses.json for revisions, original notices and license texts.
// Benchmark client of the system C++ library or pinned Boost.Unordered BSL-1.0.
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#if PROVIDER == 1
#include <boost/unordered/unordered_flat_map.hpp>
#include <boost/unordered/unordered_flat_set.hpp>
template<class K,class V> using Map=boost::unordered_flat_map<K,V>;
template<class K,class H> using Set=boost::unordered_flat_set<K,H>;
#else
template<class K,class V> using Map=std::unordered_map<K,V>;
template<class K,class H> using Set=std::unordered_set<K,H>;
#endif

bool wordStart(unsigned char c) {
    return (c>='A' && c<='Z') || (c>='a' && c<='z') || c=='_';
}
int families() {
    std::ifstream input("source-index.input",std::ios::binary|std::ios::ate);
    if (!input) return 2;
    auto length=input.tellg(); if(length<0)return 2;
    std::string source(static_cast<size_t>(length),'\0');
    input.seekg(0); if(!input.read(source.data(),length))return 2;
    Map<std::string,int> index;
    std::vector<std::string> names;
    std::vector<int> counts;
    for (size_t i=0;i<source.size();) {
        if (!wordStart(source[i])) {++i;continue;}
        const auto start=i++;
        while (i<source.size() && (wordStart(source[i]) || (source[i]>='0' && source[i]<='9'))) ++i;
        std::string word=source.substr(start,i-start), folded=word;
        for (char& c:folded) {
            if (c>='A' && c<='Z') c+=32;
            if (c>='0' && c<='9') c='#';
        }
        const auto result=index.try_emplace(folded,names.size());
        if (result.second) { names.push_back(std::move(word)); counts.push_back(1); }
        else ++counts[result.first->second];
    }
    for (size_t i=0;i<names.size();++i) std::cout<<names[i]<<' '<<counts[i]<<'\n';
    return 0;
}
struct Key {
    int64_t id=0;
    std::string bytes;
    bool operator==(const Key& k) const { return id==k.id && bytes==k.bytes; }
};
struct Hash { size_t operator()(const Key& k) const {return std::hash<int64_t>{}(k.id);} };
using Clock=std::chrono::steady_clock;
void report(const char* op,Clock::time_point start,int n,int check) {
    std::cout<<op<<' '<<std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count()
             <<' '<<n<<' '<<check<<'\n';
}
int records() {
    constexpr int n=262144;
    Key key{0,std::string(32,'r')}; key.bytes[12]=0;
    Set<Key,Hash> set; set.reserve(n);
    auto t=Clock::now();
    for(int i=0;i<n;++i) {key.id=i;if(!set.insert(key).second)return 1;}
    report("insert",t,n,set.size());
    t=Clock::now();auto copy=set; report("copy",t,n,copy.size());
    t=Clock::now();int hits=0;
    for(int i=0;i<2*n;++i) {key.id=(static_cast<int64_t>(i)*40503)&(2*n-1);hits+=copy.count(key);}
    report("mixed",t,2*n,hits);
    key.id=0; if(!copy.count(key))return 2;
    key.bytes[13]='x';if(copy.count(key))return 3;key.bytes[13]='r';
    t=Clock::now();int removed=0;
    for(int i=0;i<n;++i) {key.id=i;removed+=copy.erase(key);}
    report("remove",t,n,removed);
    if(!copy.empty() || set.size()!=n || !set.count(key))return 4;
    copy.clear();set.clear();
    Map<int64_t,Key> map;map.reserve(n);
    t=Clock::now();
    for(int i=0;i<n;++i) {key.id=i;map.insert_or_assign(key.id,key);}
    report("map_insert",t,n,map.size());
    t=Clock::now();auto clone=map;report("map_copy",t,n,clone.size());
    t=Clock::now();hits=0;
    for(int i=0;i<n;++i) {Key value=clone.at(i); hits+=value.id==i && value.bytes[12]==0;}
    report("map_get_copy",t,n,hits);
    Key changed=std::move(clone.at(0));clone.erase(0);changed.bytes[0]='x';
    return hits!=n || map.at(0).bytes[0]!='r';
}
int iteration() {
    constexpr int64_t n=65536;Map<int64_t,int64_t> map;Set<int64_t,std::hash<int64_t>> set;
    for(int64_t i=0;i<n;++i){map.emplace(i,i);set.insert(i);}
    const int64_t expected=n*(n-1)/2;
    auto t=Clock::now();int64_t sum=0;
    for(auto const& entry:map)sum+=entry.second;
    if(sum!=expected)return 1;
    report("map_iter",t,n,n);
    t=Clock::now();sum=0;
    for(auto key:set)sum+=key;
    if(sum!=expected)return 1;
    report("set_iter",t,n,n);return 0;
}
int main(int argc,char** argv) {
    std::ios::sync_with_stdio(false);
    std::string mode=argc==2?argv[1]:"families";
    if(mode=="families")return families();
    if(mode=="records")return records();
    return mode=="iteration"?iteration():2;
}
