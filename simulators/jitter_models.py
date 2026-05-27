"""
Jitter distribution models for RTT decomposition.

Fitting methods with a consistent interface:
- Simple lognormal (3 params)
- Lognormal + Gamma mixture (6 params)
- Lognormal + GPD spliced (6 params + threshold hyperparameter)
- Proper LN+GPD EVT splice (4 params + threshold, continuous PDF)
- Gamma+GPD EVT splice (4 params + threshold, continuous PDF)
- Weibull+GPD EVT splice (4 params + threshold, continuous PDF)
"""

import numpy as np
import scipy.stats as st
from scipy.optimize import minimize


class LognormGammaMixture:
    """Lognormal + Gamma mixture: pdf(x) = w*lognorm(x) + (1-w)*gamma(x)

    Parameters: (w, sigma_ln, loc_ln, scale_ln, shape_gamma, scale_gamma)
    - w: mixing weight for lognormal (0 < w < 1)
    - sigma_ln, loc_ln, scale_ln: scipy lognorm parameters
    - shape_gamma, scale_gamma: gamma shape (a) and scale, loc fixed at 0
    """

    def __init__(self, w, sigma_ln, loc_ln, scale_ln, shape_gamma, scale_gamma):
        self.w = w
        self.sigma_ln = sigma_ln
        self.loc_ln = loc_ln
        self.scale_ln = scale_ln
        self.shape_gamma = shape_gamma
        self.scale_gamma = scale_gamma

    @property
    def params(self):
        return (self.w, self.sigma_ln, self.loc_ln, self.scale_ln,
                self.shape_gamma, self.scale_gamma)

    @property
    def n_params(self):
        return 6

    def pdf(self, x):
        x = np.asarray(x, dtype=float)
        return (self.w * st.lognorm.pdf(x, self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln) +
                (1 - self.w) * st.gamma.pdf(x, self.shape_gamma, scale=self.scale_gamma))

    def logpdf(self, x):
        x = np.asarray(x, dtype=float)
        log_comp1 = np.log(self.w) + st.lognorm.logpdf(x, self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln)
        log_comp2 = np.log(1 - self.w) + st.gamma.logpdf(x, self.shape_gamma, scale=self.scale_gamma)
        return np.logaddexp(log_comp1, log_comp2)

    def cdf(self, x):
        x = np.asarray(x, dtype=float)
        return (self.w * st.lognorm.cdf(x, self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln) +
                (1 - self.w) * st.gamma.cdf(x, self.shape_gamma, scale=self.scale_gamma))

    def rvs(self, size=1, random_state=None):
        rng = np.random.default_rng(random_state)
        component = rng.binomial(1, 1 - self.w, size=size)  # 0=lognorm, 1=gamma
        ln_samples = st.lognorm.rvs(self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln,
                                     size=size, random_state=rng)
        g_samples = st.gamma.rvs(self.shape_gamma, scale=self.scale_gamma,
                                  size=size, random_state=rng)
        return np.where(component == 0, ln_samples, g_samples)

    def aic(self, data):
        ll = np.sum(self.logpdf(data))
        return 2 * self.n_params - 2 * ll

    def ks_test(self, data):
        return st.kstest(data, self.cdf)

    def __repr__(self):
        return (f"LognormGammaMixture(w={self.w:.4f}, sigma={self.sigma_ln:.4f}, "
                f"loc={self.loc_ln:.4f}, scale={self.scale_ln:.4f}, "
                f"shape_g={self.shape_gamma:.4f}, scale_g={self.scale_gamma:.4f})")


