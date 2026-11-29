"""Адаптер логического конструктора к контракту `task_api.py`.

`task_api.py` грузит модуль по строке `модуль||функция` и отдаёт результат в
JSON как есть, поэтому обёртки возвращают ровно
`{"condition": str, "answer": int}`.

Для всех `task_line_*` после `$$` обязательны ровно четыре параметра:
`topics`, `steps`, `intervals`, `seed`. Если `$$` нет, отсутствует любой ключ
или значение неверно, поднимается `ParamError` до вызова `generate_tasks`.

`topics` -- непустой список допустимых тем для одной задачи. `steps` -- точное
число преобразований от 1 до 8, не меньше числа тем; лишние шаги берутся только
из указанных тем. `intervals` -- ровно столько заданных отрезков в условии, не
считая A. `seed` -- явно заданное целое; 0 допустим.

`task_bits_*` без `prototype` сохраняют прежний путь; с `prototype` принимают
битовые маски `B1..B6`/`K1..K6` (1..1023, без повторов, до шести) и уточнения
`topics`, `steps`, `seed`. Маски строят чисто битовую задачу от пользовательских
масок; без масок нужен `seed` -- задача берётся из прежнего генератора битов.

Рекомендуемая точка входа для новых вызовов -- `task_logic`. В её prototype
обязательны `facts`, `topics`, `steps`, `intervals`, `seed`; необязателен
`question` (`min_length`, `max_length`, `min_value`, `max_value` или
`max0_value`; вопросы про число A требуют делителей или масок). Например::

    url=INFORMATIC.EGE.D_Log_Expr.logic_api||task_logic$$facts={"P":[5,30],"Q":[14,23]};topics=morgan,implication;steps=3;intervals=2;seed=1

`task_logic` использует переданные отрезки как имена множеств: допустимы имена
`P`, `Q`, `R`, `S`, `T`, `U` (от 1 до 6 фактов, роли границ A за именами не
закреплены), а также делители `a..f`/`D1..D6`, битовые маски `B1..B6`/`K1..K6`
и границы на плоскости `G1..G6`. Чисто битовые facts (только маски) дают
вопросы `min_value`, `max_value`, `max0_value`; смешанные facts допускают ещё
`min_length`/`max_length`.

Граница на плоскости задаётся неравенством по (x, y) -- строкой
(«2x + 3y ≤ 36», «x·y ≥ 12», «y ≤ x^2», «x^2 + y^2 ≥ 400») или кортежем
`[cx, cy, op, C]` / `[kind, cx, cy, op, C]`, где `op` -- `le`, `lt`, `ge`,
`gt`, `eq` (или символы `≤`, `≥`, `=`, `<`, `>`), а `kind` -- `lin`, `xy`,
`quad`, `parab`. В prototype «=» разделяет ключ и значение, поэтому знаки
пишутся символами «≤»/«≥» или словами `le`/`ge`. При наличии `G1..G6`
условие строится на решётке (x, y) >= 1, вопрос -- только
`min_value`/`max_value` (длины отрезков на плоскости не определены), а
`intervals` может совпадать с числом отрезков, числом границ или общим числом
фактов. Например::

    facts={"G1":"2x + 3y ≤ 36","P":[8,30]};intervals=1;question=max_value;...

`task_line_*`/`task_bits_*` продолжают работать с прежними сигнатурами и
прежним диапазоном `intervals` 2..4.

`task_divisibility` -- отдельная задача на делимость: после `$$` обязательны
`a`, `topics`, `steps`, `seed`, а модули `b`, `c`, `d`, `e`, `f` (до шести
чисел) и уточнения `scheme` (D1..D5, только для 1--2 модулей) и `question`
(max_value/min_value) необязательны. Модули задаются подряд начиная с `a` и не
повторяются; для 3..6 модулей схема строится деревом НОК/НОД.

Условие берётся из `Task.text` -- без префикса «Задача N.», который добавляет
`Task.statement()`.

Пример вызова::

    url=INFORMATIC.EGE.D_Log_Expr.logic_api||task_line_cover$$topics=morgan,implication,constants;steps=3;intervals=3;seed=1

`unique_skeleton=False`: для вызова одной задачи этот флаг не является причиной
отбраковки, потому что `seen_sk` пуст до первой принятой задачи. Он ограничивает
только повторы среди нескольких задач одного вызова.

`task_line_*` всегда идут с `seed`: один вызов `generate_tasks` с фиксированным
бюджетом `MAX_ATTEMPTS`. Если задача не собралась, поднимается `BudgetError`;
темы, число шагов, число отрезков и seed не изменяются.
"""
import json
import random

try:
    from task_errors import BudgetError, ParamError
except ImportError:  # прямой запуск файлом, без пакетного импорта
    import os
    import sys
    sys.path.insert(0, os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..")
    ))
    from task_errors import BudgetError, ParamError

