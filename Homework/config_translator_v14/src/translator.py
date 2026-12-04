"""CLI-транслятор учебного конфигурационного языка в XML (Вариант 14)."""

import argparse
import math
import operator
import sys
from xml.dom import minidom
from xml.etree import ElementTree as xml_tree

from lark import Lark, Token, Transformer, UnexpectedInput

ZERO_VAL = 0
SINGLE_ITEM = 1
BINARY_ARITY = 2
SLICE_OFFSET = 2
EXIT_ERROR = 1

GRAMMAR = r"""
start: item*

?item: const_decl
     | value

const_decl: "var" NAME value

?value: NUMBER
      | STRING
      | array
      | const_expr

array: "(" [value ("," value)* ","?] ")"

const_expr: "$" expr_token+ "$"

?expr_token: NUMBER
           | STRING
           | NAME
           | array
           | OP_ADD
           | OP_SUB
           | OP_MUL
           | OP_DIV
           | FUNC_SQRT

OP_ADD: "+"
OP_SUB: "-"
OP_MUL: "*"
OP_DIV: "/"
FUNC_SQRT: "sqrt()" | "sqrt"

NUMBER: /[+-]?\d+/
STRING: /\[\[[\s\S]*?\]\]/
NAME: /[_A-Z][_a-zA-Z0-9]*/

SINGLE_COMMENT: /\\[^\n]*/
MULTI_COMMENT: /\{[\s\S]*?\}/

%import common.WS
%ignore WS
%ignore SINGLE_COMMENT
%ignore MULTI_COMMENT
"""

BINARY_OPS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
}


class TranslationError(Exception):
    """Исключение при синтаксической или семантической ошибке трансляции."""


def _normalize_number(value: float) -> int | float:
    """Преобразование целого вещественного числа к типу int."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _ensure_number(value: object, op_name: str) -> int | float:
    """Проверка, что операнд является числом."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TranslationError(
            f"Операция '{op_name}' применима только к числам."
        )
    return value


def _apply_binary_op(stack: list[object], op_name: str) -> None:
    """Выполнение бинарной арифметической операции над вершиной стека."""
    if len(stack) < BINARY_ARITY:
        raise TranslationError(
            f"Недостаточно операндов для операции '{op_name}'."
        )
    right = _ensure_number(stack.pop(), op_name)
    left = _ensure_number(stack.pop(), op_name)
    if op_name == "/" and right == ZERO_VAL:
        raise TranslationError("Деление на ноль в константном выражении.")
    result = BINARY_OPS[op_name](left, right)
    stack.append(_normalize_number(result))


def _apply_sqrt(stack: list[object]) -> None:
    """Вычисление квадратного корня для верхнего элемента стека."""
    if len(stack) < SINGLE_ITEM:
        raise TranslationError("Недостаточно операндов для функции sqrt().")
    operand = _ensure_number(stack.pop(), "sqrt()")
    if operand < ZERO_VAL:
        raise TranslationError(
            "Извлечение квадратного корня из отрицательного числа."
        )
    stack.append(_normalize_number(math.sqrt(operand)))