class LognormGPDSpliced:
    """Mixture: lognormal + shifted GPD (tail-only).

    pdf(x) = w * lognorm(x)                              for x <= u
    pdf(x) = w * lognorm(x) + (1-w) * gpd(x - u; xi, b) for x > u

    The GPD component has support only above u, so it cannot affect the peak.
    Lognormal handles the full distribution; GPD adds extra tail mass.
    u is a fixed hyperparameter (data percentile), not a fitted parameter.
    """

    def __init__(self, w, sigma_ln, loc_ln, scale_ln, u, xi_gpd, beta_gpd):
        self.w = w
        self.sigma_ln = sigma_ln
        self.loc_ln = loc_ln
        self.scale_ln = scale_ln
        self.u = u
        self.xi_gpd = xi_gpd
        self.beta_gpd = beta_gpd

    @property
    def params(self):
        return (self.w, self.sigma_ln, self.loc_ln, self.scale_ln, self.xi_gpd, self.beta_gpd)

    @property
    def n_params(self):
        return 6

    def pdf(self, x):
        x = np.asarray(x, dtype=float)
        ln_part = self.w * st.lognorm.pdf(
            x, self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln)
        gpd_part = np.where(
            x > self.u,
            (1 - self.w) * st.genpareto.pdf(
                x - self.u, self.xi_gpd, scale=self.beta_gpd),
            0.0)
        return ln_part + gpd_part

    def logpdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.full_like(x, -np.inf)
        below = x <= self.u
        above = ~below
        result[below] = (np.log(self.w)
            + st.lognorm.logpdf(x[below], self.sigma_ln,
                                loc=self.loc_ln, scale=self.scale_ln))
        log_ln = (np.log(self.w)
            + st.lognorm.logpdf(x[above], self.sigma_ln,
                                loc=self.loc_ln, scale=self.scale_ln))
        log_gpd = (np.log(1 - self.w)
            + st.genpareto.logpdf(x[above] - self.u, self.xi_gpd,
                                  scale=self.beta_gpd))
        log_ln = np.where(np.isfinite(log_ln), log_ln, -np.inf)
        log_gpd = np.where(np.isfinite(log_gpd), log_gpd, -np.inf)
        result[above] = np.logaddexp(log_ln, log_gpd)
        return result

    def cdf(self, x):
        x = np.asarray(x, dtype=float)
        ln_cdf = self.w * st.lognorm.cdf(
            x, self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln)
        gpd_cdf = np.where(
            x > self.u,
            (1 - self.w) * st.genpareto.cdf(
                x - self.u, self.xi_gpd, scale=self.beta_gpd),
            0.0)
        return ln_cdf + gpd_cdf

    def rvs(self, size=1, random_state=None):
        rng = np.random.default_rng(random_state)
        is_ln = rng.uniform(size=size) < self.w
        result = np.zeros(size)
        n_ln = is_ln.sum()
        n_gpd = size - n_ln
        if n_ln > 0:
            result[is_ln] = st.lognorm.rvs(
                self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln,
                size=n_ln, random_state=rng)
        if n_gpd > 0:
            result[~is_ln] = self.u + st.genpareto.rvs(
                self.xi_gpd, scale=self.beta_gpd,
                size=n_gpd, random_state=rng)
        return result

    def aic(self, data):
        ll = np.sum(self.logpdf(data))
        return 2 * self.n_params - 2 * ll

    def ks_test(self, data):
        return st.kstest(data, self.cdf)

    def __repr__(self):
        return (f"LognormGPDSpliced(w={self.w:.3f}, sigma={self.sigma_ln:.4f}, "
                f"loc={self.loc_ln:.4f}, scale={self.scale_ln:.4f}, u={self.u:.4f}, "
                f"xi={self.xi_gpd:.4f}, beta={self.beta_gpd:.4f})")


class SimpleLognormal:
    """Thin wrapper around scipy lognormal for consistent interface."""

    def __init__(self, sigma, loc, scale):
        self.sigma = sigma
        self.loc = loc
        self.scale = scale

    @property
    def params(self):
        return (self.sigma, self.loc, self.scale)

    @property
    def n_params(self):
        return 3

    def pdf(self, x):
        return st.lognorm.pdf(x, self.sigma, loc=self.loc, scale=self.scale)

    def logpdf(self, x):
        return st.lognorm.logpdf(x, self.sigma, loc=self.loc, scale=self.scale)

    def cdf(self, x):
        return st.lognorm.cdf(x, self.sigma, loc=self.loc, scale=self.scale)

    def rvs(self, size=1, random_state=None):
        return st.lognorm.rvs(self.sigma, loc=self.loc, scale=self.scale,
                               size=size, random_state=random_state)

    def aic(self, data):
        ll = np.sum(self.logpdf(data))
        return 2 * self.n_params - 2 * ll

    def ks_test(self, data):
        return st.kstest(data, self.cdf)

    def __repr__(self):
        return (f"SimpleLognormal(sigma={self.sigma:.4f}, "
                f"loc={self.loc:.4f}, scale={self.scale:.4f})")


class SimpleWeibull:
    """Thin wrapper around scipy weibull_min (loc fixed at 0) for consistent interface.

    Parameters: (c, scale). 2-parameter Weibull with support on [0, inf), used
    as the lognormal-alternative baseline in head-to-head comparisons.
    """

    def __init__(self, c, scale):
        self.c = c
        self.scale = scale

    @property
    def params(self):
        return (self.c, self.scale)

    @property
    def n_params(self):
        return 2

    def pdf(self, x):
        return st.weibull_min.pdf(x, self.c, loc=0, scale=self.scale)

    def logpdf(self, x):
        return st.weibull_min.logpdf(x, self.c, loc=0, scale=self.scale)

    def cdf(self, x):
        return st.weibull_min.cdf(x, self.c, loc=0, scale=self.scale)

    def rvs(self, size=1, random_state=None):
        return st.weibull_min.rvs(self.c, loc=0, scale=self.scale,
                                  size=size, random_state=random_state)

    def aic(self, data):
        ll = np.sum(self.logpdf(data))
        return 2 * self.n_params - 2 * ll

    def ks_test(self, data):
        return st.kstest(data, self.cdf)

    def __repr__(self):
        return f"SimpleWeibull(c={self.c:.4f}, scale={self.scale:.4f})"


