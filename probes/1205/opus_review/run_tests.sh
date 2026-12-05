#!/bin/sh
# Все тесты одной командой: sh run_tests.sh  (или с аргументом — имя модуля/теста, напр. test_graph_spec.ZeroOk)
cd "$(dirname "$0")/tests" && PYTHONDONTWRITEBYTECODE=1 exec python3 -W ignore::ResourceWarning -m unittest ${1:-discover -s . -p "test_*.py"} -v
