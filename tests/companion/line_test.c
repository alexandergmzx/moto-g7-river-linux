// SPDX-License-Identifier: MIT
// The T-Beam's message code on the PC. Reads bytes from stdin, prints what it accepts.
#include <stdio.h>
#include <string.h>
#include "../../companion/tbeam/main/line.h"
int main(int argc, char **argv) {
    static line_in_t in;
    char out[TEXT_MAX], a[32], b[32];
    int32_t v;
    uint32_t t;
    if (argc > 1 && !strcmp(argv[1], "nmea")) {
        char l[200];
        while (fgets(l, sizeof l, stdin)) {
            l[strcspn(l, "\r\n")] = 0;
            printf("%d", nmea_ok(l));
            if (nmea_field(l, 2, a, sizeof a) && nmea_field(l, 3, b, sizeof b) && nmea_angle(a, b, &v)) printf(" %d", (int)v);
            else printf(" -");
            if (nmea_field(l, 1, a, sizeof a) && nmea_field(l, 9, b, sizeof b) && nmea_time(a, b, &t)) printf(" %u", t);
            else printf(" -");
            printf("\n");
        }
        return 0;
    }
    int c;
    while ((c = getchar()) != EOF) {
        const char *l = line_feed(&in, (char)c);
        if (l && line_make(out, sizeof out, l)) fputs(out, stdout);
    }
    fprintf(stderr, "%u", in.bad);
    return 0;
}
