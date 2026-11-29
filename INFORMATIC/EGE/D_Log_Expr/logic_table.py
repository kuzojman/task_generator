"""ЕГЭ №2: соответствие переменных столбцам таблицы истинности (TABLE-1).

Условие: даны булевы переменные (``vars=3`` -> x, y, z; ``vars=4`` -> w, x, y, z)
и формула F. Напечатан фрагмент таблицы истинности: часть строк, часть клеток
скрыта знаком ``?``. Нужно определить, какому столбцу соответствует каждая
переменная, и написать буквы в порядке столбцов без разделителей.

Конвейер (без захардкоженных формул и ответов):

1. Случайное ядро -- формула над всеми n переменными (``rand_h``, как в №15):
   смесь ∧, ∨, →, ≡ с отрицаниями на листьях, глубина из ``CORE_DEPTH``
   (2..3 для трёх переменных, 3 для четырёх) и запас по длине
   ``CORE_LIMIT`` (``MAX_SIZE - 8``) под запутывание.
2. По ядру перебором ``envs`` считается множество истинных наборов S; число
   строк фрагмента (|S| для ``all_true``, |¬S| для ``all_false``, меньшая из
   сторон для ``partial``) должно попасть в MIN_TRUE..MAX_TRUE. Затем ядро
   ещё раз сверяется с S через ``ev``/``envs``; расхождение -- брак кандидата.
3. Запутывание тем же движком, что в №15: ``Ctx`` с литералами по именам
   переменных, ``pick_schedule`` и ``obfuscate`` (эквивалентность каждого шага
   проверяет сам ``obfuscate``), в конце -- ``counterexample(final, core)``.
4. Фрагмент таблицы: ``all_true`` -- все строки с F=1, ``all_false`` -- все
   строки с F=0, ``partial`` -- ``rows`` различных строк (поровну с F=1 и F=0),
   ``auto`` -- один из трёх режимов случайно. Строки перемешиваются, затем
   каждая клетка, кроме столбца F, с вероятностью ``blank`` скрывается.
5. Дедуктивная свёртка (аналог ``_matters``): строка (только в ``partial``) или
   видимая клетка убирается, если оракул ниже по-прежнему находит ровно одну
   перестановку, напечатанные строки остаются различимыми, а в ``partial`` в
   столбце F остаются оба значения; цикл до стабилизации.
6. Оракул ответа: перебираются все n! перестановок имён по столбцам; строка
   фрагмента должна допускать продолжение скрытых клеток до набора, на котором
   F принимает напечатанное значение. Для ``all_true``/``all_false``
   дополнительно используется обещание условия «показаны все наборы, где F
   истинна (ложна)»: показанные строки должны биективно продолжается ровно до
   множества истинных (ложных) наборов. Ноль или несколько решений -- брак.

Ответ -- строка букв в порядке столбцов (``answer = "".join(perm)``). Бюджет --
``max_attempts`` попыток на вызов; ``seed=None`` заменяется на 0. При неверном
входе -- ``ParamError``, при исчерпании бюджета -- ``BudgetError``.

Ограничение движка: ``obfuscate`` принимает только формулы не длиннее
``logic_core.MAX_SIZE`` (28 узлов) и отвергает любой шаг, который этот предел
превышает. Поэтому ядро строится коротким: глубина из ``CORE_DEPTH`` и
``CORE_LIMIT = 20`` узлов, а при запутывании остаётся запас на рост. Число
строк фрагмента (3..6) задаётся мощностью меньшей из сторон S и ¬S, поэтому
таблица не разрастается даже при ``vars=4``.

Публичные имена: NAMES, FRAGMENTS, MODES, TableTask, build_table_task,
default_topics, show_vars, MAX_ATTEMPTS, MAX_BLANK, MIN_STEPS, MAX_STEPS.

Только stdlib; ``task_api.py``/``logic_api.py`` не затрагиваются, ``task_table``
остаётся внутренней функцией без URL.
"""
import random
import re
from collections import Counter
from dataclasses import dataclass
from itertools import permutations, product

try:
    from .logic_core import MAX_SIZE, counterexample, envs, ev, leaves, show, size
    from .logic_rules import BIT_ONLY, TOPICS, Ctx, obfuscate, rand_h
    from .logic_tasks import TaskParams, pick_schedule
except ImportError:  # прямой запуск файлом, без пакетного импорта
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from logic_core import MAX_SIZE, counterexample, envs, ev, leaves, show, size
    from logic_rules import BIT_ONLY, TOPICS, Ctx, obfuscate, rand_h
    from logic_tasks import TaskParams, pick_schedule

try:
    from task_errors import BudgetError, ParamError