class ConfigTransformer(Transformer):
    """Трансформер дерева разбора Lark в структуры данных конфигурации."""

    def __init__(self) -> None:
        """Инициализация таблицы констант и списка корневых значений."""
        super().__init__()
        self.constants: dict[str, object] = {}
        self.values: list[object] = []

    def start(self, items: list[object]) -> tuple[dict[str, object], list[object]]:
        """Сбор итоговых констант и значений верхнего уровня."""
        for item in items:
            if not (isinstance(item, tuple) and item[:SINGLE_ITEM] == ("decl",)):
                self.values.append(item)
        return self.constants, self.values

    def const_decl(self, items: list[object]) -> tuple[str, str]:
        """Обработка объявления константы вида 'var ИМЯ значение'."""
        _, name = items[ZERO_VAL]
        val = items[SINGLE_ITEM]
        self.constants[name] = val
        return ("decl", name)

    def array(self, items: list[object]) -> list[object]:
        """Преобразование элементов массива в список Python."""
        return list(items)

    def number(self, token: Token) -> int:
        """Преобразование числового токена в целое число."""
        return int(str(token))

    def string(self, token: Token) -> str:
        """Извлечение текста строки из обрамления [[...]]."""
        raw = str(token)
        return raw[SLICE_OFFSET:-SLICE_OFFSET]

    def name(self, token: Token) -> tuple[str, str]:
        """Упаковка идентификатора имени для последующего разрешения."""
        return ("name", str(token))

    def _resolve_operand(self, token: object) -> object:
        """Разрешение значения операнда (константы или литерала)."""
        if isinstance(token, tuple) and token[:SINGLE_ITEM] == ("name",):
            const_name = token[SINGLE_ITEM]
            if const_name not in self.constants:
                raise TranslationError(
                    f"Неизвестная константа: '{const_name}'."
                )
            return self.constants[const_name]
        return token

    def const_expr(self, tokens: list[object]) -> object:
        """Вычисление постфиксного константного выражения в стеке."""
        stack: list[object] = []
        for tok in tokens:
            if isinstance(tok, Token) and tok.type == "FUNC_SQRT":
                _apply_sqrt(stack)
            elif isinstance(tok, Token) and str(tok) in BINARY_OPS:
                _apply_binary_op(stack, str(tok))
            else:
                stack.append(self._resolve_operand(tok))

        if len(stack) != SINGLE_ITEM:
            raise TranslationError(
                "Некорректное постфиксное выражение: неверный баланс стека."
            )
        return stack[ZERO_VAL]


PARSER = Lark(GRAMMAR, parser="earley", start="start")


def _append_value_xml(parent: xml_tree.Element, value: object) -> None:
    """Рекурсивное добавление типизированного значения в XML-дерево."""
    if isinstance(value, list):
        arr_elem = xml_tree.SubElement(parent, "array")
        for item in value:
            _append_value_xml(arr_elem, item)
    elif isinstance(value, str):
        str_elem = xml_tree.SubElement(parent, "string")
        str_elem.text = value
    else:
        num_elem = xml_tree.SubElement(parent, "number")
        num_elem.text = str(value)


def build_xml_document(
    constants: dict[str, object], values: list[object]
) -> str:
    """Формирование отформатированного XML-документа из данных."""
    root = xml_tree.Element("config")
    if constants:
        consts_elem = xml_tree.SubElement(root, "constants")
        for name, val in constants.items():
            item_elem = xml_tree.SubElement(
                consts_elem, "constant", {"name": name}
            )
            _append_value_xml(item_elem, val)

    if values:
        vals_elem = xml_tree.SubElement(root, "values")
        for val in values:
            _append_value_xml(vals_elem, val)

    raw_bytes = xml_tree.tostring(root, encoding="utf-8")
    parsed = minidom.parseString(raw_bytes)
    return parsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")


def translate_config(source_text: str) -> str:
    """Синтаксический разбор и трансляция входного текста в XML."""
    try:
        tree = PARSER.parse(source_text)
    except UnexpectedInput as err:
        raise TranslationError(
            f"Синтаксическая ошибка (строка {err.line}, "
            f"столбец {err.column})."
        ) from err

    transformer = ConfigTransformer()
    constants, values = transformer.transform(tree)
    return build_xml_document(constants, values)


def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Разбор аргументов командной строки транслятора."""
    parser = argparse.ArgumentParser(
        description="Транслятор учебного конфигурационного языка в XML."
    )
    parser.add_argument(
        "-o",
        "--output",
        required=True,
        help="Путь к выходному XML-файлу.",
    )
    return parser.parse_args(argv)


def main() -> None:
    """Точка входа CLI-инструмента трансляции конфигурации."""
    args = parse_cli_args()
    source_text = sys.stdin.read()

    try:
        xml_output = translate_config(source_text)
    except TranslationError as err:
        print(f"Ошибка трансляции: {err}", file=sys.stderr)
        sys.exit(EXIT_ERROR)

    with open(args.output, "w", encoding="utf-8") as out_file:
        out_file.write(xml_output)


if __name__ == "__main__":
    main()