try:
    from .logic_tasks import (
        BIT_FACT_NAMES, DIV_FACT_NAMES, FACT_NAMES, GRAPH_FACT_NAMES,
        LINE_TOPICS, MASK, MAX_BIT_FACTS, MAX_DIV_FACTS, MAX_GRAPH_FACTS,
        MIN_BIT_MASK, MAX_BIT_MASK, TOPICS, TaskParams, bits_task,
        build_facts_task, default_topics, generate_tasks, parse_graph_bound,
    )
except ImportError:  # прямой запуск файлом, без пакетного импорта
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from logic_tasks import (
        BIT_FACT_NAMES, DIV_FACT_NAMES, FACT_NAMES, GRAPH_FACT_NAMES,
        LINE_TOPICS, MASK, MAX_BIT_FACTS, MAX_DIV_FACTS, MAX_GRAPH_FACTS,
        MIN_BIT_MASK, MAX_BIT_MASK, TOPICS, TaskParams, bits_task,
        build_facts_task, default_topics, generate_tasks, parse_graph_bound,
    )

try:
    from .logic_div import (
        DIV_TOPICS, MAX_MODULUS, MIN_MODULUS, build_div_task,
    )
except ImportError:  # прямой запуск файлом, без пакетного импорта
    from logic_div import (
        DIV_TOPICS, MAX_MODULUS, MIN_MODULUS, build_div_task,
    )


#: Лимит попыток на один вызов генератора.
MAX_ATTEMPTS = 2000

#: Максимальная длина prototype.
MAX_PROTOTYPE = 512

#: Максимум ASCII-цифр в steps/intervals до int().
MAX_INT_TEXT = 20

#: После необязательного знака seed допускается от 1 до 19 ASCII-цифр.
MAX_SEED_DIGITS = 19

#: Допустимый диапазон seed: signed 64-bit, включая 0.
MIN_SEED = -(2 ** 63)
MAX_SEED = 2 ** 63 - 1

#: Границы steps и intervals.
MIN_STEPS, MAX_STEPS = 1, 8
MIN_INTERVALS, MAX_INTERVALS = 2, 4

#: Для task_line_* все четыре ключа обязательны.
_REQUIRED_LINE_KEYS = ("topics", "steps", "intervals", "seed")
_PROTO_KEYS = _REQUIRED_LINE_KEYS

#: Для task_logic facts/steps обязательны; question -- нет.
_REQUIRED_FACTS_KEYS = ("facts", "topics", "steps", "intervals", "seed")
_OPTIONAL_FACTS_KEYS = ("question",)
_FACTS_PROTO_KEYS = _REQUIRED_FACTS_KEYS + _OPTIONAL_FACTS_KEYS
_QUESTION_KEYS = ("min_length", "max_length", "min_value", "max_value",
                  "max0_value")
#: facts -- от одного до шести отрезков P..U; MIN_INTERVALS/MAX_INTERVALS
#: по-прежнему относятся только к старым task_line_* (2..4).
MIN_FACT_INTERVALS, MAX_FACT_INTERVALS = 1, 6


def _is_ascii_digits(text):
    """Только непустые ASCII-цифры: int() после этой проверки гарантирован."""
    return bool(text) and text.isascii() and text.isdigit()


def _parse_int(name, raw, low, high):
    """Целое без знака в диапазоне [low, high]."""
    text = raw.strip()
    if len(text) > MAX_INT_TEXT:
        raise ParamError(f"{name}: значение длиннее {MAX_INT_TEXT} символов")
    if not _is_ascii_digits(text):
        raise ParamError(f"{name}: ожидается целое число, получено {raw!r}")
    value = int(text)
    if not low <= value <= high:
        raise ParamError(f"{name}: допустимо от {low} до {high}, получено {value}")
    return value


def _parse_seed(raw):
    """Целое со знаком в signed 64-bit; 0 -- допустимый seed."""
    text = raw.strip()
    digits = text[1:] if text[:1] in ("+", "-") else text
    if not (1 <= len(digits) <= MAX_SEED_DIGITS) or not _is_ascii_digits(digits):
        raise ParamError(
            "seed: ожидается от 1 до %d ASCII-цифр после необязательного знака, "
            "получено %r" % (MAX_SEED_DIGITS, raw)
        )
    value = int(text)
    if not MIN_SEED <= value <= MAX_SEED:
        raise ParamError(
            f"seed: допустимый диапазон от {MIN_SEED} до {MAX_SEED}"
        )
    return value


