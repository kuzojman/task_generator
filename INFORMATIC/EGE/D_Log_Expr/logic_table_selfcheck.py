"""Самопроверка генератора TABLE-1 (ЕГЭ №2): какой столбец какой переменной.

В проекте нет тестовой инфраструктуры (pytest не используется), поэтому
проверки живут в одном запускаемом модуле.

Что проверяется:
  * ядро: в нём есть все переменные (и только булевы листья), длина не больше
    ``CORE_LIMIT``, ``_core_ok`` подтверждает, что ядро истинно ровно на S, а
    ``_truth_set(core)`` совпадает с ``true_rows`` задачи;
  * запутывание: ``counterexample(final, core) is None``, длина final не больше
    ``FINAL_LIMIT``, ``len(hist) == steps``, из final не выпало ни одной
    переменной;
  * оракул: на настоящей таблице он находит ровно одну перестановку, и она
    равна ответу генератора; ответ -- перестановка всех имён;
  * условие: ``_parse_table`` возвращает исходную таблицу, строка формулы
    разбирается ``_Parser`` и даёт тот же S; ``_verify_table`` принимает верный
    ответ, отвергает все остальные (n! - 1) перестановки и повтор строки;
  * фрагменты: ``all_true`` -- все строки с F=1 (их |S|), ``all_false`` -- все с
    F=0 (их 2^n - |S|), ``partial`` -- от ``REDUCE_MIN_ROWS`` до ``rows`` строк с
    обоими значениями F; строки в напечатанной таблице не повторяются; заказ
    всей таблицы (``rows=2**vars``) сохраняет все строки; ``blank=0`` не мешает
    (свёртка вскрывает клетки, но ответ остаётся однозначным);
  * свёртка: после неё нельзя убрать ни строку, ни видимую клетку, не потеряв
    однозначность (проверяется оракулом, а не флагом внутри ``_reduce``);
  * детерминизм: один seed -> одинаковые condition/answer/table/fragment, разные
    seed -> разные условия;
  * темы: явный пул тем доходит до расписания (каждая тема встречается, число
    шагов равно steps, законы непустые), битовые темы и повторы отсекаются;
  * бюджет: если ядро не строится, летит ``BudgetError`` с причинами брака;
    неверные параметры дают ``ParamError``.

Запуск из корня проекта::

    python -m INFORMATIC.EGE.D_Log_Expr.logic_table_selfcheck

Запуск из этого каталога::

    python logic_table_selfcheck.py

Код возврата: 0 -- все проверки прошли, 1 -- есть падения.
"""
import os
import sys
import time
from itertools import permutations

try:
    from . import logic_core, logic_table
except ImportError:  # прямой запуск файлом, без пакетного импорта
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import logic_core
    import logic_table

try:
    from task_errors import BudgetError, ParamError
except ImportError:  # прямой запуск файлом, без пакетного импорта
    sys.path.insert(0, os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..")
    ))
    from task_errors import BudgetError, ParamError


#: Число переменных, на которых гоняются проверки.
VARS = (3, 4)
#: Seeds для построения задач: по одному на каждый блок проверок.
SEEDS = (0, 1, 2)
#: Явный пул тем для проверки расписания (длина не больше MIN_STEPS..MAX_STEPS).
TOPICS = ("morgan", "implication")
#: Сколько шагов в этом пуле: ровно длина пула, чтобы встретились все темы.
STEPS = len(TOPICS)


def _try_build(**kwargs):
    """Задача TABLE-1 или None, если бюджет исчерпан (в проверках это брак)."""
    try:
        return logic_table.build_table_task(**kwargs)
    except BudgetError:
        return None


def _truths(task):
    """Маски истинности final по всем перестановкам (для оракула извне)."""
    return logic_table._truths(lambda env: bool(logic_core.ev(task.final, env)),
                               task.names)


def _mask_set(task):
    """S задачи, пересчитанное независимо от генератора (через ``ev``)."""
    return logic_table._truth_set(task.final, task.names)


