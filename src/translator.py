"""Parser and evaluator for the educational configuration language (Variant 6).

The syntax is parsed with Lark, a dedicated parsing library.  The translator
accepts one or more root values; several root values become a JSON array.
Compile-time definitions are available to later expressions and values.
"""

from __future__ import annotations

import math
import re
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
        return raw[2:-2]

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


def _evaluate_expression(parts: list[Any], constants: dict[str, Any]) -> Any:
    stack: list[Any] = []
    for part in parts:
        if isinstance(part, Variable):
            if part.name not in constants:
                raise TranslationError(
                    f"Неизвестная константа {part.name!r} в выражении."
                )
            stack.append(constants[part.name])
        elif isinstance(part, Operator):
            if len(stack) < 2:
                raise TranslationError(
                    f"Недостаточно операндов для операции {part.name!r}."
                )
            right = stack.pop()
            left = stack.pop()
            if not isinstance(left, (int, float)) or not isinstance(
                right, (int, float)
            ):
                raise TranslationError("Арифметические операции требуют числа.")
            if part.name == "+":
                stack.append(left + right)
            elif part.name == "-":
                stack.append(left - right)
            else:
                stack.append(left * right)
        elif isinstance(part, Function):
            if not stack:
                raise TranslationError(
                    f"Для функции {part.name}() отсутствует аргумент."
                )
            argument = stack.pop()
            if part.name == "sqrt":
                if not isinstance(argument, (int, float)) or argument < 0:
                    raise TranslationError("sqrt() требует неотрицательное число.")
                stack.append(math.sqrt(argument))
            else:
                # print() is an identity function in the translator: its
                # result remains part of the expression and JSON document.
                stack.append(str(argument))
        else:
            stack.append(part)

    if len(stack) != 1:
        raise TranslationError(
            "Постфиксное выражение должно оставлять ровно одно значение."
        )
    return stack[0]


def _resolve(value: Any, constants: dict[str, Any]) -> Any:
    if isinstance(value, tuple) and value and value[0] == "expression":
        return _evaluate_expression(value[1], constants)
    if isinstance(value, list):
        return [_resolve(item, constants) for item in value]
    return value


def translate(source: str) -> Any:
    """Parse source text and return its JSON-compatible Python value."""
    try:
        tree = _parser.parse(source)
        items = BuildTree().transform(tree)
    except UnexpectedInput as exc:
        context = exc.get_context(source, span=35)
        raise TranslationError(
            f"Синтаксическая ошибка около строки {exc.line}, "
            f"столбца {exc.column}:\n{context}"
        ) from exc
    except Exception as exc:
        if isinstance(exc, TranslationError):
            raise
        raise TranslationError(f"Не удалось разобрать входной текст: {exc}") from exc

    constants: dict[str, Any] = {}
    output_values: list[Any] = []
    for item in items:
        if isinstance(item, tuple) and item and item[0] == "definition":
            _, name, value = item
            if name in constants:
                raise TranslationError(f"Константа {name!r} объявлена повторно.")
            constants[name] = _resolve(value, constants)
        else:
            output_values.append(_resolve(item, constants))

    if not output_values:
        raise TranslationError("Входной текст не содержит значения для JSON.")
    if len(output_values) == 1:
        return output_values[0]
    return output_values
