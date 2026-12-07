// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (tables-unordered-dense): Native dense and segmented Map/Set controls and the public integer hash functor in separately labeled emhash-family controls.
// Provenance (tables-boost-unordered): Native flat and node Map/Set API controls.
// Provenance (tables-emilib2): Native emilib2 Map and Set controls.
// Provenance (tables-emhash8): Native emhash8 dense-pairs Map and Set controls.
// Provenance (tables-abseil): Native Abseil flat_hash_map and flat_hash_set controls.
// See ExternalLicenses.json for revisions, original notices and license texts.
// Benchmark clients only. No container implementation code is incorporated.
#pragma once
#include <unordered_map>
#include <unordered_set>
#if PROVIDER == 1
#include <boost/unordered/unordered_flat_map.hpp>
#include <boost/unordered/unordered_flat_set.hpp>
template<class K,class V> using Map=boost::unordered_flat_map<K,V>;
template<class K,class H> using Set=boost::unordered_flat_set<K,H>;
#elif PROVIDER == 2
#include <boost/unordered/unordered_node_map.hpp>
#include <boost/unordered/unordered_node_set.hpp>
template<class K,class V> using Map=boost::unordered_node_map<K,V>;
template<class K,class H> using Set=boost::unordered_node_set<K,H>;
#elif PROVIDER == 3 || PROVIDER == 4
#include "unordered_dense.h"
#if PROVIDER == 3
template<class K,class V> using Map=ankerl::unordered_dense::map<K,V>;
template<class K,class H> using Set=ankerl::unordered_dense::set<K,H>;
#else
template<class K,class V> using Map=ankerl::unordered_dense::segmented_map<K,V>;
template<class K,class H> using Set=ankerl::unordered_dense::segmented_set<K,H>;
#endif
#elif PROVIDER == 5
#include <emilib/emihmap2.hpp>
#include <emilib/emihset2.hpp>
template<class K,class V> using Map=emilib2::HashMap<K,V>;
template<class K,class H> using Set=emilib2::HashSet<K,H>;
#elif PROVIDER == 6
#include <emhash/hash_table8.hpp>
#include <emhash/hash_set8.hpp>
template<class K,class V> using Map=emhash8::HashMap<K,V>;
template<class K,class H> using Set=emhash8::HashSet<K,H>;
#elif PROVIDER == 8 || PROVIDER == 9
#include "unordered_dense.h"
#if PROVIDER == 8
#include <emilib/emihmap2.hpp>
#include <emilib/emihset2.hpp>
namespace tested_provider = emilib2;
#else
#include <emhash/hash_table8.hpp>
#include <emhash/hash_set8.hpp>
namespace tested_provider = emhash8;
#endif
template<class K,class V> using Map=tested_provider::HashMap<K,V,ankerl::unordered_dense::hash<K>>;
template<class K,class H> using Set=tested_provider::HashSet<K,H>;
#elif PROVIDER == 7
#include <absl/container/flat_hash_map.h>
#include <absl/container/flat_hash_set.h>
template<class K,class V> using Map=absl::flat_hash_map<K,V>;
template<class K,class H> using Set=absl::flat_hash_set<K,H>;
#else
template<class K,class V> using Map=std::unordered_map<K,V>;
template<class K,class H> using Set=std::unordered_set<K,H>;
#endif

#if PROVIDER == 8 || PROVIDER == 9
using ScalarSet=Set<int32_t,ankerl::unordered_dense::hash<int32_t>>;
#elif PROVIDER == 7
using ScalarSet=absl::flat_hash_set<int32_t>;
#elif PROVIDER == 3
using ScalarSet=ankerl::unordered_dense::set<int32_t>;
#elif PROVIDER == 4
using ScalarSet=ankerl::unordered_dense::segmented_set<int32_t>;
#elif PROVIDER == 1
using ScalarSet=boost::unordered_flat_set<int32_t>;
#elif PROVIDER == 2
using ScalarSet=boost::unordered_node_set<int32_t>;
#else
using ScalarSet=Set<int32_t,std::hash<int32_t>>;
#endif