def _parse_prototype(prototype):
    """'key=value;...' -> dict с уже проверенными значениями."""
    if prototype is None:
        return {}
    if not isinstance(prototype, str):
        raise ParamError("prototype должен быть строкой")
    if len(prototype) > MAX_PROTOTYPE:
        raise ParamError(f"prototype: длиннее {MAX_PROTOTYPE} символов")
    if prototype == "":
        return {}
    opts = {}
    for part in prototype.split(";"):
        if not part:
            raise ParamError("prototype: пустой фрагмент между ';'")
        if part.count("=") != 1:
            raise ParamError(f"prototype: ожидается key=value, получено {part!r}")
        key, raw = part.split("=")
        if not key:
            raise ParamError("prototype: пустой ключ")
        if key not in _PROTO_KEYS:
            raise ParamError(
                "prototype: неизвестный параметр %r; допустимы: %s"
                % (key, ", ".join(_PROTO_KEYS))
            )
        if key in opts:
            raise ParamError("prototype: параметр %r задан дважды" % key)
        if not raw.strip():
            raise ParamError("prototype: пустое значение параметра %r" % key)
        opts[key] = raw
    if "topics" in opts:
        topics = [item.strip() for item in opts["topics"].split(",")]
        if any(not item for item in topics):
            raise ParamError("topics: пустая тема в списке")
        if len(set(topics)) != len(topics):
            raise ParamError("topics: темы не должны повторяться")
        opts["topics"] = tuple(topics)
    if "steps" in opts:
        opts["steps"] = _parse_int("steps", opts["steps"], MIN_STEPS, MAX_STEPS)
    if "intervals" in opts:
        opts["intervals"] = _parse_int(
            "intervals", opts["intervals"], MIN_INTERVALS, MAX_INTERVALS
        )
    if "seed" in opts:
        opts["seed"] = _parse_seed(opts["seed"])
    return opts


def _parse_facts(raw):
    """JSON-объект facts -> {имя: (lo, hi)}, {ключ: число} или границы G1..G6.

    Ключи ``P..U`` -- отрезки ``[lo; hi]`` (lo < hi), ключи ``a..f`` и ``D1..D6``
    -- модули ``ДЕЛ(x, m)`` из 2..999, ключи ``B1..B6`` и ``K1..K6`` -- битовые
    маски из 1..1023, ключи ``G1..G6`` -- границы на плоскости (x, y). Чисто
    битовые facts допустимы (отрезков нет вообще). Делители -- только вместе
    хотя бы с одним отрезком или границей; при наличии делителей или масок
    границы отрезков натуральны (lo >= 1), модули и маски не повторяются,
    масок не больше шести.

    Граница ``Gk`` задаётся строкой-неравенством («2x + 3y <= 36», «x·y >= 12»,
    «y <= x^2», «x^2 + y^2 <= 400») или кортежем ``[cx, cy, op, C]`` /
    ``[kind, cx, cy, op, C]``; канонизация -- ``parse_graph_bound``.
    """
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        raise ParamError(
            "facts: ожидается JSON-объект вида "
            '{"P":[5,30],"Q":[14,23]} или {"B1":12,"B2":5}'
        ) from None
    if not isinstance(data, dict):
        raise ParamError("facts: ожидается JSON-объект, получено %r" % (data,))
    if not data:
        raise ParamError("facts: нужен хотя бы один отрезок, маска или граница")
    bad = [
        name for name in data
        if (name not in FACT_NAMES and name not in DIV_FACT_NAMES
            and name not in BIT_FACT_NAMES
            and name not in GRAPH_FACT_NAMES)
    ]
    if bad:
        raise ParamError(
            "facts: допустимы %s, делители %s, маски %s и границы %s; "
            "неизвестны: %s"
            % (", ".join(FACT_NAMES), ", ".join(DIV_FACT_NAMES),
               ", ".join(BIT_FACT_NAMES), ", ".join(GRAPH_FACT_NAMES),
               ", ".join(bad))
        )
    has_div = any(name in DIV_FACT_NAMES for name in data)
    has_bit = any(name in BIT_FACT_NAMES for name in data)
    has_iv = any(name in FACT_NAMES for name in data)
    has_graph = any(name in GRAPH_FACT_NAMES for name in data)
    out, moduli, masks, bounds = {}, [], [], []
    for name, pair in data.items():
        if name in GRAPH_FACT_NAMES:
            try:
                bound = parse_graph_bound(name, pair)
            except ValueError as error:
                raise ParamError(str(error)) from error
            bounds.append(bound)
            out[name] = bound
            continue
        if name in DIV_FACT_NAMES:
            if isinstance(pair, bool) or not isinstance(pair, int):
                raise ParamError(
                    "facts.%s: ожидается целое число-делитель, получено %r"
                    % (name, pair)
                )
            if not MIN_MODULUS <= pair <= MAX_MODULUS:
                raise ParamError(
                    "facts.%s: делитель должен быть от %d до %d, получено %d"
                    % (name, MIN_MODULUS, MAX_MODULUS, pair)
                )
            moduli.append(pair)
            out[name] = pair
            continue
        if name in BIT_FACT_NAMES:
            mask = pair
            if isinstance(mask, bool) or not isinstance(mask, int):
                raise ParamError(
                    "facts.%s: ожидается целое число-маска, получено %r"
                    % (name, mask)
                )
            if not MIN_BIT_MASK <= mask <= MAX_BIT_MASK:
                raise ParamError(
                    "facts.%s: маска должна быть от %d до %d, получено %d"
                    % (name, MIN_BIT_MASK, MAX_BIT_MASK, mask)
                )
            masks.append(mask)
            out[name] = mask
            continue
        if not isinstance(pair, list) or len(pair) != 2:
            raise ParamError(
                "facts.%s: ожидается [левая; правая], получено %r"
                % (name, pair)
            )
        lo, hi = pair
        if (isinstance(lo, bool) or not isinstance(lo, int)
                or isinstance(hi, bool) or not isinstance(hi, int)):
            raise ParamError(
                "facts.%s: границы должны быть целыми, получено %r"
                % (name, pair)
            )
        if lo >= hi:
            raise ParamError(
                "facts.%s: левая граница должна быть меньше правой" % name
            )
        if (has_div or has_bit or has_graph) and lo < 1:
            raise ParamError(
                "facts.%s: при наличии делителей, масок или границ на "
                "плоскости левая граница должна быть не меньше 1" % name
            )
        out[name] = (lo, hi)
    if has_div:
        if not (has_iv or has_graph):
            raise ParamError(
                "facts: при наличии делителей нужен хотя бы один отрезок P..U "
                "или граница G1..G6"
            )
        if len(moduli) != len(set(moduli)):
            raise ParamError(
                "facts: делители не должны повторяться, получено %s"
                % ", ".join(str(m) for m in moduli)
            )
        if len(moduli) > MAX_DIV_FACTS:
            raise ParamError(
                "facts: делителей не больше %d, получено %d"
                % (MAX_DIV_FACTS, len(moduli))
            )
    if has_bit:
        if len(masks) != len(set(masks)):
            raise ParamError(
                "facts: маски не должны повторяться, получено %s"
                % ", ".join(str(m) for m in masks)
            )
        if len(masks) > MAX_BIT_FACTS:
            raise ParamError(
                "facts: масок не больше %d, получено %d"
                % (MAX_BIT_FACTS, len(masks))
            )
    if has_graph:
        if len(bounds) != len(set(bounds)):
            raise ParamError(
                "facts: границы G1..G6 не должны повторяться, получено %s"
                % ", ".join(str(b) for b in bounds)
            )
        if len(bounds) > MAX_GRAPH_FACTS:
            raise ParamError(
                "facts: границ G1..G6 не больше %d, получено %d"
                % (MAX_GRAPH_FACTS, len(bounds))
            )
    return out