# --- Fitting functions ---

def fit_simple_lognormal(data):
    """Fit a simple lognormal distribution via MLE.

    Returns a SimpleLognormal with consistent interface (params, aic, ks_test).
    """
    data = np.asarray(data, dtype=float)
    data = data[data > 0]
    sigma, loc, scale = st.lognorm.fit(data)
    return SimpleLognormal(sigma, loc, scale)


def fit_simple_weibull(data):
    """Fit a 2-parameter Weibull (loc fixed at 0) via MLE.

    Returns a SimpleWeibull with consistent interface (params, aic, ks_test).
    """
    data = np.asarray(data, dtype=float)
    data = data[data > 0]
    c, _, scale = st.weibull_min.fit(data, floc=0)
    return SimpleWeibull(c, scale)


def fit_lognorm_gamma(data, verbose=False):
    """Fit lognormal+gamma mixture via MLE with multi-start."""
    data = np.asarray(data, dtype=float)
    data = data[data > 0]

    sigma_ln, loc_ln, scale_ln = st.lognorm.fit(data)

    p90 = np.percentile(data, 90)
    tail = data[data > p90]
    if len(tail) > 10:
        shape_gamma, _, scale_gamma = st.gamma.fit(tail, floc=0)
    else:
        shape_gamma = 2.0
        scale_gamma = np.std(data)

    if verbose:
        print(f"  Init: sigma_ln={sigma_ln:.4f}, loc_ln={loc_ln:.4f}, "
              f"scale_ln={scale_ln:.4f}, shape_g={shape_gamma:.4f}, scale_g={scale_gamma:.4f}")

    def neg_loglik(raw):
        w = 1 / (1 + np.exp(-raw[0]))
        s = np.exp(raw[1])
        loc = raw[2]
        sc = np.exp(raw[3])
        sh_g = np.exp(raw[4])
        sc_g = np.exp(raw[5])

        mix = LognormGammaMixture(w, s, loc, sc, sh_g, sc_g)
        ll = mix.logpdf(data)

        if not np.all(np.isfinite(ll)):
            return 1e10
        return -np.sum(ll)

    best_result = None
    best_nll = np.inf

    for w0 in [0.85, 0.90, 0.95]:
        raw0 = np.array([
            np.log(w0 / (1 - w0)),
            np.log(max(sigma_ln, 1e-6)),
            loc_ln,
            np.log(max(scale_ln, 1e-6)),
            np.log(max(shape_gamma, 1e-6)),
            np.log(max(scale_gamma, 1e-6)),
        ])

        try:
            result = minimize(neg_loglik, raw0, method='L-BFGS-B',
                              options={'maxiter': 2000, 'ftol': 1e-12})
            if result.fun < best_nll:
                best_nll = result.fun
                best_result = result
                if verbose:
                    print(f"  w0={w0:.2f}: nll={result.fun:.2f}, success={result.success}")
        except Exception as e:
            if verbose:
                print(f"  w0={w0:.2f}: failed ({e})")

    if best_result is None:
        raise RuntimeError("All multi-start optimizations failed")

    raw = best_result.x
    w = 1 / (1 + np.exp(-raw[0]))
    sigma = np.exp(raw[1])
    loc = raw[2]
    scale = np.exp(raw[3])
    shape_g = np.exp(raw[4])
    scale_g = np.exp(raw[5])

    mix = LognormGammaMixture(w, sigma, loc, scale, shape_g, scale_g)

    if w < 0.7:
        if verbose:
            print(f"  WARNING: w={w:.3f} < 0.7, mixture interpretation questionable")

    return mix


