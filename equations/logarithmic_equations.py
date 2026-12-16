"""Генераторы логарифмических уравнений: формы A1, A2, B1, B2."""

import random

from .exponential_core import (
    BudgetError,
    MAX_TRIES,
    ParamError,
    check_sample,
)


def _iter_guard(tries, name):
    if tries > MAX_TRIES:
        raise BudgetError('Не удалось подобрать параметры для {}'.format(name))


def _linear(k, m):
    if k == 0:
        return str(m)
    if k == 1:
        result = 'x'
    elif k == -1:
        result = '-x'
    else:
        result = '{}x'.format(k)
    if m > 0:
        result += '+{}'.format(m)
    elif m < 0:
        result += '-{}'.format(abs(m))
    return result


def _log(base, argument):
    if argument == 'x':
        return '\\log _{' + str(base) + '} x'
    return '\\log _{' + str(base) + '}(' + argument + ')'


def _condition(body):
    return 'Решить уравнение: ${}$'.format(body)


def log_def_plain(sample=None):
    """A1: log_a x = b, a in [2,9], b in [1,4], x = a^b."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_def_plain')
        a = random.randint(2, 9)
        b = random.randint(1, 4)
        if a <= 0 or a == 1:
            continue
        answer = a ** b
        body = '{}{}={}'.format(_log(a, 'x'), '', b)
        return {
            'condition': _condition(body),
            'answer': answer,
        }


def log_def_linear(sample=None):
    """A2: log_a(kx+m) = b, a,b,k in [1,5], x in [-9,9], m = a^b - k*x."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_def_linear')
        a = random.randint(1, 5)
        if a <= 0 or a == 1:
            continue
        b = random.randint(1, 5)
        k = random.randint(1, 5)
        x = random.randint(-9, 9)
        m = a ** b - k * x
        argument = k * x + m
        if argument != a ** b or argument <= 0:
            continue
        body = '{}{}={}'.format(_log(a, _linear(k, m)), '', b)
        return {
            'condition': _condition(body),
            'answer': x,
        }


def log_sum_fold(sample=None):
    """B1: log_a(arg1) + log_a(arg2) = c или log_a t, a^c = u*v, u != v."""
    check_sample(sample)
    rhs_mode = random.choice(['number', 'log'])
    orientation = random.choice(['x_minus', 'p_minus'])
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_sum_fold')
        a = random.randint(2, 5)
        c = random.randint(1, 3)
        target = a ** c
        divisors = [
            value for value in range(1, target + 1)
            if target % value == 0 and value != target // value
        ]
        if not divisors:
            continue
        u = random.choice(divisors)
        v = target // u
        if u <= 0 or v <= 0 or u == v:
            continue
        r1 = random.randint(1, 9)
        if orientation == 'x_minus':
            p = r1 - u
            q = r1 - v
            r2 = r1 - u - v
            if r1 <= max(p, q):
                continue
            if r2 > max(p, q):
                continue
            left1 = _linear(1, -p)
            left2 = _linear(1, -q)
        else:
            p = r1 + u
            q = r1 + v
            r2 = r1 + u + v
            if r1 >= min(p, q):
                continue
            if r2 < min(p, q):
                continue
            left1 = '{}-x'.format(p)
            left2 = '{}-x'.format(q)
        if rhs_mode == 'log':
            right = '\\log _{{{}}} {}'.format(a, target)
        else:
            right = str(c)
        body = '{}+{}={}'.format(_log(a, left1), _log(a, left2), right)
        return {
            'condition': _condition(body),
            'answer': r1,
        }


def log_equal_args(sample=None):
    """B2: log_a(k1*x+m1) = log_a(k2*x+m2), k1 != k2."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_equal_args')
        a = random.randint(2, 9)
        k1 = random.randint(-5, 5)
        k2 = random.randint(-5, 5)
        if k1 == k2:
            continue
        m1 = random.randint(-20, 20)
        m2 = random.randint(-20, 20)
        denominator = k1 - k2
        numerator = m2 - m1
        if denominator == 0 or numerator % denominator != 0:
            continue
        x = numerator // denominator
        value1 = k1 * x + m1
        value2 = k2 * x + m2
        if value1 <= 0 or value2 <= 0:
            continue
        if value1 != value2:
            continue
        if value1 != k1 * x + m1:
            continue
        if abs(x) > 100:
            continue
        body = '{}={}'.format(
            _log(a, _linear(k1, m1)),
            _log(a, _linear(k2, m2)),
        )
        return {
            'condition': _condition(body),
            'answer': x,
        }


def _lg(argument):
    if argument == 'x':
        return '\\lg x'
    return '\\lg({})'.format(argument)


def log_diff_linear(sample=None):
    """B3: lg(x-p) - lg(x-q) = lg d, p = r - d*(r-q)."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_diff_linear')
        r = random.randint(1, 9)
        q = random.randint(-5, r - 1)
        d = random.randint(2, 5)
        p = r - d * (r - q)
        if r - p <= 0 or r - q <= 0:
            continue
        if abs(p) > 80 or abs(q) > 20:
            continue
        left1 = _linear(1, -p)
        left2 = _linear(1, -q)
        body = '{}-{}=\\lg {}'.format(_lg(left1), _lg(left2), d)
        return {
            'condition': _condition(body),
            'answer': r,
        }