def _parse_facts_prototype(prototype):
    """Разбор prototype для task_logic; facts остаются заданными отрезками."""
    if prototype is None:
        return {}
    if not isinstance(prototype, str):
        raise ParamError("prototype должен быть строкой")
    if len(prototype) > MAX_PROTOTYPE:
        raise ParamError(f"prototype: длиннее {MAX_PROTOTYPE} символов")
    if prototype == "":
        return {}
    opts = {}
    for part in prototype.split(";"):
        if not part:
            raise ParamError("prototype: пустой фрагмент между ';'")
        if part.count("=") != 1:
            raise ParamError(f"prototype: ожидается key=value, получено {part!r}")
        key, raw = part.split("=")
        if not key:
            raise ParamError("prototype: пустой ключ")
        if key not in _FACTS_PROTO_KEYS:
            raise ParamError(
                "prototype: неизвестный параметр %r; допустимы: %s"
                % (key, ", ".join(_FACTS_PROTO_KEYS))
            )
        if key in opts:
            raise ParamError("prototype: параметр %r задан дважды" % key)
        if not raw.strip():
            raise ParamError("prototype: пустое значение параметра %r" % key)
        opts[key] = raw
    if "topics" in opts:
        topics = [item.strip() for item in opts["topics"].split(",")]
        if any(not item for item in topics):
            raise ParamError("topics: пустая тема в списке")
        if len(set(topics)) != len(topics):
            raise ParamError("topics: темы не должны повторяться")
        opts["topics"] = tuple(topics)
    if "steps" in opts:
        opts["steps"] = _parse_int("steps", opts["steps"], MIN_STEPS, MAX_STEPS)
    if "intervals" in opts:
        opts["intervals"] = _parse_int(
            "intervals", opts["intervals"],
            MIN_FACT_INTERVALS, MAX_FACT_INTERVALS,
        )
    if "seed" in opts:
        opts["seed"] = _parse_seed(opts["seed"])
    if "facts" in opts:
        opts["facts"] = _parse_facts(opts["facts"])
    if "question" in opts:
        question = opts["question"].strip()
        if question not in _QUESTION_KEYS:
            raise ParamError(
                "question: допустимы %s, получено %r"
                % (", ".join(_QUESTION_KEYS), question)
            )
        facts = opts.get("facts")
        if facts is not None:
            has_div = any(name in DIV_FACT_NAMES for name in facts)
            has_bit = any(name in BIT_FACT_NAMES for name in facts)
            has_iv = any(name in FACT_NAMES for name in facts)
            has_graph = any(name in GRAPH_FACT_NAMES for name in facts)
            if question in ("min_value", "max_value") and not (
                    has_div or has_bit or has_graph):
                raise ParamError(
                    "question=%s допустим только при наличии делителей, "
                    "битовых масок или границ G1..G6 в facts" % question
                )
            if question == "max0_value" and not has_bit:
                raise ParamError(
                    "question=max0_value допустим только при наличии битовых "
                    "масок (B1..B6 или K1..K6) в facts"
                )
            if question in ("min_length", "max_length") and has_graph:
                raise ParamError(
                    "question=%s недоступен при границах на плоскости "
                    "G1..G6; допустимы: min_value, max_value" % question
                )
            if not has_iv and question in ("min_length", "max_length"):
                raise ParamError(
                    "question=%s требует хотя бы один отрезок P..U в facts"
                    % question
                )
        opts["question"] = question
    return opts


