"""Вспомогательные функции для генераторов показательных уравнений.

Только стандартная библиотека. Модуль не импортирует Flask.
"""

import random
from fractions import Fraction

try:
    from task_errors import ParamError, BudgetError
except ImportError:  # автономный запуск вне диспетчера
    class ParamError(ValueError):
        pass

    class BudgetError(RuntimeError):
        pass


MAX_TRIES = 20000


def pick(sequence):
    return random.choice(sequence)


def randint(low, high):
    return random.randint(low, high)


def linear_expr(c, d, var='x'):
    """Линейное выражение c*var+d в стиле выгрузки: 2x-3, x+1, -x+5."""
    c = int(c)
    d = int(d)
    if c == 0:
        return str(d)
    if c == 1:
        result = var
    elif c == -1:
        result = '-' + var
    else:
        result = '{}{}'.format(c, var)
    if d > 0:
        result += '+{}'.format(d)
    elif d < 0:
        result += '-{}'.format(abs(d))
    return result


def linear_expr_paren(c, d):
    text = linear_expr(c, d)
    if '+' in text[1:] or text.startswith('-'):
        return text
    return text


def power_latex(base, exponent):
    return '{}^{{{}}}'.format(base, exponent)


def decimal_latex(value):
    """Точная десятичная запись Fraction с запятой или None, если дробь не конечная."""
    fr = Fraction(value)
    sign = '-' if fr < 0 else ''
    fr = abs(fr)
    if fr.denominator == 1:
        return sign + str(fr.numerator)
    denominator = fr.denominator
    twos = 0
    fives = 0
    rest = denominator
    while rest % 2 == 0:
        twos += 1
        rest //= 2
    while rest % 5 == 0:
        fives += 1
        rest //= 5
    if rest != 1:
        return None
    digits = max(twos, fives)
    if digits == 0:
        return sign + str(fr.numerator)
    scaled = fr.numerator * (10 ** digits // denominator)
    text = str(scaled).rjust(digits + 1, '0')
    integer_part = text[:-digits]
    fraction_part = text[-digits:].rstrip('0')
    if not fraction_part:
        return sign + integer_part
    return sign + integer_part + ',' + fraction_part


def latex_number(value, force_decimal=False):
    fr = Fraction(value)
    if fr.denominator == 1:
        return str(fr.numerator)
    if force_decimal:
        text = decimal_latex(fr)
        if text is not None:
            return text
    numerator = fr.numerator
    denominator = fr.denominator
    sign = '-' if numerator < 0 else ''
    numerator = abs(numerator)
    return '{}\\frac{{{}}}{{{}}}'.format(sign, numerator, denominator)


def latex_base(value, decimal=False):
    """Основание степени: целое, \\left(\\frac{{p}}{{q}}\\right) или (0,3)."""
    fr = Fraction(value)
    if fr.denominator == 1:
        return str(fr.numerator)
    if decimal:
        text = decimal_latex(fr)
        if text is not None:
            return '({})'.format(text)
    sign = '-' if fr.numerator < 0 else ''
    return '{}\\left(\\frac{{{}}}{{{}}}\\right)'.format(
        sign, abs(fr.numerator), fr.denominator
    )


def sqrt_latex(expression, degree=None):
    if degree is None or degree == 1:
        return '\\sqrt{{{}}}'.format(expression)
    return '\\sqrt[{}]{{{}}}'.format(degree, expression)


def render_condition(body, style='resolve'):
    if style == 'resolve':
        return 'Решите уравнение:\\({}\\)'.format(body)
    if style == 'find_root':
        return 'Найдите корень уравнения ${}$.'.format(body)
    if style == 'find_smallest':
        return 'Найдите меньший корень уравнения\\({}\\)'.format(body)
    if style == 'find_minimal':
        return 'Найдите минимальный корень уравнения\\({}\\)'.format(body)
    if style == 'find_maximal':
        return 'Найдите максимальный корень уравнения\\({}\\)'.format(body)
    if style == 'find_sum':
        return 'Найдите сумму корней уравнения\\({}\\)'.format(body)
    if style == 'find_product':
        return 'Найдите произведение корней уравнения\\({}\\)'.format(body)
    if style == 'resolve_sum':
        return (
            'Решите уравнение ${}$ (Если уравнение имеет более одного корня, '
            'то в бланке ответов запишите сумму корней).'
        ).format(body)
    if style == 'resolve_product':
        return (
            'Решите уравнение ${}$. (Если уравнение имеет более одного корня, '
            'то в бланке ответов запишите их произведение.)'
        ).format(body)
    raise ParamError('Неизвестный стиль условия: {}'.format(style))


def build_terms(terms):
    """Собрать сумму членов [(коэффициент, latex_без_знака), ...] со знаками."""
    parts = []
    for index, (coef, expr) in enumerate(terms):
        if coef == 0:
            continue
        negative = coef < 0
        magnitude = abs(coef)
        if expr in ('', '1'):
            term = str(magnitude)
        elif magnitude == 1:
            term = expr
        else:
            term = '{}\\cdot {}'.format(magnitude, expr)
        if not parts:
            parts.append(('-' if negative else '') + term)
        else:
            parts.append(('-' if negative else '+') + ' ' + term)
    if not parts:
        return '0'
    return ''.join(parts)


def clear_fraction_quadratic(root_value, other_root):
    """Целые коэффициенты A t^2 + B t + C для корней root_value и other_root.

    root_value может быть Fraction, other_root задаётся явно.
    Возвращает (A, B, C) или None, если коэффициенты не целые/слишком большие.
    """
    t0 = Fraction(root_value)
    t1 = Fraction(other_root)
    poly = [Fraction(1), -(t0 + t1), t0 * t1]
    denominators = [item.denominator for item in poly]
    scale = 1
    for denominator in denominators:
        scale = scale * denominator // _gcd(scale, denominator)
    coeffs = [int(item * scale) for item in poly]
    if max(abs(c) for c in coeffs) > 100000:
        return None
    return coeffs[0], coeffs[1], coeffs[2]


def _gcd(a, b):
    a = abs(a)
    b = abs(b)
    while b:
        a, b = b, a % b
    return a or 1


def check_sample(sample):
    if sample is None:
        return None
    if not isinstance(sample, str) or not sample.strip():
        raise ParamError('Образец должен быть непустой строкой')
    return sample
