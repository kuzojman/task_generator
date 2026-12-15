"""Генераторы показательных уравнений по банку задач (exams.id = 82).

Каждая семейная функция принимает необязательный образец (строку с LaTeX или
текстом условия) и возвращает строго {"condition": str, "answer": int}.
При вызове без аргументов (url без $$прототипа) генерирует случайный вариант.
"""

import random
import re
from fractions import Fraction

from .exponential_core import (
    BudgetError,
    MAX_TRIES,
    ParamError,
    build_terms,
    check_sample,
    clear_fraction_quadratic,
    decimal_latex,
    latex_base,
    latex_number,
    linear_expr,
    pick,
    power_latex,
    randint,
    render_condition,
    sqrt_latex,
)


def _nice_fraction(value, max_num=1000000, max_den=100000):
    fr = Fraction(value)
    return abs(fr.numerator) <= max_num and fr.denominator <= max_den


def _iter_guard(tries, name):
    if tries > MAX_TRIES:
        raise BudgetError('Не удалось подобрать параметры для {}'.format(name))


def simple_power_equation(sample=None):
    """a^{f(x)} = b, где b — степень a (фаза 1, 163 записи)."""
    sample = check_sample(sample)
    variants = [
        'int_base', 'fraction_base', 'decimal', 'sqrt_base',
        'minus_const', 'coefficient_left', 'coefficient_right', 'sqrt_power',
    ]
    if sample is None:
        variant = pick(variants)
        style = 'find_root' if random.random() < 0.25 else 'resolve'
    else:
        text = sample
        if re.search(r'\\sqrt\s*\{\s*\d+\s*\^\s*\{', text):
            variant = 'sqrt_power'
        elif 'Найдите корень' in text:
            variant = 'find_root'
        elif '0,' in text:
            variant = 'decimal'
        elif '\\left(\\frac' in text or '(\\frac' in text:
            variant = 'fraction_base'
        elif text.strip().endswith('=0') or text.strip().endswith('= 0'):
            variant = 'minus_const'
        elif '\\cdot' in text:
            if re.search(r'\^\s*\{[^{}]*\}\s*\\cdot', text):
                variant = 'coefficient_right'
            else:
                variant = 'coefficient_left'
        elif '\\sqrt' in text:
            variant = 'sqrt_base'
        else:
            variant = 'int_base'
        style = 'find_root' if 'Найдите корень' in text else 'resolve'

    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'simple_power_equation')
        r = randint(-15, 15)
        c = pick([-3, -2, -1, 1, 2, 3])
        if variant in ('int_base', 'find_root', 'minus_const',
                       'coefficient_left', 'coefficient_right'):
            a = randint(2, 9)
            if variant == 'minus_const':
                k = randint(1, 5)
                if Fraction(a) ** k > 1000000:
                    continue
            elif variant in ('coefficient_left', 'coefficient_right'):
                k = randint(-2, 3)
                if not _nice_fraction(Fraction(a) ** k, 100000, 10000):
                    continue
            else:
                k = randint(-3, 6)
                if not _nice_fraction(Fraction(a) ** k, 1000000, 100000):
                    continue
            d = k - c * r
            if abs(d) > 30 or (k == 0 and variant in ('coefficient_left', 'coefficient_right')):
                continue
            exp = linear_expr(c, d)
            rhs = Fraction(a) ** k
            if variant == 'minus_const':
                body = '{}^{{{}}}-{}=0'.format(a, exp, rhs.numerator)
            elif variant == 'coefficient_left':
                m = randint(1, 2)
                coef = a ** m
                rhs = Fraction(coef) * Fraction(a) ** k
                if not _nice_fraction(rhs):
                    continue
                body = '{}\\cdot {}^{{{}}}={}'.format(
                    coef, a, exp, latex_number(rhs)
                )
            elif variant == 'coefficient_right':
                m = randint(1, 2)
                coef = a ** m
                rhs = Fraction(coef) * Fraction(a) ** k
                if not _nice_fraction(rhs):
                    continue
                body = '{}^{{{}}}\\cdot {}={}'.format(
                    a, exp, coef, latex_number(rhs)
                )
            else:
                body = '{}^{{{}}}={}'.format(a, exp, latex_number(rhs))
            answer = r
        elif variant == 'fraction_base':
            p = randint(1, 4)
            q = randint(p + 1, 9)
            base = Fraction(p, q)
            k = randint(-3, 5)
            rhs = base ** k
            if not _nice_fraction(rhs, 1000000, 100000):
                continue
            d = k - c * r
            if abs(d) > 35:
                continue
            body = '{}^{{{}}}={}'.format(
                latex_base(base), linear_expr(c, d), latex_number(rhs)
            )
            answer = r
        elif variant == 'decimal':
            base = pick([
                Fraction(3, 10), Fraction(1, 5), Fraction(1, 25),
                Fraction(4, 25), Fraction(1, 2), Fraction(4, 5),
                Fraction(5, 4), Fraction(5, 2), Fraction(1, 8),
                Fraction(3, 4), Fraction(2, 5),
            ])
            k = randint(-3, 4)
            rhs = base ** k
            rhs_text = decimal_latex(rhs)
            if rhs_text is None or len(rhs_text) > 12:
                continue
            d = k - c * r
            if abs(d) > 35:
                continue
            body = '{}^{{{}}}={}'.format(
                latex_base(base, decimal=True), linear_expr(c, d), rhs_text
            )
            answer = r
        elif variant == 'sqrt_base':
            n = pick([2, 3, 5, 6, 7, 10])
            k = pick([-4, -2, 2, 4])
            rhs = Fraction(n) ** (k // 2)
            if not _nice_fraction(rhs):
                continue
            d = k - c * r
            if abs(d) > 35:
                continue
            body = '(\\sqrt{{{}}})^{{{}}}={}'.format(
                n, linear_expr(c, d), latex_number(rhs)
            )
            answer = r
        elif variant == 'sqrt_power':
            a = randint(2, 9)
            k = pick([-4, -2, 2, 4])
            rhs = Fraction(a) ** (k // 2)
            if not _nice_fraction(rhs):
                continue
            d = k - c * r
            if abs(d) > 35:
                continue
            body = '\\sqrt{{{}^{{{}}}}}={}'.format(
                a, linear_expr(c, d), latex_number(rhs)
            )
            answer = r
        else:
            continue
        return {
            'condition': render_condition(body, style),
            'answer': answer,
        }


def root_power_equation(sample=None):
    """Произведение корней степеней одного основания (4 записи)."""
    check_sample(sample)
    style = 'resolve'
    if sample and 'Найдите корень' in sample:
        style = 'find_root'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'root_power_equation')
        a = randint(2, 9)
        n = pick([2, 3, 4, 5])
        m = pick([2, 3, 4, 5])
        r = randint(-10, 10)
        c = pick([-2, -1, 1, 2])
        q = randint(-3, 4)
        length = q * n
        d = length - c * r
        if abs(d) > 18:
            continue
        s = q * m + 1
        if s == 0 or abs(s) > 8:
            continue
        rhs = sqrt_latex('{}^{{{}}}'.format(a, s), m)
        if s == 1:
            rhs = sqrt_latex(str(a), m)
        exp = linear_expr(c, d)
        body = '{}\\cdot {}={}'.format(
            sqrt_latex('{}^{{{}}}'.format(a, exp), n),
            sqrt_latex(str(a), m),
            rhs,
        )
        return {
            'condition': render_condition(body, style),
            'answer': r,
        }


def rational_exponent_equation(sample=None):
    """a^{(cx+d)/(ex+f)} = b (3 записи)."""
    check_sample(sample)
    style = 'find_root' if sample and 'Найдите корень' in sample else 'resolve'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'rational_exponent_equation')
        a = randint(2, 5)
        r = randint(-8, 8)
        k = randint(-2, 3)
        e = pick([-1, 1])
        f = randint(-8, 8)
        if e * r + f == 0:
            continue
        c = randint(-3, 3)
        if c == 0:
            continue
        d = k * (e * r + f) - c * r
        if abs(d) > 30 or (c == k * e and d == k * f):
            continue
        rhs = Fraction(a) ** k
        if not _nice_fraction(rhs):
            continue
        numerator = linear_expr(c, d)
        denominator = linear_expr(e, f)
        body = '{}^{{\\frac{{{}}}{{{}}}}}={}'.format(
            a, numerator, denominator, latex_number(rhs)
        )
        return {
            'condition': render_condition(body, style),
            'answer': r,
        }