class LognormGPDSplice2:
    """Proper EVT bulk-tail splice: lognorm below u, GPD above u.

    pdf(x) = f_ln(x)                                   for x <= u
    pdf(x) = (1 - F_ln(u)) * gpd(x-u; xi, beta_u)     for x > u

    beta_u is derived from the continuity constraint:
        beta_u = (1 - F_ln(u)) / f_ln(u)

    This guarantees a continuous PDF at u and proper normalisation.
    Fitted parameters: (sigma_ln, loc_ln, scale_ln, xi_gpd).
    u is selected via profile likelihood grid search.
    """

    def __init__(self, sigma_ln, loc_ln, scale_ln, u, xi_gpd):
        self.sigma_ln = sigma_ln
        self.loc_ln = loc_ln
        self.scale_ln = scale_ln
        self.u = u
        self.xi_gpd = xi_gpd
        # Derive beta from continuity constraint
        F_u = st.lognorm.cdf(u, sigma_ln, loc=loc_ln, scale=scale_ln)
        f_u = st.lognorm.pdf(u, sigma_ln, loc=loc_ln, scale=scale_ln)
        if f_u > 0:
            self.beta_gpd = (1 - F_u) / f_u
        else:
            self.beta_gpd = 1e-6
        self._tail_weight = 1 - F_u

    @property
    def params(self):
        return (self.sigma_ln, self.loc_ln, self.scale_ln, self.xi_gpd)

    @property
    def n_params(self):
        return 4

    def pdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.zeros_like(x)
        below = x <= self.u
        above = ~below

        result[below] = st.lognorm.pdf(
            x[below], self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln)

        if np.any(above):
            result[above] = self._tail_weight * st.genpareto.pdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
        return result

    def logpdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.full_like(x, -np.inf)
        below = x <= self.u
        above = ~below

        result[below] = st.lognorm.logpdf(
            x[below], self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln)

        if np.any(above):
            gpd_logpdf = st.genpareto.logpdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
            result[above] = np.log(self._tail_weight) + gpd_logpdf
        return result

    def cdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.zeros_like(x)
        below = x <= self.u
        above = ~below

        result[below] = st.lognorm.cdf(
            x[below], self.sigma_ln, loc=self.loc_ln, scale=self.scale_ln)

        if np.any(above):
            F_u = 1 - self._tail_weight
            gpd_cdf = st.genpareto.cdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
            result[above] = F_u + self._tail_weight * gpd_cdf
        return result

    def rvs(self, size=1, random_state=None):
        rng = np.random.default_rng(random_state)
        u_samples = rng.uniform(size=size)
        F_u = 1 - self._tail_weight
        result = np.zeros(size)

        bulk = u_samples <= F_u
        tail = ~bulk

        if np.any(bulk):
            result[bulk] = st.lognorm.ppf(
                u_samples[bulk], self.sigma_ln,
                loc=self.loc_ln, scale=self.scale_ln)
        if np.any(tail):
            # Map uniform [F_u, 1] -> GPD quantile
            gpd_quantile = (u_samples[tail] - F_u) / self._tail_weight
            result[tail] = self.u + st.genpareto.ppf(
                gpd_quantile, self.xi_gpd, scale=self.beta_gpd)
        return result

    def aic(self, data):
        ll = np.sum(self.logpdf(data))
        return 2 * self.n_params - 2 * ll

    def ks_test(self, data):
        return st.kstest(data, self.cdf)

    def __repr__(self):
        return (f"LognormGPDSplice2(sigma={self.sigma_ln:.4f}, "
                f"loc={self.loc_ln:.4f}, scale={self.scale_ln:.4f}, "
                f"u={self.u:.4f}, xi={self.xi_gpd:.4f}, "
                f"beta={self.beta_gpd:.4f})")


