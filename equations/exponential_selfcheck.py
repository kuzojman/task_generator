"""Самопроверка генераторов показательных уравнений.

Запуск из корня проекта::

    python -m equations.exponential_selfcheck

Код возврата: 0 -- все проверки прошли, 1 -- есть падения. Не pytest.
"""

import math
import os
import random
import re
import sys
import time

try:
    from . import exponential_equations as EQ
    from .exponential_core import ParamError
except ImportError:  # прямой запуск файлом
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from equations import exponential_equations as EQ
    from equations.exponential_core import ParamError


EXCLUDED_IDS = [
    3842, 7643, 7644, 7661, 7716, 13911, 13944, 13945, 13946,
    13952, 13977, 14002, 14017, 14033, 14034, 66807, 68920, 68946,
]
EXISTING_URL_ID = 14027
RUNS_PER_FAMILY = 200
RUNS_PER_WRAPPER = 20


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
            match = re.match(r'\d+(?:,\d+)?', text[index:])
            value = match.group(0)
            tokens.append(('NUM', float(value.replace(',', '.'))))
            index += len(value)
            continue
        if char == 'x':
            tokens.append(('VAR', 'x'))
            index += 1
            continue
        if char == '\\':
            match = re.match(r'\\([A-Za-z]+)', text[index:])
            if not match:
                raise LatexError('Неизвестная команда в {}'.format(text[index:index + 10]))
            name = match.group(1)
            tokens.append(('CMD', name))
            index += len(match.group(0))
            continue
        if char in '+-*/:^(){}[]=':
            kind = char
            if char in '+':
                kind = '+'
            elif char == '-':
                kind = '-'
            elif char in '*/:' :
                kind = char
            tokens.append((kind, char))
            index += 1
            continue
        raise LatexError('Неожиданный символ {!r} в {}'.format(char, text))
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
        if token[0] == 'CMD' and token[1] in ('frac', 'sqrt'):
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
                value = value * right if op == '*' else value / right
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
            self.pop('{')
            numerator = self.parse_expr()
            self.pop('}')
            self.pop('{')
            denominator = self.parse_expr()
            self.pop('}')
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
            self.pop('{')
            argument = self.parse_expr()
            self.pop('}')
            if argument < 0:
                raise LatexError('Корень из отрицательного числа')
            return argument ** (1.0 / degree)
        raise LatexError('Неожиданный токен {}'.format(token))


def split_math(condition):
    match = re.search(r'\\\((.+?)\\\)', condition, re.S)
    if match:
        return match.group(1)
    match = re.search(r'\$(.+?)\$', condition, re.S)
    if match:
        return match.group(1)
    raise LatexError('Не найдено математическое выражение в {!r}'.format(condition))


def evaluate_side(tokens, x_value):
    return LatexParser(tokens, x_value).parse()


def _split_tokens(body):
    tokens = _tokenize(body)
    eq_positions = [i for i, token in enumerate(tokens) if token[0] == '=']
    if len(eq_positions) != 1:
        raise LatexError('Ожидался один знак = в {}'.format(body))
    pos = eq_positions[0]
    return tokens[:pos], tokens[pos + 1:]


def _is_equality(left_tokens, right_tokens, x_value):
    try:
        left = evaluate_side(left_tokens, float(x_value))
        right = evaluate_side(right_tokens, float(x_value))
    except (LatexError, ZeroDivisionError, OverflowError):
        return False
    if not (math.isfinite(left) and math.isfinite(right)):
        return False
    scale = max(1.0, abs(left), abs(right))
    return abs(left - right) <= 1e-6 * scale


def check_condition(condition, answer):
    body = split_math(condition)
    left_tokens, right_tokens = _split_tokens(body)
    if not _is_equality(left_tokens, right_tokens, answer):
        left = evaluate_side(left_tokens, float(answer))
        right = evaluate_side(right_tokens, float(answer))
        raise LatexError(
            'Подстановка x={} не сходится в {}: {} != {}'.format(
                answer, body, left, right
            )
        )


def _aggregate_mode(condition):
    if 'сумму' in condition:
        return 'sum'
    if 'произведен' in condition:
        return 'product'
    if 'меньший' in condition or 'минимальный' in condition:
        return 'min'
    if 'максимальный' in condition or 'больший' in condition:
        return 'max'
    raise LatexError('Не распознан агрегат корней в {}'.format(condition))


def check_aggregate(condition, answer):
    body = split_math(condition)
    left_tokens, right_tokens = _split_tokens(body)
    roots = [
        value for value in range(-40, 41)
        if _is_equality(left_tokens, right_tokens, value)
    ]
    if not roots:
        raise LatexError('Не найдены целые корни в {}'.format(body))
    mode = _aggregate_mode(condition)
    if mode == 'sum':
        expected = sum(roots)
    elif mode == 'product':
        expected = 1
        for root in roots:
            expected *= root
    elif mode == 'min':
        expected = min(roots)
    else:
        expected = max(roots)
    if answer != expected:
        raise LatexError(
            'Агрегат {} для корней {} равен {}, а ответ {} в {}'.format(
                mode, roots, expected, answer, body
            )
        )


AGGREGATE_FAMILIES = {
    'factor_grouping_roots_sum_equation',
    'substitution_roots_aggregate_equation',
}


