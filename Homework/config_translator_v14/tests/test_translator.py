"""Модульные тесты для транслятора конфигурационного языка (Вариант 14)."""

import os
import sys
import unittest
from xml.etree import ElementTree as xml_tree

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.translator import TranslationError, translate_config


class TestLanguageConstructs(unittest.TestCase):
    """Тестирование базовых конструкций учебного языка."""

    def test_comments_and_numbers(self) -> None:
        """Проверка однострочных, многострочных комментариев и чисел."""
        text = (
            "\\ однострочный комментарий\n"
            "{\nмногострочный\nкомментарий\n}\n"
            "var POS +42\n"
            "var NEG -15\n"
            "0\n"
        )
        xml_str = translate_config(text)
        root = xml_tree.fromstring(xml_str)
        nums = [el.text for el in root.findall(".//number")]
        self.assertEqual(nums, ["42", "-15", "0"])

    def test_strings_and_nested_arrays(self) -> None:
        """Проверка строк [[...]] и вложенных массивов."""
        text = "( [[Привет, мир!]], ( 1, -2, ( [[вложенный]], 3 ) ) )"
        xml_str = translate_config(text)
        root = xml_tree.fromstring(xml_str)
        arrays = root.findall(".//array")
        strings = [el.text for el in root.findall(".//string")]
        self.assertEqual(len(arrays), 3)
        self.assertEqual(strings, ["Привет, мир!", "вложенный"])

    def test_postfix_arithmetic_operations(self) -> None:
        """Проверка операций +, -, *, / в постфиксной форме."""
        text = (
            "var A 10\n"
            "var B 4\n"
            "var ADD_RES $A B +$\n"
            "var SUB_RES $A B -$\n"
            "var MUL_RES $A B *$\n"
            "var DIV_RES $A 2 /$\n"
            "( $ADD_RES$, $SUB_RES$, $MUL_RES$, $DIV_RES$ )\n"
        )
        xml_str = translate_config(text)
        root = xml_tree.fromstring(xml_str)
        val_nums = [
            el.text for el in root.findall("./values/array/number")
        ]
        self.assertEqual(val_nums, ["14", "6", "40", "5"])

    def test_postfix_sqrt_function(self) -> None:
        """Проверка вычисления функции sqrt() в постфиксном выражении."""
        text = (
            "var VAL 81\n"
            "var ROOT $VAL sqrt()$\n"
            "$ROOT 1 +$\n"
        )
        xml_str = translate_config(text)
        root = xml_tree.fromstring(xml_str)
        result = root.find("./values/number")
        self.assertIsNotNone(result)
        self.assertEqual(result.text, "10")


class TestErrorHandlingAndExamples(unittest.TestCase):
    """Тестирование обработки ошибок и примеров предметных областей."""

    def test_syntax_error_detection(self) -> None:
        """Проверка выдачи ошибки при некорректном синтаксисе."""
        with self.assertRaises(TranslationError):
            translate_config("var bad_lowercase_name 123")

    def test_undefined_constant_error(self) -> None:
        """Проверка ошибки при обращении к необъявленной константе."""
        with self.assertRaises(TranslationError):
            translate_config("$UNKNOWN_CONST 1 +$")

    def test_division_by_zero_and_negative_sqrt(self) -> None:
        """Проверка ошибок деления на ноль и корня из отрицательного."""
        with self.assertRaises(TranslationError):
            translate_config("$10 0 /$")
        with self.assertRaises(TranslationError):
            translate_config("$-9 sqrt()$")

    def test_domain_examples_files(self) -> None:
        """Проверка корректной трансляции всех трех примеров из examples."""
        examples_dir = os.path.join(PROJECT_ROOT, "examples")
        files = ["web_server.cfg", "game_engine.cfg", "iot_telemetry.cfg"]
        for fname in files:
            fpath = os.path.join(examples_dir, fname)
            with open(fpath, "r", encoding="utf-8") as cfg_file:
                xml_str = translate_config(cfg_file.read())
            root = xml_tree.fromstring(xml_str)
            self.assertEqual(root.tag, "config")


if __name__ == "__main__":
    unittest.main()