def fit_proper_splice(data, u_range=(75, 95), verbose=False):
    """Fit proper LN+GPD splice with threshold optimisation.

    Grid searches u over percentiles in u_range (1-step increments).
    For each u: fits sigma, loc, scale, xi via L-BFGS-B with beta
    derived from the continuity constraint.

    Returns LognormGPDSplice2 with optimal threshold.
    """
    data = np.asarray(data, dtype=float)
    data = data[data > 0]
    n = len(data)

    sigma0, loc0, scale0 = st.lognorm.fit(data)

    best_model = None
    best_ll = -np.inf

    for pct in range(u_range[0], u_range[1] + 1):
        u = np.percentile(data, pct)
        excesses = data[data > u] - u
        if len(excesses) < 30:
            continue

        def neg_loglik(raw):
            sigma = np.exp(raw[0])
            loc = raw[1]
            scale = np.exp(raw[2])
            xi = raw[3]

            # Continuity-derived beta
            F_u = st.lognorm.cdf(u, sigma, loc=loc, scale=scale)
            f_u = st.lognorm.pdf(u, sigma, loc=loc, scale=scale)
            if f_u < 1e-30:
                return 1e10
            beta = (1 - F_u) / f_u
            if beta <= 0:
                return 1e10

            # GPD support check for xi < 0
            if xi < 0:
                max_excess = excesses.max()
                if max_excess >= -beta / xi:
                    return 1e10

            below = data[data <= u]
            above_excess = excesses

            ll_bulk = np.sum(st.lognorm.logpdf(below, sigma, loc=loc, scale=scale))
            tail_weight = 1 - F_u
            if tail_weight <= 0:
                return 1e10
            ll_tail = (len(above_excess) * np.log(tail_weight)
                       + np.sum(st.genpareto.logpdf(above_excess, xi, scale=beta)))

            ll = ll_bulk + ll_tail
            if not np.isfinite(ll):
                return 1e10
            return -ll

        # Initial GPD shape estimate from excesses
        try:
            xi0, _, _ = st.genpareto.fit(excesses, floc=0)
        except Exception:
            xi0 = 0.0
        xi0 = np.clip(xi0, -1.0, 2.0)

        raw0 = [
            np.log(max(sigma0, 1e-6)),
            min(loc0, 0.0),
            np.log(max(scale0, 1e-6)),
            xi0,
        ]

        bounds = [
            (-5, 3),         # log(sigma)
            (None, 0.0),     # loc <= 0
            (-5, 3),         # log(scale)
            (-1.0, 3.0),     # xi
        ]

        try:
            result = minimize(neg_loglik, raw0, method="L-BFGS-B",
                              bounds=bounds,
                              options={"ftol": 1e-12, "maxiter": 2000})
        except Exception:
            continue

        if not result.success and result.fun >= 1e9:
            continue

        ll = -result.fun
        if ll > best_ll:
            best_ll = ll
            raw = result.x
            sigma = np.exp(raw[0])
            loc = raw[1]
            scale = np.exp(raw[2])
            xi = raw[3]
            best_model = LognormGPDSplice2(sigma, loc, scale, u, xi)
            if verbose:
                print(f"  P{pct} (u={u:.4f}): ll={ll:.1f}, "
                      f"sigma={sigma:.4f}, xi={xi:.4f}, beta={best_model.beta_gpd:.4f}")

    if best_model is None:
        raise RuntimeError("fit_proper_splice: all threshold candidates failed")

    if verbose:
        print(f"  Best threshold: u={best_model.u:.4f}, ll={best_ll:.1f}")

    return best_model


class GammaGPDSplice:
    """EVT bulk-tail splice: gamma below u, GPD above u.

    pdf(x) = f_gamma(x)                                for x <= u
    pdf(x) = (1 - F_gamma(u)) * gpd(x-u; xi, beta)    for x > u

    beta is derived from the continuity constraint:
        beta = (1 - F_gamma(u)) / f_gamma(u)

    Fitted parameters: (shape_g, loc_g, scale_g, xi_gpd).
    u is selected via profile likelihood grid search.
    """

    def __init__(self, shape_g, loc_g, scale_g, u, xi_gpd):
        self.shape_g = shape_g
        self.loc_g = loc_g
        self.scale_g = scale_g
        self.u = u
        self.xi_gpd = xi_gpd
        F_u = st.gamma.cdf(u, shape_g, loc=loc_g, scale=scale_g)
        f_u = st.gamma.pdf(u, shape_g, loc=loc_g, scale=scale_g)
        if f_u > 0:
            self.beta_gpd = (1 - F_u) / f_u
        else:
            self.beta_gpd = 1e-6
        self._tail_weight = 1 - F_u

    @property
    def params(self):
        return (self.shape_g, self.loc_g, self.scale_g, self.xi_gpd)

    @property
    def n_params(self):
        return 4

    def pdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.zeros_like(x)
        below = x <= self.u
        above = ~below
        result[below] = st.gamma.pdf(
            x[below], self.shape_g, loc=self.loc_g, scale=self.scale_g)
        if np.any(above):
            result[above] = self._tail_weight * st.genpareto.pdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
        return result

    def logpdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.full_like(x, -np.inf)
        below = x <= self.u
        above = ~below
        result[below] = st.gamma.logpdf(
            x[below], self.shape_g, loc=self.loc_g, scale=self.scale_g)
        if np.any(above):
            gpd_logpdf = st.genpareto.logpdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
            result[above] = np.log(self._tail_weight) + gpd_logpdf
        return result

    def cdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.zeros_like(x)
        below = x <= self.u
        above = ~below
        result[below] = st.gamma.cdf(
            x[below], self.shape_g, loc=self.loc_g, scale=self.scale_g)
        if np.any(above):
            F_u = 1 - self._tail_weight
            gpd_cdf = st.genpareto.cdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
            result[above] = F_u + self._tail_weight * gpd_cdf
        return result

    def rvs(self, size=1, random_state=None):
        rng = np.random.default_rng(random_state)
        u_samples = rng.uniform(size=size)
        F_u = 1 - self._tail_weight
        result = np.zeros(size)
        bulk = u_samples <= F_u
        tail = ~bulk
        if np.any(bulk):
            result[bulk] = st.gamma.ppf(
                u_samples[bulk], self.shape_g,
                loc=self.loc_g, scale=self.scale_g)
        if np.any(tail):
            gpd_quantile = (u_samples[tail] - F_u) / self._tail_weight
            result[tail] = self.u + st.genpareto.ppf(
                gpd_quantile, self.xi_gpd, scale=self.beta_gpd)
        return result

    def aic(self, data):
        ll = np.sum(self.logpdf(data))
        return 2 * self.n_params - 2 * ll

    def ks_test(self, data):
        return st.kstest(data, self.cdf)

    def __repr__(self):
        return (f"GammaGPDSplice(shape={self.shape_g:.4f}, "
                f"loc={self.loc_g:.4f}, scale={self.scale_g:.4f}, "
                f"u={self.u:.4f}, xi={self.xi_gpd:.4f}, "
                f"beta={self.beta_gpd:.4f})")


