/* Zusatzkräfte (Relativität, Abplattung) als C-Funktion für REBOUNDs additional_forces.
 *
 * Relativität: erste post-Newtonsche Näherung im Feld der Sonne (Anderson u. a. 1975),
 *   a = GM/(c² r³) [(4 GM/r − v²) r⃗ + 4 (r⃗·v⃗) v⃗],   r⃗, v⃗ relativ zur Sonne.
 * Abplattung: zonale Glieder J₂, J₄ (Formeln siehe physics.py).
 *
 * Gleiche Formeln wie ExtraForces.accelerations in physics.py (die NumPy-Fassung ist Rückfall und
 * Prüfmaßstab; die Tests vergleichen beide). Grund für C: IAS15 ruft die Kräfte etwa 20- bis 30-mal
 * je Schritt auf; mit echten Monden oder einem Satelliten in niedriger Erdbahn sind das Hunderttausende
 * Aufrufe je simuliertem Jahr bzw. Tag – in Python zu langsam.
 *
 * Die Speicherlage von reb_simulation und reb_particle setzt Python (nbx_set_layout) aus REBOUNDs
 * eigenen ctypes-Definitionen; so braucht dieser Code keine REBOUND-Header. Die Konfiguration eines
 * Laufs (welche Körper, welche Koeffizienten) hängt am Feld „extras“ der Simulation.
 *
 * Bauen: tools/build_forces.py (erzeugt _forces.so / .dylib / .dll neben dieser Datei).
 */
#include <math.h>
#include <stddef.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

#define NBX_MAX_TERMS 64

typedef struct {
    long long off_particles, off_n, n_size, off_extras, psize, off_x, off_v, off_ax, off_m;
} nbx_layout;

typedef struct {
    int sun;                       /* Index der Sonne für die Relativität, −1: aus */
    int nterms;
    double c2;                     /* c² in (AE/Tag)² */
    int idx[NBX_MAX_TERMS];        /* abgeplatteter Körper */
    int n[NBX_MAX_TERMS];          /* 2 oder 4 */
    double jrn[NBX_MAX_TERMS];     /* Jₙ Rⁿ in AEⁿ */
    double k[NBX_MAX_TERMS][3];    /* Pol (Einheitsvektor, Ekliptik) */
} nbx_config;

static nbx_layout L;

EXPORT int nbx_version(void) { return 2; }      /* muss zu _C_VERSION in physics.py passen */

EXPORT void nbx_set_layout(long long off_particles, long long off_n, long long n_size, long long off_extras,
                           long long psize, long long off_x, long long off_v, long long off_ax, long long off_m) {
    L.off_particles = off_particles; L.off_n = off_n; L.n_size = n_size; L.off_extras = off_extras;
    L.psize = psize; L.off_x = off_x; L.off_v = off_v; L.off_ax = off_ax; L.off_m = off_m;
}

#define PX(i) ((double*)(P + (size_t)(i) * L.psize + L.off_x))
#define PV(i) ((double*)(P + (size_t)(i) * L.psize + L.off_v))
#define PA(i) ((double*)(P + (size_t)(i) * L.psize + L.off_ax))
#define PM(i) (*(double*)(P + (size_t)(i) * L.psize + L.off_m))

EXPORT void nbx_forces(void* sim) {
    char* s = (char*)sim;
    const nbx_config* c = *(nbx_config**)(s + L.off_extras);
    if (!c) return;
    char* P = *(char**)(s + L.off_particles);
    size_t N = L.n_size == 8 ? *(unsigned long long*)(s + L.off_n) : *(unsigned int*)(s + L.off_n);

    if (c->sun >= 0 && (size_t)c->sun < N) {
        const int si = c->sun;
        const double* xs = PX(si);
        const double* vs = PV(si);
        const double ms = PM(si);
        double back[3] = {0.0, 0.0, 0.0};
        for (size_t i = 0; i < N; i++) {
            if ((int)i == si) continue;
            const double* x = PX(i);
            const double* v = PV(i);
            const double dx = x[0] - xs[0], dy = x[1] - xs[1], dz = x[2] - xs[2];
            const double ux = v[0] - vs[0], uy = v[1] - vs[1], uz = v[2] - vs[2];
            const double r2 = dx * dx + dy * dy + dz * dz;
            const double r = sqrt(r2);
            const double v2 = ux * ux + uy * uy + uz * uz;
            const double rv = dx * ux + dy * uy + dz * uz;
            const double q = ms / (c->c2 * r * r2);
            const double fr = q * (4.0 * ms / r - v2), fv = q * 4.0 * rv;
            const double ax = fr * dx + fv * ux, ay = fr * dy + fv * uy, az = fr * dz + fv * uz;
            double* a = PA(i);
            a[0] += ax; a[1] += ay; a[2] += az;
            const double m = PM(i);
            back[0] += m * ax; back[1] += m * ay; back[2] += m * az;
        }
        if (ms > 0.0) {
            double* a = PA(si);
            a[0] -= back[0] / ms; a[1] -= back[1] / ms; a[2] -= back[2] / ms;
        }
    }

    for (int t = 0; t < c->nterms; t++) {
        const int bi = c->idx[t];
        if ((size_t)bi >= N) continue;
        const int n = c->n[t];
        const double* xb = PX(bi);
        const double mb = PM(bi);
        const double cf = mb * c->jrn[t];
        const double kx = c->k[t][0], ky = c->k[t][1], kz = c->k[t][2];
        double back[3] = {0.0, 0.0, 0.0};
        for (size_t i = 0; i < N; i++) {
            if ((int)i == bi) continue;
            const double* x = PX(i);
            const double dx = x[0] - xb[0], dy = x[1] - xb[1], dz = x[2] - xb[2];
            const double d2 = dx * dx + dy * dy + dz * dz;
            const double d = sqrt(d2);
            const double rx = dx / d, ry = dy / d, rz = dz / d;
            const double u = rx * kx + ry * ky + rz * kz, u2 = u * u;
            double p, dp, dn;
            if (n == 2) {
                p = 1.5 * u2 - 0.5; dp = 3.0 * u; dn = d2 * d2;
            } else {
                p = (35.0 * u2 * u2 - 30.0 * u2 + 3.0) / 8.0; dp = (140.0 * u2 * u - 60.0 * u) / 8.0; dn = d2 * d2 * d2;
            }
            const double q = cf / dn;
            const double ax = q * ((n + 1) * p * rx - dp * (kx - u * rx));
            const double ay = q * ((n + 1) * p * ry - dp * (ky - u * ry));
            const double az = q * ((n + 1) * p * rz - dp * (kz - u * rz));
            double* a = PA(i);
            a[0] += ax; a[1] += ay; a[2] += az;
            const double m = PM(i);
            back[0] += m * ax; back[1] += m * ay; back[2] += m * az;
        }
        if (mb > 0.0) {
            double* a = PA(bi);
            a[0] -= back[0] / mb; a[1] -= back[1] / mb; a[2] -= back[2] / mb;
        }
    }
}
