/* gridflow.c: the value of l5_leg_check.min_cut() for legprobe.py. The maximum flow from the cells src to the cells dst over a pour's grid
   (m: 1 where copper), one unit per shared cell edge either way, stopped at cap. Shortest augmenting paths; flow per directed edge in f, as the
   gate's own solver keeps it. used (may be null) gets 1 at every cell a unit of the flow found runs through.
   cc -O2 -shared -o gridflow.dylib gridflow.c */
#include <stdlib.h>
#include <string.h>

int gridflow(int nx, int ny, const unsigned char *m, const int *src, int nsrc, const int *dst, int ndst, int cap, unsigned char *used) {
    int n = nx * ny, off[4] = {1, -1, nx, -nx}, rev[4] = {1, 0, 3, 2}, flow = 0, i, d, u, v;
    unsigned char *f = calloc(4 * (size_t)n, 1), *isdst = calloc(n, 1), *par = malloc(n);      /* par: 0 not reached, 5 a source cell, else 1 + the direction it was reached by */
    int *q = malloc(n * sizeof(int));
    for (i = 0; i < ndst; i++) isdst[dst[i]] = 1;
    while (flow < cap) {
        int head = 0, tail = 0, hit = -1;
        memset(par, 0, n);
        for (i = 0; i < nsrc; i++) if (!par[src[i]]) { par[src[i]] = 5; q[tail++] = src[i]; }
        while (head < tail) {
            u = q[head++];
            if (isdst[u]) { hit = u; break; }
            for (d = 0; d < 4; d++) {
                v = u + off[d];
                if (v < 0 || v >= n || !m[v] || par[v] || (d < 2 && v / nx != u / nx)) continue;
                if (1 - f[(size_t)d * n + u] + f[(size_t)rev[d] * n + v] <= 0) continue;
                par[v] = d + 1; q[tail++] = v;
            }
        }
        if (hit < 0) break;
        for (v = hit; par[v] != 5; v = u) {
            d = par[v] - 1; u = v - off[d];
            if (f[(size_t)rev[d] * n + v]) f[(size_t)rev[d] * n + v] = 0; else f[(size_t)d * n + u] = 1;
        }
        flow++;
    }
    if (used) {
        memset(used, 0, n);
        for (d = 0; d < 4; d++) for (u = 0; u < n; u++) if (f[(size_t)d * n + u]) { used[u] = 1; used[u + off[d]] = 1; }
    }
    free(f); free(isdst); free(par); free(q);
    return flow;
}
