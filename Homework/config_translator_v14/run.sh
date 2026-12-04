#!/usr/bin/env bash
set -e

cd "$(dirname "$0")" || exit 1

if command -v python3 &>/dev/null && python3 -V &>/dev/null; then
    PY="python3"
elif command -v python &>/dev/null; then
    PY="python"
elif command -v py &>/dev/null; then
    PY="py"
else
    echo "Ошибка: интерпретатор Python не найден."
    exit 1
fi

echo "[1/3] Установка зависимостей (Lark)..."
$PY -m pip install -q -r requirements.txt

echo "[2/3] Запуск пакета модульных тестов..."
$PY -m unittest discover -s tests

echo "[3/3] Трансляция примеров из трех предметных областей..."
$PY src/translator.py -o web_server.xml < examples/web_server.cfg
$PY src/translator.py -o game_engine.xml < examples/game_engine.cfg
$PY src/translator.py -o iot_telemetry.xml < examples/iot_telemetry.cfg

echo "Готово. Примеры успешно переведены в XML."