class WeibullGPDSplice:
    """EVT bulk-tail splice: Weibull below u, GPD above u.

    pdf(x) = f_weibull(x)                                   for x <= u
    pdf(x) = (1 - F_weibull(u)) * gpd(x-u; xi, beta)       for x > u

    beta is derived from the continuity constraint:
        beta = (1 - F_weibull(u)) / f_weibull(u)

    Fitted parameters: (c_wb, loc_wb, scale_wb, xi_gpd).
    u is selected via profile likelihood grid search.
    """

    def __init__(self, c_wb, loc_wb, scale_wb, u, xi_gpd):
        self.c_wb = c_wb
        self.loc_wb = loc_wb
        self.scale_wb = scale_wb
        self.u = u
        self.xi_gpd = xi_gpd
        F_u = st.weibull_min.cdf(u, c_wb, loc=loc_wb, scale=scale_wb)
        f_u = st.weibull_min.pdf(u, c_wb, loc=loc_wb, scale=scale_wb)
        if f_u > 0:
            self.beta_gpd = (1 - F_u) / f_u
        else:
            self.beta_gpd = 1e-6
        self._tail_weight = 1 - F_u

    @property
    def params(self):
        return (self.c_wb, self.loc_wb, self.scale_wb, self.xi_gpd)

    @property
    def n_params(self):
        return 4

    def pdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.zeros_like(x)
        below = x <= self.u
        above = ~below
        result[below] = st.weibull_min.pdf(
            x[below], self.c_wb, loc=self.loc_wb, scale=self.scale_wb)
        if np.any(above):
            result[above] = self._tail_weight * st.genpareto.pdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
        return result

    def logpdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.full_like(x, -np.inf)
        below = x <= self.u
        above = ~below
        result[below] = st.weibull_min.logpdf(
            x[below], self.c_wb, loc=self.loc_wb, scale=self.scale_wb)
        if np.any(above):
            gpd_logpdf = st.genpareto.logpdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
            result[above] = np.log(self._tail_weight) + gpd_logpdf
        return result

    def cdf(self, x):
        x = np.asarray(x, dtype=float)
        result = np.zeros_like(x)
        below = x <= self.u
        above = ~below
        result[below] = st.weibull_min.cdf(
            x[below], self.c_wb, loc=self.loc_wb, scale=self.scale_wb)
        if np.any(above):
            F_u = 1 - self._tail_weight
            gpd_cdf = st.genpareto.cdf(
                x[above] - self.u, self.xi_gpd, scale=self.beta_gpd)
            result[above] = F_u + self._tail_weight * gpd_cdf
        return result

    def rvs(self, size=1, random_state=None):
        rng = np.random.default_rng(random_state)
        u_samples = rng.uniform(size=size)
        F_u = 1 - self._tail_weight
        result = np.zeros(size)
        bulk = u_samples <= F_u
        tail = ~bulk
        if np.any(bulk):
            result[bulk] = st.weibull_min.ppf(
                u_samples[bulk], self.c_wb,
                loc=self.loc_wb, scale=self.scale_wb)
        if np.any(tail):
            gpd_quantile = (u_samples[tail] - F_u) / self._tail_weight
            result[tail] = self.u + st.genpareto.ppf(
                gpd_quantile, self.xi_gpd, scale=self.beta_gpd)
        return result

    def aic(self, data):
        ll = np.sum(self.logpdf(data))
        return 2 * self.n_params - 2 * ll

    def ks_test(self, data):
        return st.kstest(data, self.cdf)

    def __repr__(self):
        return (f"WeibullGPDSplice(c={self.c_wb:.4f}, "
                f"loc={self.loc_wb:.4f}, scale={self.scale_wb:.4f}, "
                f"u={self.u:.4f}, xi={self.xi_gpd:.4f}, "
                f"beta={self.beta_gpd:.4f})")


