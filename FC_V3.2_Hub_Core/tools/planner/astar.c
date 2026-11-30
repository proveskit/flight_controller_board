// astar.c: A* on a 3-layer grid with 8 directions, 45-degree turns only, a turn being a jump of MINRUN cells.
// State = ((l*ny + j)*nx + i)*9 + d, d 0..7 direction of travel, 8 = none (start or just after a via).
// blocked[l][j*nx+i] != 0: no track centre there. mult[l][...]: cost factor per mm. viaok[...] != 0: via allowed;
// viacost[...]: cost of a via there. goal[l][...]: bit mask of arrival directions that end the search (bit d; 0x100 for none); bit 0x200 marks a
// land (the inside of a pad or a via of the net): only there may a piece be shorter than MINRUN, so a jump ends early at a goal only on a land and a
// search that starts off a land (with no direction, or straight on from a stub's end) lays MINRUN cells first. A new via is a land.
// starts: n rows of (l, i, j, d, cost*1000). Returns the number of path states written to out (from goal back to start), 0 if no way.
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdint.h>
typedef struct { float f; int32_t s; } H;
static H *heap; static long hn, hcap;
static void push(float f, int32_t s) {
    if (hn == hcap) { hcap *= 2; heap = realloc(heap, hcap * sizeof(H)); }
    long i = hn++;
    while (i > 0) { long p = (i - 1) / 2; if (heap[p].f <= f) break; heap[i] = heap[p]; i = p; }
    heap[i].f = f; heap[i].s = s;
}
static H pop(void) {
    H top = heap[0], last = heap[--hn]; long i = 0;
    for (;;) { long c = 2 * i + 1; if (c >= hn) break; if (c + 1 < hn && heap[c + 1].f < heap[c].f) c++; if (last.f <= heap[c].f) break; heap[i] = heap[c]; i = c; }
    heap[i] = last; return top;
}
static const int DX[8] = {1, 1, 0, -1, -1, -1, 0, 1}, DY[8] = {0, 1, 1, 1, 0, -1, -1, -1};
long search(int nx, int ny, const uint8_t *blocked, const float *mult, const uint8_t *viaok, const float *viacost, const uint16_t *goal, const uint8_t *app,
            const int32_t *starts, int nstart, const float *lc, float step, float turn, int minrun, float hmin,
            int gx0, int gy0, int gx1, int gy1, long maxpops, int32_t *out, long outcap, float *cost_out) {
    long N = (long)nx * ny, NS = N * 3 * 9;
    float *g = malloc(NS * sizeof(float)); int32_t *par = malloc(NS * sizeof(int32_t));
    if (!g || !par) return -1;
    for (long k = 0; k < NS; k++) { g[k] = 1e30f; par[k] = -1; }
    hcap = 1 << 20; hn = 0; heap = malloc(hcap * sizeof(H));
#define HEUR(i, j) ({ int ddx = (i) < gx0 ? gx0 - (i) : ((i) > gx1 ? (i) - gx1 : 0), ddy = (j) < gy0 ? gy0 - (j) : ((j) > gy1 ? (j) - gy1 : 0); \
                      int mn = ddx < ddy ? ddx : ddy, mx = ddx < ddy ? ddy : ddx; (mx + 0.41421356f * mn) * step * hmin; })
    for (int k = 0; k < nstart; k++) {
        int l = starts[5 * k], i = starts[5 * k + 1], j = starts[5 * k + 2], d = starts[5 * k + 3]; float c = starts[5 * k + 4] / 1000.0f;
        long s = (((long)l * ny + j) * nx + i) * 9 + d;
        if (c < g[s]) { g[s] = c; push(c + HEUR(i, j), (int32_t)s); }
    }
    long pops = 0, end = -1;
    while (hn > 0) {
        H h = pop(); long s = h.s; int d = s % 9; long cell = s / 9; int i = cell % nx; long r = cell / nx; int j = r % ny, l = r / ny;
        float c = g[s];
        if (h.f > c + HEUR(i, j) + 1e-4f) continue;
        if (goal[(long)l * N + (long)j * nx + i] & (1 << d)) { end = s; break; }
        if (++pops > maxpops) break;
        const uint8_t *bl = blocked + (long)l * N; const float *ml = mult + (long)l * N; const uint8_t *al = app + (long)l * N;
        for (int k = 0; k < 8; k++) {
            int run = (par[s] < 0 && !(goal[(long)l * N + (long)j * nx + i] & 0x200)) ? minrun : 1; float tc = 0;      // the first move off a start that is no land: a full run, straight on from a stub's end too
            if (d < 8) { int df = (k - d + 8) % 8; if (df == 1 || df == 7) { run = minrun; tc = turn; } else if (df != 0) continue; }
            int a = i, e = j; float cc = c + tc; int ok = 1; float sl = step * ((DX[k] && DY[k]) ? 1.41421356f : 1.0f) * lc[l];
            for (int q = 0; q < run; q++) {
                a += DX[k]; e += DY[k];
                if (a < 0 || e < 0 || a >= nx || e >= ny || (bl[(long)e * nx + a] && !(al[(long)e * nx + a] & (1 << k)))) { ok = 0; break; }
                cc += sl * ml[(long)e * nx + a];
                if (q < run - 1 && (goal[(long)l * N + (long)e * nx + a] & (1 << k)) && (goal[(long)l * N + (long)e * nx + a] & 0x200)) break;      // a goal on a land ends the jump there
            }
            if (!ok) continue;
            long s2 = (((long)l * ny + e) * nx + a) * 9 + k;
            if (cc < g[s2] - 1e-6f) { g[s2] = cc; par[s2] = (int32_t)s; push(cc + HEUR(a, e), (int32_t)s2); }
        }
        long ci = (long)j * nx + i;
        if (viaok[ci]) for (int l2 = 0; l2 < 3; l2++) {
            if (l2 == l || (blocked[(long)l2 * N + ci] && !(goal[(long)l2 * N + ci] & 0x100))) continue;
            long s2 = (((long)l2 * ny + j) * nx + i) * 9 + 8; float cc = c + viacost[ci];
            if (cc < g[s2] - 1e-6f) { g[s2] = cc; par[s2] = (int32_t)s; push(cc + HEUR(i, j), (int32_t)s2); }
        }
    }
    long n = 0;
    if (end >= 0) { *cost_out = g[end]; for (long s = end; s >= 0 && n < outcap; s = par[s]) out[n++] = (int32_t)s; }
    free(g); free(par); free(heap);
    return end >= 0 ? n : (pops > maxpops ? -2 : 0);
}
