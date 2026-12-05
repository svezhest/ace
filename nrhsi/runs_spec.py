"""Описание программы runs для ролей — из самой программы (nrhsi/bin/runs), одно место (автор 06.12: «сам код был в одном
месте, и из этого же места генерировалась спека для help и для тул коллов. так мы защитимся от ошибок при копировании»).
Здесь только загрузка: схема инструмента, строка системного промпта, кусок README, вид вызова и команды — её функции.
Вызов инструмента исполняется той же программой и тем же путём, что bash: команда `runs --call '<аргументы JSON>'`."""
import importlib.machinery
import importlib.util
import json
import os
import shlex

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin", "runs")
_loader = importlib.machinery.SourceFileLoader("nrhsi_runs_program", _PATH)
_prog = importlib.util.module_from_spec(importlib.util.spec_from_loader("nrhsi_runs_program", _loader))
_loader.exec_module(_prog)

tool_schema, prompt_line, readme, help_text = _prog.tool_schema, _prog.prompt_line, _prog.readme, _prog.help_text
call_line, cli_line = _prog.call_line, _prog.cli_line


def command(args):
    """Аргументы вызова инструмента -> команда песочницы. Проверку аргументов делает сама программа."""
    return "runs --call " + shlex.quote(json.dumps(args, ensure_ascii=False))