def fit_gamma_splice(data, u_range=(75, 95), verbose=False):
    """Fit Gamma+GPD splice with threshold optimisation.

    Same structure as fit_proper_splice but with gamma bulk.
    """
    data = np.asarray(data, dtype=float)
    data = data[data > 0]

    shape0, loc0, scale0 = st.gamma.fit(data)

    best_model = None
    best_ll = -np.inf

    for pct in range(u_range[0], u_range[1] + 1):
        u = np.percentile(data, pct)
        excesses = data[data > u] - u
        if len(excesses) < 30:
            continue

        def neg_loglik(raw):
            shape = np.exp(raw[0])
            loc = raw[1]
            scale = np.exp(raw[2])
            xi = raw[3]

            F_u = st.gamma.cdf(u, shape, loc=loc, scale=scale)
            f_u = st.gamma.pdf(u, shape, loc=loc, scale=scale)
            if f_u < 1e-30:
                return 1e10
            beta = (1 - F_u) / f_u
            if beta <= 0:
                return 1e10

            if xi < 0:
                max_excess = excesses.max()
                if max_excess >= -beta / xi:
                    return 1e10

            below = data[data <= u]
            ll_bulk = np.sum(st.gamma.logpdf(below, shape, loc=loc, scale=scale))
            tail_weight = 1 - F_u
            if tail_weight <= 0:
                return 1e10
            ll_tail = (len(excesses) * np.log(tail_weight)
                       + np.sum(st.genpareto.logpdf(excesses, xi, scale=beta)))

            ll = ll_bulk + ll_tail
            if not np.isfinite(ll):
                return 1e10
            return -ll

        try:
            xi0, _, _ = st.genpareto.fit(excesses, floc=0)
        except Exception:
            xi0 = 0.0
        xi0 = np.clip(xi0, -1.0, 2.0)

        raw0 = [
            np.log(max(shape0, 1e-6)),
            min(loc0, 0.0),
            np.log(max(scale0, 1e-6)),
            xi0,
        ]

        bounds = [
            (-5, 3),         # log(shape)
            (None, 0.0),     # loc <= 0
            (-5, 3),         # log(scale)
            (-1.0, 3.0),     # xi
        ]

        try:
            result = minimize(neg_loglik, raw0, method="L-BFGS-B",
                              bounds=bounds,
                              options={"ftol": 1e-12, "maxiter": 2000})
        except Exception:
            continue

        if not result.success and result.fun >= 1e9:
            continue

        ll = -result.fun
        if ll > best_ll:
            best_ll = ll
            raw = result.x
            shape = np.exp(raw[0])
            loc = raw[1]
            scale = np.exp(raw[2])
            xi = raw[3]
            best_model = GammaGPDSplice(shape, loc, scale, u, xi)
            if verbose:
                print(f"  P{pct} (u={u:.4f}): ll={ll:.1f}, "
                      f"shape={shape:.4f}, xi={xi:.4f}, beta={best_model.beta_gpd:.4f}")

    if best_model is None:
        raise RuntimeError("fit_gamma_splice: all threshold candidates failed")

    if verbose:
        print(f"  Best threshold: u={best_model.u:.4f}, ll={best_ll:.1f}")

    return best_model