def validate_result(result, description, aggregate=False):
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
    if abs(answer) > 100:
        failures.append('{}: слишком большой ответ {}'.format(description, answer))
    try:
        if aggregate:
            check_aggregate(condition, answer)
        else:
            check_condition(condition, answer)
    except LatexError as error:
        failures.append('{}: {}'.format(description, error))
    return failures


def check_registry():
    failures = []
    all_ids = []
    for name, ids in EQ.FAMILY_IDS.items():
        if name not in EQ.FAMILY_FUNCTIONS:
            failures.append('Нет функции для семьи {}'.format(name))
        all_ids.extend(ids)
    if len(all_ids) != len(set(all_ids)):
        failures.append('Пересечения id между семьями')
    if len(all_ids) != 298:
        failures.append('Ожидалось 298 id, получено {}'.format(len(all_ids)))
    if set(all_ids) & set(EXCLUDED_IDS):
        failures.append('Исключённые id попали в семьи')
    if EXISTING_URL_ID in all_ids:
        failures.append('№ 14027 попал в семьи')
    if len(set(all_ids)) + len(EXCLUDED_IDS) + 1 != 317:
        failures.append('Реестр не покрывает 317 записей')
    reference = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        '.kilo', 'reference', 'exponential_samples.md',
    )
    if os.path.exists(reference):
        text = open(reference, encoding='utf-8').read()
        ids = set(int(value) for value in re.findall(r'^### № (\d+)\s*$', text, re.M))
        if len(ids) != 317:
            failures.append('В выгрузке {} id вместо 317'.format(len(ids)))
        expected = set(all_ids) | set(EXCLUDED_IDS) | {EXISTING_URL_ID}
        if ids != expected:
            failures.append(
                'Реестр не совпадает с выгрузкой: +{} -{}'.format(
                    sorted(expected - ids)[:5], sorted(ids - expected)[:5]
                )
            )
    return failures


def check_wrappers():
    failures = []
    wrappers = []
    for name in sorted(dir(EQ)):
        if re.match(r'^task_\d+$', name):
            wrapper_id = int(name.split('_')[1])
            wrappers.append((wrapper_id, getattr(EQ, name)))
    if len(wrappers) < 40:
        failures.append('Слишком мало обёрток task_<id>: {}'.format(len(wrappers)))
    all_ids = set()
    id_to_family = {}
    for family_name, ids in EQ.FAMILY_IDS.items():
        all_ids.update(ids)
        for item in ids:
            id_to_family[item] = family_name
    for wrapper_id, function in wrappers:
        if wrapper_id not in all_ids:
            failures.append('Обёртка task_{} не входит в реализованные id'.format(wrapper_id))
        is_aggregate = id_to_family.get(wrapper_id) in AGGREGATE_FAMILIES
        for _ in range(RUNS_PER_WRAPPER):
            try:
                result = function()
            except Exception as error:
                failures.append('task_{}: исключение {}: {}'.format(
                    wrapper_id, type(error).__name__, error
                ))
                break
            problems = validate_result(
                result, 'task_{}'.format(wrapper_id), aggregate=is_aggregate
            )
            if problems:
                failures.extend(problems)
                break
    return failures


def main():
    started = time.time()
    failures = []
    examples = []
    print('Самопроверка показательных уравнений')
    print('=' * 60)

    failures.extend(check_registry())

    families = list(EQ.FAMILY_IDS.keys())
    for index, name in enumerate(families):
        function = EQ.FAMILY_FUNCTIONS[name]
        random.seed(20261215 + index)
        family_example = None
        family_errors = 0
        for run_index in range(RUNS_PER_FAMILY):
            try:
                result = function()
            except Exception as error:
                failures.append('{}[{}]: исключение {}: {}'.format(
                    name, run_index, type(error).__name__, error
                ))
                family_errors += 1
                break
            problems = validate_result(
                result, '{}[{}]'.format(name, run_index),
                aggregate=name in AGGREGATE_FAMILIES,
            )
            if problems:
                failures.extend(problems)
                family_errors += 1
                if family_errors >= 3:
                    break
            elif family_example is None:
                family_example = result
        status = 'ok' if family_errors == 0 else 'FAIL'
        print('{:<42} {:>3}x  {}'.format(name, RUNS_PER_FAMILY, status))
        if family_example is not None:
            if len(examples) < 5:
                examples.append((name, family_example))
            print('  пример: {} -> {}'.format(
                family_example['condition'], family_example['answer']
            ))

    wrapper_failures = check_wrappers()
    failures.extend(wrapper_failures)
    print('{:<42} {:>3}x  {}'.format(
        'wrapper task_<id>', RUNS_PER_WRAPPER,
        'ok' if not wrapper_failures else 'FAIL'
    ))

    try:
        EQ.simple_power_equation('')
        failures.append('Пустой sample не поднял ParamError')
    except ParamError:
        pass
    except Exception as error:
        failures.append('Пустой sample дал {} вместо ParamError'.format(type(error).__name__))

    print('-' * 60)
    print('Примеры (5):')
    for name, result in examples:
        print('  [{}] {} -> {}'.format(name, result['condition'], result['answer']))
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
