"""Unit tests for ``bretzel.state.scopes.client``."""

from __future__ import annotations

import pytest

from bretzel.state.fields.descriptor import field
from bretzel.state.scopes.client import (
    PERSISTS,
    ClientBinding,
    ClientExpression,
    ClientState,
    ReactivityError,
    _to_js,
    rendering_scope,
)

# ───────────────────────────────────────────────────────────────────────────
# Class declaration — persist kwarg
# ───────────────────────────────────────────────────────────────────────────


class TestClassDeclaration:
    def test_default_persist_memory(self) -> None:
        class S(ClientState):
            x: int = field(default=0)

        assert S.__persist__ == "memory"

    @pytest.mark.parametrize("persist", PERSISTS)
    def test_each_persist_accepted(self, persist: str) -> None:
        cls = type(
            f"S_{persist}",
            (ClientState,),
            {"__annotations__": {"x": int}, "x": field(default=0)},
            persist=persist,
        )
        assert cls.__persist__ == persist

    def test_invalid_persist_rejected(self) -> None:
        with pytest.raises(ValueError, match="Invalid persist"):

            class S(ClientState, persist="cosmic"):  # type: ignore[call-arg]
                x: int = field(default=0)

    def test_page_persist_rejected(self) -> None:
        # "page" was a V2 mode, removed — must now be rejected like any
        # other invalid value.
        with pytest.raises(ValueError, match="Invalid persist"):

            class S(ClientState, persist="page"):  # type: ignore[call-arg]
                x: int = field(default=0)


# ───────────────────────────────────────────────────────────────────────────
# Render-flag-aware attribute access
# ───────────────────────────────────────────────────────────────────────────


class TestAttributeAccess:
    def test_outside_render_returns_raw(self) -> None:
        class S(ClientState):
            x: int = field(default=42)

        s = S()
        # Outside the render scope : raw Python value.
        assert s.x == 42

    def test_inside_render_returns_binding(self) -> None:
        class S(ClientState):
            x: int = field(default=42)

        s = S()
        with rendering_scope():
            value = s.x
        assert isinstance(value, ClientBinding)
        assert value.class_name == "S"
        assert value.instance_key == "default"
        assert value.field_name == "x"
        assert value.value == 42

    def test_binding_carries_custom_key(self) -> None:
        class S(ClientState):
            x: int = field(default=0)

        s = S(key="alpha")
        with rendering_scope():
            b = s.x
        assert isinstance(b, ClientBinding)
        assert b.instance_key == "alpha"

    def test_methods_not_wrapped(self) -> None:
        class S(ClientState):
            x: int = field(default=0)

        s = S()
        with rendering_scope():
            # ``to_dict`` is a method, not a Field — must not become a binding.
            d = s.to_dict()
        assert isinstance(d, dict)

    def test_factory_defaults_resolve_inside_render(self) -> None:
        class S(ClientState):
            items: list[int] = field(default_factory=list)

        s = S()
        with rendering_scope():
            b = s.items
        assert isinstance(b, ClientBinding)
        # Factory was materialised on access — value is a list.
        assert b.value == []


# ───────────────────────────────────────────────────────────────────────────
# Path serialisation
# ───────────────────────────────────────────────────────────────────────────


class TestPaths:
    def _make_binding(self) -> ClientBinding:
        return ClientBinding(
            class_name="FilterState",
            instance_key="default",
            field_name="is_active",
            value=False,
        )

    def test_serialize_path_short_form(self) -> None:
        assert self._make_binding().serialize_path() == (
            "FilterState.default.is_active"
        )

    def test_binding_path_full_form(self) -> None:
        assert self._make_binding().binding_path() == (
            "$bz.state.FilterState.default.is_active"
        )


# ───────────────────────────────────────────────────────────────────────────
# Bool trap
# ───────────────────────────────────────────────────────────────────────────


class TestBoolTrap:
    def test_bool_raises(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="x", value=False
        )
        with pytest.raises(ReactivityError, match="boolean context"):
            bool(b)

    def test_if_raises(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="x", value=True
        )
        with pytest.raises(ReactivityError):
            if b:
                pass


# ───────────────────────────────────────────────────────────────────────────
# Comparison operators
# ───────────────────────────────────────────────────────────────────────────


