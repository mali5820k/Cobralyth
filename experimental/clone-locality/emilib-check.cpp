// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (tables-emilib2): Native API reproducer for lookup after insertion of upper-bit keys.
// See ExternalLicenses.json for revisions, original notices and license texts.
// Native API client. Checks the original table before constructing a clone.
#include <emilib/emihmap2.hpp>
#include <cstdint>
#include <cstdio>
#include <string>

struct Item { int64_t id; std::string bytes; };

int main() {
    constexpr int size = 65536;
    emilib2::HashMap<int64_t,Item> source;
    source.reserve(size);
    auto key = [](int i) { return static_cast<int64_t>((static_cast<uint64_t>(i) << 32) | 0x80000000000000a0ULL); };
    Item item{0, std::string(32, 'r')};
    item.bytes[12] = 0;
    for (int i = 0; i < size; ++i) {
        item.id = i;
        source.insert_or_assign(key(i), item);
        auto it = source.find(key(i));
        if (it == source.end() || it->second.id != i) {
            std::printf("insert %d size %zu key %llx capacity %zu\n", i+1, size_t(source.size()),
                        static_cast<unsigned long long>(key(i)), size_t(source.bucket_count()));
            return 1;
        }
    }
    auto check = [&](auto const& table, char const* phase) {
        for (int i = 0; i < size; ++i) {
            auto it = table.find(key(i));
            if (it == table.end() || it->second.id != i || it->second.bytes != item.bytes) {
                std::printf("%s ordinal %d key %llx\n", phase, i+1, static_cast<unsigned long long>(key(i)));
                return false;
            }
        }
        return true;
    };
    if (!check(source, "original")) return 2;
    auto copy = source;
    return check(copy, "clone") ? 0 : 3;
}