except ImportError:  # прямой запуск файлом, без пакетного импорта
    import os
    import sys
    sys.path.insert(0, os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..")
    ))
    from task_errors import BudgetError, ParamError


# ============================================================ границы и имена
#: Имена переменных по числу переменных: столбцы ответа берутся из этого кортежа.
NAMES = {3: ("x", "y", "z"), 4: ("w", "x", "y", "z")}

#: Виды фрагмента таблицы; auto -- случайный выбор одного из трёх.
FRAGMENTS = ("auto", "all_true", "all_false", "partial")

#: Конкретные виды фрагмента (без auto): из них выбирается вид на попытку.
MODES = FRAGMENTS[1:]

#: Границы числа строк фрагмента (и мощности меньшей из сторон S / дополнения).
MIN_TRUE, MAX_TRUE = 3, 6

MIN_ROWS, MAX_ROWS = 2, 6          # строк во фрагменте partial (плюс «вся таблица»)
REDUCE_MIN_ROWS = 3                # меньше строк в условии не оставляем
MAX_BLANK = 0.7                    # доля скрытых клеток
MIN_STEPS, MAX_STEPS = 1, 8        # преобразований запутывания

#: Глубина случайного ядра (по числу переменных) и предел его длины:
#: остальное -- запас на запутывание.
CORE_DEPTH = {3: (2, 3), 4: (3,)}
CORE_LIMIT = MAX_SIZE - 8

#: Сколько раз пробовать ядро внутри одной попытки.
CORE_TRIES = 16

#: Предел длины итоговой формулы: реальные задания №2 короче, а 28-узловые
#: формулы читаются плохо и упираются в MAX_SIZE (запутывание начинает
#: отвергать шаги). Кандидат длиннее -- брак попытки.
FINAL_LIMIT = 22

#: Бюджет попыток по умолчанию на один вызов build_table_task.
MAX_ATTEMPTS = 2000

#: Заголовок таблицы: n раз «?» (имена столбцов неизвестны) и F.
HEADER_HIDDEN = "?"


# ============================================================ ядро: S и ДНФ
def default_topics():
    """Все булевы темы: TOPICS без BIT_ONLY.

    Битовые темы (xor, bit_test, const_split, bit_not) работают с числами и
    масками, а в таблице истинности переменные булевы, поэтому они не годятся.
    """
    return tuple(topic for topic in TOPICS if topic not in BIT_ONLY)


def _random_lit(rnd, names):
    """Случайный литерал по именам переменных: имя или его отрицание.

    Как ``line_lit`` в ``logic_rules``: положительный литерал выпадает чаще,
    чтобы в формулах было меньше отрицаний.
    """
    var = ("in", rnd.choice(names))
    return var if rnd.random() < 0.55 else ("not", var)


def _truth_set(f, names):
    """Множество наборов, на которых формула истинна.

    Набор -- кортеж из 0/1 в порядке ``names`` (имя переменной на позиции i).
    Перебор идёт через ``envs`` по булевым листьям ``("in", имя)``, поэтому
    домен исчерпывается 2^n наборами.
    """
    ls = tuple(("in", name) for name in names)
    out = set()
    for env in envs(ls):
        if ev(f, env):
            out.add(tuple(1 if env[name] else 0 for name in names))
    return frozenset(out)


def _lit_stream(rnd, names):
    """Генератор литералов, который по кругу перебирает все имена.

    Каждые ``len(names)`` литералов все имена выдаются по одному в случайном
    порядке, поэтому в формуле с достаточным числом листьев встречаются все
    переменные -- без этого ``rand_h`` на 4 переменных часто терял одну из них.
    """
    bag = []

    def lit():
        if not bag:
            bag.extend(rnd.sample(names, len(names)))
        return _random_lit(rnd, (bag.pop(),))

    return lit


def _random_core(rnd, names):
    """Случайная формула-ядро над всеми переменными (движок ``rand_h``).

    Ядро строится тем же генератором случайных булевых формул, что и в №15:
    ``rand_h`` даёт смесь ∧, ∨, →, ≡ с отрицаниями на листьях, поэтому в
    формуле есть где сработать любой булевой теме. Глубина берётся из
    ``CORE_DEPTH`` по числу переменных, а ``CORE_LIMIT`` оставляет место для
    роста при запутывании (у ``obfuscate`` жёсткий предел ``MAX_SIZE``).

    Нужны все ``n`` переменных (иначе столбцы неразличимы): литералы выдаются
    по кругу, и формулы без какой-то переменной отбрасываются.
    """
    want = set(names)
    lit = _lit_stream(rnd, names)
    for _ in range(CORE_TRIES):
        formula = rand_h(lit, rnd, rnd.choice(CORE_DEPTH[len(names)]))
        if size(formula) > CORE_LIMIT:
            continue
        ls = leaves(formula)
        if any(kind != "in" for kind, _ in ls):
            continue
        if {name for _, name in ls} != want:
            continue
        return formula
    return None