# ============================================================ блок 1: ядро
def core_cases():
    """Ядро и запутывание: переменные, длина, S и эквивалентность final."""
    cases = []
    for n in VARS:
        names = logic_table.NAMES[n]
        for seed in SEEDS:
            label = "vars=%d seed=%d" % (n, seed)
            task = _try_build(vars=n, seed=seed)
            if task is None:
                cases.append((label + ": задача не построилась", False))
                continue
            ls = logic_core.leaves(task.core)
            cases.append((label + ": в ядре все %d переменные" % n,
                          {name for _, name in ls} == set(names)
                          and all(kind == "in" for kind, _ in ls)))
            cases.append((
                label + ": длина ядра %d <= %d"
                % (logic_core.size(task.core), logic_table.CORE_LIMIT),
                logic_core.size(task.core) <= logic_table.CORE_LIMIT))
            cases.append((label + ": _core_ok(core, S) без причины",
                          logic_table._core_ok(task.core, task.true_rows,
                                               names) == (True, None)))
            cases.append((label + ": _truth_set(core) == true_rows",
                          logic_table._truth_set(task.core, names)
                          == task.true_rows))
            final_ls = logic_core.leaves(task.final)
            cases.append((
                label + ": final ≡ core, длина %d <= %d"
                % (logic_core.size(task.final), logic_table.FINAL_LIMIT),
                logic_core.counterexample(task.final, task.core) is None
                and logic_core.size(task.final) <= logic_table.FINAL_LIMIT))
            cases.append((label + ": final над теми же переменными",
                          {name for _, name in final_ls} == set(names)
                          and all(kind == "in" for kind, _ in final_ls)))
            cases.append((
                label + ": hist = %d шагов по %d теме(-ам)"
                % (len(task.hist), task.steps),
                len(task.hist) == task.steps
                and all(isinstance(law, str) and law for law, _, _ in task.hist)))
            cases.append((label + ": S из final == S ядра",
                          _mask_set(task) == task.true_rows))
    return cases


# ============================================================ блок 2: оракул
def answer_cases():
    """Оракул на настоящей таблице: ровно одна перестановка, равная ответу."""
    cases = []
    for n in VARS:
        for seed in SEEDS:
            label = "vars=%d seed=%d" % (n, seed)
            task = _try_build(vars=n, seed=seed)
            if task is None:
                cases.append((label + ": задача не построилась", False))
                continue
            found = logic_table._solutions(_truths(task), n, task.table,
                                          task.fragment)
            cases.append((
                label + ": ровно одно решение (%r)" % (task.answer,),
                len(found) == 1))
            cases.append((label + ": решение == answer",
                          found == [tuple(task.answer)]))
            cases.append((label + ": answer -- перестановка %s"
                          % ",".join(task.names),
                          len(task.answer) == n
                          and sorted(task.answer) == sorted(task.names)))
    return cases


# ============================================================ блок 3: условие
def html_cases():
    """Условие: таблица разбирается обратно, формула пересчитывается, verify."""
    cases = []
    for n in VARS:
        names = logic_table.NAMES[n]
        for seed in SEEDS:
            label = "vars=%d seed=%d" % (n, seed)
            task = _try_build(vars=n, seed=seed)
            if task is None:
                cases.append((label + ": задача не построилась", False))
                continue
            cases.append((label + ": _verify_table принимает ответ",
                          logic_table._verify_table(task.condition, task.answer,
                                                    n) is True))
            wrong = ["".join(perm) for perm in permutations(names)
                     if "".join(perm) != task.answer]
            cases.append((
                label + ": _verify_table отвергает %d чужих ответов"
                % len(wrong),
                all(logic_table._verify_table(task.condition, other, n)
                    is False for other in wrong)))
            try:
                parsed = logic_table._parse_table(task.condition, n)
                mode = logic_table._mode_from_condition(task.condition)
                tree = logic_table._Parser(
                    logic_table._formula_line(task.condition)).parse()
                mask = _parsed_truth_set(tree, names)
            except ValueError:
                cases.append((label + ": условие разбирается", False))
                continue
            cases.append((label + ": таблица из HTML == table",
                          parsed == task.table))
            cases.append((label + ": вид фрагмента из текста == %s"
                          % task.fragment, mode == task.fragment))
            cases.append((label + ": формула из условия даёт тот же S",
                          mask == task.true_rows))
            cases.append((label + ": шапка из %d «?» и F" % n,
                          task.condition.count("<th>?</th>") == n
                          and "<th>F</th>" in task.condition))
            block = logic_table._TABLE_RE.search(task.condition).group(0)
            data = logic_table._TR_RE.findall(block)[1:]
            last = "<tr>%s</tr>" % data[-1]
            broken = task.condition.replace(last, last + "\n  " + last, 1)
            cases.append((label + ": verify отвергает повтор строки",
                          logic_table._verify_table(broken, task.answer, n)
                          is False))
    return cases