class TestComparisons:
    def setup_method(self) -> None:
        self.b = ClientBinding(
            class_name="S",
            instance_key="default",
            field_name="count",
            value=0,
        )

    # Résultat PARENTHÉSÉ — cf. tests/consistency/test_client_expression_atomic.py.

    def test_eq_emits_strict_equal(self) -> None:
        expr = self.b == 5
        assert isinstance(expr, ClientExpression)
        assert expr.binding_path() == "($bz.state.S.default.count === 5)"

    def test_ne(self) -> None:
        assert (self.b != 5).binding_path() == "($bz.state.S.default.count !== 5)"

    def test_lt_le_gt_ge(self) -> None:
        assert (self.b < 5).binding_path() == "($bz.state.S.default.count < 5)"
        assert (self.b <= 5).binding_path() == "($bz.state.S.default.count <= 5)"
        assert (self.b > 5).binding_path() == "($bz.state.S.default.count > 5)"
        assert (self.b >= 5).binding_path() == "($bz.state.S.default.count >= 5)"

    def test_eq_with_string_quoting(self) -> None:
        b_str = ClientBinding(
            class_name="S", instance_key="default", field_name="name", value=""
        )
        expr = b_str == "alice"
        assert expr.binding_path() == '($bz.state.S.default.name === "alice")'


# ───────────────────────────────────────────────────────────────────────────
# Arithmetic operators
# ───────────────────────────────────────────────────────────────────────────


class TestArithmetic:
    def setup_method(self) -> None:
        self.b = ClientBinding(
            class_name="S",
            instance_key="default",
            field_name="n",
            value=0,
        )

    def test_add(self) -> None:
        assert (self.b + 1).binding_path() == "($bz.state.S.default.n + 1)"

    def test_radd(self) -> None:
        assert (1 + self.b).binding_path() == "(1 + $bz.state.S.default.n)"

    def test_sub_mul_div_mod(self) -> None:
        assert (self.b - 1).binding_path() == "($bz.state.S.default.n - 1)"
        assert (self.b * 2).binding_path() == "($bz.state.S.default.n * 2)"
        assert (self.b / 2).binding_path() == "($bz.state.S.default.n / 2)"
        # Python's modulo (the divisor's sign), not JS's ``%``.
        assert (self.b % 3).binding_path() == "$bz.py.mod($bz.state.S.default.n, 3)"

    def test_floordiv_uses_math_floor(self) -> None:
        # JS has no built-in integer division — emulate via Math.floor.
        assert (self.b // 2).binding_path() == (
            "Math.floor($bz.state.S.default.n / 2)"
        )

    def test_neg_abs_round(self) -> None:
        assert (-self.b).binding_path() == "(-$bz.state.S.default.n)"
        assert abs(self.b).binding_path() == "Math.abs($bz.state.S.default.n)"
        # Python's round: a tie goes to the even neighbour.
        assert round(self.b).binding_path() == "$bz.py.round($bz.state.S.default.n, 0)"
        assert round(self.b, 2).binding_path() == "$bz.py.round($bz.state.S.default.n, 2)"
        with pytest.raises(ReactivityError, match="an int from 0"):
            round(self.b, -1)


# ───────────────────────────────────────────────────────────────────────────
# Logical operators
# ───────────────────────────────────────────────────────────────────────────


class TestLogical:
    def setup_method(self) -> None:
        self.b = ClientBinding(
            class_name="S",
            instance_key="default",
            field_name="open",
            value=False,
        )

    def test_invert(self) -> None:
        assert (~self.b).binding_path() == "(!$bz.state.S.default.open)"

    def test_invert_of_a_comparison_negates_the_comparison(self) -> None:
        """Régression : ``!$n > 0`` se lit ``(!$n) > 0`` en JS.

        Prouvé sous node avec ``n = -1`` : la forme sans parenthèses rend
        ``false`` là où le sens voulu est ``true``. Divergence silencieuse.
        """
        n = ClientBinding(
            class_name="S", instance_key="default", field_name="n", value=0
        )
        assert (~(n > 0)).binding_path() == "(!($bz.state.S.default.n > 0))"

    def test_and(self) -> None:
        other = ClientBinding(
            class_name="T", instance_key="default", field_name="ready", value=True
        )
        result = self.b & other
        assert result.binding_path() == (
            "($bz.state.S.default.open && $bz.state.T.default.ready)"
        )

    def test_or(self) -> None:
        result = self.b | True
        assert result.binding_path() == "($bz.state.S.default.open || true)"