def _core_ok(core, true_rows, names):
    """Истинно ли ядро ровно на наборах S.

    Перебор идёт через ``envs(leaves(core))``: листья ядра -- только булевы
    ``("in", имя)``, поэтому домен исчерпывается 2^n наборами. Возвращает
    ``(True, None)`` или ``(False, причина)`` -- причина попадает в BudgetError.
    """
    ls = tuple(sorted(leaves(core)))
    if {name for _, name in ls} != set(names):
        return False, "в ядре не все переменные"
    if any(kind != "in" for kind, _ in ls):
        return False, "в ядре не булевы листья"
    for env in envs(ls):
        bits = tuple(env[name] for name in names)
        if bool(ev(core, env)) != (bits in true_rows):
            return False, "ядро не совпало с S на наборе %r" % (bits,)
    return True, None


# ============================================================ печать условия
def _as_vars(f):
    """Заменить булев лист ("in", имя) на ("var", имя): так его печатает show."""
    if f[0] == "in":
        return ("var", f[1])
    if f[0] in ("var", "c", "tf"):
        return f
    return (f[0],) + tuple(_as_vars(child) for child in f[1:])


def show_vars(f):
    """Формула юникодом, где листья-переменные печатаются именами.

    ``show`` для ``("in", "P")`` даёт «x ∈ P» -- это запись для множеств на
    прямой. В таблице истинности переменные булевы, поэтому листья заменяются
    на ``("var", имя)`` и печать отдаётся ``show``: ``("var", "x")`` -> «x»,
    отрицание -> «¬x», бинарные узлы -- с теми же скобками, что у ``show``
    (например, «(¬x ∧ y) ∨ z»).
    """
    return show(_as_vars(f))


def _cell_text(value):
    """Клетка таблицы: 0/1 печатаются цифрой, None (скрытая) -- знаком «?»."""
    return HEADER_HIDDEN if value is None else str(int(value))


def _table_html(n, table):
    """HTML-таблица фрагмента: шапка из n «?» и F, затем строки клеток."""
    head = "".join("<th>%s</th>" % HEADER_HIDDEN for _ in range(n)) + "<th>F</th>"
    lines = [
        '<table border="1" cellpadding="6" cellspacing="0" '
        'style="border-collapse:collapse">',
        "  <tr>%s</tr>" % head,
    ]
    for row in table:
        cells = "".join("<td>%s</td>" % _cell_text(value) for value in row)
        lines.append("  <tr>%s</tr>" % cells)
    lines.append("</table>")
    return "\n".join(lines)


#: Продолжение фразы про фрагмент: режим таблицы -> что обещано в условии.
FRAGMENT_TEXT = {
    "all_true": ", содержащий все наборы аргументов, при которых функция F "
                "истинна.",
    "all_false": ", содержащий все наборы аргументов, при которых функция F "
                 "ложна.",
    "partial": ", содержащий неповторяющиеся строки.",
}


def _condition(n, mode, final, table, names):
    """Многострочное условие: формула, фрагмент таблицы, вопрос."""
    letters = ", ".join(names)
    return "\n".join([
        "Логическая функция F задаётся выражением",
        show_vars(final),
        "На рисунке приведён фрагмент таблицы истинности функции F"
        + FRAGMENT_TEXT[mode],
        _table_html(n, table),
        "Определите, какому столбцу таблицы истинности функции F "
        "соответствует каждая из переменных %s." % letters,
        "В ответе напишите буквы %s в том порядке, в котором идут "
        "соответствующие им столбцы (без разделителей)." % letters,
    ])


# ============================================================ оракул ответа
def _truths(fn, names):
    """Для каждой перестановки -- маска наборов, на которых функция истинна.

    ``perm[i]`` -- имя переменной в столбце i. Набор ``a`` кодирует значения
    столбцов битами: бит i -- значение в столбце i. Возвращается список
    ``(perm, mask)`` по всем n! перестановкам.
    """
    n = len(names)
    total = 1 << n
    out = []
    for perm in permutations(names):
        mask = 0
        for a in range(total):
            env = {perm[i]: bool(a >> i & 1) for i in range(n)}
            if fn(env):
                mask |= 1 << a
        out.append((perm, mask))
    return out