def _parsed_truth_set(tree, names):
    """S разобранной из условия формулы: перебор всех 2^n наборов имён."""
    truth = set()
    for bits in range(1 << len(names)):
        env = {names[i]: bool(bits >> i & 1) for i in range(len(names))}
        if logic_table._eval_parsed(tree, env):
            truth.add(tuple(1 if env[name] else 0 for name in names))
    return frozenset(truth)


# ============================================================ блок 4: фрагмент
def fragment_cases():
    """Виды фрагмента: число строк, обещанные значения F, различимость строк."""
    cases = []
    for n in VARS:
        total = 1 << n
        for mode in ("all_true", "all_false", "partial"):
            for seed in SEEDS:
                label = "%s vars=%d seed=%d" % (mode, n, seed)
                task = _try_build(vars=n, fragment=mode, seed=seed)
                if task is None:
                    cases.append((label + ": задача не построилась", False))
                    continue
                cells = [row[:n] for row in task.table]
                cases.append((label + ": вид фрагмента -- %s" % task.fragment,
                              task.fragment == mode))
                cases.append((
                    label + ": %d строк, все напечатанные строки разные"
                    % len(cells),
                    len(set(map(tuple, cells))) == len(cells)))
                if mode == "all_true":
                    cases.append((
                        label + ": |S| = %d строк, все F=1"
                        % len(task.true_rows),
                        len(task.table) == len(task.true_rows)
                        and all(row[n] == 1 for row in task.table)))
                elif mode == "all_false":
                    cases.append((
                        label + ": |¬S| = %d строк, все F=0"
                        % (total - len(task.true_rows)),
                        len(task.table) == total - len(task.true_rows)
                        and all(row[n] == 0 for row in task.table)))
                else:
                    values = {row[n] for row in task.table}
                    cases.append((
                        label + ": %d..%d строк (запрошено %d), F бывает 0 и 1"
                        % (logic_table.REDUCE_MIN_ROWS, task.rows, task.rows),
                        logic_table.REDUCE_MIN_ROWS <= len(task.table)
                        <= task.rows and values == {0, 1}))
                cases.append((label + ": verify проходит",
                              logic_table._verify_table(task.condition,
                                                        task.answer, n)))
    # Вся таблица целиком: свёртка не имеет права выбросить строки.
    for n in VARS:
        total = 1 << n
        label = "partial vars=%d rows=%d blank=0" % (n, total)
        task = _try_build(vars=n, fragment="partial", rows=total, blank=0,
                          seed=0)
        if task is None:
            cases.append((label + ": задача не построилась", False))
            continue
        cells = {tuple(row[:n]) for row in task.table}
        cases.append((label + ": все %d строк на месте, ответ однозначен"
                      % total,
                      len(task.table) == total and len(cells) == total
                      and logic_table._verify_table(task.condition,
                                                    task.answer, n)))
        cases.append((label + ": в столбце F ровно %d единиц"
                      % len(task.true_rows),
                      sum(row[n] for row in task.table) == len(task.true_rows)))
    # fragment="auto": вид выбирается из MODES, а не остаётся "auto".
    modes = set()
    for seed in range(6):
        task = _try_build(vars=3, fragment="auto", seed=seed)
        if task is None:
            cases.append(("auto seed=%d: задача не построилась" % seed, False))
            continue
        modes.add(task.fragment)
        cases.append(("auto seed=%d: вид %s из MODES, verify проходит"
                      % (seed, task.fragment),
                      task.fragment in logic_table.MODES
                      and logic_table._verify_table(task.condition,
                                                    task.answer, 3)))
    cases.append(("auto: виды фрагмента из MODES, разных не меньше двух (%s)"
                  % ",".join(sorted(modes)),
                  modes <= set(logic_table.MODES) and len(modes) >= 2))
    return cases


