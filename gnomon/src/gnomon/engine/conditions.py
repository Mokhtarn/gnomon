"""Step conditions: a small, safe expression language over neutral state keys.

Syntax is a Python subset, so the model can write it too (Milestone 2):

    mixer.selected == $piano_track
    "mixer" in view.visible
    contains(mixer.slots, "Fruity Reeverb 2") and mixer.selected == $piano_track   # exact element
    contains_text(mixer.slots, "delay")            # loose, on purpose: any delay plugin
    changed(k("plugin.param.Wet level"))          # k("...") for keys with spaces
    grows(sheet.charts)                            # vs. the value when the step started
    exists(menu.open) and not matches(hover.label, "^Insert")
    between(k("plugin.param.Wet level"), 0.1, 0.4)

Dotted names are state keys; `$name` is a recipe parameter. A missing key is None,
and any comparison with None is False. Nothing else (attributes, imports, calls
other than the functions below) is allowed.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Any, Callable

_PARAM = re.compile(r"\$([A-Za-z_]\w*)")
_P = "__p__"


@dataclass(frozen=True)
class KeyRef:
    key: str


class Context:
    """What a condition can see: current state, the step's baseline, recipe params."""

    def __init__(self, state: dict[str, Any], baseline: dict[str, Any] | None = None,
                 params: dict[str, Any] | None = None):
        self.state, self.baseline, self.params = state, baseline or {}, params or {}

    def get(self, key: str) -> Any:
        return self.state.get(key)


def _lower(v):
    return v.lower() if isinstance(v, str) else v


def _contains(container, item):
    if container is None or item is None:
        return False
    if isinstance(container, str):
        return str(item).lower() in container.lower()
    if isinstance(container, dict):
        container = list(container)
    try:
        items = list(container)
    except TypeError:
        return False
    il = _lower(item)
    return any(_lower(x) == il for x in items)     # exact element, ignoring case


def _same(a, b) -> bool:
    """==: text compares ignoring case and spaces at the ends (live 12-05: a heading typed "min"
    failed `read.a4 == "Min"` and the user had to retype it); everything else exactly."""
    if isinstance(a, str) and isinstance(b, str):
        return a.strip().casefold() == b.strip().casefold()
    return a == b


def _contains_text(container, text):
    """Loose match, only when the plan asks for it: an element (or the text) contains `text`,
    ignoring case. contains_text(mixer.slots, "delay") accepts any delay plugin."""
    if container is None or text is None:
        return False
    t = str(text).lower()
    if isinstance(container, str):
        return t in container.lower()
    try:
        return any(isinstance(x, str) and t in x.lower() for x in container)
    except TypeError:
        return False


def _matches(value, pattern):
    return value is not None and re.search(pattern, str(value), re.IGNORECASE) is not None


def _between(value, lo, hi):
    try:
        return lo <= value <= hi
    except TypeError:
        return False


def _len(v):
    try:
        return len(v)
    except TypeError:
        return 0