def _row_masks(table, n):
    """(значения видимых клеток, скрытые клетки, F) для каждой строки.

    Значения и скрытые клетки -- битовые маски по столбцам: бит i относится к
    столбцу i. Это позволяет проверять «набор a продолжает строку» одним
    сравнением ``a & ~hidden == visible``.
    """
    rows = []
    for row in table:
        visible = hidden = 0
        for i in range(n):
            if row[i] is None:
                hidden |= 1 << i
            else:
                visible |= (row[i] & 1) << i
        rows.append((visible, hidden, int(row[n])))
    return rows


def _has_matching(options, total):
    """Есть ли инъективный выбор набора для каждой строки (алгоритм Куна).

    ``options[r]`` -- битовая маска допустимых наборов строки r. Строки
    фрагмента -- различные наборы, поэтому выбор должен быть инъективным.
    """
    match = [-1] * total

    def augment(row, seen):
        opts = options[row]
        while opts:
            bit = opts & -opts
            opts ^= bit
            assignment = bit.bit_length() - 1
            if assignment in seen:
                continue
            seen.add(assignment)
            if match[assignment] < 0 or augment(match[assignment], seen):
                match[assignment] = row
                return True
        return False

    for row in range(len(options)):
        if not augment(row, set()):
            return False
    return True


def _solutions(truths, n, table, mode):
    """Все перестановки, согласованные с фрагментом.

    Строка согласована, если скрытые клетки можно продолжить до набора, на
    котором F даёт напечатанное значение; строки должны продолжаться до
    различных наборов (фрагмент содержит неповторяющиеся строки).

    Для ``all_true``/``all_false`` используется обещание условия «показаны все
    наборы, где F истинна (ложна)»: строк столько же, сколько таких наборов, и
    продолжения строк -- это ровно они (биекция).
    """
    total = 1 << n
    full = (1 << total) - 1
    rows = _row_masks(table, n)
    bases = []
    for visible, hidden, cell in rows:
        base = 0
        for a in range(total):
            if (a & ~hidden) == visible:
                base |= 1 << a
        bases.append((base, cell))

    found = []
    for perm, truth in truths:
        if mode != "partial":
            want = mode == "all_true"
            targets = bin(truth).count("1")
            if not want:
                targets = total - targets
            if len(rows) != targets:
                continue
        options = []
        for base, cell in bases:
            if mode == "all_true":
                allowed = base & truth
            elif mode == "all_false":
                allowed = base & (full ^ truth)
            else:
                allowed = base & (truth if cell else (full ^ truth))
            if not allowed:
                options = None
                break
            options.append(allowed)
        if options is None:
            continue
        if _has_matching(options, total):
            found.append(perm)
    return found