def fit_weibull_splice(data, u_range=(75, 95), verbose=False):
    """Fit Weibull+GPD splice with threshold optimisation.

    Same structure as fit_proper_splice but with Weibull bulk.
    """
    data = np.asarray(data, dtype=float)
    data = data[data > 0]

    c0, loc0, scale0 = st.weibull_min.fit(data)

    best_model = None
    best_ll = -np.inf

    for pct in range(u_range[0], u_range[1] + 1):
        u = np.percentile(data, pct)
        excesses = data[data > u] - u
        if len(excesses) < 30:
            continue

        def neg_loglik(raw):
            c = np.exp(raw[0])
            loc = raw[1]
            scale = np.exp(raw[2])
            xi = raw[3]

            F_u = st.weibull_min.cdf(u, c, loc=loc, scale=scale)
            f_u = st.weibull_min.pdf(u, c, loc=loc, scale=scale)
            if f_u < 1e-30:
                return 1e10
            beta = (1 - F_u) / f_u
            if beta <= 0:
                return 1e10

            if xi < 0:
                max_excess = excesses.max()
                if max_excess >= -beta / xi:
                    return 1e10

            below = data[data <= u]
            ll_bulk = np.sum(st.weibull_min.logpdf(below, c, loc=loc, scale=scale))
            tail_weight = 1 - F_u
            if tail_weight <= 0:
                return 1e10
            ll_tail = (len(excesses) * np.log(tail_weight)
                       + np.sum(st.genpareto.logpdf(excesses, xi, scale=beta)))

            ll = ll_bulk + ll_tail
            if not np.isfinite(ll):
                return 1e10
            return -ll

        try:
            xi0, _, _ = st.genpareto.fit(excesses, floc=0)
        except Exception:
            xi0 = 0.0
        xi0 = np.clip(xi0, -1.0, 2.0)

        raw0 = [
            np.log(max(c0, 1e-6)),
            min(loc0, 0.0),
            np.log(max(scale0, 1e-6)),
            xi0,
        ]

        bounds = [
            (-5, 3),         # log(c)
            (None, 0.0),     # loc <= 0
            (-5, 3),         # log(scale)
            (-1.0, 3.0),     # xi
        ]

        try:
            result = minimize(neg_loglik, raw0, method="L-BFGS-B",
                              bounds=bounds,
                              options={"ftol": 1e-12, "maxiter": 2000})
        except Exception:
            continue

        if not result.success and result.fun >= 1e9:
            continue

        ll = -result.fun
        if ll > best_ll:
            best_ll = ll
            raw = result.x
            c = np.exp(raw[0])
            loc = raw[1]
            scale = np.exp(raw[2])
            xi = raw[3]
            best_model = WeibullGPDSplice(c, loc, scale, u, xi)
            if verbose:
                print(f"  P{pct} (u={u:.4f}): ll={ll:.1f}, "
                      f"c={c:.4f}, xi={xi:.4f}, beta={best_model.beta_gpd:.4f}")

    if best_model is None:
        raise RuntimeError("fit_weibull_splice: all threshold candidates failed")

    if verbose:
        print(f"  Best threshold: u={best_model.u:.4f}, ll={best_ll:.1f}")

    return best_model


def fit_spliced(data, percentile=90, verbose=False):
    """Fit lognormal + shifted-GPD mixture via joint MLE.

    1. Threshold u = data percentile (fixed hyperparameter)
    2. Initial: lognormal fit to all data, GPD fit to excesses, w=0.90
    3. Joint MLE via L-BFGS-B optimises all 6 params simultaneously
    4. Multi-start from w0 in {0.85, 0.90, 0.95}
    """
    data = np.asarray(data, dtype=float)
    data = data[data > 0]

    u = np.percentile(data, percentile)

    sigma0, loc0, scale0 = st.lognorm.fit(data)

    excesses = data[data > u] - u
    if len(excesses) > 5:
        xi0, _, beta0 = st.genpareto.fit(excesses, floc=0)
    else:
        xi0, beta0 = 0.0, np.std(data) * 0.1

    def neg_loglik(raw):
        w = 1 / (1 + np.exp(-raw[0]))
        sigma = np.exp(raw[1])
        loc = raw[2]
        scale = np.exp(raw[3])
        xi = raw[4]
        beta = np.exp(raw[5])

        dist = LognormGPDSpliced(w, sigma, loc, scale, u, xi, beta)
        ll = np.sum(dist.logpdf(data))
        if not np.isfinite(ll):
            return 1e10
        return -ll

    bounds = [
        (-7, 7),         # logit(w) -> w in [0.001, 0.999]
        (-5, 3),         # log(sigma)
        (None, 0.0),     # loc <= 0 (lognormal support includes 0+)
        (-5, 3),         # log(scale)
        (-3, 3),         # xi
        (-5, 5),         # log(beta)
    ]

    best_result = None
    best_nll = np.inf

    for w0 in [0.85, 0.90, 0.95]:
        raw0 = [
            np.log(w0 / (1 - w0)),
            np.log(max(sigma0, 1e-6)),
            min(loc0, 0.0),
            np.log(max(scale0, 1e-6)),
            np.clip(xi0, -2.9, 2.9),
            np.log(max(beta0, 1e-6)),
        ]

        result = minimize(neg_loglik, raw0, method='L-BFGS-B',
                         bounds=bounds,
                         options={'ftol': 1e-10, 'maxiter': 2000})
        if result.fun < best_nll:
            best_nll = result.fun
            best_result = result

    raw = best_result.x
    w = 1 / (1 + np.exp(-raw[0]))
    sigma = np.exp(raw[1])
    loc = raw[2]
    scale = np.exp(raw[3])
    xi = raw[4]
    beta = np.exp(raw[5])

    if w < 0.7:
        if verbose:
            print(f"  WARNING: w={w:.3f} < 0.7 — GPD tail component may be too dominant")

    return LognormGPDSpliced(w, sigma, loc, scale, u, xi, beta)