# ============================================================ блок 5: seed
def determinism_cases():
    """Один seed даёт ту же задачу, разные seed -- разные условия."""
    cases = []
    for n in VARS:
        left = _try_build(vars=n, seed=7)
        right = _try_build(vars=n, seed=7)
        if left is None or right is None:
            cases.append(("vars=%d: задача не построилась" % n, False))
            continue
        cases.append((
            "vars=%d: seed=7 повторяется (условие, ответ, таблица)" % n,
            left.condition == right.condition
            and left.answer == right.answer
            and left.table == right.table
            and left.fragment == right.fragment
            and left.schedule == right.schedule))
        conditions = set()
        for seed in range(4):
            task = _try_build(vars=n, fragment="partial", seed=seed)
            conditions.add(None if task is None else task.condition)
        cases.append(("vars=%d: 4 seed -- 4 разных условия" % n,
                      len(conditions) == 4 and None not in conditions))
    return cases


# ============================================================ блок 6: темы
def topic_cases():
    """Пул тем: расписание состоит из них, каждая встречается, законы непустые."""
    cases = []
    pool = logic_table.default_topics()
    cases.append(("default_topics: булевы темы без битовых",
                  set(pool) <= set(logic_table.TOPICS)
                  and not set(pool) & set(logic_table.BIT_ONLY)
                  and len(pool) > 0))
    for seed in SEEDS:
        label = "topics=%s steps=%d seed=%d" % (",".join(TOPICS), STEPS, seed)
        task = _try_build(vars=3, topics=TOPICS, steps=STEPS, seed=seed)
        if task is None:
            cases.append((label + ": задача не построилась", False))
            continue
        cases.append((label + ": расписание из пула, каждая тема встречается",
                      task.topics == TOPICS
                      and len(task.schedule) == STEPS
                      and set(task.schedule) == set(TOPICS)
                      and all(topic in TOPICS for topic in task.schedule)))
        cases.append((label + ": hist = %d непустых законов" % STEPS,
                      len(task.hist) == STEPS
                      and all(law and isinstance(law, str)
                              for law, _, _ in task.hist)))
        cases.append((label + ": verify проходит",
                      logic_table._verify_table(task.condition, task.answer, 3)))
    return cases


# ============================================================ блок 7: свёртка
def _floor(task):
    """До скольких строк свёртка имеет право доходить для этой задачи."""
    total = 1 << task.vars
    if task.fragment == "partial" and task.rows == total:
        return total
    return logic_table.REDUCE_MIN_ROWS


def reduce_cases():
    """Свёртка: ни строку, ни видимую клетку убрать нельзя -- ответ станет иным.

    Проверяется тот же критерий, что у ``_reduce``: одна перестановка, строки
    различимы, а в ``partial`` в столбце F остаются оба значения.
    """
    cases = []
    for n in VARS:
        for mode in ("all_true", "all_false", "partial"):
            label = "%s vars=%d seed=0" % (mode, n)
            task = _try_build(vars=n, fragment=mode, seed=0)
            if task is None:
                cases.append((label + ": задача не построилась", False))
                continue
            truths = _truths(task)
            floor = _floor(task)

            def fits(table):
                """Годится ли таблица по критериям свёртки (можно убирать)."""
                if len(logic_table._solutions(truths, n, table, mode)) != 1:
                    return False
                if not logic_table._rows_distinct(table, n):
                    return False
                return mode != "partial" or len({row[n] for row in table}) > 1

            tried_rows = 0
            rows_ok = True
            if mode == "partial":
                for i in range(len(task.table) - floor):
                    trial = task.table[:i] + task.table[i + 1:]
                    tried_rows += 1
                    if fits(trial):
                        rows_ok = False
            cases.append((label + ": убрать строку нельзя (проверено %d, "
                          "порог %d)" % (tried_rows, floor), rows_ok))

            tried = 0
            cells_ok = True
            for i, row in enumerate(task.table):
                visible = [j for j in range(n) if row[j] is not None]
                if len(visible) <= 1:
                    continue
                for j in visible:
                    trial = [list(other) for other in task.table]
                    trial[i][j] = None
                    tried += 1
                    if fits(trial):
                        cells_ok = False
            cases.append((label + ": скрыть клетку нельзя (проверено %d)" % tried,
                          cells_ok))
    return cases


