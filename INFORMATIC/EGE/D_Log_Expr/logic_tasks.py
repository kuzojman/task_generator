"""Задачи-генераторы: виды KINDS, сборка условия и решения, generate_tasks.

Перенесено из `tests/didactics.py` (строки 764-1098). Поведение сохранено, кроме
одной правки: all_matter вызывается на всех отрезках, напечатанных в условии
(used), а не только на отрезках ядра, -- иначе в условие мог попасть отрезок,
который на ответ не влияет.

Вход: TaskParams. Выход: Task (number, kind, text, answer, solution, steps,
topics, skeleton). Для API берётся Task.text -- без префикса «Задача N.».
"""
import copy
import random
from collections import Counter
from dataclasses import dataclass
from functools import partial
from math import isqrt

try:
    from .logic_core import (
        LINE_NAMES, MASK, MAX_SIZE, NB, INF, Line, all_matter, evaluate, eval_ineq,
        ev, leaves, negate, show, show_tex, size, solve, subterms, verify,
    )
    from .logic_rules import (
        BIT_ONLY, TOPICS, Ctx, bit_leaf, bit_lit, line_lit, obfuscate, rand_h,
    )
except ImportError:  # прямой запуск файлом, без пакетного импорта
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from logic_core import (
        LINE_NAMES, MASK, MAX_SIZE, NB, INF, Line, all_matter, evaluate, eval_ineq,
        ev, leaves, negate, show, show_tex, size, solve, subterms, verify,
    )
    from logic_rules import (
        BIT_ONLY, TOPICS, Ctx, bit_leaf, bit_lit, line_lit, obfuscate, rand_h,
    )

try:
    from task_errors import BudgetError
except ImportError:  # прямой запуск файлом, без пакетного импорта
    import os
    import sys
    sys.path.insert(0, os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..")
    ))
    from task_errors import BudgetError


# ============================================================ параметры и задачи
@dataclass
class TaskParams:
    kinds: tuple = None             # None = все виды из KINDS
    topics: tuple = None            # None = все подходящие теме задачи (см. default_topics)
    steps: object = (2, 4)          # число преобразований: int или (мин, макс)
    n_intervals: int = 3            # 2..4 отрезка для задач на прямой
    each_topic: bool = True         # каждая выбранная тема встретится хотя бы раз
    unique_skeleton: bool = True    # не повторять одинаковую последовательность законов
    tex: bool = False               # condition в LaTeX ($$...$$) вместо Unicode-символов
    exact_intervals: bool = False   # true: в условии ровно n_intervals отрезков
    no_repeat_operands: bool = False  # true: запретить бинарные узлы с равными операндами


@dataclass
class Task:
    number: int
    kind: str
    text: str
    answer: int
    solution: list
    steps: int
    topics: list
    skeleton: tuple

    def statement(self):
        return f"Задача {self.number}. {self.text}"

    def solution_text(self):
        head = (f"Решение задачи {self.number} (преобразований: {self.steps}; "
                f"темы: {', '.join(self.topics) or '—'})")
        return head + "\n" + "\n".join(self.solution) + f"\nОтвет: {self.answer}"


def default_topics(kind):
    ts = list(TOPICS)
    return ts if kind.startswith("bit") else [t for t in ts if t not in BIT_ONLY]


#: Темы, допустимые для задач на числовой прямой (без битовых тем).
LINE_TOPICS = tuple(t for t in TOPICS if t not in BIT_ONLY)


def pick_schedule(rnd, p, kind):
    lo, hi = (p.steps, p.steps) if isinstance(p.steps, int) else p.steps
    steps = rnd.randint(lo, hi)
    topics = list(p.topics or default_topics(kind))
    if p.each_topic:
        sched = (rnd.sample(topics, steps) if steps <= len(topics)
                 else topics + [rnd.choice(topics) for _ in range(steps - len(topics))])
    else:
        sched = [rnd.choice(topics) for _ in range(steps)]
    rnd.shuffle(sched)
    return steps, sched


def chain_lines(final, hist):
    lines = [f"   {show(final)}"]
    for law, before, _ in reversed(hist):
        lines.append(f" ≡ {show(before)}   [{law}]")
    return lines


# ---------------------------------------------------------------- виды 1-3: отрезок A на прямой
def rand_intervals(rnd, names, span=60):
    pts = rnd.sample(range(1, span + 1), 2 * len(names))
    return {n: (min(pts[2 * i], pts[2 * i + 1]), max(pts[2 * i], pts[2 * i + 1]))
            for i, n in enumerate(names)}


REASON = {
    "cover": "2. A ∨ H истинна при любом x, если везде, где H ложно, x ∈ A: "
             "A содержит множество, где H ложно.",
    "avoid": "2. ¬A ∨ H истинна при любом x, если везде, где H ложно, x ∉ A: "
             "A не пересекается с множеством, где H ложно.",
    "both": "2. Формула — конъюнкция двух условий, обе скобки должны быть истинны всегда. "
            "Из (¬A ∨ H1): там, где H1 ложно, x ∉ A. Из (A ∨ H2): там, где H2 ложно, x ∈ A.",
    "differ": "3. Выражения (A ∨ G) и H различны при каждом x. Где H истинно, A ∨ G должно быть ложным: "
              "x ∉ A и G ложно. Где H ложно, A ∨ G должно быть истинным: x ∈ A или G истинно. "
              "Отсюда: A не пересекается с множеством, где H истинно; A содержит множество "
              "«H ложно и G ложно»; G не пересекается с H.",
}

#: Бинарные логические операции logic_core, для которых проверяется повтор операндов.
NO_REPEAT_BINARY = ("and", "or", "imp", "eqv")


def has_repeat_operands(f):
    """True, если в f есть бинарный узел с двумя структурно равными операндами."""
    for _, node in subterms(f):
        if node[0] in NO_REPEAT_BINARY and node[1] == node[2]:
            return True
    return False


def line_task(kind, rnd, p, number, tex=False):
    base = kind.partition("_")[0]
    want = "min" if kind in ("cover", "both_min", "differ_min") else "max"
    names = LINE_NAMES[:p.n_intervals]
    ivs = rand_intervals(rnd, names)
    ctx = Ctx(rnd, lambda: line_lit(rnd, names))
    A = ("in", "A")
    steps, sched = pick_schedule(rnd, p, kind)
    h = lambda: rand_h(ctx.lit, rnd, rnd.choice((1, 2)))
    parts = {}
    if base == "cover":
        parts["H"] = h()
        cores = [("or", A, parts["H"])]
    elif base == "avoid":
        parts["H"] = h()
        cores = [("or", ("not", A), parts["H"])]
    elif base == "both":
        parts["H1"], parts["H2"] = h(), h()
        cores = [("and", ("or", ("not", A), parts["H1"]), ("or", A, parts["H2"]))]
    else:                                                    # differ
        parts["G"] = ctx.lit() if rnd.random() < 0.6 else rand_h(ctx.lit, rnd, 1)
        parts["H"] = h()
        cores = [("or", A, parts["G"]), parts["H"]]
    if len(cores) == 1:
        chains = [sched]
    else:
        k1 = (len(sched) + 1) // 2
        chains = [sched[:k1], sched[k1:]]

    finals, hists = [], []
    for core, ch in zip(cores, chains):
        out, why = obfuscate(core, ch, ctx)
        if out is None:
            return None, why
        finals.append(out[0])
        hists.append(out[1])
    if ("in", "A") not in leaves(finals[0]):
        return None, "A выпало из формулы"
    core_vars = {n for c in cores for _, n in leaves(c) if n != "A"}
    shown = core_vars | {n for f in finals for _, n in leaves(f) if n != "A"}
    used = [n for n in names if n in shown]
    if len(used) < 2 or len(core_vars) < 2:
        return None, "в формуле меньше двух отрезков"
    if p.exact_intervals and len(used) != p.n_intervals:
        return None, "число отрезков в условии не совпало с intervals"
    if p.no_repeat_operands and "idempotency" not in (p.topics or ()):
        if any(has_repeat_operands(f) for f in finals):
            return None, "повтор одинаковых операндов"
    L = Line({n: ivs[n] for n in used})

    def sets(Lx, log=None):
        if base == "cover":
            return evaluate(Lx, negate(parts["H"]), log), frozenset()
        if base == "avoid":
            return frozenset(), evaluate(Lx, negate(parts["H"]), log)
        if base == "both":
            O = evaluate(Lx, negate(parts["H1"]), log)
            I = evaluate(Lx, negate(parts["H2"]), log)
        else:
            SG = evaluate(Lx, parts["G"], log)
            SH = evaluate(Lx, parts["H"], log)
            if SG & SH:
                return None
            O, I = SH, Lx.all - SH - SG
        if not I or not O or I & O:
            return None
        return I, O

    def answer(Lx):
        s = sets(Lx)
        if s is None:
            return None
        r = solve(Lx, s[0], s[1], want)
        return r[0] if r else None

    log = []
    s = sets(L, log)
    if s is None:
        return None, "условия вырождены или противоречат друг другу"
    res = solve(L, s[0], s[1], want)
    if res is None:
        return None, "нет подходящего конечного A"
    ans, fin, lo, hi = res
    if base == "differ":
        cond = lambda env: ev(finals[0], env) != ev(finals[1], env)
    else:
        cond = lambda env: ev(finals[0], env)
    if not verify(L, cond, lo, hi):
        return None, "проверка ответа не прошла"
    if not all_matter(L, used, answer):
        return None, "какой-то отрезок не влияет на ответ"

    sep, pad = SEP[tex]
    word = {2: "два отрезка", 3: "три отрезка", 4: "четыре отрезка"}[len(used)]
    qual = "наименьшую" if want == "min" else "наибольшую"
    intro = (f"На числовой прямой даны {word}: "
             + ", ".join(f"{n} = [{a}; {b}]" for n, (a, b) in L.ivs.items()) + ".")
    if base == "differ":
        text = (f"{intro} Определите {qual} возможную длину отрезка A, при выборе которого выражения{sep}"
                f"{pad}{fmt_formula(finals[0], tex)}{sep}и{sep}{pad}{fmt_formula(finals[1], tex)}{sep}"
                f"принимают различные значения при любых x.")
        lines = ["1. Упрощаем первое выражение:"] + chain_lines(finals[0], hists[0])
        lines.append(f"   Получили: {show(cores[0])}.")
        lines.append("2. Упрощаем второе выражение:" if hists[1] else "2. Второе выражение уже простое:")
        lines += chain_lines(finals[1], hists[1])
        lines.append(f"   Обозначим G = {show(parts['G'])}, H = {show(parts['H'])}.")
    else:
        text = (f"{intro} Укажите {qual} возможную длину такого отрезка A, что формула{sep}"
                f"{pad}{fmt_formula(finals[0], tex)}{sep}"
                f"тождественно истинна, то есть принимает значение 1 при любом значении переменной x.")
        lines = ["1. Упрощаем формулу законами логики:"] + chain_lines(finals[0], hists[0])
        desc = ", ".join(f"{k} = {show(v)}" for k, v in parts.items())
        lines.append(f"   Получили: {show(cores[0])},  где {desc}.")
    lines.append(REASON[base])
    lines.append("Множества на прямой:" if base == "differ" else "3. Множества на прямой:")
    lines += [f"   {n} = {L.fmt(L.atom[n])}" for n in used]
    lines += [f"   {show(f)}:  {L.fmt(r)}   [{how}]" for f, r, how in log]
    if base != "cover" and base != "avoid":
        lines.append(f"   A обязан содержать {L.fmt(s[0])} и не пересекать {L.fmt(s[1])}.")
    lines.append("Выбираем A:")
    lines += ["   " + x for x in fin]
    skeleton = (kind,) + tuple(law for hh in hists for law, _, _ in hh)
    return Task(number, kind, text, ans, lines, steps, list(dict.fromkeys(sched)), skeleton), None


# ---------------------------------------------------------------- задачи из facts
#: Допустимые имена фактов: P..U -- только имена отрезков, без ролей границ A.
FACT_NAMES = ("P", "Q", "R", "S", "T", "U")

#: Ключи фактов-делителей ДЕЛ(x, m): D1..D6 -- те же модули, что a..f.
DIV_FACT_NAMES = ("D1", "D2", "D3", "D4", "D5", "D6", "a", "b", "c", "d", "e", "f")

#: Границы модуля в ДЕЛ(x, m): как MIN_MODULUS/MAX_MODULUS в logic_div.
MIN_FACT_MODULUS, MAX_FACT_MODULUS = 2, 999

#: Сколько делителей допускается в гибридных facts.
MAX_DIV_FACTS = 6

#: Ключи фактов-масок: B1..B6 и синонимы K1..K6 задают одни и те же маски.
BIT_FACT_NAMES = ("B1", "B2", "B3", "B4", "B5", "B6",
                  "K1", "K2", "K3", "K4", "K5", "K6")

#: Сколько битовых масок допускается в facts.
MAX_BIT_FACTS = 6

#: Границы битовой маски: 1..1023 (до десяти бит).
MIN_BIT_MASK, MAX_BIT_MASK = 1, 1023

#: Преамбула условия, если в формуле есть битовые операции.
BIT_PREAMBLE = ("Обозначим через m & n поразрядную конъюнкцию неотрицательных "
                "целых чисел m и n. ")

#: Пояснение остальных битовых операций: узел -> как его читать.
BIT_OPS_NOTE = (
    ("bor", "| — поразрядная дизъюнкция"),
    ("bxor", "^ — поразрядное исключающее ИЛИ"),
    ("bnot", "~ — поразрядное отрицание"),
)

#: Семейства гибридных схем с битовой целью: A -- маска, а не отрезок.
BIT_HYBRID_FAMILIES = (
    ("bit_min", "min_value", "hyb_bit_min"),
    ("bit_max", "max_value", "hyb_bit_max"),
    ("bit_max0", "max0_value", "hyb_bit_max0"),
)

#: Преамбула условия, если в формуле появляется ДЕЛ(n, m).
DIV_PREAMBLE = ("Обозначим через ДЕЛ(n, m) утверждение «натуральное число n "
                "делится без остатка на натуральное число m». ")

#: Вопросы, которые можно задать уже построенному условию.
FACT_QUESTIONS = (
    ("min_length", "min"), ("max_length", "max"),
    ("min_value", "min"), ("max_value", "max"),
)

#: Сколько схем держать активными в раундах запутывания. При 1-2 фактах схем
#: не больше 14, поэтому потолок ни на что не влияет; при 3..6 фактах пул
#: содержит сотни схем, а для выбора по seed достаточно 20 активных.
MAX_ACTIVE_SPECS = 20

# ---------------------------------------------------------------- границы на плоскости
#: Ключи границ на плоскости (x, y): G1..G6.
GRAPH_FACT_NAMES = ("G1", "G2", "G3", "G4", "G5", "G6")

#: Сколько границ на плоскости допускается в facts.
MAX_GRAPH_FACTS = 6

#: Виды левой части неравенства: lin -- cx·x + cy·y, xy -- cx·x·y,
#: quad -- cx·x^2 + cy·y^2, parab -- cy·y - cx·x^2.
GRAPH_KINDS = ("lin", "xy", "quad", "parab")

#: Знаки сравнения в неравенствах на плоскости.
GRAPH_OPS = ("<=", "<", ">=", ">", "==")

#: Словесные синонимы знаков для кортежей: в prototype «=» разделяет ключ и
#: значение, поэтому «<=» там записывают как «le» (или как символ «≤»).
GRAPH_OP_ALIASES = {"le": "<=", "lt": "<", "ge": ">=", "gt": ">", "eq": "==",
                    "≤": "<=", "≥": ">="}

#: Границы коэффициентов и правой части неравенства.
MIN_GRAPH_COEF, MAX_GRAPH_COEF = -50, 50
MAX_GRAPH_RHS = 10000

#: Решётка 1..G по каждой оси: база 80, расширяется до 150 при координатах > 60.
GRAPH_BASE, GRAPH_CAP, GRAPH_SPREAD = 80, 150, 60

#: Сколько схем на плоскости держать активными в раундах запутывания.
MAX_ACTIVE_GRAPH_SPECS = 10

#: Сколько попыток запутывания отводится одной схеме на плоскости.
GRAPH_ATTEMPTS_PER_SPEC = 24

#: Семейства целевых неравенств: (семейство, вопрос, веса).
#: веса -- коэффициенты метрики wx·x + wy·y, None -- уголок min/max(x, y).
GRAPH_FAMILIES = (
    ("line_sum_min", "min_value", (1, 1)),
    ("line_2x_y_min", "min_value", (2, 1)),
    ("line_x_2y_min", "min_value", (1, 2)),
    ("corner_min", "min_value", None),
    ("line_sum_max", "max_value", (1, 1)),
    ("line_2x_y_max", "max_value", (2, 1)),
    ("corner_max", "max_value", None),
)

#: Вопросы, допустимые при границах G1..G6 (длины отрезков теряют смысл).
GRAPH_QUESTIONS = ("min_value", "max_value")

#: Атомы цели Ψ_A до подстановки; пара GAx/GAy -- уголок.
GRAPH_TARGET_ATOMS = ("GA", "GAx", "GAy")