#: Ключи модулей task_divisibility: до шести чисел a..f.
DIV_MODULUS_KEYS = ("a", "b", "c", "d", "e", "f")

#: Обязательные ключи prototype для task_divisibility.
_REQUIRED_DIV_KEYS = ("a", "topics", "steps", "seed")

#: Необязательные ключи prototype для task_divisibility: модули b..f и уточнения.
_OPTIONAL_DIV_KEYS = ("b", "c", "d", "e", "f", "scheme", "question")


def _parse_div_prototype(prototype):
    """Разбор prototype для task_divisibility.

    Обязательны ``a``, ``topics``, ``steps`` и ``seed``; ``b``, ``c``, ``d``,
    ``e``, ``f``, ``scheme`` и ``question`` -- необязательные уточнения. Модули
    задаются подряд начиная с ``a``: ``a`` и ``c`` без ``b`` -- ошибка. Формат
    тот же, что у task_logic: пары key=value через ';', ровно один '=' в паре.
    """
    required = _REQUIRED_DIV_KEYS
    optional = _OPTIONAL_DIV_KEYS
    keys = required + optional
    questions = ("max_value", "min_value")
    schemes = ("D1", "D2", "D3", "D4", "D5")
    if prototype is None:
        return {}
    if not isinstance(prototype, str):
        raise ParamError("prototype должен быть строкой")
    if len(prototype) > MAX_PROTOTYPE:
        raise ParamError(f"prototype: длиннее {MAX_PROTOTYPE} символов")
    if prototype == "":
        return {}
    opts = {}
    for part in prototype.split(";"):
        if not part:
            raise ParamError("prototype: пустой фрагмент между ';'")
        if part.count("=") != 1:
            raise ParamError(f"prototype: ожидается key=value, получено {part!r}")
        key, raw = part.split("=")
        if not key:
            raise ParamError("prototype: пустой ключ")
        if key not in keys:
            raise ParamError(
                "prototype: неизвестный параметр %r; допустимы: %s"
                % (key, ", ".join(keys))
            )
        if key in opts:
            raise ParamError("prototype: параметр %r задан дважды" % key)
        if not raw.strip():
            raise ParamError("prototype: пустое значение параметра %r" % key)
        opts[key] = raw
    if "topics" in opts:
        topics = [item.strip() for item in opts["topics"].split(",")]
        if any(not item for item in topics):
            raise ParamError("topics: пустая тема в списке")
        if len(set(topics)) != len(topics):
            raise ParamError("topics: темы не должны повторяться")
        opts["topics"] = tuple(topics)
    for key in DIV_MODULUS_KEYS:
        if key in opts:
            opts[key] = _parse_int(key, opts[key], MIN_MODULUS, MAX_MODULUS)
    present = [key for key in DIV_MODULUS_KEYS if key in opts]
    if present:
        last = DIV_MODULUS_KEYS.index(present[-1])
        for key in DIV_MODULUS_KEYS[:last]:
            if key not in opts:
                raise ParamError(
                    "prototype: модули должны задаваться подряд начиная с a, "
                    "пропущен %r" % key
                )
    if "steps" in opts:
        opts["steps"] = _parse_int("steps", opts["steps"], MIN_STEPS, MAX_STEPS)
    if "seed" in opts:
        opts["seed"] = _parse_seed(opts["seed"])
    if "scheme" in opts:
        scheme = opts["scheme"].strip()
        if scheme not in schemes:
            raise ParamError("scheme: допустимы %s, получено %r"
                             % (", ".join(schemes), scheme))
        opts["scheme"] = scheme
    if "question" in opts:
        question = opts["question"].strip()
        if question not in questions:
            raise ParamError("question: допустимы %s, получено %r"
                             % (", ".join(questions), question))
        opts["question"] = question
    return opts


def _check_topics(kinds, topics):
    """Проверяет, что темы допустимы хотя бы для одного из видов."""
    allowed = set()
    for kind in kinds:
        allowed.update(default_topics(kind))
    bad = [topic for topic in topics if topic not in allowed]
    if bad:
        raise ParamError(
            "topics: недопустимы для видов %s: %s"
            % (", ".join(kinds), ", ".join(bad))
        )


def _as_api(task):
    return {"condition": task.text, "answer": int(task.answer)}