def log_lin_eq_klog(sample=None):
    """B14: log_a(m-sx) = k*log_a d, m = d^k + s*x."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_lin_eq_klog')
        a = random.randint(2, 5)
        x = random.randint(-9, 9)
        s = random.randint(1, 5)
        d = random.randint(2, 5)
        k = random.randint(2, 3)
        m = d ** k + s * x
        argument = m - s * x
        if argument != d ** k or argument <= 0:
            continue
        body = '\\log _{{{}}}({})={}\\log _{{{}}} {}'.format(
            a, _linear(-s, m), k, a, d
        )
        return {
            'condition': _condition(body),
            'answer': x,
        }


def log_x_eq_sum(sample=None):
    """B15: log_a x = log_a u + log_a v, x = u*v."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_x_eq_sum')
        a = random.randint(2, 9)
        u = random.randint(2, 9)
        v = random.randint(2, 9)
        answer = u * v
        body = '\\log _{{{}}} x=\\log _{{{}}} {}+\\log _{{{}}} {}'.format(
            a, a, u, a, v
        )
        return {
            'condition': _condition(body),
            'answer': answer,
        }


def _quadratic_leading1(b, c):
    result = 'x^{2}'
    if b > 0:
        result += '+{}x'.format('' if b == 1 else b)
    elif b < 0:
        result += '-{}x'.format('' if b == -1 else abs(b))
    if c > 0:
        result += '+{}'.format(c)
    elif c < 0:
        result += '-{}'.format(abs(c))
    return result


def log_quad_eq_lin(sample=None):
    """B4: lg(x^2+px+q) = lg x, r >= 2, s <= 0."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_quad_eq_lin')
        r = random.randint(2, 9)
        s = random.randint(-8, 0)
        p = 1 - (r + s)
        q = r * s
        if r <= 0:
            continue
        if r * r + p * r + q != r:
            continue
        if s > 0:
            continue
        body = '{}={}'.format(
            _lg(_quadratic_leading1(p, q)),
            _lg('x'),
        )
        return {
            'condition': _condition(body),
            'answer': r,
        }


def log_diff_poly(sample=None):
    """B5: log_a(x^3-dx) - log_a x = log_a t, d = r^2 - a^c > 0."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_diff_poly')
        a = random.randint(2, 5)
        c = random.randint(1, 3)
        target = a ** c
        r = random.randint(2, 9)
        d = r * r - target
        if d <= 0:
            continue
        if r * r - d != target:
            continue
        if r - 1 == 0:
            continue
        poly = 'x^{{3}}-{}x'.format('' if d == 1 else d)
        rhs = '\\log _{{{}}} {}'.format(a, target)
        body = '{}-{}={}'.format(_log(a, poly), _log(a, 'x'), rhs)
        return {
            'condition': _condition(body),
            'answer': r,
        }


def log_half_coef(sample=None):
    """B6: (1/2)lg(x^2+px+q) = lg u +/- lg v, u*v=t или u/v=t."""
    check_sample(sample)
    mode = random.choice(['plus', 'minus'])
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_half_coef')
        r = random.randint(1, 9)
        s = random.randint(-8, -1)
        p = -(r + s)
        if mode == 'plus':
            t = 1
            q = r * s + t * t
            m = random.randint(2, 5)
            rhs = '{}+{}'.format(
                _lg('{}x'.format(m)),
                _lg('\\frac{{1}}{{{}x}}'.format(m)),
            )
        else:
            t = random.randint(2, 5)
            k = random.randint(2, 4)
            q = r * s + t * t
            rhs = '{}-{}'.format(
                _lg('{}x'.format(t * k)),
                _lg('{}x'.format(k)),
            )
        poly = _quadratic_leading1(p, q)
        body = '\\frac{{1}}{{2}}\\lg({})={}'.format(poly, rhs)
        return {
            'condition': _condition(body),
            'answer': r,
        }