# ───────────────────────────────────────────────────────────────────────────
# Named accessors
# ───────────────────────────────────────────────────────────────────────────


class TestNamedAccessors:
    def test_eq_alias(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="x", value=0
        )
        assert b.eq(5).binding_path() == (b == 5).binding_path()

    def test_between(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="x", value=0
        )
        expr = b.between(0, 100)
        assert expr.binding_path() == (
            "($bz.state.S.default.x >= 0 && $bz.state.S.default.x <= 100)"
        )

    def test_length(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="items", value=[]
        )
        assert b.length().binding_path() == "$bz.py.len($bz.state.S.default.items)"

    def test_contains(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="tags", value=[]
        )
        assert b.contains("foo").binding_path() == (
            '$bz.py.contains($bz.state.S.default.tags, "foo")'
        )
        with pytest.raises(ReactivityError, match=r"x.contains\('foo'\)"):
            "foo" in b

    def test_not_alias(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="open", value=False
        )
        assert b.not_().binding_path() == (~b).binding_path()

    def test_then_else_ternary(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="count", value=0
        )
        expr = (b > 0).then_else("In cart", "Empty")
        assert expr.binding_path() == (
            '(($bz.state.S.default.count > 0) ? "In cart" : "Empty")'
        )

    def test_format_parses_the_spec_on_the_server(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="price", value=0
        )
        assert b.format(",.2f").binding_path() == (
            '$bz.py.format($bz.state.S.default.price, "f", 2, true, false)'
        )
        assert b.format("d").binding_path().endswith('"d", 0, false, false)')
        assert b.format("+.1%").binding_path().endswith('"%", 1, false, true)')
        assert b.format("f").binding_path().endswith('"f", 6, false, false)')

    @pytest.mark.parametrize("spec", [".2", ",", "x", ".2d", "e", ">10.2f", 2])
    def test_format_refuses_a_spec_it_cannot_mirror(self, spec: object) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="price", value=0
        )
        with pytest.raises(ReactivityError, match="supported"):
            b.format(spec)  # type: ignore[arg-type]

    def test_text_methods(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="s", value=""
        )
        p = "$bz.state.S.default.s"
        assert b.strip().binding_path() == f"$bz.py.strip({p})"
        assert b.lower().binding_path() == f"$bz.py.lower({p})"
        assert b.upper().binding_path() == f"$bz.py.upper({p})"
        assert b.startswith("Re:").binding_path() == f'$bz.py.startswith({p}, "Re:")'
        assert b.endswith("?").binding_path() == f'$bz.py.endswith({p}, "?")'
        assert b.replace("-", " ").binding_path() == f'$bz.py.replace({p}, "-", " ")'
        with pytest.raises(ReactivityError, match="takes a text"):
            b.startswith(3)  # type: ignore[arg-type]

    def test_indexing_and_slicing(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="s", value=""
        )
        p = "$bz.state.S.default.s"
        assert b[-1].binding_path() == f"$bz.py.item({p}, -1)"
        assert b["key"].binding_path() == f'$bz.py.item({p}, "key")'
        assert b[:3].binding_path() == f"$bz.py.slice({p}, null, 3)"
        assert b[1:-1].binding_path() == f"$bz.py.slice({p}, 1, -1)"
        with pytest.raises(ReactivityError, match="without a step"):
            b[::2]
        with pytest.raises(TypeError, match="not iterable"):
            list(b)

    def test_lookup(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="s", value=""
        )
        assert b.lookup({"open": "Open", 1: None}, "?").binding_path() == (
            '$bz.py.lookup($bz.state.S.default.s, [["open", "Open"], [1, null]], "?")'
        )
        with pytest.raises(ReactivityError, match="not a text, a number or None"):
            b.lookup({True: "yes"})
        with pytest.raises(ReactivityError, match="dict literal"):
            b.lookup([("a", 1)])  # type: ignore[arg-type]

    def test_a_renamed_method_says_what_to_write(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="s", value=[]
        )
        with pytest.raises(AttributeError, match=r"\.append\(item\)"):
            b.push(1)
        with pytest.raises(AttributeError, match=r'\.format\("\.2f"\)'):
            b.to_fixed(2)
        with pytest.raises(AttributeError, match="no attribute 'nope'"):
            b.nope


# ───────────────────────────────────────────────────────────────────────────
# Mutation helpers
# ───────────────────────────────────────────────────────────────────────────


