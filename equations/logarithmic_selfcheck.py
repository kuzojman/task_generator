"""Самопроверка всех генераторов логарифмических уравнений (18 функций).

Запуск из корня проекта::

    python -m equations.logarithmic_selfcheck

Код возврата: 0 -- все проверки прошли, 1 -- есть падения. Не pytest.
"""

import json
import math
import os
import random
import re
import sys
import time

try:
    from . import logarithmic_equations as LE
    from .exponential_core import ParamError
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from equations import logarithmic_equations as LE
    from equations.exponential_core import ParamError


RUNS_PER_FUNCTION = 200


class LatexError(ValueError):
    pass


def _tokenize(text):
    text = text.replace('\\left', '').replace('\\right', '')
    tokens = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char.isspace():
            index += 1
            continue
        if char.isdigit():
            match = re.match(r'\d+(?:[.,]\d+)?', text[index:])
            raw = match.group(0)
            if ',' in raw or '.' in raw:
                value = float(raw.replace(',', '.'))
            else:
                value = int(raw)
            tokens.append(('NUM', value))
            index += len(raw)
            continue
        if char == 'x':
            tokens.append(('VAR', 'x'))
            index += 1
            continue
        if char == '\\':
            match = re.match(r'\\([A-Za-z]+)', text[index:])
            if not match:
                raise LatexError('Неизвестная команда: {}'.format(text[index:index + 10]))
            tokens.append(('CMD', match.group(1)))
            index += len(match.group(0))
            continue
        if char in '+-*/:^(){}_=':
            tokens.append((char, char))
            index += 1
            continue
        raise LatexError('Неожиданный символ {!r}'.format(char))
    return tokens


class LatexParser:
    def __init__(self, tokens, x_value):
        self.tokens = tokens
        self.pos = 0
        self.x_value = x_value

    def peek(self):
        if self.pos >= len(self.tokens):
            return None
        return self.tokens[self.pos]

    def pop(self, expected=None):
        token = self.peek()
        if token is None:
            raise LatexError('Неожиданный конец выражения')
        if expected is not None and token[0] != expected:
            raise LatexError('Ожидался {}, получен {}'.format(expected, token))
        self.pos += 1
        return token

    def parse(self):
        value = self.parse_expr()
        if self.peek() is not None:
            raise LatexError('Лишние токены: {}'.format(self.tokens[self.pos:]))
        return value

    def parse_expr(self):
        value = self.parse_term()
        while self.peek() is not None and self.peek()[0] in ('+', '-'):
            op = self.pop()[0]
            right = self.parse_term()
            value = value + right if op == '+' else value - right
        return value

    def _starts_factor(self, token):
        if token is None:
            return False
        if token[0] in ('NUM', 'VAR', '('):
            return True
        if token[0] == 'CMD' and token[1] in ('frac', 'sqrt', 'log', 'lg'):
            return True
        return False

    def parse_term(self):
        value = self.parse_factor()
        while True:
            token = self.peek()
            if token is not None and token[0] == 'CMD' and token[1] == 'cdot':
                self.pop()
                value = value * self.parse_factor()
            elif token is not None and token[0] in ('*', '/', ':'):
                op = self.pop()[0]
                right = self.parse_factor()
                if op == '/' or op == ':':
                    if right == 0:
                        raise LatexError('Деление на ноль')
                    value = value / right
                else:
                    value = value * right
            elif self._starts_factor(token):
                value = value * self.parse_factor()
            else:
                break
        return value

    def parse_factor(self):
        token = self.peek()
        if token is not None and token[0] in ('+', '-'):
            op = self.pop()[0]
            value = self.parse_factor()
            return value if op == '+' else -value
        return self.parse_power()

    def parse_power(self):
        base = self.parse_atom()
        token = self.peek()
        if token is not None and token[0] == '^':
            self.pop('^')
            if self.peek() is not None and self.peek()[0] == '{':
                self.pop('{')
                exponent = self.parse_expr()
                self.pop('}')
            else:
                exponent = self.parse_factor()
            return base ** exponent
        return base

    def parse_braced_expr(self):
        self.pop('{')
        value = self.parse_expr()
        self.pop('}')
        return value

    def parse_log_argument(self):
        token = self.peek()
        if token is not None and token[0] == '(':
            self.pop('(')
            value = self.parse_expr()
            self.pop(')')
            return value
        return self.parse_factor()

    def parse_log(self, is_lg):
        if is_lg:
            base = 10.0
        else:
            if self.peek() is None or self.peek()[0] != '_':
                raise LatexError('У логарифма не указано основание')
            self.pop('_')
            if self.peek() is not None and self.peek()[0] == '{':
                base = self.parse_braced_expr()
            else:
                base = self.parse_factor()
        if base <= 0 or base == 1:
            raise LatexError('ОДЗ: основание логарифма должно быть > 0 и != 1')
        argument = self.parse_log_argument()
        if argument <= 0:
            raise LatexError('ОДЗ: аргумент логарифма должен быть > 0')
        return math.log(argument) / math.log(base)

    def parse_atom(self):
        token = self.peek()
        if token is None:
            raise LatexError('Ожидалось значение')
        kind = token[0]
        if kind == 'NUM':
            self.pop()
            return token[1]
        if kind == 'VAR':
            self.pop()
            return self.x_value
        if kind == '(':
            self.pop('(')
            value = self.parse_expr()
            self.pop(')')
            return value
        if kind == 'CMD' and token[1] == 'frac':
            self.pop()
            numerator = self.parse_braced_expr()
            denominator = self.parse_braced_expr()
            if denominator == 0:
                raise LatexError('Деление на ноль')
            return numerator / denominator
        if kind == 'CMD' and token[1] == 'sqrt':
            self.pop()
            degree = 2.0
            if self.peek() is not None and self.peek()[0] == '[':
                self.pop('[')
                degree = self.parse_expr()
                self.pop(']')
            argument = self.parse_braced_expr()
            if argument < 0:
                raise LatexError('Корень из отрицательного числа')
            return argument ** (1.0 / degree)
        if kind == 'CMD' and token[1] == 'lg':
            self.pop()
            return self.parse_log(True)
        if kind == 'CMD' and token[1] == 'log':
            self.pop()
            return self.parse_log(False)
        raise LatexError('Неожиданный токен {}'.format(token))