def _size(v):
    """Numeric size for grows(): numbers as-is, collections by length."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return len(v)
    except TypeError:
        return None


def _lookup(mapping, pattern):
    """Value of the first key in a dict that contains `pattern` (case-insensitive)."""
    if not isinstance(mapping, dict) or pattern is None:
        return None
    p = str(pattern).lower()
    for k, v in mapping.items():
        if p in str(k).lower():
            return v
    return None


def _index_of(seq, item):
    """Index of the first element equal to item (None allowed), or None."""
    try:
        return list(seq).index(item)
    except (TypeError, ValueError):
        return None


VALUE_FUNCS: dict[str, Callable] = {
    "contains": _contains, "contains_text": _contains_text, "matches": _matches, "between": _between,
    "lower": _lower, "len": _len, "lookup": _lookup, "index_of": _index_of,
}
KEY_FUNCS = {"changed", "grows", "exists", "k"}      # take a key, not its value


class ConditionError(ValueError):
    pass


class Condition:
    def __init__(self, source: str):
        self.source = source
        try:
            tree = ast.parse(_PARAM.sub(lambda m: _P + m.group(1), source), mode="eval")
        except SyntaxError as e:
            raise ConditionError(f"bad condition {source!r}: {e.msg}") from None
        self.keys: set[str] = set()
        self.params: set[str] = set()
        self._fn = self._compile(tree.body)

    def __repr__(self):
        return f"Condition({self.source!r})"

    def __call__(self, ctx: Context) -> bool:
        try:
            return bool(self._fn(ctx))
        except TypeError:
            return False

    def value(self, ctx: Context) -> Any:
        """The expression's raw value (recipe params), None on a type error."""
        try:
            return self._fn(ctx)
        except TypeError:
            return None

    @property
    def uses_baseline(self) -> bool:
        return bool(re.search(r"\b(changed|grows)\s*\(", self.source))

    # ── compiler: AST -> closure ────────────────────────────────────────────
    def _key_of(self, node) -> str | None:
        if isinstance(node, ast.Name) and not node.id.startswith(_P):
            return node.id
        if isinstance(node, ast.Attribute):
            base = self._key_of(node.value)
            return None if base is None else f"{base}.{node.attr}"
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "k"
                and len(node.args) == 1 and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)):
            return node.args[0].value
        return None

    def _compile(self, n):
        key = self._key_of(n)
        if key is not None:
            self.keys.add(key)
            return lambda c: c.get(key)
        if isinstance(n, ast.Name) and n.id.startswith(_P):
            name = n.id[len(_P):]
            self.params.add(name)
            return lambda c: c.params.get(name)
        if isinstance(n, ast.Constant):
            v = n.value
            return lambda c: v
        if isinstance(n, (ast.List, ast.Tuple)):
            parts = [self._compile(e) for e in n.elts]
            return lambda c: [p(c) for p in parts]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            f = self._compile(n.operand)
            return lambda c: not f(c)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            f = self._compile(n.operand)
            return lambda c: -f(c)
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)):
            a, b = self._compile(n.left), self._compile(n.right)
            add = isinstance(n.op, ast.Add)

            def arith(c):
                x, y = a(c), b(c)
                if x is None or y is None:
                    return None
                return x + y if add else x - y
            return arith
        if isinstance(n, ast.BoolOp):
            fs = [self._compile(v) for v in n.values]
            if isinstance(n.op, ast.And):
                return lambda c: all(f(c) for f in fs)
            return lambda c: any(f(c) for f in fs)
        if isinstance(n, ast.Compare):
            return self._compare(n)
        if isinstance(n, ast.Subscript):
            base, idx = self._compile(n.value), self._compile(n.slice)

            def sub(c):
                b, i = base(c), idx(c)
                try:
                    return b[i]
                except (TypeError, KeyError, IndexError):
                    return None
            return sub
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            return self._call(n)
        raise ConditionError(f"not allowed in a condition: {ast.unparse(n)!r} in {self.source!r}")

    def _compare(self, n):
        left = self._compile(n.left)
        rights = [self._compile(r) for r in n.comparators]
        ops = n.ops

        def cmp(c):
            a = left(c)
            for op, rf in zip(ops, rights):
                b = rf(c)
                if isinstance(op, (ast.In, ast.NotIn)):
                    ok = _contains(b, a)
                    ok = ok if isinstance(op, ast.In) else (b is not None and not ok)
                elif a is None or b is None:
                    ok = isinstance(op, ast.NotEq) and a is not b
                elif isinstance(op, ast.Eq):
                    ok = _same(a, b)
                elif isinstance(op, ast.NotEq):
                    ok = not _same(a, b)
                else:
                    try:
                        ok = {ast.Lt: a < b, ast.LtE: a <= b, ast.Gt: a > b,
                              ast.GtE: a >= b}[type(op)]
                    except (TypeError, KeyError):
                        ok = False
                if not ok:
                    return False
                a = b
            return True
        return cmp

    def _call(self, n):
        name = n.func.id
        if name in KEY_FUNCS - {"k"}:
            if len(n.args) != 1 or (key := self._key_of(n.args[0])) is None:
                raise ConditionError(f"{name}() takes one state key, in {self.source!r}")
            self.keys.add(key)
            if name == "exists":
                return lambda c: c.get(key) is not None
            if name == "changed":
                # from a known value only: a key that merely appears (a plugin window
                # opening and reporting its knobs) is not the user changing it
                def changed(c):
                    then = c.baseline.get(key)
                    return then is not None and c.get(key) is not None and c.get(key) != then
                return changed

            def grows(c):
                now, then = _size(c.get(key)), _size(c.baseline.get(key))
                if now is None:
                    return False
                return now > (then or 0)
            return grows
        if name in VALUE_FUNCS:
            fn = VALUE_FUNCS[name]
            args = [self._compile(a) for a in n.args]
            return lambda c: fn(*[a(c) for a in args])
        raise ConditionError(f"unknown function {name}() in {self.source!r}")


def compile_condition(src: str | None) -> Condition | None:
    return None if src is None or str(src).strip() == "" else Condition(str(src))