def _one(kinds, topics=None, steps=(2, 4), n_intervals=3, max_attempts=MAX_ATTEMPTS):
    """Одна задача выбранного вида в формате API.

    -> {"condition": str, "answer": int}. Если задача не собралась ни за
    `max_attempts`, ни за 4 * `max_attempts` попыток -- RuntimeError.
    """
    params = TaskParams(kinds=kinds, topics=topics, steps=steps,
                        n_intervals=n_intervals,
                        each_topic=False, unique_skeleton=False, tex=True)
    for attempt in (max_attempts, 4 * max_attempts):
        tasks = generate_tasks(1, params=params, max_attempts=attempt, verbose=False)
        if tasks:
            task = tasks[0]
            return {"condition": task.text, "answer": int(task.answer)}
    raise RuntimeError("не удалось собрать задачу: kinds=%s, topics=%s" % (kinds, topics))


def _line_one(kinds, prototype):
    """Одна задача task_line_* только с явно заданными четырьмя параметрами."""
    opts = _parse_prototype(prototype)
    missing = [key for key in _REQUIRED_LINE_KEYS if key not in opts]
    if missing:
        raise ParamError(
            "task_line_*: обязательны параметры %s; отсутствуют: %s"
            % (", ".join(_REQUIRED_LINE_KEYS), ", ".join(missing))
        )
    topics = opts["topics"]
    steps = opts["steps"]
    n_intervals = opts["intervals"]
    seed = opts["seed"]
    _check_topics(kinds, topics)
    if steps < len(topics):
        raise ParamError(
            "steps=%d меньше числа явно заданных тем (%d)"
            % (steps, len(topics))
        )
    params = TaskParams(kinds=kinds, topics=topics, steps=steps,
                        n_intervals=n_intervals,
                        exact_intervals=True, each_topic=True,
                        unique_skeleton=False, tex=True,
                        no_repeat_operands=True)
    tasks = generate_tasks(1, seed=seed, params=params,
                           max_attempts=MAX_ATTEMPTS, verbose=False)
    if tasks:
        return _as_api(tasks[0])
    raise BudgetError(
        "не удалось собрать задачу за %d попыток: kinds=%s, topics=%s, "
        "steps=%s, intervals=%s, seed=%r"
        % (MAX_ATTEMPTS, kinds, topics, steps, n_intervals, seed)
    )


def _check_facts_topics(topics, facts=None):
    """Темы task_logic: для прямой -- LINE_TOPICS, для чистых битов -- все."""
    if facts is not None and facts:
        only_bits = all(name in BIT_FACT_NAMES for name in facts)
        if only_bits and all(value <= MASK for value in facts.values()):
            bad = [topic for topic in topics if topic not in TOPICS]
            if bad:
                raise ParamError(
                    "topics: недопустимы для битовых задач: %s"
                    % ", ".join(bad)
                )
            return
    bad = [topic for topic in topics if topic not in LINE_TOPICS]
    if bad:
        raise ParamError(
            "topics: недопустимы для задач на прямой и плоскости: %s"
            % ", ".join(bad)
        )


def _check_facts(facts, n_intervals):
    """Число отрезков проверяется до генерации.

    Расположение фактов P..U (пересечение, вложенность в любую сторону или
    непересечение) -- допустимые исходные данные, а не ошибка входа. При
    наличии делителей, битовых масок или границ на плоскости ``intervals``
    может совпадать либо с числом отрезков, либо с числом границ G1..G6, либо
    с общим числом фактов (для чисто битовых facts -- с числом масок).
    """
    n_div = sum(1 for name in facts if name in DIV_FACT_NAMES)
    n_bit = sum(1 for name in facts if name in BIT_FACT_NAMES)
    n_graph = sum(1 for name in facts if name in GRAPH_FACT_NAMES)
    if not n_div and not n_bit and not n_graph:
        if len(facts) != n_intervals:
            raise ParamError(
                "intervals=%d не совпадает с числом отрезков в facts (%d)"
                % (n_intervals, len(facts))
            )
        return
    n_segments = len(facts) - n_div - n_bit - n_graph
    allowed = (n_segments, len(facts)) + ((n_graph,) if n_graph else ())
    if n_intervals not in allowed:
        raise ParamError(
            "intervals=%d не совпадает ни с числом отрезков в facts (%d), "
            "ни с числом границ на плоскости (%d), ни с общим числом "
            "фактов (%d)"
            % (n_intervals, n_segments, n_graph, len(facts))
        )