def split_math(condition):
    match = re.search(r'\\\((.+?)\\\)', condition, re.S)
    if match:
        return match.group(1)
    match = re.search(r'\$(.+?)\$', condition, re.S)
    if match:
        return match.group(1)
    raise LatexError('Не найдено математическое выражение в {!r}'.format(condition))


def _split_tokens(body):
    tokens = _tokenize(body)
    positions = [i for i, token in enumerate(tokens) if token[0] == '=']
    if len(positions) != 1:
        raise LatexError('Ожидался один знак = в {}'.format(body))
    pos = positions[0]
    return tokens[:pos], tokens[pos + 1:]


def evaluate_side(tokens, x_value):
    return LatexParser(tokens, float(x_value)).parse()


def check_condition(condition, answer):
    body = split_math(condition)
    left_tokens, right_tokens = _split_tokens(body)
    try:
        left = evaluate_side(left_tokens, answer)
        right = evaluate_side(right_tokens, answer)
    except (LatexError, ValueError, ZeroDivisionError, OverflowError) as error:
        raise LatexError('Ошибка вычисления/ОДЗ в {}: {}'.format(body, error))
    if not (math.isfinite(left) and math.isfinite(right)):
        raise LatexError('Нечисловое значение в {}'.format(body))
    scale = max(1.0, abs(left), abs(right))
    if abs(left - right) > 1e-6 * scale:
        raise LatexError(
            'Подстановка x={} не сходится в {}: {} != {}'.format(
                answer, body, left, right
            )
        )


def validate_result(result, description):
    failures = []
    if not isinstance(result, dict):
        return ['{}: результат не dict'.format(description)]
    if set(result.keys()) != {'condition', 'answer'}:
        return ['{}: ключи {}'.format(description, sorted(result.keys()))]
    condition = result.get('condition')
    answer = result.get('answer')
    if not isinstance(condition, str) or not condition.strip():
        failures.append('{}: condition не строка'.format(description))
    if type(answer) is not int:
        failures.append('{}: answer не int: {!r}'.format(description, answer))
    if failures:
        return failures
    try:
        check_condition(condition, answer)
    except LatexError as error:
        failures.append('{}: {}'.format(description, error))
    return failures


def main():
    started = time.time()
    failures = []
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    form_map_path = os.path.join(root, '.kilo', 'plans', '002-form-map.json')
    with open(form_map_path, encoding='utf-8') as handle:
        form_map = json.load(handle)
    functions = form_map['form_to_function']
    print('Самопроверка логарифмических уравнений')
    print('=' * 60)
    print('Функций из form-map: {}'.format(len(functions)))

    for index, (form, function_name) in enumerate(functions.items()):
        function = getattr(LE, function_name, None)
        if not callable(function):
            failures.append('{}: нет функции {}'.format(form, function_name))
            print('{:<4} {:<26} FAIL (нет функции)'.format(form, function_name))
            continue
        random.seed(20261216 + index)
        errors = 0
        for run_index in range(RUNS_PER_FUNCTION):
            try:
                result = function()
            except Exception as error:
                failures.append('{}[{}]: исключение {}: {}'.format(
                    form, run_index, type(error).__name__, error
                ))
                errors += 1
                break
            problems = validate_result(result, '{}[{}]'.format(form, run_index))
            if problems:
                failures.extend(problems)
                errors += 1
                if errors >= 3:
                    break
        status = 'ok' if errors == 0 else 'FAIL'
        print('{:<4} {:<26} {:>3}x  {}'.format(
            form, function_name, RUNS_PER_FUNCTION, status
        ))

    if len(functions) != 18:
        failures.append('Ожидалось 18 функций, в form-map {}'.format(len(functions)))

    print('-' * 60)
    elapsed = time.time() - started
    if failures:
        print('ПРОВАЛЕНО: {}'.format(len(failures)))
        for failure in failures[:20]:
            print('  - {}'.format(failure))
        return 1
    print('Все проверки пройдены за {:.2f} c'.format(elapsed))
    return 0


if __name__ == '__main__':
    sys.exit(main())