@dataclass
class FactsTask:
    """Условие, построенное по facts; вопросы применяются без пересборки.

    `inner` -- множество, которое A обязан содержать; `outer` -- множество,
    которого A не должен касаться. Конкретная пара inner/outer соответствует
    одному из внутренних правил (I ⊆ A ⊆ U или U ⊆ A), а `answers` считаются
    уже после принятия итоговой формулы.
    """
    intervals: dict
    inner: frozenset
    outer: frozenset
    final: tuple
    core: tuple
    hist: list
    steps: int
    topics: tuple
    schedule: list
    line: Line
    answers: dict
    available: tuple
    selected_question: str
    tex: bool = True
    scheme: str = ""
    divisors: dict = None
    bitmasks: dict = None
    graphs: dict = None

    def answer_for(self, question):
        """Ответ на вопрос по уже построенному условию."""
        if question not in self.answers:
            raise ValueError(
                "question=%s недоступен; доступны: %s"
                % (question, ", ".join(self.available))
            )
        return int(self.answers[question])

    def condition_for(self, question):
        """Текст условия с формулировкой выбранного вопроса."""
        if question not in self.answers:
            raise ValueError(
                "question=%s недоступен; доступны: %s"
                % (question, ", ".join(self.available))
            )
        qual = "наименьшую" if question in ("min_length", "min_value") \
            else "наибольшую"
        sep, pad = SEP[self.tex]
        if self.graphs:
            return self._graph_condition(question, sep, pad)
        if not self.intervals:
            return self._bit_condition(question, sep, pad)
        word = {1: "один отрезок", 2: "два отрезка", 3: "три отрезка",
                4: "четыре отрезка", 5: "пять отрезков",
                6: "шесть отрезков"}.get(len(self.intervals),
                                         "%d отрезков" % len(self.intervals))
        intro = ("На числовой прямой дан %s: " % word
                 if len(self.intervals) == 1 else
                 "На числовой прямой даны %s: " % word)
        intro += (", ".join("%s = [%s; %s]" % (name, lo, hi)
                            for name, (lo, hi) in self.intervals.items())
                  + ".")
        prefix = DIV_PREAMBLE if self.divisors else ""
        prefix += _bit_preface(self.final)
        intro = prefix + intro
        if question in ("min_value", "max_value", "max0_value"):
            qual = ("наименьшего" if question == "min_value"
                    else "наибольшего")
            return (f"{intro} Для какого {qual} натурального числа A формула"
                    f"{sep}{pad}{fmt_formula(self.final, self.tex)}{sep}"
                    "тождественно истинна, то есть принимает значение 1 при "
                    "любом натуральном значении переменной x.")
        what = "такого отрезка A"
        if question == "max_length" and (self.divisors or self.bitmasks):
            what += " с целыми концами"
        tail = ("при любом натуральном значении переменной x."
                if (self.divisors or self.bitmasks)
                else "при любом значении переменной x.")
        return (f"{intro} Укажите {qual} возможную длину {what}, "
                f"что формула{sep}{pad}{fmt_formula(self.final, self.tex)}{sep}"
                f"тождественно истинна, то есть принимает значение 1 {tail}")

    def _bit_condition(self, question, sep, pad):
        """Условие чисто битовой задачи: только маски и число A."""
        qual = ("наименьшего" if question == "min_value"
                else "наибольшего")
        preface = _bit_preface(self.final) or BIT_PREAMBLE
        return (f"{preface}Для какого {qual} натурального числа A формула"
                f"{sep}{pad}{fmt_formula(self.final, self.tex)}{sep}"
                "тождественно истинна, то есть принимает значение 1 при "
                "любом неотрицательном целом значении переменной x?")

    def _graph_condition(self, question, sep, pad):
        """Условие задачи с границами на плоскости (возможно, плюс отрезки)."""
        qual = "наименьшего" if question == "min_value" else "наибольшего"
        head = DIV_PREAMBLE if self.divisors else ""
        head += _bit_preface(self.final)
        intro = ""
        if self.intervals:
            word = {1: "один отрезок", 2: "два отрезка", 3: "три отрезка",
                    4: "четыре отрезка", 5: "пять отрезков",
                    6: "шесть отрезков"}.get(len(self.intervals),
                                             "%d отрезков" % len(self.intervals))
            intro += ("На числовой прямой дан %s: " % word
                      if len(self.intervals) == 1 else
                      "На числовой прямой даны %s: " % word)
            intro += (", ".join("%s = [%s; %s]" % (name, lo, hi)
                                for name, (lo, hi) in self.intervals.items())
                      + ". ")
        word = {1: "одно неравенство", 2: "два неравенства",
                3: "три неравенства", 4: "четыре неравенства",
                5: "пять неравенств", 6: "шесть неравенств"}.get(
                    len(self.graphs), "%d неравенств" % len(self.graphs))
        intro += ("На координатной плоскости дано %s: " % word
                  if len(self.graphs) == 1 else
                  "На координатной плоскости даны %s: " % word)
        intro += (", ".join("%s: %s" % (name, fmt_formula(_graph_bound_node(bound),
                                                          self.tex))
                            for name, bound in self.graphs.items()) + ".")
        return (f"{head}{intro} Для какого {qual} натурального числа A формула"
                f"{sep}{pad}{fmt_formula(self.final, self.tex)}{sep}"
                "тождественно истинна, то есть принимает значение 1 при любых "
                "натуральных значениях переменных x и y?")

    @property
    def condition(self):
        return self.condition_for(self.selected_question)

    @property
    def answer(self):
        return self.answer_for(self.selected_question)


def _facts_formula(names, op):
    """Формула пересечения/объединения всех facts через литералы x ∈ имя."""
    nodes = [("in", name) for name in names]
    if not nodes:
        raise ValueError("facts: нужен хотя бы один отрезок")
    node = nodes[0]
    for other in nodes[1:]:
        node = (op, node, other)
    return node


# ---------------------------------------------------------------- реестр схем
#: Дескриптор множества на прямой: один объект даёт и формулу Φ, и множество
#: точек, поэтому отдельных лямбд «формула»/«множество» нет.
@dataclass(frozen=True)
class _SetExpr:
    """Множество из фактов: дерево inter/union/diff/symdiff/name.

    Элементы `args` -- либо имена фактов (str), либо вложенные `_SetExpr`
    (тогда формулы и множества считаются рекурсивно). Пустой `args` у
    inter/union означает «все факты в порядке order». Для плоских дескрипторов
    (только имена) формулы и множества совпадают с прежними побайтово.
    """

    kind: str                       # inter | union | diff | symdiff | name
    args: tuple = ()                # имена фактов и/или вложенные _SetExpr

    def _items(self, order):
        """Аргументы дескриптора: явные либо все факты в порядке order."""
        return self.args if self.args else tuple(order)

    def formula(self, order):
        """Φ_X: формула из литералов x ∈ имя; вложенные дескрипторы -- рекурсивно.

        inter/union/diff -- левая свёртка по аргументам, symdiff -- свёртка
        ¬(acc ≡ rhs). Исключение: симметрическая разность ровно двух имён
        остаётся прежней формулой (a ∧ ¬b) ∨ (¬a ∧ b), чтобы текст уже
        существующих схем `cover_symdiff` не менялся побайтово.
        """
        items = self._items(order)
        if self.kind == "name":
            return _child_formula(items[0], order)
        if self.kind == "inter":
            node = _child_formula(items[0], order)
            for item in items[1:]:
                node = ("and", node, _child_formula(item, order))
            return node
        if self.kind == "union":
            node = _child_formula(items[0], order)
            for item in items[1:]:
                node = ("or", node, _child_formula(item, order))
            return node
        if self.kind == "diff":
            node = _child_formula(items[0], order)
            for item in items[1:]:
                node = ("and", node, ("not", _child_formula(item, order)))
            return node
        if self.kind == "symdiff":
            if len(items) == 2 and all(isinstance(x, str) for x in items):
                a, b = items
                return ("or", ("and", ("in", a), ("not", ("in", b))),
                        ("and", ("not", ("in", a)), ("in", b)))
            node = _child_formula(items[0], order)
            for item in items[1:]:
                node = ("not", ("eqv", node, _child_formula(item, order)))
            return node
        raise ValueError("неизвестный дескриптор множества: %s" % self.kind)

    def evaluate(self, env, order, all_pts=None):
        """То же множество, но как frozenset элементов Line.

        `all_pts` (контрольные точки прямой) множеству не нужен: оно целиком
        берётся из env; параметр сохранён, чтобы вызовы `_child_eval` были
        однородными для имён и вложенных дескрипторов.
        """
        items = self._items(order)
        if self.kind == "name":
            return frozenset(_child_eval(items[0], env, order, all_pts))
        if self.kind == "inter":
            out = frozenset(_child_eval(items[0], env, order, all_pts))
            for item in items[1:]:
                out = out & _child_eval(item, env, order, all_pts)
            return out
        if self.kind == "union":
            out = frozenset(_child_eval(items[0], env, order, all_pts))
            for item in items[1:]:
                out = out | _child_eval(item, env, order, all_pts)
            return out
        if self.kind == "diff":
            out = frozenset(_child_eval(items[0], env, order, all_pts))
            for item in items[1:]:
                out = out - _child_eval(item, env, order, all_pts)
            return out
        if self.kind == "symdiff":
            out = frozenset(_child_eval(items[0], env, order, all_pts))
            for item in items[1:]:
                out = out ^ _child_eval(item, env, order, all_pts)
            return out
        raise ValueError("неизвестный дескриптор множества: %s" % self.kind)


def _child_formula(item, order):
    """Φ элемента дескриптора: рекурсия в `_SetExpr`, иначе литерал x ∈ имя."""
    if isinstance(item, _SetExpr):
        return item.formula(order)
    return ("in", item)


def _child_eval(item, env, order, all_pts=None):
    """Множество элемента дескриптора: рекурсия в `_SetExpr`, иначе env[имя]."""
    if isinstance(item, _SetExpr):
        return item.evaluate(env, order, all_pts)
    return frozenset(env[item])


@dataclass(frozen=True)
class _Scheme:
    """Схема вывода: форма, Φ_X, Φ_Y и вопросы с конечным ответом.

    form=cover    core=(Φ_X → A),           inner=X, outer=∅
    form=inside   core=(A → Φ_X),           inner=∅, outer=дополнение(X)
    form=between  core=(Φ_X → A)∧(A → Φ_Y), inner=X, outer=дополнение(Y)
    """

    name: str
    form: str                       # cover | inside | between
    x: _SetExpr
    questions: tuple
    y: _SetExpr = None
    legacy: bool = False

    def constraints(self, env, order, universe):
        """(inner, outer) или (None, None), если схема к фактам неприменима."""
        x = self.x.evaluate(env, order)
        if self.form == "inside":
            return frozenset(), frozenset(universe - x)
        if not x:
            return None, None
        if self.form == "cover":
            return x, frozenset()
        y = self.y.evaluate(env, order) if self.y else None
        if y is None or not x <= y:
            return None, None
        return x, frozenset(universe - y)

    def core(self, order):
        """Ядро до запутывания; A -- единственная роль отрезка A."""
        a = ("in", "A")
        phi_x = self.x.formula(order)
        if self.form == "cover":
            return ("imp", phi_x, a)
        if self.form == "inside":
            return ("imp", a, phi_x)
        return ("and", ("imp", phi_x, a), ("imp", a, self.y.formula(order)))


#: Дескрипторы, которые встречаются в нескольких схемах (одни и те же объекты).
_DIFF_PQ = _SetExpr("diff", ("P", "Q"))
_DIFF_QP = _SetExpr("diff", ("Q", "P"))

#: Реестр схем. Порядок фиксирован: первые две -- legacy, они же первые в
#: _facts_rule_specs, поэтому specs[0] остаётся побайтово прежним.
_SCHEMES = (
    _Scheme("i_subset_a_subset_u", "between", _SetExpr("inter"),
            ("min_length", "max_length"), _SetExpr("union"), legacy=True),
    _Scheme("u_subset_a", "cover", _SetExpr("union"), ("min_length",),
            legacy=True),
    _Scheme("cover_inter", "cover", _SetExpr("inter"), ("min_length",)),
    _Scheme("cover_diff_pq", "cover", _DIFF_PQ, ("min_length",)),
    _Scheme("cover_diff_qp", "cover", _DIFF_QP, ("min_length",)),
    _Scheme("cover_symdiff", "cover", _SetExpr("symdiff", ("P", "Q")),
            ("min_length",)),
    _Scheme("inside_union", "inside", _SetExpr("union"), ("max_length",)),
    _Scheme("inside_inter", "inside", _SetExpr("inter"), ("max_length",)),
    _Scheme("inside_diff_pq", "inside", _DIFF_PQ, ("max_length",)),
    _Scheme("inside_diff_qp", "inside", _DIFF_QP, ("max_length",)),
    _Scheme("between_diff_pq_p", "between", _DIFF_PQ,
            ("min_length", "max_length"), _SetExpr("name", ("P",))),
    _Scheme("between_diff_qp_q", "between", _DIFF_QP,
            ("min_length", "max_length"), _SetExpr("name", ("Q",))),
    _Scheme("between_inter_p", "between", _SetExpr("inter"),
            ("min_length", "max_length"), _SetExpr("name", ("P",))),
    _Scheme("between_inter_q", "between", _SetExpr("inter"),
            ("min_length", "max_length"), _SetExpr("name", ("Q",))),
)


#: Базовые n-арные схемы реестра: пустой args у _SetExpr означает «все факты»,
#: поэтому они работают при любом числе фактов и входят в пул для 3..6.
_MULTI_BASE_NAMES = ("i_subset_a_subset_u", "u_subset_a", "cover_inter",
                     "inside_union", "inside_inter")


def _pair_schemes(p, q):
    """Схемы на двух фактах p и q: параметризованный аналог `_SCHEMES`.

    Порядок схем и их имена повторяют реестр: для (p, q) == ("P", "Q") кортеж
    побайтово совпадает с `_SCHEMES` (это проверяет `logic_facts_selfcheck`),
    поэтому specs[0] и specs[1] остаются прежними и для остальных пар.
    """
    lp, lq = p.lower(), q.lower()
    diff_pq = _SetExpr("diff", (p, q))
    diff_qp = _SetExpr("diff", (q, p))
    return (
        _Scheme("i_subset_a_subset_u", "between", _SetExpr("inter"),
                ("min_length", "max_length"), _SetExpr("union"), legacy=True),
        _Scheme("u_subset_a", "cover", _SetExpr("union"), ("min_length",),
                legacy=True),
        _Scheme("cover_inter", "cover", _SetExpr("inter"), ("min_length",)),
        _Scheme("cover_diff_%s%s" % (lp, lq), "cover", diff_pq,
                ("min_length",)),
        _Scheme("cover_diff_%s%s" % (lq, lp), "cover", diff_qp,
                ("min_length",)),
        _Scheme("cover_symdiff", "cover", _SetExpr("symdiff", (p, q)),
                ("min_length",)),
        _Scheme("inside_union", "inside", _SetExpr("union"), ("max_length",)),
        _Scheme("inside_inter", "inside", _SetExpr("inter"), ("max_length",)),
        _Scheme("inside_diff_%s%s" % (lp, lq), "inside", diff_pq,
                ("max_length",)),
        _Scheme("inside_diff_%s%s" % (lq, lp), "inside", diff_qp,
                ("max_length",)),
        _Scheme("between_diff_%s%s_%s" % (lp, lq, lp), "between", diff_pq,
                ("min_length", "max_length"), _SetExpr("name", (p,))),
        _Scheme("between_diff_%s%s_%s" % (lq, lp, lq), "between", diff_qp,
                ("min_length", "max_length"), _SetExpr("name", (q,))),
        _Scheme("between_inter_%s" % lp, "between", _SetExpr("inter"),
                ("min_length", "max_length"), _SetExpr("name", (p,))),
        _Scheme("between_inter_%s" % lq, "between", _SetExpr("inter"),
                ("min_length", "max_length"), _SetExpr("name", (q,))),
    )


def _multi_orderings(order, intervals):
    """Уникальные упорядочения фактов: [(тег, seq)] в порядке появления.

    Теги: "" -- исходный порядок, "_pos" -- по возрастанию левого конца,
    "_len" -- по убыванию длины. Совпавшие кортежи отбрасываются, чтобы не
    дублировать выражения.
    """
    candidates = [
        ("", tuple(order)),
        ("_pos", tuple(sorted(order, key=lambda n: (intervals[n][0],
                                                     intervals[n][1], n)))),
        ("_len", tuple(sorted(order, key=lambda n: (intervals[n][0] - intervals[n][1],
                                                     -intervals[n][0], n)))),
    ]
    seen, uniq = set(), []
    for tag, seq in candidates:
        if seq in seen:
            continue
        seen.add(seq)
        uniq.append((tag, seq))
    return uniq


def _sub_variants(sub):
    """Варианты выражения подкортежа: [(тег, _SetExpr)]; все элементы входят.

    Для 2 фактов пять бинарных форм, для 3 -- шесть компактных форм; длиннее
    трёх не бывает (деление seq пополам при k <= 6).
    """
    sub = tuple(sub)
    if len(sub) == 1:
        return (("id", _SetExpr("name", sub)),)
    if len(sub) == 2:
        a, b = sub
        return (("union", _SetExpr("union", sub)),
                ("inter", _SetExpr("inter", sub)),
                ("diff", _SetExpr("diff", (a, b))),
                ("diff_rev", _SetExpr("diff", (b, a))),
                ("symdiff", _SetExpr("symdiff", (a, b))))
    a, b, c = sub[0], sub[1], sub[2]
    return (("union", _SetExpr("union", sub)),
            ("inter", _SetExpr("inter", sub)),
            ("symdiff", _SetExpr("symdiff", sub)),
            ("diff_ab_c", _SetExpr("diff", (_SetExpr("union", (a, b)), c))),
            ("diff_bc_a", _SetExpr("diff", (_SetExpr("union", (b, c)), a))),
            ("union_ab_bc", _SetExpr("union", (_SetExpr("inter", (a, b)),
                                               _SetExpr("inter", (b, c))))))


