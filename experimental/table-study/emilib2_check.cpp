// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Reduction of the failed aligned-key control. It uses the unmodified emilib2 header.
#include <cstdint>
#include <iostream>
#include <emilib/emihmap2.hpp>
int main(){
    emilib2::HashMap<int32_t,int32_t> held;
    for(int i=0;i<16384;++i){
        auto key=static_cast<int32_t>(static_cast<uint32_t>(i)*65536+17);
        held.insert_or_assign(key,i+1);
        auto current=held.find(key);
        if(current==held.end() || current->second!=i+1){
            std::cout<<"first failing insertion ordinal "<<i+1<<" key "<<key<<" size "<<held.size()<<" capacity "<<held.bucket_count()<<"\n"; return 1;
        }
        if((i+1)%256==0){
            for(int j=0;j<=i;++j){
                auto previous=static_cast<int32_t>(static_cast<uint32_t>(j)*65536+17);
                auto found=held.find(previous);
                if(found==held.end() || found->second!=j+1){
                    std::cout<<"missing existing key at prefix "<<i+1<<" original ordinal "<<j+1<<" key "<<previous<<" size "<<held.size()<<" capacity "<<held.bucket_count()<<"\n"; return 2;
                }
            }
        }
    }
}