def task_logic(prototype=None):
    """Рекомендуемая точка входа: условие из facts и ответ на question.

    Возвращает ровно ``{"condition": str, "answer": int}``. Сначала строятся
    применимые внутренние условия по facts, затем вопрос
    ``min_length``/``max_length`` фильтрует уже полученные варианты;
    среди подходящих вариант выбирается детерминированно по seed. Если
    вопрос не задан, вариант и вопрос выбираются по seed только среди
    вопросов с конечным ответом.
    """
    opts = _parse_facts_prototype(prototype)
    missing = [key for key in _REQUIRED_FACTS_KEYS if key not in opts]
    if missing:
        raise ParamError(
            "task_logic: обязательны параметры %s; отсутствуют: %s"
            % (", ".join(_REQUIRED_FACTS_KEYS), ", ".join(missing))
        )
    facts = opts["facts"]
    topics = opts["topics"]
    steps = opts["steps"]
    n_intervals = opts["intervals"]
    seed = opts["seed"]
    question = opts.get("question")
    _check_facts(facts, n_intervals)
    _check_facts_topics(topics, facts)
    if steps < len(topics):
        raise ParamError(
            "steps=%d меньше числа явно заданных тем (%d)"
            % (steps, len(topics))
        )
    try:
        built = build_facts_task(
            facts, topics, steps, seed, question=question,
            tex=True, max_attempts=MAX_ATTEMPTS,
        )
    except ValueError as error:
        raise ParamError(str(error)) from error
    return {"condition": built.condition, "answer": int(built.answer)}


def _check_div_topics(topics):
    """Темы task_divisibility -- логические темы без битовых."""
    bad = [topic for topic in topics if topic not in DIV_TOPICS]
    if bad:
        raise ParamError(
            "topics: недопустимы для задач на делимость: %s" % ", ".join(bad)
        )


def task_divisibility(prototype=None):
    """Условие на делимость: ДЕЛ(x, m) и ответ на max_value/min_value.

    Возвращает ровно ``{"condition": str, "answer": int}``. Обязательны ``a``,
    ``topics``, ``steps`` и ``seed``; ``b``..``f`` -- остальные модули (подряд,
    без пропусков и повторов), ``scheme`` (D1..D5, только для 1--2 модулей) и
    ``question`` (max_value/min_value) -- необязательные уточнения. Например::

        url=INFORMATIC.EGE.D_Log_Expr.logic_api||task_divisibility$$a=6;b=4;topics=morgan,implication;steps=3;seed=1

    Модули ``a``..``f`` -- из 2..999; в двухфактных схемах ни один не делит
    другой, НОК(a, b) <= 2520, у D5 НОД > 1. Для 3..6 модулей схема строится
    деревом НОК/НОД, период НОК(moduli) не больше 10080, и каждый модуль должен
    влиять на ответ. Несовместимый вход -- ParamError, исчерпанный бюджет --
    BudgetError.
    """
    opts = _parse_div_prototype(prototype)
    required = _REQUIRED_DIV_KEYS
    missing = [key for key in required if key not in opts]
    if missing:
        raise ParamError(
            "task_divisibility: обязательны параметры %s; отсутствуют: %s"
            % (", ".join(required), ", ".join(missing))
        )
    moduli = tuple(opts[key] for key in DIV_MODULUS_KEYS if key in opts)
    if len(set(moduli)) != len(moduli):
        raise ParamError(
            "moduli: модули не должны повторяться, получено %s"
            % ", ".join(str(m) for m in moduli)
        )
    topics = opts["topics"]
    steps = opts["steps"]
    seed = opts["seed"]
    _check_div_topics(topics)
    if steps < len(topics):
        raise ParamError(
            "steps=%d меньше числа явно заданных тем (%d)"
            % (steps, len(topics))
        )
    try:
        built = build_div_task(
            moduli, topics=topics, steps=steps, seed=seed,
            scheme=opts.get("scheme"), question=opts.get("question"),
            tex=True, max_attempts=MAX_ATTEMPTS,
        )
    except ValueError as error:
        raise ParamError(str(error)) from error
    return {"condition": built.condition, "answer": int(built.answer)}


def task_line_cover(prototype=None):
    """Прямая: A ∨ H тождественно истинна; наименьшая возможная длина A."""
    return _line_one(("cover",), prototype)


def task_line_avoid(prototype=None):
    """Прямая: ¬A ∨ H тождественно истинна; наибольшая возможная длина A."""
    return _line_one(("avoid",), prototype)


def task_line_both_min(prototype=None):
    """Прямая: (¬A ∨ H1) ∧ (A ∨ H2) тождественно истинна; наименьшая длина A."""
    return _line_one(("both_min",), prototype)


def task_line_both_max(prototype=None):
    """Прямая: (¬A ∨ H1) ∧ (A ∨ H2) тождественно истинна; наибольшая длина A."""
    return _line_one(("both_max",), prototype)


def task_line_differ_min(prototype=None):
    """Прямая: два выражения различны при любом x; наименьшая длина A."""
    return _line_one(("differ_min",), prototype)


def task_line_differ_max(prototype=None):
    """Прямая: два выражения различны при любом x; наибольшая длина A."""
    return _line_one(("differ_max",), prototype)


#: Ключи prototype для task_bits_*: маски B1..B6/K1..K6 и уточнения.
_BITS_PROTO_KEYS = BIT_FACT_NAMES + ("topics", "steps", "seed")

#: Темы task_bits_* по умолчанию: прежний набор битовых тем.
_BITS_DEFAULT_TOPICS = ("bit_test", "const_split", "bit_not")