def log_powers_fold(sample=None):
    """B7: lg x^m + lg(kx) = c + lg x^n, m+1-n=2, k=10^c/r^2."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_powers_fold')
        c = random.randint(1, 3)
        r = random.randint(2, 5)
        if (10 ** c) % (r * r) != 0:
            continue
        k = (10 ** c) // (r * r)
        if k <= 0:
            continue
        n = random.randint(1, 3)
        m = n + 1
        body = '\\lg x^{{{}}}+\\lg({}x)={}+\\lg x^{{{}}}'.format(
            m, k, c, n
        )
        return {
            'condition': _condition(body),
            'answer': r,
        }


def log_square_fold(sample=None):
    """B8: log_a((x-p)/(x+q)) + log_a((x-p)(x+q)) = c, a^c = t^2."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_square_fold')
        t = random.randint(2, 5)
        a = t
        c = 2
        if a ** c != t * t:
            continue
        p = random.randint(-2, 5)
        if p + t <= 0:
            continue
        min_q = max(t - p, -p - t)
        q = min_q + random.randint(1, 4)
        if q <= 0:
            continue
        if (p + t) - p <= 0 or (p - t) + q <= 0:
            continue
        if (p - t) - p >= 0:
            continue
        num = _linear(1, -p)
        den = _linear(1, q)
        body = (
            '\\log _{{{a}}}\\frac{{{num}}}{{{den}}}'
            '+\\log _{{{a}}}(({num})({den}))={c}'
        ).format(a=a, num=num, den=den, c=c)
        return {
            'condition': _condition(body),
            'answer': p + t,
        }


def log_diff_negx(sample=None):
    """B10: log_a(d-x^2) - log_a(-x) = 0, d = u*v, a^c = v-u."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_diff_negx')
        u = random.randint(1, 8)
        v = u + 1
        if not u < v:
            continue
        d = u * v
        a = random.randint(2, 5)
        c = 0
        if a ** c != v - u:
            continue
        if d - u * u <= 0 or u <= 0:
            continue
        body = '\\log _{{{a}}}({d}-x^{{2}})-\\log _{{{a}}}(-x)=0'.format(
            a=a, d=d
        )
        return {
            'condition': _condition(body),
            'answer': -u,
        }


def log_const_over_lin(sample=None):
    """B12: log_a(k/(x-p)) = log_a x, k = r*u, p = r-u."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_const_over_lin')
        a = random.randint(2, 5)
        r = random.randint(1, 9)
        u = random.randint(1, 9)
        k = r * u
        p = r - u
        denominator = _linear(1, -p)
        if denominator == '0':
            continue
        if k <= 0:
            continue
        if r - p != u or u <= 0:
            continue
        body = (
            '\\log _{{{a}}}\\frac{{{k}}}{{{den}}}=\\log _{{{a}}} x'
        ).format(a=a, k=k, den=denominator)
        return {
            'condition': _condition(body),
            'answer': r,
        }


def log_frac_eq_x(sample=None):
    """B13: lg((x+p)/(x-q)) = lg x, p = -r*s, q = r+s-1."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_frac_eq_x')
        r = random.randint(2, 9)
        s = random.randint(-8, -1)
        p = -r * s
        q = r + s - 1
        numerator = _linear(1, p)
        denominator = _linear(1, -q)
        if denominator == '0':
            continue
        if r + p <= 0 or r - q <= 0:
            continue
        if (r + p) != r * (r - q):
            continue
        body = '\\lg\\frac{{{}}}{{{}}}=\\lg x'.format(numerator, denominator)
        return {
            'condition': _condition(body),
            'answer': r,
        }


def log_exp_arg(sample=None):
    """A4: log_{a^k}(a^{mx+n}) = c, n = k*c - m*x."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_exp_arg')
        a = random.randint(2, 5)
        k = random.randint(2, 4)
        c = random.randint(1, 3)
        m = random.randint(1, 4)
        x = random.randint(-9, 9)
        n = k * c - m * x
        if m * x + n != k * c:
            continue
        if a <= 0 or a == 1:
            continue
        exponent = _linear(m, n)
        body = '\\log _{{{}}}{}^{{{}}}={}'.format(a ** k, a, exponent, c)
        return {
            'condition': _condition(body),
            'answer': x,
        }


def log_var_base(sample=None):
    """A5: log_x b = c, x >= 2, c in [2,3], b = x^c."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_var_base')
        x = random.randint(2, 9)
        c = random.randint(2, 3)
        if x <= 0 or x == 1:
            continue
        b = x ** c
        body = '\\log _{{x}} {}={}'.format(b, c)
        return {
            'condition': _condition(body),
            'answer': x,
        }


def log_sqrt_sum(sample=None):
    """B11: log_a sqrt(x-p) + log_a sqrt(kx-q) = c, (r-p)*(kr-q)=a^{2c}."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'log_sqrt_sum')
        a = random.randint(2, 4)
        c = random.randint(1, 2)
        target = a ** (2 * c)
        divisors = [value for value in range(1, target + 1) if target % value == 0]
        if not divisors:
            continue
        u = random.choice(divisors)
        v = target // u
        k = random.randint(2, 4)
        r = random.randint(2, 9)
        p = r - u
        q = k * r - v
        if not (r > p and k * r > q):
            continue
        if (r - p) * (k * r - q) != target:
            continue
        arg1 = _linear(1, -p)
        arg2 = _linear(k, -q)
        body = '\\log _{{{}}}\\sqrt{{{}}}+\\log _{{{}}}\\sqrt{{{}}}={}'.format(
            a, arg1, a, arg2, c
        )
        return {
            'condition': _condition(body),
            'answer': r,
        }