def _multi_exprs(seq):
    """Выражения одного порядка фактов: [(тег, expr, upper)].

    upper -- второе множество between-схемы (Φ_Y): обычно объединение всех
    фактов, для разностей чётных/нечётных -- сама часть, для head-выражений --
    первый факт. Все выражения содержат каждый факт seq хотя бы один раз.
    """
    seq = tuple(seq)
    k = len(seq)
    all_u = _SetExpr("union", seq)
    name_head = _SetExpr("name", (seq[0],))
    out = [("all_u", all_u, all_u)]

    chain = tuple(_SetExpr("inter", (seq[i], seq[i + 1]))
                  for i in range(k - 1))
    out.append(("chain_inter", _SetExpr("union", chain), all_u))

    pairs = [(seq[i], seq[i + 1]) for i in range(0, k - 1, 2)]
    if k % 2:
        pairs.append((seq[-2], seq[-1]))        # нечётный хвост -- ещё пара
    out.append(("pair_inter",
                _SetExpr("union", tuple(_SetExpr("inter", pr)
                                        for pr in pairs)), all_u))
    out.append(("pair_diff_lr",
                _SetExpr("union", tuple(_SetExpr("diff", pr)
                                        for pr in pairs)), all_u))
    out.append(("pair_diff_rl",
                _SetExpr("union", tuple(_SetExpr("diff", (pr[1], pr[0]))
                                        for pr in pairs)), all_u))
    out.append(("pair_symdiff",
                _SetExpr("union", tuple(_SetExpr("symdiff", pr)
                                        for pr in pairs)), all_u))

    evens = _SetExpr("union", seq[0::2])
    odds = _SetExpr("union", seq[1::2])
    out.append(("eo_inter", _SetExpr("inter", (evens, odds)), all_u))
    out.append(("eo_diff", _SetExpr("diff", (evens, odds)), evens))
    out.append(("oe_diff", _SetExpr("diff", (odds, evens)), odds))
    out.append(("eo_symdiff", _SetExpr("symdiff", (evens, odds)), all_u))
    out.append(("symdiff_all", _SetExpr("symdiff", seq), all_u))

    out.append(("head_diff_rest",
                _SetExpr("diff", (seq[0], _SetExpr("union", seq[1:]))),
                name_head))
    out.append(("rest_diff_head",
                _SetExpr("diff", (_SetExpr("union", seq[1:]), seq[0])), all_u))
    out.append(("head_inter_rest",
                _SetExpr("inter", (seq[0], _SetExpr("union", seq[1:]))),
                name_head))
    out.append(("init_diff_last",
                _SetExpr("diff", (_SetExpr("union", seq[:-1]), seq[-1])),
                all_u))

    m = k // 2
    left, right = seq[:m], seq[m:]
    for l_tag, l_expr in _sub_variants(left):
        for r_tag, r_expr in _sub_variants(right):
            for top in ("inter", "diff", "symdiff", "union"):
                out.append(("%s_%s_%s" % (l_tag, r_tag, top),
                            _SetExpr(top, (l_expr, r_expr)), all_u))
    return out


def _multi_fact_schemes(order, intervals):
    """Пул схем для 3..6 фактов: базовые n-арные плюс комбинаторные ядра.

    Каждая схема использует все факты order: базовые -- через пустой args
    (_SetExpr по всем фактам), остальные -- через выражения из `_multi_exprs`
    по каждому уникальному упорядочению. Дубликаты по (expr, upper) внутри
    пула отбрасываются; имена схем включают тег упорядочения и тег выражения.
    """
    order = tuple(order)
    if len(order) < 3:
        raise ValueError("_multi_fact_schemes: нужно не меньше трёх фактов")
    schemes = [scheme for scheme in _SCHEMES
               if scheme.name in _MULTI_BASE_NAMES]
    seen = set()
    for order_tag, seq in _multi_orderings(order, intervals):
        for tag, expr, upper in _multi_exprs(seq):
            key = (expr, upper)
            if key in seen:
                continue
            seen.add(key)
            schemes.append(_Scheme("cover%s_%s" % (order_tag, tag), "cover",
                                   expr, ("min_length",)))
            schemes.append(_Scheme("inside%s_%s" % (order_tag, tag), "inside",
                                   expr, ("max_length",)))
            schemes.append(_Scheme("between%s_%s" % (order_tag, tag),
                                   "between", expr,
                                   ("min_length", "max_length"), upper))
    return tuple(schemes)


def _scheme_candidates(order, intervals):
    """Схемы под число фактов: 1 -- только legacy, 2 -- пара p/q, 3+ -- пул."""
    if len(order) == 1:
        return tuple(scheme for scheme in _SCHEMES if scheme.legacy)
    if len(order) == 2:
        return _pair_schemes(order[0], order[1])
    return _multi_fact_schemes(order, intervals)


def _facts_env(intervals):
    """(Line, {имя: множество}, порядок фактов); проверки входа как раньше."""
    names = set(intervals)
    if not names:
        raise ValueError("facts: нужен хотя бы один отрезок")
    unknown = names - set(FACT_NAMES)
    if unknown:
        raise ValueError(
            "facts: допустимы %s, получены: %s"
            % (", ".join(FACT_NAMES), ", ".join(sorted(unknown)))
        )
    order = tuple(intervals)
    line = Line(dict(intervals))
    return line, {name: line.atom[name] for name in order}, order


def _span(S, line):
    """(lo, hi) -- границы выпуклой оболочки S; None для пустого множества."""
    if not S:
        return None
    return line.bounds(min(S))[0], line.bounds(max(S))[1]


def _positive(S, line):
    """True, если у S есть промежуток положительной длины (нужен min_length)."""
    span = _span(S, line)
    if span is None:
        return False
    lo, hi = span
    return lo != -INF and hi != INF and hi - lo > 0


def _positive_run(S, line):
    """True, если у S есть цельный кусок положительной длины (нужен max_length)."""
    return any(_positive(frozenset(run), line) for run in line.runs(S))


def _question_possible(inner, outer, question, line):
    """Может ли вопрос получить конечный ответ при данных inner/outer."""
    if question == "min_length":
        return _positive(inner, line)
    return _positive_run(line.all - outer, line)


def _questions_for(scheme, inner, outer, line):
    """Вопросы схемы, у которых есть конечный ответ (отсев по вопросу).

    Отсев идёт по вопросу, а не по схеме целиком, и по форме схемы:

    * cover: точечное или пустое X -> схемы нет вовсе. Для X из одной точки
      ответ min формально существовал бы (A=[min X; max X] имеет
      положительную длину), но задача вырождена, поэтому схема отбрасывается;
    * inside: если в X нет цельного промежутка положительной длины, схемы нет
      (A обязано лежать в X, а max длины нулевого промежутка не бывает);
    * between, включая legacy i_subset_a_subset_u: точечное X отбрасывает
      только min_length (A=[X; X] имеет нулевую длину), а max_length остаётся,
      если solve даёт конечный ответ.
    """
    keep = []
    for question in scheme.questions:
        if scheme.form == "cover":
            ok = _positive(inner, line)
        elif scheme.form == "inside":
            ok = _positive_run(line.all - outer, line)
        else:
            ok = _question_possible(inner, outer, question, line)
        if ok:
            keep.append(question)
    return tuple(keep)


@dataclass
class _Spec:
    """Применимая схема и её вопросы, у которых есть конечный ответ."""

    scheme: _Scheme
    core: tuple
    inner: frozenset
    outer: frozenset
    questions: tuple

    @property
    def name(self):
        return self.scheme.name

    def constraints(self, env, order, universe):
        return self.scheme.constraints(env, order, universe)


def _scheme_specs(intervals, question=None):
    """Применимые схемы: отсев по вопросу, вырожденности и дубликатам.

    Порядок отсева: (а) вопрос не входит в схему; (б) вырожденность, причём по
    вопросу и по форме (см. `_questions_for`): cover с точечным X и inside без
    промежутка положительной длины исчезают целиком, between с точечным X
    теряет только min_length; (в) дубликаты по (core, inner, outer). Набор
    схем зависит от числа фактов (см. `_scheme_candidates`): 1 -- только
    legacy, 2 -- параметризованная пара p/q (для P и Q это прежние 14 схем),
    3..6 -- пул комбинаторных ядер `_multi_fact_schemes`.
    """
    line, env, order = _facts_env(intervals)
    specs, seen = [], set()
    for scheme in _scheme_candidates(order, intervals):
        if question is not None and question not in scheme.questions:
            continue
        inner, outer = scheme.constraints(env, order, line.all)
        if inner is None:
            continue
        questions = _questions_for(scheme, inner, outer, line)
        if not questions:
            continue
        core = scheme.core(order)
        key = (core, inner, outer)
        if key in seen:
            continue
        seen.add(key)
        specs.append(_Spec(scheme, core, inner, outer, questions))
    return line, specs


def _facts_rule_specs(intervals):
    """Legacy-схемы как раньше: (Line, [(core, что A содержит, чего нельзя)]).

    Возвращаются только две прежние схемы и без отсева вырожденности:
    ровно [I ⊆ A ⊆ U, U ⊆ A] при непустом пересечении и [U ⊆ A] иначе.
    """
    line, env, order = _facts_env(intervals)
    specs = []
    for scheme in _SCHEMES:
        if not scheme.legacy:
            continue
        inner, outer = scheme.constraints(env, order, line.all)
        if inner is None:
            continue
        specs.append((scheme.core(order), inner, outer))
    return line, specs


def facts_constraints(intervals):
    """Совместимый доступ к первому правилу: (Line, что A содержит, чего нельзя)."""
    line, specs = _facts_rule_specs(intervals)
    _, inner, outer = specs[0]
    return line, inner, outer


def facts_core(intervals):
    """Совместимый доступ к ядру первого правила до преобразований."""
    _, specs = _facts_rule_specs(intervals)
    return specs[0][0]


def pick_facts_schedule(rnd, steps, topics):
    """Ровно steps тем, причём каждая заказанная тема встречается хотя бы раз."""
    topics = list(topics)
    if not topics:
        raise ValueError("topics: нужна хотя бы одна тема")
    if steps < len(topics):
        raise ValueError(
            "steps=%d меньше числа явно заданных тем (%d)"
            % (steps, len(topics))
        )
    sched = topics + [rnd.choice(topics) for _ in range(steps - len(topics))]
    rnd.shuffle(sched)
    return sched


def _matters(line, env, order, spec, question, answer):
    """Влияет ли каждый факт на ответ именно на этот вопрос.

    Семантика та же, что у all_matter: факт по очереди заменяется на ∅ и на
    всю прямую, inner/outer пересчитываются из дескриптора схемы (Line
    копируется, меняется только atom), ответ сравнивается с базовым; None
    считается изменением. Как и all_matter, это эвристика: «не влияет»
    доказывается, а «влияет» -- нет, потому что проверены только две крайние
    замены, а не все промежуточные множества.
    """
    want = dict(FACT_QUESTIONS)[question]
    for name in order:
        same = 0
        for repl in (frozenset(), line.all):
            line2 = copy.copy(line)
            line2.atom = dict(line.atom)
            line2.atom[name] = repl
            inner, outer = spec.constraints(line2.atom, order, line2.all)
            if inner is None:
                continue
            res = solve(line2, inner, outer, want)
            if (res[0] if res else None) == answer:
                same += 1
        if same == 2:
            return False
    return True


@dataclass
class _State:
    """Состояние одной живой схемы в раундах генерации."""

    spec: _Spec
    rnd: object
    ctx: object
    questions: tuple
    base: dict
    task: object = None
    why: str = ""
    tries: int = 0                  # безуспешных попыток запутывания


def _build_facts_candidate(spec, rnd, ctx, line, intervals, topics, steps,
                           questions, base, tex):
    """Одна попытка схемы: расписание, запутывание, проверка ответа."""
    names = tuple(intervals)
    sched = pick_facts_schedule(rnd, steps, topics)
    out, why = obfuscate(spec.core, sched, ctx)
    if out is None:
        return None, why
    final, hist = out
    if len(hist) != steps:
        return None, "получилось не ровно steps преобразований"
    used = leaves(final)
    if ("in", "A") not in used:
        return None, "A выпало из формулы"
    if any(("in", name) not in used for name in names):
        return None, "какой-то отрезок выпал из формулы"
    available, answers = [], {}
    for question, _ in FACT_QUESTIONS:
        if question not in questions:
            continue
        ans, _, lo, hi = base[question]
        if not verify(line, lambda env: ev(final, env), lo, hi):
            continue
        available.append(question)
        answers[question] = int(ans)
    if not available:
        return None, "у условия нет конечного вопроса"
    return FactsTask(
        intervals=dict(intervals), inner=spec.inner, outer=spec.outer,
        final=final, core=spec.core, hist=hist, steps=steps,
        topics=tuple(topics), schedule=sched, line=line, answers=answers,
        available=tuple(available), selected_question=available[0], tex=tex,
        scheme=spec.name,
    ), None