def _common_base_variant(sample):
    text = sample or ''
    if not text:
        return pick(['product', 'quotient', 'roots', 'equal_exponents', 'square_exponent'])
    if 'x^{2}' in text or 'x^{2}' in text.replace(' ', ''):
        return 'square_exponent'
    if ':' in text:
        return 'quotient'
    if '\\sqrt' in text:
        return 'roots'
    if text.count('\\frac{') >= 2 and '^' in text:
        return 'fractional'
    if '\\cdot' in text:
        return 'product'
    return 'equal_exponents'


def common_base_equation(sample=None):
    """Разные основания, приводимые к общему (25 записей)."""
    sample = check_sample(sample)
    variant = _common_base_variant(sample)
    style = 'find_root' if sample and 'Найдите корень' in sample else 'resolve'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'common_base_equation')
        r = randint(-8, 8)
        c = pick([-2, -1, 1, 2])
        if variant == 'product':
            a = randint(2, 5)
            b = randint(2, 6)
            if a == b:
                continue
            k = randint(-2, 3)
            d = k - c * r
            if abs(d) > 20:
                continue
            rhs = Fraction(a * b) ** k
            if not _nice_fraction(rhs):
                continue
            exp = linear_expr(c, d)
            body = '{}^{{{}}}\\cdot {}^{{{}}}={}'.format(
                a, exp, b, exp, latex_number(rhs)
            )
        elif variant == 'quotient':
            a_base = pick([Fraction(1, 5), Fraction(1, 2), Fraction(2, 3), Fraction(3, 4)])
            b = randint(2, 5)
            ratio = a_base / b
            k = randint(-2, 3)
            rhs = ratio ** k
            rhs_text = decimal_latex(rhs) if random.random() < 0.5 else None
            rhs_render = rhs_text if rhs_text is not None and len(rhs_text) <= 10 else latex_number(rhs)
            d = k - c * r
            if abs(d) > 20 or not _nice_fraction(rhs, 1000000, 100000):
                continue
            exp = linear_expr(c, d)
            body = '{}^{{{}}}:{}^{{{}}}={}'.format(
                latex_base(a_base), exp, b, exp, rhs_render
            )
        elif variant == 'roots':
            a = randint(2, 6)
            n = pick([2, 3, 4, 5])
            m = pick([2, 3, 4, 5])
            q = randint(-2, 3)
            common = q * (n * m)
            length = common
            d1 = length - c * r
            if abs(d1) > 25:
                continue
            c2 = pick([-2, -1, 1, 2])
            target_right = common * m // n
            d2 = target_right - c2 * r
            if abs(d2) > 25:
                continue
            left = sqrt_latex('{}^{{{}}}'.format(a, linear_expr(c, d1)), n)
            right = sqrt_latex('{}^{{{}}}'.format(a, linear_expr(c2, d2)), m)
            body = '{}={}'.format(left, right)
        elif variant == 'equal_exponents':
            a = randint(2, 5)
            b = randint(6, 9)
            if a == b:
                continue
            if random.random() < 0.5:
                c1 = pick([-2, -1, 1, 2])
                d1 = -c1 * r
                exp = linear_expr(c1, d1)
                body = '{}^{{{}}}={}^{{{}}}'.format(a, exp, b, exp)
            else:
                # пропорциональные показатели с нулём в x = r
                c1 = pick([-2, -1, 1, 2])
                c2 = pick([-2, -1, 1, 2])
                d1 = -c1 * r
                d2 = -c2 * r
                body = '{}^{{{}}}={}^{{{}}}'.format(
                    a, linear_expr(c1, d1), b, linear_expr(c2, d2)
                )
        elif variant == 'fractional':
            a = randint(2, 5)
            s = randint(-6, 6)
            w = randint(-6, 6)
            if s == r or w == r:
                continue
            candidate_e = randint(-2, 2)
            p = pick([-2, -1, 1, 2])
            u = pick([-2, -1, 1, 2])
            # exponent_left(r) = 2 * candidate_e, exponent_right(r) = candidate_e
            exp_left_val = Fraction(2 * candidate_e)
            exp_right_val = Fraction(candidate_e)
            q1 = exp_left_val * (r - s) - p * r
            v = exp_right_val * (r - w) - u * r
            if q1.denominator != 1 or v.denominator != 1:
                continue
            q1 = int(q1)
            v = int(v)
            if max(abs(q1), abs(v)) > 20:
                continue
            num1 = linear_expr(p, q1)
            den1 = linear_expr(1, -s)
            num2 = linear_expr(u, v)
            den2 = linear_expr(1, -w)
            body = '{}^{{\\frac{{{}}}{{{}}}}}=({})^{{\\frac{{{}}}{{{}}}}}'.format(
                a, num1, den1, a * a, num2, den2
            )
        elif variant == 'square_exponent':
            a = randint(2, 5)
            if abs(r) > 4:
                continue
            rhs = Fraction(a) ** (-r * r)
            if not _nice_fraction(rhs, 1000000, 100000):
                continue
            body = '{}^{{x^{{2}}{}}}={}'.format(
                a,
                ('-{}x'.format(2 * r) if r > 0 else '+{}x'.format(-2 * r)) if r != 0 else '',
                latex_number(rhs),
            )
        else:
            continue
        return {
            'condition': render_condition(body, style),
            'answer': r,
        }


