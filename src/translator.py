"""Parser and evaluator for the educational configuration language (Variant 6).

The syntax is parsed with Lark, a dedicated parsing library.  The translator
accepts one or more root values; several root values become a JSON array.
Compile-time definitions are available to later expressions and values.
"""

from __future__ import annotations

import math
import operator
from dataclasses import dataclass
from typing import Any

from lark import Lark, Transformer, UnexpectedInput, v_args


GRAMMAR = r"""
start: item*

?item: const_def
     | value

const_def: "def" NAME ":=" value ";"

?value: SIGNED_INT          -> number
      | STRING              -> string
      | array
      | expression

array: "(" "list" value* ")"

expression: "$" expr_part+ "$"
?expr_part: SIGNED_INT      -> number
          | NAME            -> variable
          | "+"              -> plus
          | "-"              -> minus
          | "*"              -> multiply
          | "sqrt()"          -> sqrt_fn
          | "print()"         -> print_fn

NAME: /[A-Z]+/
SIGNED_INT: /[+-]?\d+/
STRING: /\[\[[\s\S]*?\]\]/

%import common.WS
%ignore WS
COMMENT: /\{[\s\S]*?\}/
%ignore COMMENT
"""

_parser = Lark(GRAMMAR, parser="lalr", lexer="contextual")

BINARY_OPERANDS = 2
UNARY_OPERANDS = 1
STRING_DELIMITER_LEN = 2

_OPERATIONS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
}


class TranslationError(Exception):
    """Raised for syntax and semantic errors in the source language."""


@dataclass
class Variable:
    name: str


@dataclass
class Operator:
    name: str


@dataclass
class Function:
    name: str


@v_args(inline=True)
class BuildTree(Transformer):
    def number(self, token):
        return int(str(token))

    def string(self, token):
        raw = str(token)
        return raw[STRING_DELIMITER_LEN:-STRING_DELIMITER_LEN]

    def variable(self, token):
        return Variable(str(token))

    def plus(self):
        return Operator("+")

    def minus(self):
        return Operator("-")

    def multiply(self):
        return Operator("*")

    def sqrt_fn(self):
        return Function("sqrt")

    def print_fn(self):
        return Function("print")

    def array(self, *values):
        return list(values)

    def expression(self, *parts):
        return ("expression", list(parts))

    def const_def(self, name, value):
        return ("definition", str(name), value)

    def start(self, *items):
        return list(items)


def _is_number(value: Any) -> bool:
    """Return True if the value is an int or a float."""
    return isinstance(value, (int, float))


def _apply_variable(
    part: Variable, stack: list[Any], constants: dict[str, Any]
) -> None:
    """Push the value of a named constant onto the stack."""
    if part.name not in constants:
        raise TranslationError(
            f"Неизвестная константа {part.name!r} в выражении."
        )
    stack.append(constants[part.name])


def _apply_operator(part: Operator, stack: list[Any]) -> None:
    """Apply a binary arithmetic operator to the two top stack values."""
    if len(stack) < BINARY_OPERANDS:
        raise TranslationError(
            f"Недостаточно операндов для операции {part.name!r}."
        )
    right = stack.pop()
    left = stack.pop()
    if not (_is_number(left) and _is_number(right)):
        raise TranslationError("Арифметические операции требуют числа.")
    stack.append(_OPERATIONS[part.name](left, right))


def _apply_function(part: Function, stack: list[Any]) -> None:
    """Apply sqrt() or print() to the top stack value.

    print() is an identity function in the translator: its result
    remains part of the expression and of the JSON document.
    """
    if len(stack) < UNARY_OPERANDS:
        raise TranslationError(
            f"Для функции {part.name}() отсутствует аргумент."
        )
    argument = stack.pop()
    if part.name == "sqrt":
        if not _is_number(argument) or argument < 0:
            raise TranslationError(
                "sqrt() требует неотрицательное число."
            )
        argument = math.sqrt(argument)
    stack.append(argument)


def _evaluate_expression(parts: list[Any], constants: dict[str, Any]) -> Any:
    """Evaluate a postfix expression and return its single result."""
    stack: list[Any] = []
    for part in parts:
        if isinstance(part, Variable):
            _apply_variable(part, stack, constants)
        elif isinstance(part, Operator):
            _apply_operator(part, stack)
        elif isinstance(part, Function):
            _apply_function(part, stack)
        else:
            stack.append(part)

    if len(stack) != 1:
        raise TranslationError(
            "Постфиксное выражение должно оставлять ровно одно значение."
        )
    return stack[0]


def _resolve(value: Any, constants: dict[str, Any]) -> Any:
    """Recursively evaluate expressions inside a parsed value."""
    if isinstance(value, tuple) and value and value[0] == "expression":
        return _evaluate_expression(value[1], constants)
    if isinstance(value, list):
        return [_resolve(item, constants) for item in value]
    return value


def _parse(source: str) -> list[Any]:
    """Parse source text into a list of top-level items."""
    try:
        tree = _parser.parse(source)
        return BuildTree().transform(tree)
    except UnexpectedInput as exc:
        context = exc.get_context(source, span=35)
        raise TranslationError(
            f"Синтаксическая ошибка около строки {exc.line}, "
            f"столбца {exc.column}:\n{context}"
        ) from exc
    except TranslationError:
        raise
    except Exception as exc:
        raise TranslationError(
            f"Не удалось разобрать входной текст: {exc}"
        ) from exc


def _collect_values(items: list[Any]) -> list[Any]:
    """Register constant definitions and return the resolved root values."""
    constants: dict[str, Any] = {}
    output_values: list[Any] = []
    for item in items:
        if isinstance(item, tuple) and item and item[0] == "definition":
            _, name, value = item
            if name in constants:
                raise TranslationError(
                    f"Константа {name!r} объявлена повторно."
                )
            constants[name] = _resolve(value, constants)
        else:
            output_values.append(_resolve(item, constants))
    return output_values


def translate(source: str) -> Any:
    """Parse source text and return its JSON-compatible Python value."""
    output_values = _collect_values(_parse(source))
    if not output_values:
        raise TranslationError("Входной текст не содержит значения для JSON.")
    if len(output_values) == 1:
        return output_values[0]
    return output_values
