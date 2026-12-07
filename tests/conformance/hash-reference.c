// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include "rapidhash.h"
#include <inttypes.h>
#include <stdio.h>
int main(void) {
    const unsigned char input[]={'H','2',0,'C','l','y','t','h'};
    printf("%" PRIu64,rapidhash(input,sizeof input));
    return 0;
}