def _reciprocal_variant(sample):
    text = sample or ''
    if not text:
        return pick(['same', 'reciprocal', 'power', 'decimal'])
    if '0,' in text:
        return 'decimal'
    if '\\left(\\frac' in text:
        return 'fraction'
    if 'Найдите корень' in text:
        return 'same'
    return pick(['same', 'reciprocal', 'power'])


def reciprocal_base_equation(sample=None):
    """Одинаковые/взаимно обратные основания по обе стороны (13 записей)."""
    sample = check_sample(sample)
    variant = _reciprocal_variant(sample)
    if variant == 'fraction':
        variant = pick(['reciprocal', 'power', 'same'])
    style = 'find_root' if sample and 'Найдите корень' in sample else 'resolve'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'reciprocal_base_equation')
        r = randint(-8, 8)
        c1 = pick([-2, -1, 1, 2])
        c2 = pick([-2, -1, 1, 2])
        if variant == 'decimal':
            base = pick([Fraction(4, 5), Fraction(3, 4), Fraction(1, 8), Fraction(1, 4)])
            inverse = 1 / base
            if decimal_latex(base) is None or decimal_latex(inverse) is None:
                continue
            v = randint(1, 4)
            d1 = v - c1 * r
            d2 = -v - c2 * r
            if abs(d1) > 20 or abs(d2) > 20:
                continue
            body = '{}^{{{}}}={}^{{{}}}'.format(
                latex_base(base, decimal=True), linear_expr(c1, d1),
                latex_base(inverse, decimal=True), linear_expr(c2, d2),
            )
        elif variant == 'same':
            p = randint(1, 5)
            q = randint(p + 1, 9)
            base = Fraction(p, q)
            v = randint(-3, 4)
            d1 = v - c1 * r
            d2 = v - c2 * r
            if abs(d1) > 20 or abs(d2) > 20:
                continue
            body = '{}^{{{}}}={}^{{{}}}'.format(
                latex_base(base), linear_expr(c1, d1),
                latex_base(base), linear_expr(c2, d2),
            )
        elif variant == 'power':
            p = randint(1, 4)
            q = randint(p + 1, 7)
            base = Fraction(p, q)
            v = randint(1, 3)
            d1 = v - c1 * r
            d2 = 2 * v - c2 * r
            if abs(d1) > 20 or abs(d2) > 20:
                continue
            body = '{}^{{{}}}={}^{{{}}}'.format(
                latex_base(base * base), linear_expr(c1, d1),
                latex_base(base), linear_expr(c2, d2),
            )
        else:  # reciprocal
            p = randint(1, 5)
            q = randint(p + 1, 9)
            base = Fraction(p, q)
            v = randint(1, 4)
            d1 = v - c1 * r
            d2 = -v - c2 * r
            if abs(d1) > 20 or abs(d2) > 20:
                continue
            body = '{}^{{{}}}={}^{{{}}}'.format(
                latex_base(base), linear_expr(c1, d1),
                latex_base(1 / base), linear_expr(c2, d2),
            )
        return {
            'condition': render_condition(body, style),
            'answer': r,
        }