def _parse_bits_prototype(prototype):
    """Разбор prototype для task_bits_*: маски B1..B6/K1..K6, topics, steps, seed."""
    if prototype is None:
        return {}
    if not isinstance(prototype, str):
        raise ParamError("prototype должен быть строкой")
    if len(prototype) > MAX_PROTOTYPE:
        raise ParamError(f"prototype: длиннее {MAX_PROTOTYPE} символов")
    if prototype == "":
        return {}
    opts = {}
    for part in prototype.split(";"):
        if not part:
            raise ParamError("prototype: пустой фрагмент между ';'")
        if part.count("=") != 1:
            raise ParamError(f"prototype: ожидается key=value, получено {part!r}")
        key, raw = part.split("=")
        if not key:
            raise ParamError("prototype: пустой ключ")
        if key not in _BITS_PROTO_KEYS:
            raise ParamError(
                "prototype: неизвестный параметр %r; допустимы: %s"
                % (key, ", ".join(_BITS_PROTO_KEYS))
            )
        if key in opts:
            raise ParamError("prototype: параметр %r задан дважды" % key)
        if not raw.strip():
            raise ParamError("prototype: пустое значение параметра %r" % key)
        opts[key] = raw
    if "topics" in opts:
        topics = [item.strip() for item in opts["topics"].split(",")]
        if any(not item for item in topics):
            raise ParamError("topics: пустая тема в списке")
        if len(set(topics)) != len(topics):
            raise ParamError("topics: темы не должны повторяться")
        opts["topics"] = tuple(topics)
    if "steps" in opts:
        opts["steps"] = _parse_int("steps", opts["steps"], MIN_STEPS, MAX_STEPS)
    if "seed" in opts:
        opts["seed"] = _parse_seed(opts["seed"])
    masks = {}
    for key in BIT_FACT_NAMES:
        if key in opts:
            masks[key] = _parse_int(key, opts[key], MIN_BIT_MASK, MAX_BIT_MASK)
    values = list(masks.values())
    if len(values) != len(set(values)):
        raise ParamError(
            "маски не должны повторяться, получено %s"
            % ", ".join(str(m) for m in values)
        )
    if len(masks) > MAX_BIT_FACTS:
        raise ParamError(
            "масок не больше %d, получено %d" % (MAX_BIT_FACTS, len(masks))
        )
    opts["bitmasks"] = masks
    return opts


def _bits_api(kind, question, prototype):
    """task_bits_*: без prototype -- прежний путь, с prototype -- маски/биты."""
    if prototype is None or prototype == "":
        return _one((kind,), topics=_BITS_DEFAULT_TOPICS)
    opts = _parse_bits_prototype(prototype)
    topics = opts.get("topics") or _BITS_DEFAULT_TOPICS
    steps = opts.get("steps", 3)
    seed = opts.get("seed")
    _check_topics((kind,), topics)
    if steps < len(topics):
        raise ParamError(
            "steps=%d меньше числа явно заданных тем (%d)"
            % (steps, len(topics))
        )
    masks = opts["bitmasks"]
    if masks:
        try:
            built = build_facts_task(
                dict(masks), topics, steps, 0 if seed is None else seed,
                question=question, tex=True, max_attempts=MAX_ATTEMPTS,
            )
        except ValueError as error:
            raise ParamError(str(error)) from error
        return {"condition": built.condition, "answer": int(built.answer)}
    if seed is None:
        raise ParamError(
            "prototype без масок: обязателен seed (детерминированный выбор)"
        )
    rnd = random.Random(seed)
    params = TaskParams(kinds=(kind,), topics=topics, steps=steps,
                        n_intervals=3, each_topic=False,
                        unique_skeleton=False, tex=True)
    for _attempt in range(MAX_ATTEMPTS):
        task, _why = bits_task(kind, rnd, params, 1, tex=True)
        if task is not None:
            return {"condition": task.text, "answer": int(task.answer)}
    raise BudgetError(
        "не удалось собрать задачу за %d попыток: kinds=%s, topics=%s, "
        "steps=%s, seed=%r"
        % (MAX_ATTEMPTS, (kind,), topics, steps, seed)
    )


def task_bits_min(prototype=None):
    """Биты: H → (x & A ≠ 0) при любом x; наименьшее A."""
    return _bits_api("bitmin", "min_value", prototype)


def task_bits_max(prototype=None):
    """Биты: (x & A ≠ 0) → H при любом x; наибольшее A."""
    return _bits_api("bitmax", "max_value", prototype)


def task_bits_max0(prototype=None):
    """Биты: H → (x & A = 0) при любом x; наибольшее A."""
    return _bits_api("bitmax0", "max0_value", prototype)


#: Вид задачи -> обёртка (нужен самопроверке и как справка по URL).
WRAPPERS = {
    "cover": task_line_cover,
    "avoid": task_line_avoid,
    "both_min": task_line_both_min,
    "both_max": task_line_both_max,
    "differ_min": task_line_differ_min,
    "differ_max": task_line_differ_max,
    "bitmin": task_bits_min,
    "bitmax": task_bits_max,
    "bitmax0": task_bits_max0,
}