# ============================================================ фрагмент и свёртка
def _partial_rows(rnd, true_rows, domain, rows):
    """``rows`` различных наборов, поровну из истинных и ложных строк F.

    Случайная выборка почти всегда даёт все нули в столбце F (истинных наборов
    всего 3..6 из 8/16), и тогда фрагмент не различает перестановки. Поэтому
    половина строк берётся там, где F=1, половина -- где F=0 (сколько хватает),
    а недостающие добираются из оставшихся наборов.
    """
    rows = min(rows, len(domain))
    yes = [bits for bits in domain if bits in true_rows]
    no = [bits for bits in domain if bits not in true_rows]
    half = max(1, rows // 2)
    k_yes = min(len(yes), half)
    k_no = min(len(no), rows - k_yes)
    chosen = rnd.sample(yes, k_yes) + rnd.sample(no, k_no)
    if len(chosen) < rows:
        taken = set(chosen)
        rest = [bits for bits in domain if bits not in taken]
        chosen += rnd.sample(rest, rows - len(chosen))
    return chosen


def _make_table(rnd, mode, true_rows, names, rows, blank):
    """Строки фрагмента, маскировка клеток и порядок столбцов.

    Возвращает ``(table, columns)``: таблица -- список строк по n+1 клетке
    (последняя -- F), ``columns[i]`` -- имя переменной в столбце i. Именно
    ``columns`` -- правильный ответ; оракул находит его независимо, но
    самопроверка сверяет и это. Напечатанные строки гарантированно различны:
    если маскировка сделала строку неотличимой от предыдущей, её клетки
    раскрываются.
    """
    n = len(names)
    domain = [tuple(bits) for bits in product((0, 1), repeat=n)]
    if mode == "all_true":
        chosen = [bits for bits in domain if bits in true_rows]
    elif mode == "all_false":
        chosen = [bits for bits in domain if bits not in true_rows]
    else:
        chosen = _partial_rows(rnd, true_rows, domain, rows)
    rnd.shuffle(chosen)
    columns = list(names)
    rnd.shuffle(columns)
    table = []
    for bits in chosen:
        values = dict(zip(names, bits))
        row = [int(values[name]) for name in columns]
        row.append(1 if bits in true_rows else 0)
        shown = list(row)
        for i in range(n):
            if rnd.random() < blank:
                row[i] = None
        if any(prev[:n] == row[:n] for prev in table):
            # Маскировка сделала строку неотличимой от уже напечатанной, а
            # условие обещает неповторяющиеся строки: раскрываем клетки этой
            # строки (порядок случайный), пока она не станет единственной.
            # Полностью раскрытая строка отличается от любой другой, потому
            # что наборы в таблице различны.
            order = list(range(n))
            rnd.shuffle(order)
            for i in order:
                row[i] = shown[i]
                if not any(prev[:n] == row[:n] for prev in table):
                    break
        table.append(row)
    return table, tuple(columns)


def _rows_distinct(table, n):
    """Все напечатанные строки таблицы попарно различны.

    Условие обещает фрагмент с неповторяющимися строками, а скрытые клетки
    могут сделать разные наборы неразличимыми на печати.
    """
    seen = set()
    for row in table:
        key = tuple(row[:n])
        if key in seen:
            return False
        seen.add(key)
    return True


def _reduce(truths, n, table, mode, floor=REDUCE_MIN_ROWS):
    """Жадно убрать лишнюю информацию, пока задача остаётся однозначной.

    Пробуются все строки (только в ``partial`` и не ниже ``floor``: в
    ``all_true``/``all_false`` число строк -- часть обещания условия, а при
    заказе всей таблицы ``floor`` равно её длине) и все видимые клетки.
    Удаление принимается, только если оракул по-прежнему находит ровно одну
    перестановку, строки остаются различимыми, а в ``partial`` в столбце F
    остаются оба значения (иначе фрагмент из одних нулей или одних единиц
    перестаёт быть задачей). Проход повторяется до стабилизации.
    """
    table = [list(row) for row in table]

    def accept(candidate):
        """Таблица годится: одна перестановка, строки разные, F как обещано."""
        if len(_solutions(truths, n, candidate, mode)) != 1:
            return False
        if not _rows_distinct(candidate, n):
            return False
        return mode != "partial" or len({row[n] for row in candidate}) > 1

    while True:
        changed = False
        if mode == "partial":
            i = 0
            while i < len(table):
                if len(table) <= floor:
                    break
                trial = table[:i] + table[i + 1:]
                if accept(trial):
                    table = trial
                    changed = True
                    continue
                i += 1
        for i in range(len(table)):
            visible = [j for j in range(n) if table[i][j] is not None]
            if len(visible) <= 1:
                continue
            removed = False
            for j in visible:
                trial = [list(row) for row in table]
                trial[i][j] = None
                if accept(trial):
                    table = trial
                    changed = removed = True
                    break
            if removed:
                break
        if not changed:
            return table


# ============================================================ задача и генератор
@dataclass
class TableTask:
    """Условие TABLE-1, ответ и диагностика.

    ``table`` -- список строк по n+1 клетке: 0/1 или ``None`` (скрытая клетка);
    последняя клетка строки -- значение F. ``rows`` -- заказанное число строк
    ``partial``, а после свёртки строк может остаться меньше (не ниже
    ``REDUCE_MIN_ROWS``, а при ``rows = 2**vars`` -- ровно ``rows``).
    ``true_rows`` -- множество S, на котором ядро истинно (пересчитано перебором
    ``envs``); ``topics`` -- пул тем вызова, ``schedule`` -- фактическая очередь
    преобразований (в ней ``steps`` тем, каждая тема пула встречается).
    """

    condition: str
    answer: str
    core: tuple
    final: tuple
    hist: list
    table: list
    vars: int
    names: tuple
    fragment: str
    rows: int
    blank: float
    steps: int
    topics: tuple
    schedule: list
    seed: int
    true_rows: frozenset

    def solution_text(self):
        """Ответ одной строкой -- для демонстраций и отчётов."""
        return "Ответ: %s" % self.answer


def _check_topics(topics, steps):
    """Проверить явный список тем; None -- «все булевы темы».

    Явный список должен состоять из известных булевых тем без повторов, и
    ``pick_schedule`` требует, чтобы каждая тема встретилась, поэтому
    ``steps`` не меньше числа тем.
    """
    if topics is None:
        return None
    if isinstance(topics, str):
        raise ParamError("topics: ожидается последовательность тем, "
                         "получена строка %r" % (topics,))
    pool = tuple(topics)
    if not pool:
        raise ParamError("topics: нужна хотя бы одна тема")
    for topic in pool:
        if not isinstance(topic, str) or topic not in TOPICS:
            raise ParamError("topics: неизвестная тема %r" % (topic,))
        if topic in BIT_ONLY:
            raise ParamError("topics: битовая тема %r не подходит для таблицы "
                             "истинности" % (topic,))
    if len(set(pool)) != len(pool):
        raise ParamError("topics: темы не должны повторяться")
    if steps < len(pool):
        raise ParamError("steps=%d меньше числа явно заданных тем (%d)"
                         % (steps, len(pool)))
    return pool


def _sample_pool(rnd, pool, steps):
    """Подмножество ровно из steps тем -- новое на каждой попытке.

    Если тем в пуле не больше steps, берётся весь пул. Иначе выбор случайный:
    от набора тем зависит, какие преобразования вообще применимы, поэтому
    фиксировать один набор на весь вызов нельзя (слабый набор бракует все
    попытки подряд).
    """
    if steps >= len(pool):
        return pool
    return tuple(rnd.sample(pool, steps))


def _build_candidate(rnd, vars, mode, rows, blank, topics, steps):
    """Одна попытка: ядро -> S -> запутывание -> фрагмент -> свёртка -> оракул."""
    names = NAMES[vars]
    total = 1 << vars
    core = true_rows = None
    fail = "ядро не построилось"
    for _ in range(CORE_TRIES):
        formula = _random_core(rnd, names)
        if formula is None:
            fail = "ядро не уложилось в %d узлов" % CORE_LIMIT
            continue
        candidate = _truth_set(formula, names)
        ok, why = _core_ok(formula, candidate, names)
        if not ok:
            fail = why
            continue
        shown = len(candidate) if mode == "all_true" else total - len(candidate)
        if mode == "partial":
            shown = min(len(candidate), total - len(candidate))
        if not MIN_TRUE <= shown <= MAX_TRUE:
            fail = "строк фрагмента %d, нужно %d..%d" % (shown, MIN_TRUE, MAX_TRUE)
            continue
        core, true_rows = formula, candidate
        break
    if core is None:
        return None, fail
    params = TaskParams(topics=topics, steps=steps, each_topic=True)
    _, sched = pick_schedule(rnd, params, "line")
    ctx = Ctx(rnd, lambda: _random_lit(rnd, names))
    out, why = obfuscate(core, sched, ctx)
    if out is None:
        return None, why
    final, hist = out
    if len(hist) != steps:
        return None, "получилось не ровно steps преобразований"
    if size(final) > FINAL_LIMIT:
        return None, "формула длиной %d узлов > %d" % (size(final), FINAL_LIMIT)
    used = {name for kind, name in leaves(final) if kind == "in"}
    if used != set(names):
        lost = ", ".join(sorted(set(names) - used))
        return None, "из формулы выпали переменные: %s" % lost
    if leaves(final) - {("in", name) for name in names}:
        return None, "в формуле чужие листья"
    if counterexample(final, core) is not None:
        return None, "final не эквивалентна ядру"
    table, columns = _make_table(rnd, mode, true_rows, names, rows, blank)
    truths = _truths(lambda env: bool(ev(final, env)), names)
    found = _solutions(truths, vars, table, mode)
    if len(found) != 1:
        return None, "решений: %d" % len(found)
    floor = rows if mode == "partial" and rows == total else REDUCE_MIN_ROWS
    table = _reduce(truths, vars, table, mode, floor)
    found = _solutions(truths, vars, table, mode)
    if len(found) != 1:
        return None, "после свёртки решений: %d" % len(found)
    if not _rows_distinct(table, vars):
        return None, "строки в таблице повторились"
    if mode == "partial" and len({row[vars] for row in table}) < 2:
        return None, "в столбце F осталось одно значение"
    if tuple(found[0]) != columns:
        return None, "оракул нашёл не ту перестановку"
    return TableTask(
        condition=_condition(vars, mode, final, table, names),
        answer="".join(found[0]),
        core=core,
        final=final,
        hist=hist,
        table=table,
        vars=vars,
        names=names,
        fragment=mode,
        rows=rows,
        blank=blank,
        steps=steps,
        topics=tuple(topics),
        schedule=list(sched),
        seed=0,
        true_rows=true_rows,
    ), None


def _check_int(name, value, low, high):
    """Целое (не bool) в диапазоне low..high, иначе ParamError."""
    if isinstance(value, bool) or not isinstance(value, int) \
            or not low <= value <= high:
        raise ParamError("%s: ожидается целое от %d до %d, получено %r"
                         % (name, low, high, value))
    return value


def build_table_task(vars=3, fragment="auto", rows=None, blank=0.35,
                     topics=None, steps=3, seed=None,
                     max_attempts=MAX_ATTEMPTS):
    """Построить задачу TABLE-1 (-> TableTask).

    ``vars`` -- 3 (x, y, z) или 4 (w, x, y, z). ``fragment`` -- ``all_true``
    (все истинные строки), ``all_false`` (все ложные), ``partial`` (``rows``
    различных строк) или ``auto`` (случайный из трёх). ``rows`` -- 2..6 либо
    ``2**vars`` (вся таблица); ``None`` -- 4 строки для трёх переменных и 5 для
    четырёх (при меньшем числе строк фрагмент со скрытыми клетками почти
    никогда не определяет ответ однозначно); в ``all_true``/``all_false`` число
    строк задаёт фрагмент, а ``rows`` не используется. Свёртка может убрать
    часть заказанных строк (но не ниже трёх, а при ``rows = 2**vars`` -- не
    трогает ни одной). ``blank`` -- доля скрытых клеток (0..0.7).
    ``topics=None`` -- все булевы темы, иначе явный список тем, и тогда
    ``steps`` не меньше числа тем. ``steps`` -- 1..8.

    ``seed=None`` заменяется на 0: вызов без seed воспроизводим. Бюджет --
    ``max_attempts`` попыток; при исчерпании -- BudgetError с причинами брака.
    """
    if isinstance(vars, bool) or not isinstance(vars, int) or vars not in NAMES:
        raise ParamError("vars: ожидается 3 или 4, получено %r" % (vars,))
    n = vars
    domain = 1 << n
    if rows is None:
        rows = max(MIN_ROWS + 2, n + 1)
    if isinstance(rows, bool) or not isinstance(rows, int) \
            or not (MIN_ROWS <= rows <= MAX_ROWS or rows == domain):
        raise ParamError("rows: ожидается от %d до %d или %d (вся таблица), "
                         "получено %r" % (MIN_ROWS, MAX_ROWS, domain, rows))
    if fragment not in FRAGMENTS:
        raise ParamError("fragment: ожидается %s, получено %r"
                         % (", ".join(FRAGMENTS), fragment))
    if isinstance(blank, bool) or not isinstance(blank, (int, float)) \
            or not 0 <= blank <= MAX_BLANK:
        raise ParamError("blank: ожидается число от 0 до %.1f, получено %r"
                         % (MAX_BLANK, blank))
    steps = _check_int("steps", steps, MIN_STEPS, MAX_STEPS)
    max_attempts = _check_int("max_attempts", max_attempts, 1, 10 ** 9)
    seed = 0 if seed is None else seed
    given = _check_topics(topics, steps)
    full = given if given is not None else default_topics()
    rnd = random.Random(seed)
    reasons = Counter()
    for _ in range(max_attempts):
        mode = fragment if fragment != "auto" else rnd.choice(MODES)
        pool = given if given is not None else _sample_pool(rnd, full, steps)
        task, why = _build_candidate(rnd, n, mode, rows, blank, pool, steps)
        if task is not None:
            task.seed = seed
            return task
        reasons["%s: %s" % (mode, why)] += 1
    top = "; ".join("%s -- %d раз" % (why, count)
                    for why, count in reasons.most_common(6))
    src = given if given is not None else "все булевы, по %d на попытку" % steps
    raise BudgetError(
        "не удалось построить задачу TABLE-1 за %d попыток: vars=%d, "
        "fragment=%s, rows=%d, blank=%s, topics=%s, steps=%d, seed=%r; "
        "причины: %s"
        % (max_attempts, n, fragment, rows, blank, src, steps, seed,
           top or "нет попыток"))


# ============================================================ разбор и проверка
_TOKENS = re.compile(r"[A-Za-z]+|[¬∧∨→≡()]|[01]")
_SYMBOL_OP = {"≡": "eqv", "→": "imp", "∨": "or", "∧": "and"}
_PRECEDENCE = {"eqv": 1, "imp": 2, "or": 3, "and": 4}
_TABLE_RE = re.compile(r"<table.*?</table>", re.S)
_TR_RE = re.compile(r"<tr>(.*?)</tr>", re.S)
_TH_RE = re.compile(r"<th>(.*?)</th>", re.S)
_TD_RE = re.compile(r"<td>(.*?)</td>", re.S)


class _Parser:
    """Разбор напечатанной show() формулы обратно в дерево ("var"/"tf"/операции).

    Приоритеты как в logic_core: ¬ > ∧ > ∨ > → > ≡, импликация
    правоассоциативна, остальные бинарные -- левоассоциативны.
    """

    def __init__(self, text):
        self.tokens = _TOKENS.findall(text)
        self.pos = 0

    def _peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _take(self):
        token = self._peek()
        if token is None:
            raise ValueError("формула оборвалась")
        self.pos += 1
        return token

    def parse(self):
        node = self._expr(_PRECEDENCE["eqv"])
        if self._peek() is not None:
            raise ValueError("лишний токен %r" % (self._peek(),))
        return node

    def _expr(self, min_prec):
        node = self._unary()
        while True:
            op = _SYMBOL_OP.get(self._peek())
            if op is None or _PRECEDENCE[op] < min_prec:
                return node
            self._take()
            shift = 0 if op == "imp" else 1
            node = (op, node, self._expr(_PRECEDENCE[op] + shift))

    def _unary(self):
        token = self._take()
        if token == "¬":
            return ("not", self._unary())
        if token == "(":
            node = self._expr(_PRECEDENCE["eqv"])
            if self._take() != ")":
                raise ValueError("не закрыта скобка")
            return node
        if token in ("0", "1"):
            return ("tf", token == "1")
        if token[0].isalpha():
            return ("var", token)
        raise ValueError("неожиданный токен %r" % (token,))


def _eval_parsed(node, env):
    """Значение разобранного дерева на словаре env: имя -> bool."""
    kind = node[0]
    if kind == "var":
        return env[node[1]]
    if kind == "tf":
        return node[1]
    if kind == "not":
        return not _eval_parsed(node[1], env)
    left = _eval_parsed(node[1], env)
    right = _eval_parsed(node[2], env)
    if kind == "and":
        return left and right
    if kind == "or":
        return left or right
    if kind == "imp":
        return (not left) or right
    if kind == "eqv":
        return left == right
    raise ValueError("неизвестная операция %r" % (kind,))


def _formula_line(condition):
    """Строка условия сразу после «задаётся выражением» -- печать формулы."""
    lines = condition.split("\n")
    for i, line in enumerate(lines):
        if "задаётся выражением" in line and i + 1 < len(lines):
            return lines[i + 1].strip()
    raise ValueError("в условии нет строки с формулой")


def _mode_from_condition(condition):
    """Вид фрагмента по тексту условия (обещание «все истинные/ложные/...»)."""
    if "при которых функция F истинна" in condition:
        return "all_true"
    if "при которых функция F ложна" in condition:
        return "all_false"
    if "неповторяющиеся строки" in condition:
        return "partial"
    raise ValueError("не понял вид фрагмента")


def _parse_table(condition, n):
    """Разобрать HTML-таблицу условия обратно в список строк (None -- «?»)."""
    block = _TABLE_RE.search(condition)
    if block is None:
        raise ValueError("в условии нет таблицы")
    raw_rows = _TR_RE.findall(block.group(0))
    if not raw_rows:
        raise ValueError("таблица пустая")
    head = [cell.strip() for cell in _TH_RE.findall(raw_rows[0])]
    if len(head) != n + 1 or head[-1] != "F" \
            or any(cell != HEADER_HIDDEN for cell in head[:-1]):
        raise ValueError("шапка таблицы не та: %r" % (head,))
    table = []
    for raw in raw_rows[1:]:
        cells = [cell.strip() for cell in _TD_RE.findall(raw)]
        if len(cells) != n + 1:
            raise ValueError("в строке %d клеток" % len(cells))
        row = []
        for cell in cells[:-1]:
            if cell == HEADER_HIDDEN:
                row.append(None)
            elif cell in ("0", "1"):
                row.append(int(cell))
            else:
                raise ValueError("клетка %r" % (cell,))
        if cells[-1] not in ("0", "1"):
            raise ValueError("значение F %r" % (cells[-1],))
        row.append(int(cells[-1]))
        table.append(row)
    return table


def _verify_table(condition, answer, n):
    """Независимая проверка: печатная таблица и формула из самого условия.

    Разбирает HTML обратно, пересчитывает оракул по напечатанной формуле и
    требует ровно одно решение, совпадающее с answer, а также чтобы строки
    напечатанной таблицы не повторялись. Любая ошибка разбора -- False,
    исключения наружу не летят.
    """
    if n not in NAMES or not isinstance(answer, str):
        return False
    try:
        mode = _mode_from_condition(condition)
        table = _parse_table(condition, n)
        tree = _Parser(_formula_line(condition)).parse()
    except ValueError:
        return False
    names = NAMES[n]
    if not _rows_distinct(table, n):
        return False                       # строки фрагмента повторяются
    truths = _truths(lambda env: bool(_eval_parsed(tree, env)), names)
    found = _solutions(truths, n, table, mode)
    return len(found) == 1 and "".join(found[0]) == answer