def conjugate_base_equation(sample=None):
    """Сопряжённые основания с произведением 1 (4 записи)."""
    check_sample(sample)
    style = 'resolve'
    pairs = [
        ('7+4\\sqrt{3}', '7-4\\sqrt{3}'),
        ('\\sqrt{2}+1', '\\sqrt{2}-1'),
        ('2+\\sqrt{3}', '2-\\sqrt{3}'),
        ('\\sqrt{3}-\\sqrt{2}', '\\sqrt{3}+\\sqrt{2}'),
    ]
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'conjugate_base_equation')
        left, right = pick(pairs)
        if random.random() < 0.5:
            left, right = right, left
        r = randint(-8, 8)
        c = pick([-3, -2, -1, 1, 2, 3])
        v = pick([-3, -2, -1, 1, 2, 3])
        d = v - c * r
        if abs(d) > 20:
            continue
        exp = linear_expr(c, d)
        k = -v
        if k == 0:
            rhs = '1'
        elif k == 1:
            rhs = right
        else:
            rhs = '({})^{{{}}}'.format(right, k)
        body = '({})^{{{}}}={}'.format(left, exp, rhs)
        return {
            'condition': render_condition(body, style),
            'answer': r,
        }


def factor_common_power_equation(sample=None):
    """Вынесение общего множителя (фаза 2, 22 записи)."""
    check_sample(sample)
    style = 'find_root' if sample and 'Найдите корень' in sample else 'resolve'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'factor_common_power_equation')
        a = randint(2, 5)
        r = randint(-5, 6)
        term_count = randint(2, 3)
        shifts = random.sample(range(-2, 4), term_count)
        coefs = []
        for _ in range(term_count):
            coef = pick([-6, -5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 6, 7, 8])
            if not coefs and coef < 0:
                coef = abs(coef)
            coefs.append(coef)
        combined = sum(Fraction(coef) * (Fraction(a) ** shift)
                       for coef, shift in zip(coefs, shifts))
        if combined == 0 or abs(combined) > 500:
            continue
        rhs = combined * (Fraction(a) ** r)
        if not _nice_fraction(rhs, 10000000, 100000):
            continue
        terms = []
        for coef, shift in zip(coefs, shifts):
            exp = linear_expr(1, shift)
            terms.append((coef, '{}^{{{}}}'.format(a, exp)))
        body = '{}={}'.format(build_terms(terms), latex_number(rhs))
        return {
            'condition': render_condition(body, style),
            'answer': r,
        }


def grouping_multi_base_equation(sample=None):
    """Группировка двух оснований (фаза 2, 15 записей)."""
    check_sample(sample)
    style = 'find_root' if sample and 'Найдите корень' in sample else 'resolve'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'grouping_multi_base_equation')
        a = randint(2, 5)
        b = randint(2, 5)
        if a == b:
            continue
        r = randint(-2, 2)
        ratio = Fraction(a, b) ** r
        p = ratio.numerator
        q = ratio.denominator
        if p <= 0 or q <= 0 or max(p, q) > 25:
            continue
        c_coef = pick([-3, -2, -1, 1, 2, 3])
        a_coef = c_coef + q
        b_coef = pick([-3, -2, -1, 1, 2, 3])
        d_coef = b_coef + p
        if 0 in (a_coef, c_coef, b_coef, d_coef):
            continue
        if max(abs(a_coef), abs(c_coef), abs(b_coef), abs(d_coef)) > 100:
            continue
        left = build_terms([
            (a_coef, '{}^{{x}}'.format(a)),
            (b_coef, '{}^{{x}}'.format(b)),
        ])
        right = build_terms([
            (c_coef, '{}^{{x}}'.format(a)),
            (d_coef, '{}^{{x}}'.format(b)),
        ])
        body = '{}={}'.format(left, right)
        return {
            'condition': render_condition(body, style),
            'answer': r,
        }


def factor_grouping_roots_sum_equation(sample=None):
    """Группировка (a^x-a^r1)(b^x-b^r2)=0, ответ — сумма корней (4 записи)."""
    check_sample(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'factor_grouping_roots_sum_equation')
        a = randint(2, 4)
        b = randint(2, 4)
        if a == b:
            continue
        r1 = randint(0, 3)
        r2 = randint(0, 3)
        if r1 == r2:
            continue
        coef_b = b ** r2
        coef_a = a ** r1
        coef_const = coef_a * coef_b
        if max(coef_b, coef_a, coef_const) > 10000:
            continue
        left = build_terms([
            (1, '{}^{{x}}'.format(a * b)),
            (-coef_b, '{}^{{x}}'.format(a)),
        ])
        right = build_terms([
            (coef_a, '{}^{{x}}'.format(b)),
            (-coef_const, '1'),
        ])
        body = '{}={}'.format(left, right)
        return {
            'condition': render_condition(body, 'resolve_sum'),
            'answer': r1 + r2,
        }


def _substitution_variant(sample):
    text = sample or ''
    if not text:
        return pick(['classic', 'reciprocal', 'sqrt_x', 'fraction_base'])
    compact = text.replace(' ', '')
    if 'x^{2}' in compact:
        return 'x_squared'
    if re.search(r'\\frac\{1\}\{x\}\s*\+\s*x', text) or '\\frac{1}{x}+x' in compact:
        return 'x_plus_inv_x'
    if '\\frac{1}{x}' in compact or '\\frac{2}{x}' in compact:
        return 'inv_x'
    if '\\sqrt' in text:
        return 'sqrt_x'
    if '\\left(\\frac' in text or '(\\frac' in text:
        return 'fraction_base'
    if re.search(r'\\frac\{\d+\}\{[^{}]*\^\s*\{', text):
        return 'reciprocal'
    if re.search(r'\{}\^\{{\s*\d+\s*\^\s*\{{', text):
        return 'classic'
    return pick(['classic', 'reciprocal'])