# ============================================================ блок 8: параметры
def budget_cases():
    """Невыполнимый вызов -- BudgetError с причинами, кривой вход -- ParamError."""
    cases = [
        ("MODES == FRAGMENTS без auto",
         logic_table.MODES == logic_table.FRAGMENTS[1:]
         and "auto" not in logic_table.MODES),
        ("CORE_LIMIT (%d) < FINAL_LIMIT (%d) <= MAX_SIZE (%d)"
         % (logic_table.CORE_LIMIT, logic_table.FINAL_LIMIT,
            logic_core.MAX_SIZE),
         logic_table.CORE_LIMIT < logic_table.FINAL_LIMIT
         <= logic_core.MAX_SIZE),
        ("MIN_STEPS <= MAX_STEPS, MIN_ROWS < MAX_ROWS, MAX_BLANK < 1",
         logic_table.MIN_STEPS <= logic_table.MAX_STEPS
         and logic_table.MIN_ROWS < logic_table.MAX_ROWS
         and 0 < logic_table.MAX_BLANK < 1),
    ]
    original = logic_table._random_core
    logic_table._random_core = lambda rnd, names: None
    try:
        logic_table.build_table_task(vars=3, seed=0, max_attempts=5)
    except BudgetError as exc:
        text = str(exc)
        cases.append(("BudgetError: в тексте есть причины брака",
                      "причины" in text and "ядро" in text))
        cases.append(("BudgetError: в тексте есть параметры вызова",
                      "vars=3" in text and "за 5 попыток" in text))
    except Exception as exc:                       # pylint: disable=broad-except
        cases.append(("BudgetError вместо %s" % type(exc).__name__, False))
    else:
        cases.append(("BudgetError при непостроенном ядре", False))
    finally:
        logic_table._random_core = original

    bad = (
        ("vars=5", {"vars": 5}),
        ("vars=True", {"vars": True}),
        ("fragment='x'", {"fragment": "x"}),
        ("rows=1", {"rows": 1}),
        ("rows=7", {"rows": 7}),
        ("rows=8 при vars=4", {"vars": 4, "rows": 8}),
        ("rows=4.0", {"rows": 4.0}),
        ("blank=-0.1", {"blank": -0.1}),
        ("blank=0.8", {"blank": 0.8}),
        ("blank='0.3'", {"blank": "0.3"}),
        ("steps=0", {"steps": 0}),
        ("steps=9", {"steps": 9}),
        ("max_attempts=0", {"max_attempts": 0}),
        ("topics='morgan'", {"topics": "morgan"}),
        ("topics=()", {"topics": ()}),
        ("topics=('xor',)", {"topics": ("xor",)}),
        ("topics с повтором", {"topics": ("morgan", "morgan")}),
        ("steps < числа тем", {"topics": TOPICS, "steps": 1}),
    )
    for label, kwargs in bad:
        try:
            logic_table.build_table_task(seed=0, **kwargs)
        except ParamError:
            cases.append(("ParamError: " + label, True))
        except Exception as exc:                   # pylint: disable=broad-except
            cases.append(("ParamError: %s, получено %s"
                          % (label, type(exc).__name__), False))
        else:
            cases.append(("ParamError: %s, исключения нет" % label, False))
    return cases


# ============================================================ запуск
def run(cases, title):
    """Печатает таблицу проверок и возвращает число падений."""
    failures = 0
    print("\n=== %s ===" % title)
    for description, passed in cases:
        print("  [%s] %s" % ("ok  " if passed else "FAIL", description))
        if not passed:
            failures += 1
    print("  --- всего: %d, провалено: %d" % (len(cases), failures))
    return failures


def print_sample():
    """Печатает одно условие целиком -- видно, как выглядит задача."""
    task = _try_build(vars=4, fragment="partial", seed=0)
    print("\n=== пример задачи (vars=4, partial, seed=0) ===")
    if task is None:
        print("(не построилась)")
        return
    print(task.condition)
    print(task.solution_text())


def main():
    """Запускает все блоки самопроверки генератора TABLE-1."""
    started = time.time()
    print("logic_table_selfcheck: vars %s, seeds %s, темы %s, steps %d"
          % (",".join(map(str, VARS)), SEEDS, ",".join(TOPICS), STEPS))
    failures = 0
    failures += run(core_cases(), "ядро и запутывание")
    failures += run(answer_cases(), "оракул: ровно одна перестановка")
    failures += run(html_cases(), "условие: разбор, формула и verify")
    failures += run(fragment_cases(), "фрагменты: строки и значения F")
    failures += run(determinism_cases(), "детерминизм по seed")
    failures += run(topic_cases(), "явный пул тем")
    failures += run(reduce_cases(), "свёртка: ничего лишнего")
    failures += run(budget_cases(), "бюджет и границы параметров")
    print_sample()
    print("\nИтого провалов: %d, время: %.3f с"
          % (failures, time.time() - started))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
