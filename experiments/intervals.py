"""The Student t quantile behind the 95 % intervals of the experiment scripts.

One function serves every script, so that an interval over 19 or 28 runs uses the quantile for
that number of runs. Standard library only.
"""

# Two-sided 95 % quantiles of Student's t for 1 to 30 degrees of freedom, to three decimals.
_T95 = (
    12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042,
)  # fmt: skip
_Z95 = 1.959963984540054


def t95(n):
    """The two-sided 95 % quantile of Student's t for the mean of `n` values (n - 1 degrees of freedom).

    Read from a table up to 31 values and from the series in powers of 1 / (n - 1) beyond, which
    agrees with the exact quantile to three decimals there.
    """
    df = n - 1
    if df < 1:
        raise ValueError('an interval needs at least two values')
    if df <= len(_T95):
        return _T95[df - 1]
    z = _Z95
    terms = (
        z,
        (z**3 + z) / 4,
        (5 * z**5 + 16 * z**3 + 3 * z) / 96,
        (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / 384,
        (79 * z**9 + 776 * z**7 + 1482 * z**5 - 1920 * z**3 - 945 * z) / 92160,
    )
    return round(sum(term / df**power for power, term in enumerate(terms)), 3)