def _build_facts_candidates(intervals, topics, steps, seed, tex=True,
                            max_attempts=2000, question=None):
    """Раунды по живым схемам в порядке реестра при общем бюджете попыток.

    Одна попытка на схему за раунд; схема выбывает после первого успеха,
    неуспех одной схемы вызов не валит -- причина попадает в отчёт. Фильтр
    влияния факта на вопрос применяется здесь, на уровне кандидата и вопроса,
    и может только сократить список вопросов схемы. У каждой схемы свой
    random.Random(seed), созданный один раз на вызов.

    Активных схем не больше `MAX_ACTIVE_SPECS`: при 3..6 фактах реестр даёт
    сотни схем, и перебирать их все после первых двадцати прошедших solve и
    `_matters` незачем. Если хотя бы одна схема уже построила задачу, схема,
    сделавшая `fair_share` безуспешных попыток, выбывает -- иначе одна
    несовместимая с темой схема сожгла бы остаток бюджета. Пока ни одна задача
    не построена, бюджет расходуется как раньше, вплоть до max_attempts.
    """
    line, specs = _scheme_specs(intervals, question)
    topics = tuple(topics)
    order = tuple(intervals)
    env = {name: line.atom[name] for name in order}
    states, reasons = [], []
    for spec in specs:
        if len(states) >= MAX_ACTIVE_SPECS:
            break
        base, questions = {}, []
        for q, want in FACT_QUESTIONS:
            if q not in spec.questions:
                continue
            res = solve(line, spec.inner, spec.outer, want)
            if res is None:
                continue
            if not _matters(line, env, order, spec, q, res[0]):
                continue
            base[q] = res
            questions.append(q)
        if not questions:
            reasons.append("%s: факты не влияют на вопрос" % spec.name)
            continue
        rnd = random.Random(seed)
        ctx = Ctx(rnd, lambda rnd=rnd: line_lit(rnd, order))
        states.append(_State(spec, rnd, ctx, tuple(questions), base))

    attempts = 0
    total = len(states)
    fair_share = (max(10, (max_attempts + total - 1) // total)
                  if total else 0)
    while attempts < max_attempts:
        built = any(st.task is not None for st in states)
        alive = [st for st in states
                 if st.task is None and not (built and st.tries >= fair_share)]
        if not alive:
            break
        for st in alive:
            if attempts >= max_attempts:
                break
            attempts += 1
            st.tries += 1
            task, why = _build_facts_candidate(
                st.spec, st.rnd, st.ctx, line, intervals, topics, steps,
                st.questions, st.base, tex,
            )
            if task is None:
                st.why = why
            else:
                st.task = task
    candidates = [st.task for st in states if st.task is not None]
    reasons.extend("%s: %s" % (st.spec.name, st.why or "бюджет исчерпан")
                   for st in states if st.task is None)
    return candidates, reasons

# ---------------------------------------------------------------- гибриды: отрезки + ДЕЛ
#: Порог активных гибридных схем в раундах запутывания (как MAX_ACTIVE_SPECS).
MAX_ACTIVE_HYBRID_SPECS = 20


def _split_facts(facts):
    """facts -> (intervals, divisors, bitmasks, graphs).

    Отрезки -- ключи P..U, делители -- целые из MIN_FACT_MODULUS..MAX_FACT_MODULUS
    под ключом a..f или D1..D6, битовые маски -- целые из MIN_BIT_MASK..MAX_BIT_MASK
    под ключом B1..B6 или K1..K6, границы на плоскости -- записи вида
    ``"2x + 3y <= 36"`` (или кортеж ``(kind, cx, cy, op, C)``) под ключом G1..G6.
    Делители и маски допустимы только вместе хотя бы с одним отрезком или хотя бы
    одной границей; при наличии делителей или масок границы отрезков натуральны,
    модули и маски не повторяются, границы G1..G6 не повторяются.
    """
    intervals, divisors, bitmasks, graphs = {}, {}, {}, {}
    for name, value in facts.items():
        if name in FACT_NAMES:
            try:
                pair = tuple(value)
            except TypeError:
                pair = ()
            if len(pair) != 2 or any(isinstance(v, bool) or not isinstance(v, int)
                                     for v in pair):
                raise ValueError(
                    "facts.%s: ожидается [левая; правая], получено %r"
                    % (name, value)
                )
            lo, hi = pair
            if lo >= hi:
                raise ValueError(
                    "facts.%s: левая граница должна быть меньше правой" % name
                )
            intervals[name] = (lo, hi)
            continue
        if name in DIV_FACT_NAMES:
            modulus = value
            if isinstance(modulus, bool) or not isinstance(modulus, int):
                raise ValueError(
                    "facts.%s: ожидается целое число-делитель, получено %r"
                    % (name, value)
                )
            if not MIN_FACT_MODULUS <= modulus <= MAX_FACT_MODULUS:
                raise ValueError(
                    "facts.%s: делитель должен быть от %d до %d, получено %d"
                    % (name, MIN_FACT_MODULUS, MAX_FACT_MODULUS, modulus)
                )
            divisors[name] = modulus
            continue
        if name in BIT_FACT_NAMES:
            mask = value
            if isinstance(mask, bool) or not isinstance(mask, int):
                raise ValueError(
                    "facts.%s: ожидается целое число-маска, получено %r"
                    % (name, value)
                )
            if not MIN_BIT_MASK <= mask <= MAX_BIT_MASK:
                raise ValueError(
                    "facts.%s: маска должна быть от %d до %d, получено %d"
                    % (name, MIN_BIT_MASK, MAX_BIT_MASK, mask)
                )
            bitmasks[name] = mask
            continue
        if name in GRAPH_FACT_NAMES:
            graphs[name] = parse_graph_bound(name, value)
            continue
        raise ValueError(
            "facts: допустимы %s, делители %s, маски %s и границы %s; "
            "неизвестны: %s"
            % (", ".join(FACT_NAMES), ", ".join(DIV_FACT_NAMES),
               ", ".join(BIT_FACT_NAMES), ", ".join(GRAPH_FACT_NAMES), name)
        )
    if divisors:
        if not intervals and not graphs:
            raise ValueError(
                "facts: нужен хотя бы один отрезок P..U или граница G1..G6"
            )
        if len(divisors) > MAX_DIV_FACTS:
            raise ValueError(
                "facts: делителей не больше %d, получено %d"
                % (MAX_DIV_FACTS, len(divisors))
            )
        moduli = list(divisors.values())
        if len(set(moduli)) != len(moduli):
            raise ValueError(
                "facts: делители не должны повторяться, получено %s"
                % ", ".join(str(m) for m in moduli)
            )
    if bitmasks:
        if len(bitmasks) > MAX_BIT_FACTS:
            raise ValueError(
                "facts: масок не больше %d, получено %d"
                % (MAX_BIT_FACTS, len(bitmasks))
            )
        masks = list(bitmasks.values())
        if len(set(masks)) != len(masks):
            raise ValueError(
                "facts: маски не должны повторяться, получено %s"
                % ", ".join(str(m) for m in masks)
            )
    if graphs:
        if len(graphs) > MAX_GRAPH_FACTS:
            raise ValueError(
                "facts: границ G1..G6 не больше %d, получено %d"
                % (MAX_GRAPH_FACTS, len(graphs))
            )
        bounds = list(graphs.values())
        if len(set(bounds)) != len(bounds):
            raise ValueError(
                "facts: границы G1..G6 не должны повторяться, получено %s"
                % ", ".join(str(b) for b in bounds)
            )
    if divisors or bitmasks:
        for name, (lo, _hi) in intervals.items():
            if lo < 1:
                raise ValueError(
                    "facts.%s: при наличии делителей или масок левая граница "
                    "должна быть не меньше 1" % name
                )
    return intervals, divisors, bitmasks, graphs


# ---------------------------------------------------------------- битовые маски
def _bit_nz(mask):
    """Атом «в числе x есть бит маски mask»: (x & mask) ≠ 0."""
    return ("nz", ("band", ("var", "x"), ("c", mask)))


def _bit_z(mask):
    """Атом «биты маски mask не задеты»: (x & mask) = 0."""
    return ("not", _bit_nz(mask))


def _bit_mask_atom(mask):
    """Атом маски до подстановки: ("in", "B<маска>")."""
    return ("in", "B%d" % mask)


def _bit_atomize(phi):
    """Настоящие битовые атомы -> ("in", "B<маска>") для булева конвейера."""
    if phi[0] == "nz" and len(phi) == 2 and phi[1][0] == "band":
        left, right = phi[1][1], phi[1][2]
        if left[0] == "c" and right == ("var", "x"):
            left, right = right, left
        if left == ("var", "x") and right[0] == "c":
            return _bit_mask_atom(right[1])
    if phi[0] in ("var", "c", "tf"):
        return phi
    return (phi[0],) + tuple(_bit_atomize(child) for child in phi[1:])


def _bit_atomized(phi):
    """Атомизированная формула или None, если остались не-атомные битовые узлы."""
    core_phi = _bit_atomize(phi)
    for _path, node in subterms(core_phi):
        if node[0] in ("nz", "band", "bor", "bxor", "bnot"):
            return None
    return core_phi


def _bit_group(masks, kind):
    """Свёртка группы масок: all_z -- все Z, all_nz -- все NZ, any_nz -- хоть один."""
    nz = [_bit_nz(mask) for mask in masks]
    if kind == "all_nz":
        return _fold("and", nz)
    if kind == "any_nz":
        return _fold("or", nz)
    return _fold("and", [("not", atom) for atom in nz])


def _bit_expr_pool(masks):
    """Пул Φ_bit по 1..6 маскам: в каждом выражении участвуют все маски."""
    masks = tuple(masks)
    k = len(masks)
    if k == 1:
        mask = masks[0]
        low = mask & -mask
        high = mask ^ low
        pool = [("nz_0", _bit_nz(mask)), ("z_0", _bit_z(mask))]
        if high:
            split = ("bor", ("band", ("var", "x"), ("c", low)),
                     ("band", ("var", "x"), ("c", high)))
            pool.append(("bor_split", ("nz", split)))
            pool.append(("bor_split_z", ("not", ("nz", split))))
        return pool
    nz = [_bit_nz(mask) for mask in masks]
    z = [("not", atom) for atom in nz]
    if k == 2:
        pool = [
            ("both_z", ("and", z[0], z[1])),
            ("both_nz", ("and", nz[0], nz[1])),
            ("or_nz", ("or", nz[0], nz[1])),
            ("z1_nz2", ("and", z[0], nz[1])),
            ("z2_nz1", ("and", z[1], nz[0])),
            ("xor_nz", ("not", ("eqv", nz[0], nz[1]))),
        ]
    else:
        pool = [
            ("all_z", _fold("and", z)),
            ("all_nz", _fold("and", nz)),
            ("any_nz", _fold("or", nz)),
            ("chain_nz", _fold("or", [("and", nz[i], nz[i + 1])
                                       for i in range(k - 1)])),
            ("chain_z_nz", _fold("or", [("and", z[i], nz[i + 1])
                                        for i in range(k - 1)])),
            ("eo_z_nz", ("and", _fold("or", z[0::2]), _fold("or", nz[1::2]))),
            ("head_z_rest_nz", ("and", z[0], _fold("or", nz[1:]))),
            ("last_nz_rest_z", ("and", _fold("and", z[:-1]), nz[-1])),
        ]
        left, right = masks[:k // 2], masks[k // 2:]
        for kind in ("all_z", "all_nz", "any_nz"):
            pool.append(("split_and_" + kind,
                         ("and", _bit_group(left, kind),
                          _bit_group(right, kind))))
            pool.append(("split_or_" + kind,
                         ("or", _bit_group(left, kind),
                          _bit_group(right, kind))))
    seen, unique = set(), []
    for tag, node in pool:
        if node in seen:
            continue
        seen.add(node)
        unique.append((tag, node))
    return unique


def _bit_domain(masks):
    """(nb, dom_mask): разрядность домена x и маска домена."""
    nb = max([NB] + [mask.bit_length() for mask in masks])
    return nb, (1 << nb) - 1


def _bit_points(phi, dom_mask):
    """S -- точки x из 0..dom_mask, где Φ_bit(x) = 1."""
    return frozenset(x for x in range(dom_mask + 1) if ev(phi, {"x": x}))


def _bit_answer(points, question, dom_mask):
    """Ответ A по множеству S на домене 0..dom_mask; None -- ответа нет."""
    if question == "min_value":
        if not points or 0 in points:
            return None
        valid = [a for a in range(1, dom_mask + 1)
                 if all(x & a for x in points)]
        return min(valid) if valid else None
    forbidden = 0
    if question == "max_value":
        for x in range(dom_mask + 1):
            if x not in points:
                forbidden |= x
    else:
        for x in points:
            forbidden |= x
    answer = dom_mask & ~forbidden
    return answer if 1 <= answer < dom_mask else None


def _bit_plan(phi, question, dom_mask):
    """(ответ, S) по Φ_bit и вопросу."""
    points = _bit_points(phi, dom_mask)
    return _bit_answer(points, question, dom_mask), points


def _bit_band_const(node):
    """Константа в (x & C) или (C & x); None, если узел не такого вида."""
    if node[0] != "band":
        return None
    left, right = node[1], node[2]
    if left[0] == "c" and right == ("var", "x"):
        return left[1]
    if right[0] == "c" and left == ("var", "x"):
        return right[1]
    return None


def _bit_exact_atom(phi, mask):
    """Есть ли в phi точный атом (x & mask ≠ 0)."""
    if phi[0] == "nz" and len(phi) == 2 and _bit_band_const(phi[1]) == mask:
        return True
    if phi[0] in ("var", "c", "tf", "in"):
        return False
    return any(_bit_exact_atom(child, mask) for child in phi[1:])


def _bit_mentions(node, mask):
    """Есть ли в поддереве атом (x & C), где C пересекает mask."""
    const = _bit_band_const(node)
    if const is not None:
        return bool(const & mask)
    if node[0] in ("var", "c", "tf", "in"):
        return False
    return any(_bit_mentions(child, mask) for child in node[1:])


def _bit_substitute_mask(phi, mask, value, fuzzy=False):
    """Замена атома (x & mask ≠ 0) на константу value (значимость маски).

    fuzzy=True (маска записана разложением на куски) заменяет любой атом
    nz(...), внутри которого есть (x & C) с C, пересекающим mask.
    """
    if phi[0] == "nz" and len(phi) == 2:
        const = _bit_band_const(phi[1])
        if const == mask or (fuzzy and _bit_mentions(phi[1], mask)):
            return ("tf", value)
    if phi[0] in ("var", "c", "tf", "in"):
        return phi
    return (phi[0],) + tuple(
        _bit_substitute_mask(child, mask, value, fuzzy)
        for child in phi[1:]
    )


def _bit_matters(phi, masks, question, dom_mask):
    """Значимость каждой маски: меняет ли она S и численный ответ."""
    answer, points = _bit_plan(phi, question, dom_mask)
    if answer is None:
        return False, "нет конечного ответа"
    for mask in masks:
        fuzzy = not _bit_exact_atom(phi, mask)
        s_changed = a_changed = False
        for value in (False, True):
            got, pts = _bit_plan(
                _bit_substitute_mask(phi, mask, value, fuzzy),
                question, dom_mask,
            )
            s_changed = s_changed or pts != points
            a_changed = a_changed or got != answer
        if not (s_changed and a_changed):
            return False, "маска %d не влияет на ответ" % mask
    return True, ""


def _bit_preface(final):
    """Преамбула про битовые операции, встречающиеся в формуле ('' -- нет)."""
    opers = {node[0] for _path, node in subterms(final)}
    if not opers & {"band", "bor", "bxor", "bnot"}:
        return ""
    text = BIT_PREAMBLE
    extra = [note for op, note in BIT_OPS_NOTE if op in opers]
    if extra:
        text += "Также " + ", ".join(extra) + ". "
    return text


def _bit_core(phi, question):
    """Ядро чисто битовой задачи; цель -- ("in", "BA") до подстановки.

    min_value: Φ_bit → (x & A ≠ 0); max_value: (x & A ≠ 0) → Φ_bit;
    max0_value: Φ_bit → (x & A = 0).
    """
    target = ("in", "BA")
    if question == "min_value":
        return ("imp", phi, target)
    if question == "max_value":
        return ("imp", target, phi)
    return ("imp", phi, ("not", target))


def _verify_pure_bit(final, question, answer, dom_mask):
    """Независимая проверка ответа перебором x = 0..dom_mask."""
    xs = range(dom_mask + 1)

    def works(a):
        return all(ev(final, {"x": x, "A": a}) for x in xs)

    if not works(answer):
        return False
    if question == "min_value":
        return not any(works(a) for a in range(1, answer))
    return not any(works(a) for a in range(answer + 1, dom_mask + 1))


def _bit_mask_in(final, mask):
    """Покрыты ли все биты маски mask константами, которые есть в формуле."""
    covered = 0
    for _path, node in subterms(final):
        if node[0] == "c":
            covered |= node[1] & mask
        elif node[0] == "band":
            const = _bit_band_const(node)
            if const is not None:
                covered |= const & mask
    return covered == mask


@dataclass
class _BitSpec:
    """Применимая чисто битовая схема с готовым ответом."""

    phi: tuple
    question: str
    answer: int
    tag: str


def _pure_bit_specs(bitmasks, topics, question=None):
    """Применимые Φ_bit: есть конечный ответ и каждая маска значима."""
    masks = tuple(bitmasks.values())
    dom_mask = _bit_domain(masks)[1]
    atoms = not any(topic in BIT_ONLY for topic in topics)
    questions = (("min_value", "max_value", "max0_value")
                 if question is None else (question,))
    specs, reasons = [], []
    for tag, phi in _bit_expr_pool(masks):
        for q in questions:
            answer, _points = _bit_plan(phi, q, dom_mask)
            if answer is None:
                reasons.append("%s/%s: нет конечного ответа" % (tag, q))
                continue
            ok, why = _bit_matters(phi, masks, q, dom_mask)
            if not ok:
                reasons.append("%s/%s: %s" % (tag, q, why))
                continue
            if atoms:
                core_phi = _bit_atomized(phi)
                if core_phi is None:
                    reasons.append(
                        "%s/%s: маска записана не атомом, булев конвейер не годится"
                        % (tag, q)
                    )
                    continue
            else:
                core_phi = phi
                if size(_bit_core(phi, q)) + 6 > MAX_SIZE:
                    reasons.append(
                        "%s/%s: настоящее битовое ядро не влезает в MAX_SIZE=%d"
                        % (tag, q, MAX_SIZE)
                    )
                    continue
            specs.append(_BitSpec(core_phi, q, answer, "%s_%s" % (tag, q)))
    return specs, reasons


@dataclass
class _BitState:
    """Состояние одной живой битовой схемы в раундах запутывания."""

    spec: _BitSpec
    rnd: object
    ctx: object
    dom_mask: int
    atoms: bool
    task: object = None
    why: str = ""
    tries: int = 0


def _bit_lit_masks(rnd, masks):
    """Случайный битовый литерал только по заданным маскам."""
    atom = _bit_nz(rnd.choice(masks))
    return atom if rnd.random() < 0.5 else ("not", atom)


def _build_pure_bit_candidate(state, masks, bitmasks, topics, steps, tex):
    """Одна попытка: запутать ядро и проверить итоговую формулу и ответ."""
    spec = state.spec
    schedule = pick_facts_schedule(state.rnd, steps, topics)
    core = _bit_core(spec.phi, spec.question)
    out, why = obfuscate(core, schedule, state.ctx)
    if out is None:
        return None, why
    final, hist = out
    if len(hist) != steps:
        return None, "получилось не ровно steps преобразований"
    used = leaves(final)
    if state.atoms:
        lost = [mask for mask in masks
                if ("in", "B%d" % mask) not in used]
    else:
        lost = [mask for mask in masks if not _bit_mask_in(final, mask)]
    if lost:
        return None, ("из формулы выпала маска %s"
                      % ", ".join(str(mask) for mask in lost))
    if ("in", "BA") not in used:
        return None, "из формулы выпала цель (x & A ≠ 0)"
    ast = _hybrid_substitute(final, (), masks)
    if not _verify_pure_bit(ast, spec.question, spec.answer, state.dom_mask):
        return None, ("итоговая формула не подтвердила ответ %d"
                      % spec.answer)
    answers = {spec.question: spec.answer}
    return FactsTask(
        intervals={}, inner=frozenset(), outer=frozenset(),
        final=ast, core=core, hist=list(hist), steps=steps,
        topics=tuple(topics), schedule=schedule, line=None, answers=answers,
        available=(spec.question,), selected_question=spec.question, tex=tex,
        scheme=spec.tag, bitmasks=dict(bitmasks),
    ), None


def _build_pure_bit_facts_task(bitmasks, topics, steps, seed, question=None,
                               tex=True, max_attempts=2000):
    """Чисто битовая задача от 1..6 пользовательских масок."""
    masks = tuple(bitmasks.values())
    if not masks:
        raise ValueError("facts: нужна хотя бы одна битовая маска B1..B6/K1..K6")
    if len(masks) > MAX_BIT_FACTS:
        raise ValueError(
            "facts: масок не больше %d, получено %d"
            % (MAX_BIT_FACTS, len(masks))
        )
    topics = tuple(topics)
    if not topics:
        raise ValueError("topics: нужна хотя бы одна тема")
    if steps < len(topics):
        raise ValueError(
            "steps=%d меньше числа явно заданных тем (%d)"
            % (steps, len(topics))
        )
    nb, dom_mask = _bit_domain(masks)
    bit_topics = [topic for topic in topics if topic in BIT_ONLY]
    if bit_topics and dom_mask != MASK:
        raise ValueError(
            "topics: битовые темы %s допустимы только для масок не больше %d "
            "(домен %d бит), получено %d бит"
            % (", ".join(bit_topics), MASK, dom_mask, nb)
        )
    specs, reasons = _pure_bit_specs(bitmasks, topics, question)
    names = tuple("B%d" % mask for mask in masks)
    states = []
    for spec in specs:
        if len(states) >= MAX_ACTIVE_SPECS:
            break
        rnd = random.Random(seed)
        if bit_topics:
            ctx = Ctx(rnd,
                      lambda rnd=rnd, masks=masks: _bit_lit_masks(rnd, masks),
                      lambda rnd=rnd: bit_leaf(rnd))
        else:
            ctx = Ctx(rnd,
                      lambda rnd=rnd, names=names: line_lit(rnd,
                                                            names + ("BA",)))
        states.append(_BitState(spec, rnd, ctx, dom_mask, not bit_topics))
    attempts, total = 0, len(states)
    fair_share = (max(10, (max_attempts + total - 1) // total)
                  if total else 0)
    while attempts < max_attempts:
        built = any(st.task is not None for st in states)
        alive = [st for st in states
                 if st.task is None and not (built and st.tries >= fair_share)]
        if not alive:
            break
        for st in alive:
            if attempts >= max_attempts:
                break
            attempts += 1
            st.tries += 1
            task, why = _build_pure_bit_candidate(
                st, masks, bitmasks, topics, steps, tex
            )
            if task is None:
                st.why = why
            else:
                st.task = task
    candidates = [st.task for st in states if st.task is not None]
    reasons.extend("%s: %s" % (st.spec.tag, st.why or "бюджет исчерпан")
                   for st in states if st.task is None)
    if not candidates:
        raise BudgetError(
            "не удалось построить битовое условие за %d попыток: facts=%s, "
            "topics=%s, steps=%s, seed=%r; причины по схемам: %s"
            % (max_attempts, dict(bitmasks), tuple(topics), steps, seed,
               "; ".join(reasons) if reasons else "нет применимых схем")
        )
    if question is not None:
        suitable = [task for task in candidates if question in task.answers]
        if not suitable:
            raise ValueError(
                "question=%s недоступен; доступны: %s"
                % (question, ", ".join(candidates[0].available))
            )
        chosen = random.Random(seed).choice(suitable)
        chosen.selected_question = question
        return chosen
    chosen = random.Random(seed).choice(candidates)
    chosen.selected_question = chosen.available[0]
    return chosen


@dataclass(frozen=True)
class _HybridScheme:
    """Схема гибридной задачи: Φ_iv по отрезкам, Φ_div по атомам ДЕЛ и вопрос.

    family=cover    core = (Φ_iv ∧ Φ_div) → (x ∈ A)       -- min_length
    family=avoid    core = (x ∈ A) → (Φ_iv ∧ ¬Φ_div)      -- max_length
    family=div_max  core = (Φ_iv ∧ Φ_div) → ДЕЛ(x, A)     -- max_value
    family=div_min  core = ДЕЛ(x, A) → (¬Φ_iv ∨ Φ_div)    -- min_value
    family=bit_min  core = (Φ_iv ∧ Φ_bit) → (x & A ≠ 0)   -- min_value
    family=bit_max  core = (x & A ≠ 0) → (Φ_iv ∧ Φ_bit)   -- max_value
    family=bit_max0 core = (Φ_iv ∧ Φ_bit) → (x & A = 0)   -- max0_value

    Атомы до подстановки: ``("in", "D<модуль>")``, ``("in", "DA")`` для ДЕЛ и
    ``("in", "B<маска>")``, ``("in", "BA")`` для битовых масок.
    """

    name: str
    family: str
    x: object
    div: tuple
    question: str

    def core(self, order):
        """Ядро до запутывания; order -- порядок отрезков в facts."""
        phi = self.x.formula(order)
        if self.family == "cover":
            return ("imp", ("and", phi, self.div), ("in", "A"))
        if self.family == "avoid":
            return ("imp", ("in", "A"), ("and", phi, ("not", self.div)))
        if self.family == "div_max":
            return ("imp", ("and", phi, self.div), ("in", "DA"))
        if self.family == "div_min":
            return ("imp", ("in", "DA"), ("or", ("not", phi), self.div))
        if self.family == "bit_min":
            return ("imp", ("and", phi, self.div), ("in", "BA"))
        if self.family == "bit_max":
            return ("imp", ("in", "BA"), ("and", phi, self.div))
        return ("imp", ("and", phi, self.div), ("not", ("in", "BA")))


def _div_atom(modulus):
    """Атом делимости до подстановки: ДЕЛ(x, modulus)."""
    return ("in", "D%d" % modulus)

def _hybrid_iv_pool(order):
    """Пул выражений Φ_iv по отрезкам: (метка, _SetExpr)."""
    k = len(order)
    if k == 1:
        return [("name", _SetExpr("name", order))]
    if k == 2:
        first, second = order
        return [
            ("inter", _SetExpr("inter", order)),
            ("union", _SetExpr("union", order)),
            ("diff_12", _SetExpr("diff", (first, second))),
            ("diff_21", _SetExpr("diff", (second, first))),
            ("symdiff", _SetExpr("symdiff", (first, second))),
        ]
    seq = order
    chain = tuple(_SetExpr("inter", (seq[i], seq[i + 1]))
                  for i in range(k - 1))
    pairs = [(seq[i], seq[i + 1]) for i in range(0, k - 1, 2)]
    if k % 2:
        pairs.append((seq[-2], seq[-1]))
    evens = _SetExpr("union", seq[0::2])
    odds = _SetExpr("union", seq[1::2])
    return [
        ("union", _SetExpr("union", seq)),
        ("inter", _SetExpr("inter", seq)),
        ("chain_inter", _SetExpr("union", chain)),
        ("pair_inter", _SetExpr("union", tuple(
            _SetExpr("inter", pair) for pair in pairs))),
        ("pair_diff_lr", _SetExpr("union", tuple(
            _SetExpr("diff", pair) for pair in pairs))),
        ("eo_diff", _SetExpr("diff", (evens, odds))),
        ("head_diff_rest", _SetExpr("diff", (
            seq[0], _SetExpr("union", seq[1:])))),
    ]


def _hybrid_div_pool(moduli):
    """Пул выражений Φ_div по атомам ДЕЛ: (метка, формула)."""
    atoms = [_div_atom(modulus) for modulus in moduli]
    k = len(atoms)
    if k == 1:
        return [("div_m", atoms[0]), ("not_div_m", ("not", atoms[0]))]
    if k == 2:
        first, second = atoms
        return [
            ("lcm", ("and", first, second)),
            ("gcd_or", ("or", first, second)),
            ("diff_12", ("and", first, ("not", second))),
            ("diff_21", ("and", second, ("not", first))),
            ("xor_div", ("not", ("eqv", first, second))),
        ]
    chain_lcm = [("and", atoms[i], atoms[i + 1]) for i in range(k - 1)]
    chain_gcd = [("or", atoms[i], atoms[i + 1]) for i in range(k - 1)]
    pairs = [(atoms[i], atoms[i + 1]) for i in range(0, k - 1, 2)]
    if k % 2:
        pairs.append((atoms[-2], atoms[-1]))
    pool = [
        ("all_lcm", _fold("and", atoms)),
        ("all_gcd", _fold("or", atoms)),
        ("chain_lcm_gcd", _fold("or", chain_lcm)),
        ("chain_gcd_lcm", _fold("and", chain_gcd)),
        ("pair_lcm_gcd", _fold("or", [("and", a, b) for a, b in pairs])),
        ("isolate_lcm_gcd_0", ("or", _fold("and", atoms[1:]), atoms[0])),
        ("lcm_not_last", ("and", _fold("and", atoms[:-1]),
                          ("not", atoms[-1]))),
    ]
    seen, unique = set(), []
    for tag, node in pool:
        if node in seen:
            continue
        seen.add(node)
        unique.append((tag, node))
    return unique


def _hybrid_arith_pool(divisors, bitmasks):
    """Пул Φ_arith: делители, битовые маски и их комбинации (метка, формула)."""
    moduli = tuple(divisors.values())
    masks = tuple(bitmasks.values()) if bitmasks else ()
    parts = []
    if moduli:
        parts.extend(_hybrid_div_pool(moduli))
    bit_pool = []
    if masks:
        for tag, node in _bit_expr_pool(masks):
            atom = _bit_atomized(node)
            if atom is None:
                continue
            bit_pool.append(("bit_" + tag, atom))
        parts.extend(bit_pool)
    if moduli and bit_pool:
        for div_tag, div_node in _hybrid_div_pool(moduli)[:4]:
            for bit_tag, bit_node in bit_pool[:4]:
                parts.append(("%s_and_%s" % (div_tag, bit_tag),
                              ("and", div_node, bit_node)))
                parts.append(("%s_or_%s" % (div_tag, bit_tag),
                              ("or", div_node, bit_node)))
    seen, unique = set(), []
    for tag, node in parts:
        if node in seen:
            continue
        seen.add(node)
        unique.append((tag, node))
    return unique


#: Семейства гибридных схем: (family, вопрос, префикс имени).
HYBRID_FAMILIES = (
    ("cover", "min_length", "hyb_cover"),
    ("avoid", "max_length", "hyb_avoid"),
    ("div_max", "max_value", "hyb_div_max"),
    ("div_min", "min_value", "hyb_div_min"),
)


def _hybrid_families(divisors, bitmasks):
    """Семейства схем: cover/avoid -- всегда, ДЕЛ -- при делителях, биты -- при масках."""
    families = HYBRID_FAMILIES[:2]
    if divisors:
        families += HYBRID_FAMILIES[2:]
    if bitmasks:
        families += BIT_HYBRID_FAMILIES
    return families


def _hybrid_schemes(intervals, divisors, bitmasks=None):
    """Все пары (Φ_iv, Φ_arith): каждая пара даёт схемы всех семейств."""
    order = tuple(intervals)
    families = _hybrid_families(divisors, bitmasks)
    schemes, seen = [], set()
    for iv_tag, x in _hybrid_iv_pool(order):
        for div_tag, div in _hybrid_arith_pool(divisors, bitmasks):
            for family, question, prefix in families:
                key = (x, div, family)
                if key in seen:
                    continue
                seen.add(key)
                schemes.append(_HybridScheme(
                    "%s_%s_%s" % (prefix, iv_tag, div_tag),
                    family, x, div, question,
                ))
    return tuple(schemes)


def _gcd(a, b):
    """НОД двух натуральных чисел."""
    while b:
        a, b = b, a % b
    return a


def _longest_run(points):
    """Самый левый отрезок из подряд идущих чисел: (a, b) при b > a."""
    best, start, prev = None, None, None
    for x in sorted(points):
        if prev is None or x != prev + 1:
            if start is not None and prev > start:
                if best is None or prev - start > best[1] - best[0]:
                    best = (start, prev)
            start = x
        prev = x
    if start is not None and prev > start:
        if best is None or prev - start > best[1] - best[0]:
            best = (start, prev)
    return best


def _fold(op, items):
    """Левая свёртка списка узлов бинарной операцией op."""
    node = items[0]
    for item in items[1:]:
        node = (op, node, item)
    return node

def _iv_mask(expr, intervals, limit, over=None):
    """Точки 1..limit, где истинна Φ_iv; over заменяет литерал отрезка."""
    phi = expr.formula(tuple(intervals))
    over = over or {}
    points = set()
    for x in range(1, limit + 1):
        env = {name: lo <= x <= hi for name, (lo, hi) in intervals.items()}
        for name, value in over.items():
            env[name] = value
        if ev(phi, env):
            points.add(x)
    return frozenset(points)


def _div_mask(expr, moduli, limit, over=None):
    """Точки 1..limit, где истинна Φ_div; over заменяет атом "D<модуль>"."""
    over = over or {}
    points = set()
    for x in range(1, limit + 1):
        env = {"D%d" % m: x % m == 0 for m in moduli}
        for name, value in over.items():
            env[name] = value
        if ev(expr, env):
            points.add(x)
    return frozenset(points)


def _arith_mask(expr, moduli, limit, over=None, masks=()):
    """Точки 1..limit, где истинна Φ_arith; over заменяет атомы D<m>/B<m>."""
    over = over or {}
    masks = tuple(masks or ())
    points = set()
    for x in range(1, limit + 1):
        env = {"D%d" % m: x % m == 0 for m in moduli}
        env.update({"B%d" % m: (x & m) != 0 for m in masks})
        for name, value in over.items():
            env[name] = value
        if ev(expr, env):
            points.add(x)
    return frozenset(points)


def _hyb_bit_domain(limit):
    """Маска домена A для гибридов: не меньше NB бит и не меньше чисел 1..limit."""
    nb = max(NB, int(limit).bit_length())
    return (1 << nb) - 1


def _hyb_plan(scheme, intervals, moduli, limit, iv_over=None, div_over=None,
              div_fixed=None, bitmasks=None):
    """(ответ, отрезок A или None, множество S/W) при заданных заменах атомов."""
    masks = tuple(bitmasks or ())
    iv = _iv_mask(scheme.x, intervals, limit, iv_over)
    if div_fixed is None:
        arith = _arith_mask(scheme.div, moduli, limit, div_over, masks)
    else:
        arith = frozenset(range(1, limit + 1)) if div_fixed else frozenset()
    if scheme.family == "avoid":
        active = iv - arith
        run = _longest_run(active)
        if run is None:
            return None, None, active
        return run[1] - run[0], run, active
    active = iv & arith
    if scheme.family == "cover":
        if len(active) < 2:
            return None, None, active
        lo, hi = min(active), max(active)
        return hi - lo, (lo, hi), active
    if scheme.family in ("bit_min", "bit_max", "bit_max0"):
        dom = _hyb_bit_domain(limit)
        if scheme.family == "bit_min":
            if not active:
                return None, None, active
            valid = [a for a in range(1, dom + 1)
                     if all(x & a for x in active)]
            return (min(valid) if valid else None), None, active
        forbidden = 0
        if scheme.family == "bit_max":
            for x in range(1, limit + 1):
                if x not in active:
                    forbidden |= x
        else:
            for x in active:
                forbidden |= x
        answer = dom & ~forbidden
        return (answer if 1 <= answer < dom else None), None, active
    if scheme.family == "div_max":
        if not active:
            return None, None, active
        divisor = 0
        for x in active:
            divisor = _gcd(divisor, x)
        return ((divisor, None, active) if divisor >= 2
                else (None, None, active))
    for candidate in range(2, limit + 1):
        inside = [x for x in iv if x % candidate == 0]
        if inside and all(x in arith for x in inside):
            return candidate, None, active
    return None, None, active


def _hybrid_matters(scheme, intervals, moduli, limit, bitmasks=None):
    """Влияют ли все отрезки, делители и маски; сдвигают ли они ответ."""
    masks = tuple(bitmasks or ())
    base, _place, focus = _hyb_plan(scheme, intervals, moduli, limit,
                                    bitmasks=masks)
    if base is None:
        return False, "нет конечного ответа"
    for name in intervals:
        got = [
            _hyb_plan(scheme, intervals, moduli, limit,
                      iv_over={name: value}, bitmasks=masks)
            for value in (False, True)
        ]
        answers = [ans for ans, _, _ in got]
        points = [mask for _, _, mask in got]
        if not (any(ans != base for ans in answers)
                and any(mask != focus for mask in points)):
            return False, "отрезок %s не влияет на ответ" % name
    for modulus in moduli:
        atom = "D%d" % modulus
        got = [
            _hyb_plan(scheme, intervals, moduli, limit,
                      div_over={atom: value}, bitmasks=masks)
            for value in (True, False)
        ]
        answers = [ans for ans, _, _ in got]
        points = [mask for _, _, mask in got]
        if not (any(ans != base for ans in answers)
                and any(mask != focus for mask in points)):
            return False, "делитель %d не влияет на ответ" % modulus
    for mask in masks:
        atom = "B%d" % mask
        got = [
            _hyb_plan(scheme, intervals, moduli, limit,
                      div_over={atom: value}, bitmasks=masks)
            for value in (True, False)
        ]
        answers = [ans for ans, _, _ in got]
        points = [pointset for _, _, pointset in got]
        if not (any(ans != base for ans in answers)
                and any(pointset != focus for pointset in points)):
            return False, "маска %d не влияет на ответ" % mask
    fixed = {"cover": True, "avoid": False, "bit_min": True,
             "bit_max": False, "bit_max0": False}.get(scheme.family)
    pure = None
    if fixed is not None:
        pure = _hyb_plan(scheme, intervals, moduli, limit,
                         div_fixed=fixed, bitmasks=masks)[0]
    if pure == base:
        return False, "делители и маски не сдвигают ответ"
    return True, ""

def _hybrid_env(intervals, x, a):
    """Окружение для ev: литералы отрезков, x, A -- отрезок или число."""
    env = {name: lo <= x <= hi for name, (lo, hi) in intervals.items()}
    env["x"] = x
    env["A"] = (a[0] <= x <= a[1]) if isinstance(a, tuple) else a
    return env


def _verify_hybrid(final, intervals, question, answer, lo=None, hi=None):
    """Независимая проверка ответа перебором x = 1..X_max+2.

    Для min_length/max_length формула проверяется на A=[lo;hi]: минимальность
    -- через два максимальных собственных отрезка (монотонность по A), а
    максимальность -- через все отрезки длины answer+1 внутри 1..X_max+1.
    """
    limit = max(hi_point for _lo, hi_point in intervals.values())
    points = range(1, limit + 3)

    def works(a, xs=None):
        return all(ev(final, _hybrid_env(intervals, x, a))
                   for x in (points if xs is None else xs))

    if question == "min_length":
        return (works((lo, hi))
                and not works((lo + 1, hi))
                and not works((lo, hi - 1)))
    if question == "max_length":
        if not works((lo, hi)):
            return False
        for a in range(1, limit + 2):
            if works((a, a + answer + 1)):
                return False
        return True
    if question == "max_value":
        if not works(answer):
            return False
        for a in range(answer + 1, limit + 1):
            if works(a, range(1, limit + 1)):
                return False
        return True
    if not works(answer):
        return False
    for a in range(2, answer):
        if works(a, range(1, limit + 1)):
            return False
    return True


def _verify_hybrid_bits(final, intervals, question, answer):
    """Независимая проверка битовой цели перебором x = 1..X_max.

    A -- число (маска), поэтому достаточно проверить, что формула истинна при
    A=answer, и что ни одно меньшее (min_value) или большее (max/max0) A в
    домене 1..dom_mask не подходит.
    """
    limit = max(hi_point for _lo, hi_point in intervals.values())
    points = range(1, limit + 1)
    dom = _hyb_bit_domain(limit)

    def works(a):
        return all(ev(final, _hybrid_env(intervals, x, a)) for x in points)

    if not works(answer):
        return False
    if question == "min_value":
        return not any(works(a) for a in range(1, answer))
    return not any(works(a) for a in range(answer + 1, dom + 1))


def _hybrid_substitute(final, moduli, masks=None):
    """Подстановка атомов ДЕЛ и битовых масок.

    ("in", "D<m>") -> ДЕЛ(x, m), ("in", "DA") -> ДЕЛ(x, A),
    ("in", "B<m>") -> (x & m) ≠ 0, ("in", "BA") -> (x & A) ≠ 0.
    """
    kind = final[0]
    masks = tuple(masks or ())
    if kind == "in":
        name = final[1]
        if name == "DA":
            return ("div", ("var", "x"), ("var", "A"))
        if name == "BA":
            return ("nz", ("band", ("var", "x"), ("var", "A")))
        if name.startswith("D") and name[1:].isdigit():
            modulus = int(name[1:])
            if modulus in moduli:
                return ("div", ("var", "x"), ("c", modulus))
        if name.startswith("B") and name[1:].isdigit():
            mask = int(name[1:])
            if mask in masks:
                return ("nz", ("band", ("var", "x"), ("c", mask)))
        return final
    if kind in ("var", "c", "tf"):
        return final
    return (kind,) + tuple(_hybrid_substitute(child, moduli, masks)
                           for child in final[1:])


@dataclass
class _HybridSpec:
    """Применимая гибридная схема с готовым ответом."""

    scheme: _HybridScheme
    core: tuple
    answer: int
    place: tuple = None

    @property
    def name(self):
        return self.scheme.name

    @property
    def question(self):
        return self.scheme.question


def _hybrid_specs(intervals, divisors, bitmasks=None, question=None):
    """Применимые гибридные схемы: есть ответ, все факты значимы."""
    moduli = tuple(divisors.values())
    masks = tuple(bitmasks.values()) if bitmasks else ()
    order = tuple(intervals)
    limit = max(hi for _lo, hi in intervals.values())
    specs, reasons = [], []
    for scheme in _hybrid_schemes(intervals, divisors, bitmasks):
        if question is not None and scheme.question != question:
            continue
        core = scheme.core(order)
        if size(core) > MAX_SIZE:
            reasons.append("%s: ядро длиннее %d узлов"
                           % (scheme.name, MAX_SIZE))
            continue
        answer, place, focus = _hyb_plan(scheme, intervals, moduli, limit,
                                         bitmasks=masks)
        if answer is None:
            reasons.append("%s: нет конечного ответа" % scheme.name)
            continue
        if (scheme.family == "avoid"
                and focus == _iv_mask(scheme.x, intervals, limit)):
            reasons.append("%s: делители и маски ничего не вырезают"
                           % scheme.name)
            continue
        ok, why = _hybrid_matters(scheme, intervals, moduli, limit,
                                  bitmasks=masks)
        if not ok:
            reasons.append("%s: %s" % (scheme.name, why))
            continue
        specs.append(_HybridSpec(scheme, core, answer, place))
    return specs, reasons


@dataclass
class _HybridState:
    """Состояние одной активной гибридной схемы в раундах запутывания."""

    spec: _HybridSpec
    rnd: object
    ctx: object
    task: object = None
    why: str = ""
    tries: int = 0


def _build_hybrid_candidate(spec, rnd, ctx, intervals, divisors, topics, steps,
                            tex, bitmasks=None):
    """Одна попытка: запутать ядро и проверить итоговую формулу и ответ."""
    order = tuple(intervals)
    moduli = tuple(divisors.values())
    masks = tuple(bitmasks.values()) if bitmasks else ()
    schedule = pick_facts_schedule(rnd, steps, topics)
    out, why = obfuscate(spec.core, schedule, ctx)
    if out is None:
        return None, why
    final, hist = out
    if len(hist) != steps:
        return None, "получилось не ровно steps преобразований"
    used = leaves(final)
    lost = [name for name in order if ("in", name) not in used]
    if lost:
        return None, "из формулы выпал отрезок %s" % ", ".join(lost)
    lost = [m for m in moduli if ("in", "D%d" % m) not in used]
    if lost:
        return None, ("из формулы выпал делитель %s"
                      % ", ".join(str(m) for m in lost))
    lost = [m for m in masks if ("in", "B%d" % m) not in used]
    if lost:
        return None, ("из формулы выпала маска %s"
                      % ", ".join(str(m) for m in lost))
    family = spec.scheme.family
    if family in ("cover", "avoid"):
        target = "A"
    elif family.startswith("bit_"):
        target = "BA"
    else:
        target = "DA"
    if ("in", target) not in used:
        return None, "из формулы выпало A"
    ast = _hybrid_substitute(final, moduli, masks)
    if family.startswith("bit_"):
        verified = _verify_hybrid_bits(ast, intervals, spec.question,
                                       spec.answer)
    else:
        verified = _verify_hybrid(ast, intervals, spec.question, spec.answer,
                                 *(spec.place or (None, None)))
    if not verified:
        return None, "итоговая формула не подтвердила ответ %d" % spec.answer
    answers = {spec.question: spec.answer}
    return FactsTask(
        intervals=dict(intervals), inner=frozenset(), outer=frozenset(),
        final=ast, core=spec.core, hist=list(hist), steps=steps,
        topics=tuple(topics), schedule=schedule, line=None, answers=answers,
        available=(spec.question,), selected_question=spec.question, tex=tex,
        scheme=spec.name, divisors=dict(divisors) or None,
        bitmasks=dict(bitmasks) or None,
    ), None


def _build_hybrid_candidates(intervals, divisors, bitmasks, topics, steps, seed,
                             tex=True, max_attempts=2000, question=None):
    """Раунды по живым гибридным схемам при общем бюджете попыток."""
    specs, reasons = _hybrid_specs(intervals, divisors, bitmasks, question)
    topics = tuple(topics)
    moduli = tuple(divisors.values())
    masks = tuple(bitmasks.values()) if bitmasks else ()
    states = []
    for spec in specs:
        if len(states) >= MAX_ACTIVE_HYBRID_SPECS:
            break
        rnd = random.Random(seed)
        atoms = (tuple(intervals) + tuple("D%d" % m for m in moduli)
                 + tuple("B%d" % m for m in masks))
        ctx = Ctx(rnd, lambda rnd=rnd, atoms=atoms: line_lit(rnd, atoms))
        states.append(_HybridState(spec, rnd, ctx))
    attempts, total = 0, len(states)
    fair_share = (max(10, (max_attempts + total - 1) // total)
                  if total else 0)
    while attempts < max_attempts:
        built = any(st.task is not None for st in states)
        alive = [st for st in states
                 if st.task is None and not (built and st.tries >= fair_share)]
        if not alive:
            break
        for st in alive:
            if attempts >= max_attempts:
                break
            attempts += 1
            st.tries += 1
            task, why = _build_hybrid_candidate(
                st.spec, st.rnd, st.ctx, intervals, divisors, topics, steps,
                tex, bitmasks=bitmasks,
            )
            if task is None:
                st.why = why
            else:
                st.task = task
    candidates = [st.task for st in states if st.task is not None]
    reasons.extend("%s: %s" % (st.spec.name, st.why or "бюджет исчерпан")
                   for st in states if st.task is None)
    return candidates, reasons


def _build_hybrid_facts_task(intervals, divisors, bitmasks, topics, steps, seed,
                             question=None, tex=True, max_attempts=2000):
    """Выбор подходящего гибридного кандидата по question и seed."""
    bad = [topic for topic in topics if topic in BIT_ONLY]
    if bad:
        raise ValueError(
            "topics: битовые темы %s допустимы только для чисто битовых "
            "facts (без отрезков)" % ", ".join(bad)
        )
    candidates, reasons = _build_hybrid_candidates(
        intervals, divisors, bitmasks, topics, steps, seed, tex=tex,
        max_attempts=max_attempts, question=question,
    )
    facts = {**intervals, **divisors, **bitmasks}
    if not candidates:
        raise BudgetError(
            "не удалось построить гибридное условие за %d попыток: "
            "facts=%s, topics=%s, steps=%s, seed=%r; причины по схемам: %s"
            % (max_attempts, facts, tuple(topics), steps, seed,
               "; ".join(reasons) if reasons else "нет применимых схем")
        )
    if question is not None:
        suitable = [task for task in candidates if question in task.answers]
        if not suitable:
            available = []
            for task in candidates:
                for q in task.available:
                    if q not in available:
                        available.append(q)
            raise ValueError(
                "question=%s недоступен; доступны: %s"
                % (question, ", ".join(available))
            )
        chosen = random.Random(seed).choice(suitable)
        chosen.selected_question = question
        return chosen
    choices = [(task, q) for task in candidates for q in task.available]
    chosen, selected = random.Random(seed).choice(choices)
    chosen.selected_question = selected
    return chosen




# ---------------------------------------------------------------- границы на плоскости
#: Члены, которые понимает разбор левой части: порядок важен (x^2 раньше x).
GRAPH_MONOS = ("x^2", "y^2", "xy", "yx", "x", "y")


def _graph_split_compare(text):
    """Разделить «левая часть знак правая часть»: (левая, знак, правая).

    Кроме ASCII-знаков понимаются «≤» и «≥»: в prototype такой записи нет «=»,
    а он разделяет ключ и значение.
    """
    for op, canonical in (("<=", "<="), (">=", ">="), ("==", "=="),
                          ("≤", "<="), ("≥", ">="), ("<", "<"), (">", ">")):
        pos = text.find(op)
        if pos >= 0:
            return text[:pos], canonical, text[pos + len(op):]
    return None


def _graph_terms(text):
    """Левая часть -> [(знак, токен)]: «2x - 3y» -> [(1, '2x'), (-1, '3y')]."""
    compact = (text.replace(" ", "").replace("*", "")
               .replace("·", "").replace("×", ""))
    if not compact:
        raise ValueError("пустая левая часть")
    terms, sign, buf = [], 1, ""
    for ch in compact:
        if ch in "+-":
            if buf:
                terms.append((sign, buf))
                buf = ""
            sign = -1 if ch == "-" else 1
            continue
        buf += ch
    if buf:
        terms.append((sign, buf))
    if not terms:
        raise ValueError("пустая левая часть")
    return terms


def _graph_monomial(token):
    """Один член «2x», «-y», «3x^2», «xy», «5» -> (коэффициент, имя члена).

    Имя члена -- «x», «y», «xy», «x^2», «y^2» или «» для свободного числа.
    """
    if token.isdigit():
        return int(token), ""
    for var in GRAPH_MONOS:
        if not token.endswith(var):
            continue
        head = token[:-len(var)]
        if head in ("", "+"):
            coef = 1
        elif head == "-":
            coef = -1
        else:
            digits = head[1:] if head[:1] in ("+", "-") else head
            if not digits.isascii() or not digits.isdigit():
                raise ValueError("не разобрать член %r" % token)
            coef = int(head)
        return coef, ("xy" if var == "yx" else var)
    raise ValueError("неизвестный член %r" % token)


def _graph_coefs(left, right):
    """Коэффициенты «левая − правая»: «2x + 3y <= 36» -> {'x': 2, 'y': 3, '': -36}."""
    coefs = {}
    for terms, factor in ((left, 1), (right, -1)):
        for sign, token in terms:
            coef, var = _graph_monomial(token)
            coefs[var] = coefs.get(var, 0) + factor * sign * coef
    return {var: coef for var, coef in coefs.items() if coef}


def _graph_classify(coefs, name):
    """Коэффициенты неравенства -> (вид, cx, cy, C); C -- свободный член справа."""
    coefs = dict(coefs)
    rhs = -coefs.pop("", 0)
    if not coefs:
        raise ValueError("facts.%s: в неравенстве нет переменных x и y" % name)
    keys = set(coefs)
    if keys <= {"x", "y"}:
        return "lin", coefs.get("x", 0), coefs.get("y", 0), rhs
    if keys <= {"xy"}:
        return "xy", coefs["xy"], 0, rhs
    if keys <= {"x^2", "y^2"}:
        return "quad", coefs.get("x^2", 0), coefs.get("y^2", 0), rhs
    if keys <= {"x^2", "y"}:
        # парабола: узел хранит left = cy·y - cx·x^2, поэтому cx = -[x^2]
        return "parab", -coefs["x^2"], coefs.get("y", 0), rhs
    raise ValueError(
        "facts.%s: недопустимый набор членов %s (можно x, y, x·y, x^2, y^2)"
        % (name, ", ".join(sorted(keys)))
    )


def parse_graph_bound(name, value):
    """Канонизировать границу G1..G6 в (kind, cx, cy, op, C).

    value -- строка «2x + 3y <= 36» (пробелы, «*» и «·» необязательны; знак
    можно записать как «≤»/«≥») либо кортеж (cx, cy, op, C) /
    (kind, cx, cy, op, C). Знаки -- из GRAPH_OPS или GRAPH_OP_ALIASES
    (le/lt/ge/gt/eq), коэффициенты -- из MIN_GRAPH_COEF..MAX_GRAPH_COEF,
    правая часть -- целое по модулю не больше MAX_GRAPH_RHS, хотя бы один
    коэффициент не 0.
    """
    if isinstance(value, str):
        split = _graph_split_compare(value)
        if split is None:
            raise ValueError(
                "facts.%s: ожидается неравенство вида «2x + 3y <= 36», "
                "получено %r" % (name, value)
            )
        left, op, right = split
        try:
            kind, cx, cy, rhs = _graph_classify(
                _graph_coefs(_graph_terms(left), _graph_terms(right)), name)
        except ValueError as error:
            message = str(error)
            if message.startswith("facts."):
                raise
            raise ValueError("facts.%s: %s" % (name, message)) from error
    elif isinstance(value, (list, tuple)):
        parts = tuple(value)
        if len(parts) == 4:
            parts = ("lin",) + parts
        if len(parts) != 5:
            raise ValueError(
                "facts.%s: ожидается (kind, cx, cy, op, C) или (cx, cy, op, C), "
                "получено %r" % (name, value)
            )
        kind, cx, cy, op, rhs = parts
        if isinstance(op, str):
            op = GRAPH_OP_ALIASES.get(op.strip(), op.strip())
        if not isinstance(kind, str) or kind not in GRAPH_KINDS:
            raise ValueError(
                "facts.%s: вид должен быть одним из %s, получено %r"
                % (name, ", ".join(GRAPH_KINDS), kind)
            )
        for label, number in (("cx", cx), ("cy", cy), ("C", rhs)):
            if isinstance(number, bool) or not isinstance(number, int):
                raise ValueError(
                    "facts.%s: %s должен быть целым числом, получено %r"
                    % (name, label, number)
                )
        if not isinstance(op, str) or op not in GRAPH_OPS:
            raise ValueError(
                "facts.%s: знак сравнения должен быть одним из %s, получено %r"
                % (name, ", ".join(GRAPH_OPS), op)
            )
    else:
        raise ValueError(
            "facts.%s: ожидается строка-неравенство или кортеж, получено %r"
            % (name, value)
        )
    if not (MIN_GRAPH_COEF <= cx <= MAX_GRAPH_COEF
            and MIN_GRAPH_COEF <= cy <= MAX_GRAPH_COEF):
        raise ValueError(
            "facts.%s: коэффициенты должны быть от %d до %d, получено %r"
            % (name, MIN_GRAPH_COEF, MAX_GRAPH_COEF, (cx, cy))
        )
    if not -MAX_GRAPH_RHS <= rhs <= MAX_GRAPH_RHS:
        raise ValueError(
            "facts.%s: правая часть должна быть от -%d до %d, получено %d"
            % (name, MAX_GRAPH_RHS, MAX_GRAPH_RHS, rhs)
        )
    if (cx, cy) == (0, 0):
        raise ValueError(
            "facts.%s: хотя бы один коэффициент должен быть ненулевым" % name
        )
    if kind == "parab" and (cx == 0 or cy == 0):
        raise ValueError(
            "facts.%s: для параболы y - x^2 нужны ненулевые коэффициенты "
            "при y и x^2" % name
        )
    return kind, cx, cy, op, rhs


def _graph_bound_node(bound, rhs=None):
    """Узел неравенства по канонической границе; rhs=None -- правая часть C."""
    kind, cx, cy, op, const = bound
    return ("ineq", ("c", kind), ("c", cx), ("var", "x"), ("c", cy),
            ("var", "y"), ("c", op), ("c", const) if rhs is None else rhs)


def _graph_scale(bound):
    """Типичная координата границы: для кривых -- корень из отношения C/коэф."""
    kind, cx, cy, _op, rhs = bound
    top = abs(rhs)
    if kind == "lin":
        return top // max(abs(cx), abs(cy), 1) + 1
    return isqrt(top // max(abs(cx), abs(cy), 1)) + 1


def _graph_grid_size(graphs, intervals):
    """Размер решётки: 80, а при координатах больше 60 -- до 150."""
    coords = [_graph_scale(bound) for bound in graphs.values()]
    for _lo, hi in intervals.values():
        coords.append(abs(hi))
    top = max(coords) if coords else 0
    if top <= GRAPH_SPREAD:
        return GRAPH_BASE
    return max(GRAPH_BASE, min(GRAPH_CAP, top + 20))


def _mask_points(mask, size):
    """Точки маски решётки size×size: номер бита (x-1)·size + (y-1)."""
    points = []
    while mask:
        low = mask & -mask
        idx = low.bit_length() - 1
        points.append((idx // size + 1, idx % size + 1))
        mask ^= low
    return points


class _GraphGrid:
    """Решётка 1..G по каждой оси: точка (x, y) -> бит (x-1)·G + (y-1).

    Для каждой метрики заранее строятся маски уровней (точек с данным
    значением метрики), поэтому экстремум на множестве ищется несколькими
    битовыми «И» по уровням, а не перебором тысяч точек.
    """

    #: Метрика -> минимальное значение (уровни идут подряд с этим сдвигом).
    BASES = {"sum": 2, "w21": 3, "w12": 3, "min": 1, "max": 1}

    def __init__(self, size):
        self.size = size
        self.full = (1 << (size * size)) - 1
        row = (1 << size) - 1
        self.cols = [0] * (size + 1)
        for x in range(1, size + 1):
            self.cols[x] = row << ((x - 1) * size)
        self.border = self.cols[size]
        for x in range(1, size + 1):
            self.border |= 1 << self.index(x, size)
        self.levels = self._build_levels()

    def index(self, x, y):
        return (x - 1) * self.size + (y - 1)

    def _build_levels(self):
        size = self.size
        count = {"sum": 2 * size - 1, "w21": 3 * size - 2,
                 "w12": 3 * size - 2, "min": size, "max": size}
        levels = {key: [0] * count[key] for key in count}
        for x in range(1, size + 1):
            for y in range(1, size + 1):
                bit = 1 << self.index(x, y)
                levels["sum"][x + y - 2] |= bit
                levels["w21"][2 * x + y - 3] |= bit
                levels["w12"][x + 2 * y - 3] |= bit
                levels["min"][min(x, y) - 1] |= bit
                levels["max"][max(x, y) - 1] |= bit
        return levels

    def extreme(self, mask, key, want_max):
        """Наибольшее (want_max) или наименьшее значение метрики key на маске."""
        levels = self.levels[key]
        order = (range(len(levels) - 1, -1, -1) if want_max
                 else range(len(levels)))
        for idx in order:
            if mask & levels[idx]:
                return idx + self.BASES[key]
        return None

    def points(self, mask):
        """Точки маски: список (x, y)."""
        return _mask_points(mask, self.size)

    def column(self, pred):
        """Маска столбцов (все y), где pred(x) истинно."""
        bits = 0
        for x in range(1, self.size + 1):
            if pred(x):
                bits |= self.cols[x]
        return bits

    def curve(self, pred):
        """Маска точек, где pred(x, y) истинно."""
        bits = 0
        for x in range(1, self.size + 1):
            for y in range(1, self.size + 1):
                if pred(x, y):
                    bits |= 1 << self.index(x, y)
        return bits


def _graph_atom_masks(grid, graphs, intervals, divisors, bitmasks):
    """Маски всех атомов на решётке: границы, отрезки, делители, маски."""
    masks = {}
    for name, bound in graphs.items():
        masks[name] = grid.curve(
            lambda x, y, b=bound: eval_ineq(b[0], b[1], x, b[2], y, b[3], b[4])
        )
    for name, (lo, hi) in intervals.items():
        masks[name] = grid.column(lambda x, lo=lo, hi=hi: lo <= x <= hi)
    for name, modulus in divisors.items():
        masks[name] = grid.column(lambda x, m=modulus: x % m == 0)
    for name, mask in bitmasks.items():
        masks[name] = grid.column(lambda x, m=mask: (x & m) != 0)
    return masks


def _graph_metric_key(side, question):
    """Ключ метрики решётки: веса семейства или уголок min/max(x, y)."""
    if side is None:
        return "min" if question == "min_value" else "max"
    return {(1, 1): "sum", (2, 1): "w21", (1, 2): "w12"}[side]


def _graph_answer(grid, mask, question, side):
    """Ответ A по множеству S; None -- ответа нет (S пусто/не ограничено)."""
    if not mask:
        return None
    key = _graph_metric_key(side, question)
    if question == "min_value":
        # S должно быть ограничено: точка на краю решётки означает, что за ней
        # метрика может расти дальше, и максимум не определён.
        if mask & grid.border:
            return None
        top = grid.extreme(mask, key, True)
        return None if top is None else top + 1
    low = grid.extreme(mask, key, False)
    if low is None:
        return None
    answer = low - 1
    return answer if answer >= 1 else None


def _graph_answer_cached(grid, cache, mask, question, side):
    """_graph_answer с кэшем по (маска, вопрос, веса): замены границ повторяются."""
    key = (mask, question, side)
    if key not in cache:
        cache[key] = _graph_answer(grid, mask, question, side)
    return cache[key]


def _graph_atoms_of(expr, acc=None):
    """Имена атомов, входящих в дескриптор."""
    acc = [] if acc is None else acc
    if expr[0] == "atom":
        if expr[1] not in acc:
            acc.append(expr[1])
        return acc
    for child in expr[1:]:
        _graph_atoms_of(child, acc)
    return acc


def _graph_region_pool(names):
    """Пул Φ по границам: (метка, дескриптор). В выражении участвуют все границы.

    k = 1: пересечение и дополнение; k = 2: плюс объединение и симметрическая
    разность; k >= 3: плюс цепочка пересечений соседей, пересечения пар,
    «чётные минус нечётные» и «первая граница ИЛИ остальные».
    """
    keys = tuple(names)
    atoms = [("atom", key) for key in keys]
    k = len(keys)
    pool = [("all_inter", _fold("and", atoms))]
    for i, key in enumerate(keys):
        rest = [("atom", other) for j, other in enumerate(keys) if j != i]
        pool.append(("cut_%s" % key,
                     ("and", _fold("and", rest), ("not", atoms[i]))
                     if rest else ("not", atoms[i])))
    if k == 1:
        return pool
    if k == 2:
        first, second = atoms
        pool += [
            ("union_12", ("or", first, second)),
            ("symdiff_12", ("and", ("or", first, second),
                            ("not", ("and", first, second)))),
        ]
        return pool
    chain = [("and", atoms[i], atoms[i + 1]) for i in range(k - 1)]
    pool.append(("chain_inter", _fold("or", chain)))
    pairs = [(atoms[i], atoms[i + 1]) for i in range(0, k - 1, 2)]
    if k % 2:
        pairs.append((atoms[-2], atoms[-1]))
    pool.append(("pair_inter", _fold("or", [("and", a, b) for a, b in pairs])))
    pool.append(("eo_diff", ("and", _fold("and", atoms[0::2]),
                             ("not", _fold("and", atoms[1::2])))))
    pool.append(("head_inter_or", ("and", atoms[0], _fold("or", atoms[1:]))))
    return pool


def _graph_one_pool(intervals, divisors, bitmasks):
    """Пул Φ_1d по отрезкам, делителям и маскам: (метка, дескриптор или None)."""
    names = tuple(intervals) + tuple(divisors) + tuple(bitmasks)
    if not names:
        return [(None, None)]
    atoms = [("atom", name) for name in names]
    if len(names) == 1:
        return [(None, None), (names[0], atoms[0])]
    return [(None, None), ("all_1d", _fold("and", atoms)),
            ("any_1d", _fold("or", atoms))]


def _graph_mask_eval(expr, masks, full, over=None):
    """Маска истинности дескриптора; over заменяет атом на True/False."""
    kind = expr[0]
    if kind == "atom":
        if over and expr[1] in over:
            return full if over[expr[1]] else 0
        return masks[expr[1]]
    if kind == "not":
        return full & ~_graph_mask_eval(expr[1], masks, full, over)
    left = _graph_mask_eval(expr[1], masks, full, over)
    right = _graph_mask_eval(expr[2], masks, full, over)
    return (left & right) if kind == "and" else (left | right)


def _graph_expr_node(expr):
    """Дескриптор -> формула с атомами ("in", имя)."""
    kind = expr[0]
    if kind == "atom":
        return ("in", expr[1])
    if kind == "not":
        return ("not", _graph_expr_node(expr[1]))
    return (kind, _graph_expr_node(expr[1]), _graph_expr_node(expr[2]))


def _graph_target(side):
    """Цель Ψ_A до подстановки: атом GA или пара GAx/GAy для уголка."""
    if side is None:
        return ("or", ("in", "GAx"), ("in", "GAy"))
    return ("in", "GA")


def _graph_core(region, question, side):
    """Ядро схемы: Φ → Ψ_A (атомы -- до подстановки).

    Направление импликации одно для обоих вопросов, а вопрос задаёт знак Ψ_A:
    для min_value Ψ_A = «форма < A» (ответ на 1 больше максимума формы на S),
    для max_value Ψ_A = «форма > A» (ответ на 1 меньше минимума).
    """
    return ("imp", _graph_expr_node(region), _graph_target(side))


def _graph_matters(region, masks, grid, cache, question, side, mask, answer):
    """Проверить, что каждая граница влияет на S и на ответ.

    Граница заменяется на тождественно истинную/ложную: замена обязана менять
    множество S, а хотя бы одна замена -- ещё и ответ. Иначе граница лишняя и
    на ответ не влияет.
    """
    changes_answer = False
    for name in _graph_atoms_of(region):
        moved = False
        for value in (True, False):
            other = _graph_mask_eval(region, masks, grid.full, {name: value})
            if other != mask:
                moved = True
            if (_graph_answer_cached(grid, cache, other, question, side)
                    != answer):
                changes_answer = True
        if not moved:
            return False, "граница %s не меняет множество S" % name
    if not changes_answer:
        return False, "замена границ не меняет ответ"
    return True, ""


def _graph_controls(points, size):
    """Контрольные точки: S, её граница, окрестности и сетка с шагом."""
    active = set(points)
    if len(points) <= 240:
        sample = list(points)
    else:
        step = len(points) // 240 + 1
        sample = list(points)[::step]
    controls = set(sample)
    fringe = [(x, y) for x, y in points
              if x == 1 or y == 1 or x == size or y == size
              or (x + 1, y) not in active or (x - 1, y) not in active
              or (x, y + 1) not in active or (x, y - 1) not in active]
    controls.update(fringe[:400])
    for x, y in list(controls):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = x + dx, y + dy
                if 1 <= nx <= size and 1 <= ny <= size:
                    controls.add((nx, ny))
    step = max(1, size // 16)
    for x in range(1, size + 1, step):
        for y in range(1, size + 1, step):
            controls.add((x, y))
    return sorted(controls)


def _verify_graph(final, intervals, question, answer, g_max, mask=None):
    """Независимая проверка ответа на решётке 1..g_max через ev(final, env).

    При A=answer формула обязана быть истинной во всех контрольных точках
    (S, её граница, окрестности и сетка с шагом), а при A=answer∓1 -- найтись
    конкретная точка-контрпример, где формула ложна. Без маски S
    восстанавливается по самой формуле: при A=0 цель «линейная форма < A»
    ложна, поэтому для min_value формула ложна ровно на S, а для max_value --
    истинна ровно на S.
    """
    def env_at(x, y, a):
        env = {"x": x, "y": y, "A": a}
        for name, (lo, hi) in intervals.items():
            env[name] = lo <= x <= hi
        return env

    points_all = [(x, y) for x in range(1, g_max + 1)
                  for y in range(1, g_max + 1)]
    if mask is None:
        keep_true = question == "max_value"
        points = [point for point in points_all
                  if bool(ev(final, env_at(point[0], point[1], 0))) == keep_true]
    else:
        points = _mask_points(mask, g_max)
    if not points:
        return False
    controls = _graph_controls(points, g_max)
    if not all(ev(final, env_at(x, y, answer)) for x, y in controls):
        return False
    probe = answer - 1 if question == "min_value" else answer + 1
    rest = [point for point in points_all if point not in set(controls)]
    for x, y in list(controls) + rest:
        if not ev(final, env_at(x, y, probe)):
            return True
    return False


def _graph_target_nodes(side, question):
    """Целевые узлы Ψ_A: {"GA": ...} для прямой или {"GAx", "GAy"} для уголка.

    Ψ_A -- строгое неравенство: для min_value «форма < A» (тогда ответ на 1
    больше максимума формы на S), для max_value «форма > A» (ответ на 1 меньше
    минимума). Уголок заменяет min(x, y) < A на (x < A) ∨ (y < A), а
    max(x, y) > A -- на (x > A) ∨ (y > A).
    """
    op = "<" if question == "min_value" else ">"

    def node(wx, wy):
        return ("ineq", ("c", "lin"), ("c", wx), ("var", "x"),
                ("c", wy), ("var", "y"), ("c", op), ("var", "A"))

    if side is None:
        return {"GAx": node(1, 0), "GAy": node(0, 1)}
    return {"GA": node(*side)}


def _graph_substitute(final, graphs, targets, divisors=None, bitmasks=None):
    """Подстановка: ("in", "Gk") -> граница, ("in", "GA"/"GAx"/"GAy") -> Ψ_A.

    Делители заменяются на ДЕЛ(x, m), маски -- на (x & m) ≠ 0; отрезки прямой
    остаются атомами ("in", "P"), они и так вычисляются по x.
    """
    kind = final[0]
    divisors = divisors or {}
    bitmasks = bitmasks or {}
    if kind == "in":
        name = final[1]
        if name in graphs:
            return _graph_bound_node(graphs[name])
        if name in targets:
            return targets[name]
        if name in divisors:
            return ("div", ("var", "x"), ("c", divisors[name]))
        if name in bitmasks:
            return _bit_nz(bitmasks[name])
        return final
    if kind in ("var", "c", "tf"):
        return final
    return (kind,) + tuple(_graph_substitute(child, graphs, targets,
                                             divisors, bitmasks)
                           for child in final[1:])


@dataclass
class _GraphSpec:
    """Применимая схема на плоскости: регион, цель, вопрос и готовый ответ."""

    name: str
    region: tuple
    side: tuple
    question: str
    answer: int
    mask: int


def _graph_schemes(graphs, intervals, divisors, bitmasks, question=None):
    """Применимые схемы на плоскости: (specs, reasons).

    Регион S собирается из Φ_graph по всем границам и (для гибридов) из Φ_1d по
    отрезкам, делителям и маскам. Схема пригодна, если по решётке у неё есть
    определённый ответ и каждая граница (и каждый 1d-атом) влияет на S, а замена
    хотя бы одной границы меняет ответ (`_graph_matters`).
    """
    grid = _GraphGrid(_graph_grid_size(graphs, intervals))
    atom_masks = _graph_atom_masks(grid, graphs, intervals, divisors, bitmasks)
    cache = {}
    specs, reasons = [], []
    for label, region in _graph_region_pool(graphs):
        mask = _graph_mask_eval(region, atom_masks, grid.full)
        for one_label, one in _graph_one_pool(intervals, divisors, bitmasks):
            if one is None:
                full, expr = mask, region
            else:
                full = mask & _graph_mask_eval(one, atom_masks, grid.full)
                expr = ("and", region, one)
            for family, side_question, side in GRAPH_FAMILIES:
                if question is not None and side_question != question:
                    continue
                name = "graph_%s%s_%s" % (
                    label, "" if one_label is None else "_and_" + str(one_label),
                    family,
                )
                answer = _graph_answer_cached(grid, cache, full, side_question,
                                              side)
                if answer is None:
                    reasons.append("%s: ответ на решётке не определён" % name)
                    continue
                ok, why = _graph_matters(expr, atom_masks, grid, cache,
                                         side_question, side, full, answer)
                if not ok:
                    reasons.append("%s: %s" % (name, why))
                    continue
                specs.append(_GraphSpec(name, expr, side, side_question,
                                        answer, full))
    return specs, reasons


@dataclass
class _GraphState:
    """Состояние одной активной схемы на плоскости в раундах запутывания."""

    spec: _GraphSpec
    rnd: object
    ctx: object
    task: object = None
    why: str = ""
    tries: int = 0


def _build_graph_candidate(spec, rnd, ctx, graphs, intervals, divisors, bitmasks,
                           grid, topics, steps, tex):
    """Одна попытка: запутать ядро, подставить границы и проверить ответ."""
    schedule = pick_facts_schedule(rnd, steps, topics)
    out, why = obfuscate(_graph_core(spec.region, spec.question, spec.side),
                         schedule, ctx)
    if out is None:
        return None, why
    final, hist = out
    if len(hist) != steps:
        return None, "получилось не ровно steps преобразований"
    used = leaves(final)
    lost = [name for name in graphs if ("in", name) not in used]
    if lost:
        return None, "из формулы выпала граница %s" % ", ".join(lost)
    one = tuple(intervals) + tuple(divisors) + tuple(bitmasks)
    lost = [name for name in one if ("in", name) not in used]
    if lost:
        return None, "из формулы выпал факт %s" % ", ".join(lost)
    targets = _graph_target_nodes(spec.side, spec.question)
    missing = [name for name in targets if ("in", name) not in used]
    if missing:
        return None, "из формулы выпало A"
    ast = _graph_substitute(final, graphs, targets, divisors, bitmasks)
    names = [node[1] for _path, node in subterms(ast) if node[0] == "var"]
    if "x" not in names or "y" not in names:
        return None, "в формуле осталась не все переменные x и y"
    verified = _verify_graph(ast, intervals, spec.question, spec.answer,
                             grid.size, spec.mask)
    if not verified:
        return None, "итоговая формула не подтвердила ответ %d" % spec.answer
    answers = {spec.question: spec.answer}
    return FactsTask(
        intervals=dict(intervals), inner=frozenset(), outer=frozenset(),
        final=ast, core=_graph_core(spec.region, spec.question, spec.side),
        hist=list(hist), steps=steps, topics=tuple(topics),
        schedule=schedule, line=None, answers=answers,
        available=(spec.question,), selected_question=spec.question, tex=tex,
        scheme=spec.name, divisors=dict(divisors) or None,
        bitmasks=dict(bitmasks) or None, graphs=dict(graphs),
    ), None


def _build_graph_candidates(graphs, intervals, divisors, bitmasks, topics, steps,
                            seed, tex=True, max_attempts=2000, question=None):
    """Раунды по живым схемам на плоскости при общем бюджете попыток."""
    specs, reasons = _graph_schemes(graphs, intervals, divisors, bitmasks,
                                    question)
    topics = tuple(topics)
    grid = _GraphGrid(_graph_grid_size(graphs, intervals))
    atoms = (tuple(graphs) + tuple(intervals) + tuple(divisors)
             + tuple(bitmasks) + GRAPH_TARGET_ATOMS)
    states = []
    for spec in specs:
        if len(states) >= MAX_ACTIVE_GRAPH_SPECS:
            break
        rnd = random.Random(seed)
        ctx = Ctx(rnd, lambda rnd=rnd, atoms=atoms: line_lit(rnd, atoms))
        states.append(_GraphState(spec, rnd, ctx))
    attempts, total = 0, len(states)
    # Схемы жёсткие: после нескольких удачных попыток запутывания менять нечего,
    # поэтому на каждую схему отводится доля бюджета, но не больше потолка.
    share = (max(4, min(GRAPH_ATTEMPTS_PER_SPEC,
                        (max_attempts + total - 1) // total))
             if total else 0)
    while attempts < max_attempts:
        alive = [st for st in states if st.task is None and st.tries < share]
        if not alive:
            break
        for st in alive:
            if attempts >= max_attempts:
                break
            attempts += 1
            st.tries += 1
            task, why = _build_graph_candidate(
                st.spec, st.rnd, st.ctx, graphs, intervals, divisors, bitmasks,
                grid, topics, steps, tex,
            )
            if task is None:
                st.why = why
            else:
                st.task = task
    candidates = [st.task for st in states if st.task is not None]
    reasons.extend("%s: %s" % (st.spec.name, st.why or "бюджет исчерпан")
                   for st in states if st.task is None)
    return candidates, reasons


def _build_graph_facts_task(graphs, intervals, divisors, bitmasks, topics, steps,
                            seed, question=None, tex=True, max_attempts=2000):
    """Выбор подходящего кандидата на плоскости по question и seed."""
    bad = [topic for topic in topics if topic in BIT_ONLY]
    if bad:
        raise ValueError(
            "topics: битовые темы %s допустимы только для чисто битовых "
            "facts (без границ на плоскости)" % ", ".join(bad)
        )
    if question is not None and question not in GRAPH_QUESTIONS:
        raise ValueError(
            "question=%s недоступен при границах на плоскости; доступны: %s"
            % (question, ", ".join(GRAPH_QUESTIONS))
        )
    candidates, reasons = _build_graph_candidates(
        graphs, intervals, divisors, bitmasks, topics, steps, seed, tex=tex,
        max_attempts=max_attempts, question=question,
    )
    facts = {**intervals, **divisors, **bitmasks, **graphs}
    if not candidates:
        raise BudgetError(
            "не удалось построить условие на плоскости за %d попыток: "
            "facts=%s, topics=%s, steps=%s, seed=%r; причины по схемам: %s"
            % (max_attempts, facts, tuple(topics), steps, seed,
               "; ".join(reasons) if reasons else "нет применимых схем")
        )
    if question is not None:
        suitable = [task for task in candidates if question in task.answers]
        if not suitable:
            available = []
            for task in candidates:
                for q in task.available:
                    if q not in available:
                        available.append(q)
            raise ValueError(
                "question=%s недоступен; доступны: %s"
                % (question, ", ".join(available))
            )
        chosen = random.Random(seed).choice(suitable)
        chosen.selected_question = question
        return chosen
    choices = [(task, q) for task in candidates for q in task.available]
    chosen, selected = random.Random(seed).choice(choices)
    chosen.selected_question = selected
    return chosen


def build_facts_task(facts, topics, steps, seed, question=None, tex=True,
                     max_attempts=2000):
    """Построить варианты из facts и выбрать подходящий под question.

    Сначала по реестру строятся все применимые схемы: для двух фактов --
    прежние cover/inside/between на пересечении, объединении, разностях и
    симметрической разности, для 3..6 фактов -- комбинаторные ядерные
    выражения по всем фактам (`_multi_fact_schemes`). Затем question фильтрует
    уже полученные варианты: если у одной схемы нет максимума, запрос
    max_length может выбрать другую. Среди всех подходящих вариантов выбор
    детерминированно распределяется по seed, без предпочтения первого. Без
    question вариант и вопрос выбираются так же детерминированно по seed. При
    исчерпании бюджета -- BudgetError.

    Если в facts есть только битовые маски (B1..B6 или K1..K6, без отрезков и
    делителей), строится чисто битовая задача: Φ_bit по маскам, вопрос --
    min_value/max_value/max0_value. Если маски или делители идут вместе с
    отрезками, строится гибридное условие Φ_iv ∧ Φ_arith; вопрос может быть
    любым из min_length/max_length и вопросов про число A.

    Чисто битовые topics из BIT_ONLY (bit_test, const_split, xor, bit_not)
    допустимы только при масках, помещающихся в NB бит; для гибридов -- только
    темы на прямой.

    Если в facts есть границы G1..G6 (неравенства на плоскости), строится
    задача на плоскости: Φ_graph по границам и, возможно, Φ_1d по отрезкам,
    делителям и маскам; вопрос -- min_value/max_value (длины отрезков на
    плоскости не определены).
    """
    intervals, divisors, bitmasks, graphs = _split_facts(facts)
    if graphs:
        return _build_graph_facts_task(
            graphs, intervals, divisors, bitmasks, topics, steps, seed,
            question=question, tex=tex, max_attempts=max_attempts,
        )
    if not divisors and not bitmasks:
        candidates, reasons = _build_facts_candidates(
            intervals, topics, steps, seed, tex=tex, max_attempts=max_attempts,
            question=question,
        )
    elif bitmasks and not intervals and not divisors:
        return _build_pure_bit_facts_task(
            bitmasks, topics, steps, seed, question=question, tex=tex,
            max_attempts=max_attempts,
        )
    else:
        return _build_hybrid_facts_task(
            intervals, divisors, bitmasks, topics, steps, seed,
            question=question, tex=tex, max_attempts=max_attempts,
        )
    if not candidates:
        raise BudgetError(
            "не удалось построить условие по facts за %d попыток: facts=%s, "
            "topics=%s, steps=%s, seed=%r; причины по схемам: %s"
            % (max_attempts, dict(intervals), tuple(topics), steps, seed,
               "; ".join(reasons) if reasons else "нет применимых схем")
        )

    if question is not None:
        suitable = [task for task in candidates if question in task.answers]
        if not suitable:
            available = []
            for task in candidates:
                for q in task.available:
                    if q not in available:
                        available.append(q)
            raise ValueError(
                "question=%s недоступен; доступны: %s"
                % (question, ", ".join(available))
            )
        chosen = random.Random(seed).choice(suitable)
        chosen.selected_question = question
        return chosen

    choices = [(task, q) for task in candidates for q in task.available]
    chosen, selected = random.Random(seed).choice(choices)
    chosen.selected_question = selected
    return chosen


# ---------------------------------------------------------------- виды 4-6: битовые операции
def b5(v):
    return format(v, f"0{NB}b")


def fmt_formula(f, tex=False):
    """Формула внутри условия: в tex-режиме -- $$...$$, иначе show() как раньше."""
    return ("$$ " + show_tex(f) + " $$") if tex else show(f)


#: Как вставить формулу в текст: tex -> одна строка, Unicode -> три строки с отступом.
SEP = {True: (" ", ""), False: ("\n", "   ")}


def bits_task(kind, rnd, p, number, tex=False):
    ctx = Ctx(rnd, lambda: bit_lit(rnd), lambda: bit_leaf(rnd))
    x, A = ("var", "x"), ("var", "A")
    H = rand_h(ctx.lit, rnd, rnd.choice((1, 2)))
    test = ("nz", ("band", x, A))
    core = {"bitmin": ("imp", H, test),
            "bitmax": ("imp", test, H),
            "bitmax0": ("imp", H, ("not", test))}[kind]
    want_max = kind != "bitmin"
    steps, sched = pick_schedule(rnd, p, kind)
    out, why = obfuscate(core, sched, ctx)
    if out is None:
        return None, why
    final, hist = out
    if not {("var", "x"), ("var", "A")} <= leaves(final):
        return None, "x или A выпали из формулы"
    xs = range(MASK + 1)

    def good(f, a):
        return all(ev(f, {"x": v, "A": a}) for v in xs)
    valid = [a for a in range(1, MASK + 1) if good(final, a)]
    if not valid or len(valid) == MASK:
        return None, "ответ тривиален или не существует"
    if valid != [a for a in range(1, MASK + 1) if good(core, a)]:
        return None, "ядро и итоговая формула разошлись (ошибка в правиле?)"
    Hs = [v for v in xs if ev(H, {"x": v})]
    Hn = [v for v in xs if not ev(H, {"x": v})]
    if not Hs or not Hn:
        return None, "H постоянна и не влияет на ответ"
    ans = max(valid) if want_max else min(valid)

    def sset(S):
        sh = ", ".join(f"{v} ({b5(v)})" for v in S[:8])
        return "{" + sh + (", …" if len(S) > 8 else "") + f"}}  — всего {len(S)}"

    def union(S):
        o = 0
        for v in S:
            o |= v
        return o

    used = {n[0] for _, n in subterms(final)}
    opnames = {"band": "& — поразрядное И", "bor": "| — поразрядное ИЛИ",
               "bxor": "^ — поразрядное исключающее ИЛИ", "bnot": f"~ — поразрядное НЕ ({NB} бит)"}
    note = "; ".join(v for k, v in opnames.items() if k in used)
    qual = "наибольшее" if want_max else "наименьшее"
    sep, pad = SEP[tex]
    lim = (r"$A \le " + str(MASK) + "$") if tex else f"A ≤ {MASK}"
    text = (f"Найдите {qual} натуральное число A ({lim}), при котором формула{sep}"
            f"{pad}{fmt_formula(final, tex)}{sep}"
            f"тождественно истинна (равна 1) при любом целом x от 0 до {MASK}. ({note}.)")
    lines = ["1. Упрощаем формулу законами логики и битовыми тождествами:"] + chain_lines(final, hist)
    lines.append(f"   Получили: {show(core)},  где H = {show(H)}.")
    if kind == "bitmin":
        lines += ["2. H → (x & A ≠ 0) истинно при любом x, если у каждого x, где H истинно, "
                  "есть общий бит с A.",
                  f"   H истинно при x ∈ {sset(Hs)}",
                  "   Подбираем наименьшее A, у которого есть общий бит с каждым из этих x."]
    elif kind == "bitmax":
        o = union(Hn)
        lines += ["2. (x & A ≠ 0) → H истинно при любом x, если у A нет общих битов "
                  "ни с одним x, где H ложно.",
                  f"   H ложно при x ∈ {sset(Hn)}",
                  f"   Объединение их битов: {b5(o)}; A может использовать только остальные биты: "
                  f"наибольшее A = {b5(MASK & ~o)} = {MASK & ~o}."]
    else:
        o = union(Hs)
        lines += ["2. H → (x & A = 0) истинно при любом x, если у A нет общих битов "
                  "ни с одним x, где H истинно.",
                  f"   H истинно при x ∈ {sset(Hs)}",
                  f"   Объединение их битов: {b5(o)}; наибольшее A = {b5(MASK & ~o)} = {MASK & ~o}."]
    lines.append(f"3. A = {ans} ({b5(ans)}) подходит: формула истинна при всех x от 0 до {MASK} (перебор).")
    a2 = ans + 1 if want_max else ans - 1
    if 1 <= a2 <= MASK:
        cx = next(v for v in xs if not ev(final, {"x": v, "A": a2}))
        lines.append(f"   A = {a2} ({b5(a2)}) не подходит: при x = {cx} ({b5(cx)}) формула ложна "
                     f"(H {'истинно' if ev(H, {'x': cx}) else 'ложно'}, "
                     f"x & A {'≠' if cx & a2 else '='} 0).")
    skeleton = (kind,) + tuple(law for law, _, _ in hist)
    return Task(number, kind, text, ans, lines, steps, list(dict.fromkeys(sched)), skeleton), None


KINDS = {       # вид -> функция (rnd, params, number, tex) -> (Task | None, причина неудачи)
    "cover": partial(line_task, "cover"),            # прямая: A ∨ H, наименьшая длина
    "avoid": partial(line_task, "avoid"),            # прямая: ¬A ∨ H, наибольшая длина
    "both_min": partial(line_task, "both_min"),      # прямая: (¬A ∨ H1) ∧ (A ∨ H2), наименьшая
    "both_max": partial(line_task, "both_max"),      # то же, наибольшая
    "differ_min": partial(line_task, "differ_min"),  # прямая: «выражения различны при любом x»
    "differ_max": partial(line_task, "differ_max"),
    "bitmin": partial(bits_task, "bitmin"),          # биты: H → (x & A ≠ 0), наименьшее A
    "bitmax": partial(bits_task, "bitmax"),          # биты: (x & A ≠ 0) → H, наибольшее A
    "bitmax0": partial(bits_task, "bitmax0"),        # биты: H → (x & A = 0), наибольшее A
}


# ============================================================ генерация
def generate_tasks(n=5, seed=None, params=None, max_attempts=4000, verbose=True):
    p = params or TaskParams()
    bad = [t for t in (p.topics or ()) if t not in TOPICS]
    if bad:
        raise ValueError(f"неизвестные темы: {bad}; есть: {list(TOPICS)}")
    kinds = tuple(p.kinds or KINDS)
    badk = [k for k in kinds if k not in KINDS]
    if badk:
        raise ValueError(f"неизвестные виды: {badk}; есть: {list(KINDS)}")
    rnd = random.Random(seed)
    out, seen_text, seen_sk, fails = [], set(), set(), Counter()
    for _ in range(max_attempts):
        if len(out) >= n:
            break
        kind = rnd.choice(kinds)
        task, why = KINDS[kind](rnd, p, len(out) + 1, p.tex)
        if task is None:
            fails[(kind, why)] += 1
        elif task.text in seen_text:
            fails[(kind, "повтор условия")] += 1
        elif p.unique_skeleton and task.skeleton in seen_sk:
            fails[(kind, "повтор скелета")] += 1
        else:
            seen_text.add(task.text)
            seen_sk.add(task.skeleton)
            out.append(task)
    if len(out) < n and verbose:
        print(f"Найдено {len(out)} из {n}. Причины неудач:")
        for (k, why), c in fails.most_common(8):
            print(f"  [{k}] {why}: {c} раз")
    return out


def print_tasks(tasks, solutions=True):
    for t in tasks:
        print(t.statement(), "\n")
    if solutions:
        print("=" * 20, "РЕШЕНИЯ", "=" * 20)
        for t in tasks:
            print(t.solution_text(), "\n")