def substitution_quadratic_equation(sample=None):
    """Замена переменной -> квадратное уравнение (фаза 2, 26 записей)."""
    sample = check_sample(sample)
    variant = _substitution_variant(sample)
    style = 'find_root' if sample and 'Найдите корень' in sample else 'resolve'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'substitution_quadratic_equation')
        r = randint(-2, 4)
        if variant == 'classic':
            a = randint(2, 5)
            t0 = Fraction(a) ** r
            coeffs = clear_fraction_quadratic(t0, -1)
            if coeffs is None:
                continue
            A, B, C = coeffs
            if max(abs(A), abs(B), abs(C)) > 50000:
                continue
            base = str(a)
            body = build_terms([
                (A, '{}^{{2x}}'.format(base)),
                (B, '{}^{{x}}'.format(base)),
                (C, '1'),
            ]) + '=0'
            answer = r
        elif variant == 'reciprocal':
            a = randint(2, 5)
            r = randint(1, 4)
            t0 = a ** r
            B = t0 - 1
            left = '{}^{{x}}'.format(a)
            if B != 0:
                if B > 0:
                    left = '{}-{}'.format(left, B)
                else:
                    left = '{}+{}'.format(left, -B)
            body = '{}=\\frac{{{}}}{{{}^{{x}}}}'.format(left, t0, a)
            answer = r
        elif variant == 'sqrt_x':
            a = randint(2, 5)
            shift = randint(0, 3)
            s = randint(1, 3)
            r = s * s + shift
            t0 = a ** s
            A, B, C = 1, 1 - t0, -t0
            rad = '\\sqrt{{x}}'.format() if shift == 0 else '\\sqrt{{x-{}}}'.format(shift)
            body = build_terms([
                (A, '{}^{{2{}}}'.format(a, rad)),
                (B, '{}^{{{}}}'.format(a, rad)),
                (C, '1'),
            ]) + '=0'
            answer = r
        elif variant == 'inv_x':
            r = randint(1, 3)
            m = randint(2, 4)
            a = m ** r
            if a > 100:
                continue
            t0 = m
            A, B, C = 1, 1 - t0, -t0
            body = build_terms([
                (A, '{}^{{\\frac{{2}}{{x}}}}'.format(a)),
                (B, '{}^{{\\frac{{1}}{{x}}}}'.format(a)),
                (C, '1'),
            ]) + '=0'
            answer = r
        elif variant == 'x_plus_inv_x':
            a = randint(2, 4)
            r = pick([1, -1])
            t0 = Fraction(a) ** (2 * r)
            coeffs = clear_fraction_quadratic(t0, -1)
            if coeffs is None:
                continue
            A, B, C = coeffs
            if max(abs(A), abs(B), abs(C)) > 50000:
                continue
            body = build_terms([
                (A, '{}^{{2x+\\frac{{2}}{{x}}}}'.format(a)),
                (B, '{}^{{x+\\frac{{1}}{{x}}}}'.format(a)),
                (C, '1'),
            ]) + '=0'
            answer = r
        elif variant == 'fraction_base':
            base = pick([
                Fraction(2, 3), Fraction(3, 4),
                Fraction(1, 2), Fraction(4, 9),
            ])
            r = randint(1, 3)
            t0 = base ** r
            coeffs = clear_fraction_quadratic(t0, -1)
            if coeffs is None:
                continue
            A, B, C = coeffs
            if max(abs(A), abs(B), abs(C)) > 50000:
                continue
            body = build_terms([
                (A, '{}^{{2x}}'.format(latex_base(base))),
                (B, '{}^{{x}}'.format(latex_base(base))),
                (C, '1'),
            ]) + '=0'
            answer = r
        elif variant == 'x_squared':
            a = randint(2, 5)
            body = build_terms([
                (a, '{}^{{2x^{{2}}}}'.format(a)),
                (-(a + 1), '{}^{{x^{{2}}}}'.format(a)),
                (1, '1'),
            ]) + '=0'
            answer = 0
        else:
            continue
        return {
            'condition': render_condition(body, style),
            'answer': answer,
        }


def _rational_substitution_variant(sample):
    text = sample or ''
    if '9^{x}' in text and '3^{x}-3' in text:
        return 'pole_cancel'
    if '3^{x}-3' in text and '\\frac{9^{x}' in text:
        return 'pole_cancel'
    return 'fraction_equality'


def substitution_rational_equation(sample=None):
    """Замена переменной -> дробно-рациональное уравнение (4 записи)."""
    sample = check_sample(sample)
    variant = _rational_substitution_variant(sample)
    style = 'find_root' if sample and 'Найдите корень' in sample else 'resolve'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'substitution_rational_equation')
        a = randint(2, 4)
        r = randint(1, 4)
        if variant == 'fraction_equality':
            t0 = a ** r
            if t0 > 256:
                continue
            p = 2 - t0
            q = t0
            left_den = '{}^{{x}}'.format(a)
            if p > 0:
                left_den = '{}+{}'.format(left_den, p)
            elif p < 0:
                left_den = '{}-{}'.format(left_den, abs(p))
            body = '\\frac{{1}}{{{}}}=\\frac{{{}^{{x}}}}{{{}^{{x}}+{}}}'.format(
                left_den, a, a, q
            )
            answer = r
        else:
            t0 = a ** r
            if t0 > 81:
                continue
            pole = randint(1, t0 - 1) if t0 > 1 else 1
            if pole == t0:
                continue
            shift = randint(1, 9)
            # (t - pole) * (t - t0 + shift) / (t - pole) = shift
            B = shift - t0 - pole
            C = pole * (t0 - shift)
            numerator = build_terms([
                (1, '{}^{{2x}}'.format(a)),
                (B, '{}^{{x}}'.format(a)),
                (C, '1'),
            ])
            denominator = '{}^{{x}}-{}'.format(a, pole)
            body = '\\frac{{{}}}{{{}}}={}'.format(numerator, denominator, shift)
            answer = r
        return {
            'condition': render_condition(body, style),
            'answer': answer,
        }


def _aggregate_variant(sample):
    text = sample or ''
    if not text:
        return pick(['sum', 'min', 'max'])
    if 'сумму' in text or 'сумма' in text:
        return 'sum'
    if 'произведение' in text or 'произведен' in text:
        return 'product'
    if 'меньший' in text or 'минимальный' in text:
        return 'min'
    if 'максимальный' in text or 'больший' in text:
        return 'max'
    return pick(['sum', 'min', 'max'])