class TestMutationHelpers:
    def setup_method(self) -> None:
        self.b = ClientBinding(
            class_name="S",
            instance_key="default",
            field_name="x",
            value=0,
        )

    def test_toggle(self) -> None:
        assert self.b.toggle() == (
            "$bz.state.S.default.x = !$bz.state.S.default.x"
        )

    def test_increment_default(self) -> None:
        assert self.b.increment() == "$bz.state.S.default.x += 1"

    def test_increment_by(self) -> None:
        assert self.b.increment(5) == "$bz.state.S.default.x += 5"

    def test_decrement(self) -> None:
        assert self.b.decrement() == "$bz.state.S.default.x -= 1"

    def test_set_int(self) -> None:
        assert self.b.set(10) == "$bz.state.S.default.x = 10"

    def test_set_string_quotes(self) -> None:
        assert self.b.set("hello") == '$bz.state.S.default.x = "hello"'

    def test_list_writes(self) -> None:
        # Reassign with a fresh array (NOT in-place ``.push()``) — V3
        # signals are identity-compared, so a mutation would never fire.
        tags = ClientBinding(
            class_name="S", instance_key="default", field_name="t", value=[]
        )
        p = "$bz.state.S.default.t"
        assert tags.append(42) == f"{p} = [...({p} || []), 42]"
        assert tags.remove("a") == f'{p} = $bz.py.removed({p}, "a")'
        assert tags.toggle("urgent") == f'{p} = $bz.py.toggled({p}, "urgent")'

    def test_a_list_write_on_a_scalar_is_refused(self) -> None:
        for write in (lambda: self.b.append(1), lambda: self.b.remove(1),
                      lambda: self.b.toggle(1)):
            with pytest.raises(ReactivityError, match="writes a list"):
                write()

    def test_toggle_without_an_item_on_a_list_is_refused(self) -> None:
        tags = ClientBinding(
            class_name="S", instance_key="default", field_name="t", value=[]
        )
        with pytest.raises(ReactivityError, match=r"toggle\(item\)"):
            tags.toggle()

    def test_set_takes_an_expression(self) -> None:
        assert self.b.set(self.b.strip()) == (
            "$bz.state.S.default.x = $bz.py.strip($bz.state.S.default.x)"
        )

    def test_clear(self) -> None:
        assert self.b.clear() == "$bz.state.S.default.x = []"


# ───────────────────────────────────────────────────────────────────────────
# ClientExpression — composability
# ───────────────────────────────────────────────────────────────────────────


class TestClientExpression:
    def test_constructed_from_binding(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="x", value=0
        )
        expr = b == 5
        assert isinstance(expr, ClientExpression)
        assert isinstance(expr, ClientBinding)  # subclass

    def test_chained_operators(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="x", value=0
        )
        expr = (b > 0) & (b < 10)
        # Combine two ClientExpressions via &. Chaque comparaison porte
        # ses propres parenthèses (atomicité), le `&&` ajoute les siennes.
        assert expr.binding_path() == (
            "(($bz.state.S.default.x > 0) && ($bz.state.S.default.x < 10))"
        )

    def test_bool_trap_inherited(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="x", value=0
        )
        expr = b == 5
        with pytest.raises(ReactivityError):
            bool(expr)


# ───────────────────────────────────────────────────────────────────────────
# _to_js — JS literal conversion
# ───────────────────────────────────────────────────────────────────────────


class TestToJs:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (None, "null"),
            (True, "true"),
            (False, "false"),
            (42, "42"),
            (3.14, "3.14"),
            ("hello", '"hello"'),
            ([1, 2, 3], "[1, 2, 3]"),
            ({"a": 1}, '{"a": 1}'),
        ],
    )
    def test_primitives(self, value: object, expected: str) -> None:
        assert _to_js(value) == expected

    def test_string_with_quotes_escaped(self) -> None:
        # JSON encoding handles escaping properly.
        assert _to_js('say "hi"') == '"say \\"hi\\""'

    def test_binding_inlined(self) -> None:
        b = ClientBinding(
            class_name="S", instance_key="default", field_name="x", value=0
        )
        assert _to_js(b) == "$bz.state.S.default.x"

    def test_unsupported_type_raises(self) -> None:
        class Custom:
            pass

        with pytest.raises(TypeError):
            _to_js(Custom())