def _k_minus_x(k):
    if k == 0:
        return '-x'
    if k > 0:
        return '{}-x'.format(k)
    return '-x-{}'.format(abs(k))


def substitution_roots_aggregate_equation(sample=None):
    """Замена + сумма/меньший/больший/произведение корней (6 записей)."""
    sample = check_sample(sample)
    variant = _aggregate_variant(sample)
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'substitution_roots_aggregate_equation')
        if variant == 'product':
            a = pick([2, 3, 5, 6, 7])
            r1, r2 = pick([2, 4, 6]), pick([2, 4, 6])
            if r1 == r2:
                continue
            u1 = a ** (r1 // 2)
            u2 = a ** (r2 // 2)
            if max(u1, u2, u1 * u2) > 5000:
                continue
            middle = u1 + u2
            body = build_terms([
                (1, '{}^{{x}}'.format(a)),
                (-middle, '\\left(\\sqrt{{{}}}\\right)^{{x}}'.format(a)),
                (u1 * u2, '1'),
            ]) + '=0'
            style = 'resolve_product'
            answer = r1 * r2
        else:
            a = randint(2, 5)
            r1 = randint(0, 4)
            r2 = randint(0, 4)
            if r1 == r2:
                continue
            k = r1 + r2
            d_val = a ** r1 + a ** r2
            if d_val > 100000:
                continue
            body = '{}^{{x}}+{}^{{{}}}={}'.format(
                a, a, _k_minus_x(k), d_val
            )
            if variant == 'sum':
                style = 'find_sum'
                answer = r1 + r2
            elif variant == 'min':
                style = pick(['find_smallest', 'find_minimal'])
                answer = min(r1, r2)
            else:
                style = pick(['find_maximal'])
                answer = max(r1, r2)
        return {
            'condition': render_condition(body, style),
            'answer': answer,
        }


def homogeneous_equation(sample=None):
    """Однородное уравнение (фаза 2, 9 записей; 10-я — № 14027 не трогаем)."""
    check_sample(sample)
    style = 'resolve'
    tries = 0
    while True:
        tries += 1
        _iter_guard(tries, 'homogeneous_equation')
        a = randint(2, 5)
        b = randint(2, 5)
        if a == b:
            continue
        r = randint(-2, 3)
        t0 = Fraction(a, b) ** r
        coeffs = clear_fraction_quadratic(t0, -1)
        if coeffs is None:
            continue
        A, B, C = coeffs
        if max(abs(A), abs(B), abs(C)) > 50000:
            continue
        body = build_terms([
            (A, '{}^{{2x}}'.format(a)),
            (B, '{}^{{x}}'.format(a * b)),
            (C, '{}^{{2x}}'.format(b)),
        ]) + '=0'
        return {
            'condition': render_condition(body, style),
            'answer': r,
        }


FAMILY_IDS = {
    'simple_power_equation': [
        3667, 3668, 3679, 7536, 7545, 7547, 7551, 7556, 7588, 9315, 9379,
        13725, 13833, 13834, 13836, 13841, 13842, 13843, 13845, 13848, 13849,
        13852, 13853, 13856, 13857, 13858, 13873, 13985, 64123, 64141, 64159,
        64177, 64195, 64213, 64231, 64249, 64267, 64285, 64303, 64321, 64339,
        64357, 64375, 64393, 64411, 64429, 64447, 64465, 64483, 64501, 64519,
        64555, 64573, 64591, 64609, 64627, 64645, 64663, 64681, 64699, 64717,
        64735, 64753, 64771, 64789, 64807, 64825, 64843, 64861, 64879, 64897,
        64915, 64933, 64951, 64969, 64987, 65005, 65023, 65041, 65059, 65077,
        65095, 65113, 65131, 65149, 65167, 65185, 65203, 65221, 65239, 65257,
        65275, 65293, 65311, 65329, 65347, 65365, 65383, 65401, 65419, 65437,
        65455, 65473, 65491, 65509, 65527, 65545, 65563, 65581, 65599, 65617,
        65635, 65653, 65671, 65689, 65707, 65725, 65743, 65761, 66147, 66167,
        66187, 66207, 66227, 66247, 66267, 66287, 66627, 66647, 66667, 66687,
        66707, 66727, 66747, 67065, 67083, 67101, 67119, 67137, 67155, 67173,
        67191, 67209, 67227, 67245, 67263, 67281, 67299, 67317, 67335, 68217,
        68235, 68253, 68271, 68289, 68325, 68343, 68361, 68379, 68397, 68415,
        68433, 68451,
    ],
    'root_power_equation': [3718, 13889, 13892, 13895],
    'rational_exponent_equation': [3740, 7569, 13913],
    'common_base_equation': [
        3705, 3706, 3719, 3721, 3743, 3746, 3748, 3827, 7572, 7573, 7575,
        7595, 7608, 7704, 13896, 13897, 13898, 13909, 13914, 13916, 13917,
        13921, 13937, 13938, 13939,
    ],
    'reciprocal_base_equation': [
        3665, 3666, 3675, 3716, 3736, 7582, 7583, 13880, 13883, 13884,
        13885, 13886, 13910,
    ],
    'conjugate_base_equation': [7648, 7649, 7650, 7651],
    'factor_common_power_equation': [
        3691, 3692, 3693, 3694, 3731, 3733, 3801, 7563, 7600, 7603, 7676,
        7677, 7693, 13859, 13860, 13861, 13901, 13904, 13971, 13972, 13974,
        14005,
    ],
    'grouping_multi_base_equation': [
        3753, 3754, 3755, 3756, 3757, 3759, 3763, 7623, 7631, 7635, 13906,
        13923, 13924, 13932, 13951,
    ],
    'factor_grouping_roots_sum_equation': [68740, 68766, 68792, 68844],
    'substitution_quadratic_equation': [
        3728, 3795, 3823, 3825, 7654, 7658, 7659, 7667, 7682, 7683, 7687,
        7694, 13954, 13955, 13956, 13963, 13968, 13978, 13979, 13980, 13983,
        13987, 13990, 13991, 13998, 14001,
    ],
    'substitution_rational_equation': [3828, 7690, 13984, 13994],
    'substitution_roots_aggregate_equation': [
        7663, 13961, 13969, 13970, 68870, 68896,
    ],
    'homogeneous_equation': [
        3848, 3853, 7719, 7722, 14018, 14020, 14023, 14025, 14032,
    ],
}


FAMILY_FUNCTIONS = {
    'simple_power_equation': simple_power_equation,
    'root_power_equation': root_power_equation,
    'rational_exponent_equation': rational_exponent_equation,
    'common_base_equation': common_base_equation,
    'reciprocal_base_equation': reciprocal_base_equation,
    'conjugate_base_equation': conjugate_base_equation,
    'factor_common_power_equation': factor_common_power_equation,
    'grouping_multi_base_equation': grouping_multi_base_equation,
    'factor_grouping_roots_sum_equation': factor_grouping_roots_sum_equation,
    'substitution_quadratic_equation': substitution_quadratic_equation,
    'substitution_rational_equation': substitution_rational_equation,
    'substitution_roots_aggregate_equation': substitution_roots_aggregate_equation,
    'homogeneous_equation': homogeneous_equation,
}


SAMPLE_3667 = r'Решите уравнение:\(2^{2x+1}=32\)'
SAMPLE_13842 = r'Решите уравнение:\(\left(\frac{1}{3}\right)^{x+1}=\frac{1}{81}\)'
SAMPLE_9315 = r'Решите уравнение:\((0,3)^{x}=0,027\)'
SAMPLE_7551 = r'Решите уравнение:\((\sqrt{3})^{x}=\frac{1}{3}\)'
SAMPLE_13834 = r'Решите уравнение:\(2^{x}=1\)'
SAMPLE_3679 = r'Решите уравнение:\(2^{x}-2=0\)'
SAMPLE_13857 = r'Решите уравнение:\(5\cdot 3^{x}=15\)'
SAMPLE_13873 = r'Решите уравнение:\(\sqrt{2^{x}}=4\)'
SAMPLE_64123 = r'Найдите корень уравнения $5^{x-18}=\frac{1}{25}$.'
SAMPLE_66147 = r'Найдите корень уравнения  $ 6^{-6+x} = 36 $.'
SAMPLE_13985 = r'Решите уравнение:\(\frac{0,2^{x-0,5}}{\sqrt{5}}=5\cdot 0,04^{x-1}\)'
SAMPLE_3718 = r'Решите уравнение:\(\sqrt[3]{5^{x-1}}\cdot \sqrt{5}=5\)'
SAMPLE_3740 = r'Решите уравнение:\(3^{\frac{2-x}{x-5}}=\frac{1}{9}\)'
SAMPLE_3705 = r'Решите уравнение:\(2^{x}\cdot 3^{x}=6\)'
SAMPLE_7575 = r'Решите уравнение:\(\left(\frac{1}{5}\right)^{x}:2^{x}=0,01\)'
SAMPLE_3719 = r'Решите уравнение:\(\sqrt[9]{4^{2x+1}}\cdot \sqrt[5]{2}=2\)'
SAMPLE_3827 = r'Решите уравнение:\((\sqrt[3]{2})^{x+6}=(\sqrt[3]{17})^{x+6}\)'
SAMPLE_13939 = r'Решите уравнение:\(3^{\frac{x+2}{4}}=5^{x+2}\)'
SAMPLE_13914 = (
    r'Решите уравнение:\(32^{\frac{x+5}{x-7}}=0,25\cdot 128^{\frac{x+17}{x-3}}\)'
)
SAMPLE_7704 = r'Решите уравнение:\(2^{x-1}-2^{x-2}=6\cdot 3^{2-x}\)'
SAMPLE_7608 = r'Решите уравнение:\(3^{x^{2}-\frac{5}{7}x}=\sqrt[7]{9}\)'
SAMPLE_3716 = r'Решите уравнение:\((0,8)^{3-2x}=(1,25)^{3}\)'
SAMPLE_3736 = r'Решите уравнение:\(\left(\frac{3}{4}\right)^{x+1}=\left(\frac{4}{3}\right)^{2x+5}\)'
SAMPLE_3665 = r'Решите уравнение:\(\left(\frac{1}{2}\right)^{x-1}=\left(\frac{1}{2}\right)^{2}\)'
SAMPLE_7648 = r'Решите уравнение:\((7+4\sqrt{3})^{3x-1}=7-4\sqrt{3}\)'
SAMPLE_3693 = r'Решите уравнение:\(3^{x+1}+3^{x}=108\)'
SAMPLE_3692 = r'Решите уравнение:\(2+3^{x-2}=3^{x-1}\)'
SAMPLE_7677 = r'Решите уравнение:\(2^{12x-1}-4^{6x-1}+8^{4x-1}-16^{3x-1}=1280\)'
SAMPLE_13972 = (
    r'Решите уравнение:\(5^{4x+1}+\left(\frac{1}{5}\right)^{1-4x}+25^{2x}'
    r'-\frac{1}{5^{2-4x}}=770\)'
)
SAMPLE_3755 = r'Решите уравнение:\(7^{x}-5^{x+1}=3\cdot 5^{x-1}-13\cdot 7^{x-1}\)'
SAMPLE_13906 = (
    r'Решите уравнение:\(3^{x-1}\cdot 2^{x+1}+2^{x-1}\cdot 3^{x}=\frac{7}{36}\)'
)
SAMPLE_68740 = (
    r'Решите уравнение $48^{x}-9\cdot16^{x}=2\cdot3^{x}-18$ '
    r'(Если уравнение имеет более одного корня, то в бланке ответов '
    r'запишите сумму корней).'
)
SAMPLE_7654 = r'Решите уравнение:\(4^{x}-3\cdot 2^{x+2}=64\)'
SAMPLE_3795 = r'Решите уравнение:\(6^{x}-35=\frac{36}{6^{x}}\)'
SAMPLE_3823 = r'Решите уравнение:\(5^{\sqrt{x}}-5^{3-\sqrt{x}}=20\)'
SAMPLE_13987 = r'Решите уравнение:\(16^{\frac{1}{x}}-20\cdot 2^{\frac{2}{x}-2}+4=0\)'
SAMPLE_13990 = r'Решите уравнение:\(4^{\frac{1}{x}+x}-5\cdot 2^{\frac{1}{x}+x}+4=0\)'
SAMPLE_7683 = r'Решите уравнение:\(3\cdot 9^{x^{2}+1}-5\cdot 3^{x^{2}+2}+18=0\)'
SAMPLE_13978 = (
    r'Решите уравнение:\(18\cdot \left(\frac{4}{9}\right)^{x}'
    r'-35\cdot \left(\frac{2}{3}\right)^{x}+12=0\)'
)
SAMPLE_3828 = r'Решите уравнение:\(\frac{2}{2^{x}+1}=\frac{2^{x}}{2^{x}+6}\)'
SAMPLE_13984 = (
    r'Решите уравнение:\(\frac{9^{x}-12\cdot 3^{x}+27}{3^{x}-3}=18\)'
)
SAMPLE_13969 = r'Найдите сумму корней уравнения\(5^{x}+5^{2-x}=26\)'
SAMPLE_7663 = (
    r'Найдите меньший корень уравнения\(25^{\frac{1}{x}}+1=6\cdot '
    r'5^{\frac{1}{x}-\frac{1}{2}}\)'
)
SAMPLE_68870 = (
    r'Решите уравнение $3^{x}-26\cdot\left(\sqrt{3}\right)^{x}-27=0$. '
    r'(Если уравнение имеет более одного корня, то в бланке ответов '
    r'запишите их произведение.)'
)
SAMPLE_3848 = r'Решите уравнение:\(3\cdot 2^{2x}+6^{x}-2\cdot 3^{2x}=0\)'
SAMPLE_14020 = r'Решите уравнение:\(3\cdot 16^{x}+36^{x}=2\cdot 81^{x}\)'


def task_3667():
    return simple_power_equation(SAMPLE_3667)


def task_13842():
    return simple_power_equation(SAMPLE_13842)


def task_9315():
    return simple_power_equation(SAMPLE_9315)


def task_7551():
    return simple_power_equation(SAMPLE_7551)


def task_13834():
    return simple_power_equation(SAMPLE_13834)


def task_3679():
    return simple_power_equation(SAMPLE_3679)


def task_13857():
    return simple_power_equation(SAMPLE_13857)


def task_13873():
    return simple_power_equation(SAMPLE_13873)


def task_64123():
    return simple_power_equation(SAMPLE_64123)


def task_66147():
    return simple_power_equation(SAMPLE_66147)


def task_13985():
    return simple_power_equation(SAMPLE_13985)


def task_3718():
    return root_power_equation(SAMPLE_3718)


def task_3740():
    return rational_exponent_equation(SAMPLE_3740)


def task_3705():
    return common_base_equation(SAMPLE_3705)


def task_7575():
    return common_base_equation(SAMPLE_7575)


def task_3719():
    return common_base_equation(SAMPLE_3719)


def task_3827():
    return common_base_equation(SAMPLE_3827)


def task_13939():
    return common_base_equation(SAMPLE_13939)


def task_13914():
    return common_base_equation(SAMPLE_13914)


def task_7704():
    return common_base_equation(SAMPLE_7704)


def task_7608():
    return common_base_equation(SAMPLE_7608)


def task_3716():
    return reciprocal_base_equation(SAMPLE_3716)


def task_3736():
    return reciprocal_base_equation(SAMPLE_3736)


def task_3665():
    return reciprocal_base_equation(SAMPLE_3665)


def task_7648():
    return conjugate_base_equation(SAMPLE_7648)


def task_3693():
    return factor_common_power_equation(SAMPLE_3693)


def task_3692():
    return factor_common_power_equation(SAMPLE_3692)


def task_7677():
    return factor_common_power_equation(SAMPLE_7677)


def task_13972():
    return factor_common_power_equation(SAMPLE_13972)


def task_3755():
    return grouping_multi_base_equation(SAMPLE_3755)


def task_13906():
    return grouping_multi_base_equation(SAMPLE_13906)


def task_68740():
    return factor_grouping_roots_sum_equation(SAMPLE_68740)


def task_7654():
    return substitution_quadratic_equation(SAMPLE_7654)


def task_3795():
    return substitution_quadratic_equation(SAMPLE_3795)


def task_3823():
    return substitution_quadratic_equation(SAMPLE_3823)


def task_13987():
    return substitution_quadratic_equation(SAMPLE_13987)


def task_13990():
    return substitution_quadratic_equation(SAMPLE_13990)


def task_7683():
    return substitution_quadratic_equation(SAMPLE_7683)


def task_13978():
    return substitution_quadratic_equation(SAMPLE_13978)


def task_3828():
    return substitution_rational_equation(SAMPLE_3828)


def task_13984():
    return substitution_rational_equation(SAMPLE_13984)


def task_13969():
    return substitution_roots_aggregate_equation(SAMPLE_13969)


def task_7663():
    return substitution_roots_aggregate_equation(SAMPLE_7663)


def task_68870():
    return substitution_roots_aggregate_equation(SAMPLE_68870)


def task_3848():
    return homogeneous_equation(SAMPLE_3848)


def task_14020():
    return homogeneous_equation(SAMPLE_14020)
