"""Разбор команды до запуска: белый список, запись, heredoc python3, тексты отказов."""
import os
import re
import shlex
import shutil

from . import cfg as C
from . import prompt as P


class _Deny(Exception):
    pass


# 01.12 (BR9): «the directory is read-only» 9B читала как «только /tmp» и писала в рабочую папку (2 из 10)
READONLY_MSG_BASE = ("nothing can be written anywhere here, neither in the working directory nor in /tmp; "
                     "print results to stdout instead and narrow them with grep, head or sed -n")


def readonly_msg():
    """31.10 (SCRATCH): писать можно только в scratch/."""
    if C.SCRATCH:
        return (f"only {C.SCRATCH_DIR}/ can be written (> {C.SCRATCH_DIR}/NAME, or from python3); everything else is "
                "read-only and there is no /tmp")
    return READONLY_MSG_BASE


HD_OP_RE = re.compile(r"<<(-?)[ \t]*(?:'([A-Za-z_][\w.-]*)'|\"([A-Za-z_][\w.-]*)\"|(\\?)([A-Za-z_][\w.-]*))")
HD_VAR = "__H"
HEREDOC_MSG = "here-documents (<<) are not supported here"


def lift_heredocs(cmd):
    """31.10 (PYTHON): here-documents в любом месте командной строки верхнего уровня. Разбор находит каждое <<WORD
    и его тело (строки после конца строки команды до строки WORD; <<- — без ведущих табуляций; строки WORD нет —
    до конца). Тело вынимается из команды: на месте <<WORD — < <(printf '%s\\n' "$__Hk") (тело — в переменной окружения __Hk), пустое
    тело — </dev/null. (Не <<<: here-string bash пишет во временный файл, а /tmp закрыт.) bash тела не видит, остаток команды проверяется как обычно.
    -> (команда без тел, {имя: тело}) или _Deny."""
    if "<<" not in cmd:
        return cmd, {}
    hd = {"ops": [], "cuts": [], "pending": [], "texts": {}}
    _scan(cmd, 0, None, [], [], None, hd=hd)
    if hd["pending"]:
        _bodies(cmd, len(cmd), hd)
    if not hd["ops"]:
        return cmd, {}
    rep = [(a, b, (f"< <(printf '%s\\n' \"${HD_VAR}{k}\")" if hd["texts"][k] is not None else "</dev/null"))
           for a, b, k in hd["ops"]] + [(a, b, "") for a, b in hd["cuts"]]
    out, j = [], 0
    for a, b, t in sorted(rep):
        out.append(cmd[j:a] + t)
        j = b
    out.append(cmd[j:])
    env = {f"{HD_VAR}{k}": v for k, v in hd["texts"].items() if v is not None}
    return "".join(out), env


def _bodies(s, j, hd):
    """Тела ожидающих here-documents с позиции j (начало строки после команды) -> позиция после последнего тела."""
    for word, tabs, quoted, k in hd["pending"]:
        lines = []
        while j < len(s):
            e = s.find("\n", j)
            e = len(s) if e < 0 else e
            x = s[j:e].lstrip("\t") if tabs else s[j:e]
            j = e + 1
            if x.rstrip() == word:
                break
            lines.append(x)
        body = "\n".join(lines) if lines else None
        if body is not None and not quoted and re.search(r"[$`\\]", body):
            raise _Deny(f"the here-document delimiter {word} is unquoted, so bash would expand $, ` and \\ in its text; "
                        f"quote it: <<'{word}'")
        hd["texts"][k] = body
    hd["pending"] = []
    return min(j, len(s))


NO_SUBST_MSG = ("command substitution inside ${...} or $((...)) is not supported; "
                "assign it to a variable first: v=$(...)")


def _in_scratch(target):
    """Цель перенаправления — путь внутрь scratch/: относительный (из корня или через ..) или от «/» вида
    (01.12, BR9: «/» — корень вида, /scratch/x — тот же scratch/x; bash получит "$__R"/scratch/x)."""
    t = target.strip("'\"")
    if not t or "$" in t or "`" in t:
        return False
    if t.startswith("/"):
        parts = os.path.normpath(t).split("/")[1:]
        return len(parts) >= 2 and parts[0] == C.SCRATCH_DIR
    parts = os.path.normpath(t).split("/")
    while parts and parts[0] == "..":
        parts = parts[1:]
    return len(parts) >= 2 and parts[0] == C.SCRATCH_DIR


def _cmd_pos(cur):
    """Начало простой команды: до сих пор в ней только ключевые слова (if, while, do, ! ...)."""
    return all(w in C.KEYWORDS for w in "".join(cur).split())


WORD_END = " \t\n;|&()<>"


def _word_at(s, i, w):
    """В s[i:] стоит отдельное слово w."""
    return (s.startswith(w, i) and (i + len(w) == len(s) or s[i + len(w)] in WORD_END)
            and (i == 0 or s[i - 1] in WORD_END))


FN_RE = re.compile(r"function[ \t]+([A-Za-z_]\w*)(?:[ \t]*\([ \t]*\))?|([A-Za-z_]\w*)[ \t]*\([ \t]*\)")
# встроенные команды и ключевые слова bash 3.2: имя функции не может их подменять
SHELL_NAMES = set("""alias bg bind break builtin caller case cd command compgen complete continue declare dirs disown do
done echo elif else enable esac eval exec exit export false fc fg fi for function getopts hash help history if in jobs
kill let local logout popd printf pushd pwd read readonly return select set shift shopt source suspend test then time
times trap true type typeset ulimit umask unalias unset until wait while""".split()) | {".", ":", "[", "[[", "]]", "{", "}", "!"}


def _fn_name_err(name):
    """01.12 (BR9): своя функция в команде разрешена, если её имя не подменяет программу или команду оболочки:
    иначе вызов «name» при неисполненном определении (if false; then perl(){ :; }; fi; perl …) обошёл бы белый список."""
    if name in ("report", "finish"):
        return (f"'{name}' is a separate tool, not a shell command: call the {name} tool directly instead of bash"
                + (", e.g. " + P.REPORT_EXAMPLE if name == "report" else "") + ".")
    if (name in C.ALLOWED or name in C.WRITE_PROGS or name in SHELL_NAMES
            or shutil.which(name, path=f"{C.BIN}:/usr/bin:/bin")):
        return (f"a function cannot be named '{name}' here: that name is already a program or a shell command; "
                "choose another name")
    return None


def _pattern_end(s, i):
    """Шаблон ветки case с позиции i (необязательная '(' в начале) -> индекс после ')'. Подстановку внутри не пускаем."""
    if s[i] == "(":
        i += 1
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
        elif c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                raise _Deny("unbalanced quotes")
            i = j + 1
        elif c == '"':
            i += 1
            while i < len(s) and s[i] != '"':
                if s[i] == "`" or s.startswith("$(", i):
                    raise _Deny(CASE_SUBST_MSG)
                i += 2 if s[i] == "\\" else 1
            if i >= len(s):
                raise _Deny("unbalanced quotes")
            i += 1
        elif c == "`" or s.startswith("$(", i):
            raise _Deny(CASE_SUBST_MSG)
        elif c == ")":
            return i + 1
        elif c in ";&<>":
            break
        else:
            i += 1
    raise _Deny("a case pattern must end with ')', e.g. case \"$x\" in a*) echo yes;; *) echo no;; esac")


FN_BUILTINS = {"local", "shift", "return"}      # в своих функциях: переменные и аргументы, ничего не запускают
CASE_SUBST_MSG = "command substitution in a case pattern is not supported; assign it to a variable first: v=$(...)"


def _arith_end(s, i):
    """s[i:] начинается с '((' или '$((': -> индекс после '))'. Подстановку команды внутри не пускаем:
    v2 пропускал тело $((...)) не глядя, и $(( $(prog) )) обходил белый список."""
    j = s.find("))", i)
    if j < 0:
        raise _Deny("unbalanced $((")
    if "$(" in s[i + 2:j] or "`" in s[i + 2:j]:
        raise _Deny(NO_SUBST_MSG)
    return j + 2


def _scan(s, i, close, segs, meta=None, pipeamp=None, depth=0, hd=None, abs_scratch=None):
    """Разбор командной строки с кавычками. Режет на простые команды (segs); подстановки $(...), `...` и <(...)
    разбираются рекурсивно как отдельные команды, на их месте остаётся слово X. meta (v3): на каждую простую
    команду {piped: вход из пайпа, procsub: есть <(...), redir_in: есть '<'}. -> индекс после close.
    v3c: вложенность не глубже MAX_DEPTH (иначе RecursionError ронял харнесс).
    01.12 (BR9): case … esac (шаблоны не исполняются), свои функции (meta fndef), < <(...) как источник ввода,
    запись в /scratch/… (позиция цели -> abs_scratch), у команд из `...` в meta — текст между обратными кавычками (bq)."""
    if depth > C.MAX_DEPTH:
        raise _Deny(f"command substitutions are nested more than {C.MAX_DEPTH} levels deep")
    cur = []
    st = {"piped": False, "procsub": False, "redir_in": False}
    dbl = False                                         # внутри [[ ... ]]: < > && || ( ) | — операторы теста
    case_depth, case_hdr, case_pat = 0, False, False    # открытые case; читается «case WORD in»; ждём шаблон ветки
    rec = (pipeamp, depth + 1, hd, abs_scratch)

    def sub(j, close_, bq=False):
        """Подстановка с позиции j до close_ -> индекс после неё; у команд из `...` — их текст в meta."""
        n0 = len(meta) if meta is not None else 0
        k = _scan(s, j, close_, segs, meta, rec[0], rec[1], rec[2], rec[3])
        if bq and meta is not None:
            for x in meta[n0:]:
                x.setdefault("bq", s[j:k - 1])
        return k

    def cut(piped_next=False):
        segs.append("".join(cur))
        if meta is not None:
            meta.append(dict(st))
        cur.clear()
        st.update(piped=piped_next, procsub=False, redir_in=False)

    while i < len(s):
        c = s[i]
        if case_pat:
            if c in " \t\n":
                i += 1
            elif _word_at(s, i, "esac"):
                case_pat, case_depth = False, case_depth - 1
                i += 4
            else:
                i = _pattern_end(s, i)
                case_pat = False
            continue
        if case_hdr and c in " \t\n;":
            ws = "".join(cur).split()
            if len(ws) >= 3 and ws[-1] == "in":
                cut()
                case_hdr, case_pat, case_depth = False, True, case_depth + 1
                i += 1
                continue
        if close and not dbl and s.startswith(close, i) and not (close == ")" and case_depth):
            cut()
            return i + len(close)
        if c == "\\":
            cur.append(s[i:i + 2])
            i += 2
        elif c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                raise _Deny("unbalanced quotes")
            cur.append(s[i:j + 1])
            i = j + 1
        elif c == '"':
            i += 1
            buf = ['"']
            while True:
                if i >= len(s):
                    raise _Deny("unbalanced quotes")
                if s[i] == "\\":
                    buf.append(s[i:i + 2])
                    i += 2
                elif s[i] == '"':
                    buf.append('"')
                    i += 1
                    break
                elif s.startswith("$((", i):
                    i = _arith_end(s, i + 1)
                    buf.append("0")
                elif s.startswith("$(", i):
                    i = sub(i + 2, ")")
                    buf.append("X")
                elif s[i] == "`":
                    i = sub(i + 1, "`", bq=True)
                    buf.append("X")
                else:
                    buf.append(s[i])
                    i += 1
            cur.append("".join(buf))
        elif s.startswith("$((", i):
            i = _arith_end(s, i + 1)
            cur.append("0")
        elif s.startswith("$(", i):
            i = sub(i + 2, ")")
            cur.append("X")
        elif c == "`":
            i = sub(i + 1, "`", bq=True)
            cur.append("X")
        elif s.startswith("${", i):
            j = s.find("}", i)
            if j < 0:
                raise _Deny("unbalanced ${")
            if "$(" in s[i:j] or "`" in s[i:j]:             # v2 пропускал ${x:-$(prog)} не глядя
                raise _Deny(NO_SUBST_MSG)
            cur.append(s[i:j + 1])
            i = j + 1
        elif dbl and s.startswith("]]", i):
            dbl = False
            cur.append("]]")
            i += 2
        elif dbl and (s.startswith("&&", i) or s.startswith("||", i)):
            cur.append(s[i:i + 2])
            i += 2
        elif dbl and c in "<>()|":
            cur.append(c)
            i += 1
        elif s.startswith("[[", i) and _cmd_pos(cur) and s[i + 2:i + 3] in (" ", "\t", "\n"):
            dbl = True                                      # v3: [[ "$a" > "$b" ]] — сравнение, не запись
            cur.append("[[")
            i += 2
        elif s.startswith("((", i) and _cmd_pos(cur):
            i = _arith_end(s, i)                            # v3: (( n > 3 )) — арифметика, не запись
            cur.append(":")
        elif s.startswith("<<<", i) and C.PYTHON:
            raise _Deny("here-strings (<<<) are not supported (bash needs a temporary file for them); "
                        "pipe the text instead: printf '%s\\n' TEXT | ...")
        elif s.startswith("<<", i) and hd is not None:
            if depth:
                raise _Deny("here-documents (<<) are not supported inside $(...) or `...`")
            m = HD_OP_RE.match(s, i)
            if not m:
                raise _Deny("a here-document needs a word after <<, e.g. <<'EOF'")
            k = len(hd["ops"]) + 1
            word = m.group(2) or m.group(3) or m.group(5)
            hd["ops"].append((i, m.end(), k))
            hd["pending"].append((word, m.group(1) == "-", bool(m.group(2) or m.group(3) or m.group(4)), k))
            st["redir_in"] = True
            cur.append(" ")
            i = m.end()
        elif s.startswith("<<", i):
            raise _Deny(HEREDOC_MSG if C.PYTHON else
                        "here-documents (<<) are not supported; pass text with echo or printf through a pipe")
        elif s.startswith("<(", i):
            i = sub(i + 2, ")")                             # v3: подстановка процесса — команда проверяется
            cur.append("X")
            st["procsub"] = True
        elif s.startswith(">(", i):
            raise _Deny("output process substitution >(...) is not supported; use a pipe")
        elif c in "<>" or s.startswith("&>", i):
            # номер дескриптора перед > (2>/dev/null) уже лежит в cur — убрать
            if cur and cur[-1].isdigit() and (len(cur) < 2 or cur[-2].isspace()):
                cur.pop()
            m = re.match(r"(&>>?|>>?&?|<&?)\s*([^\s|;&<>()]*)", s[i:])
            op, target = m.group(1), m.group(2)
            if op == "<" and not target and s.startswith("<(", i + m.end()):
                st["redir_in"] = True                       # 01.12 (BR9): done < <(cmd) — ввод из подстановки процесса
                i = sub(i + m.end() + 2, ")")
                cur.append(" ")
                continue
            if op.startswith("<"):
                st["redir_in"] = True                       # чтение из файла: можно
            elif target == "/dev/null" or (op.endswith("&") and target.isdigit()) or op == ">&" and target.isdigit():
                pass
            elif op == ">" and target.startswith("&") and target[1:].isdigit():
                pass
            elif C.SCRATCH and _in_scratch(target):
                if target.strip("'\"").startswith("/") and abs_scratch is not None:
                    abs_scratch.append(i + m.start(2))      # /scratch/x -> "$__R"/scratch/x (run_bash)
                pass                                        # запись держит песочница: только каталог scratch/
            else:
                raise _Deny(f"'{op}{target}': {readonly_msg()}")
            cur.append(" ")
            i += m.end()
        elif case_depth and (s.startswith(";;", i) or s.startswith(";&", i)):
            cut()                                           # конец ветки case: дальше шаблон или esac
            i += 3 if s.startswith(";;&", i) else 2
            case_pat = True
        elif case_depth and _cmd_pos(cur) and _word_at(s, i, "esac"):
            cut()                                           # esac после последней ветки без ;;
            case_depth -= 1
            i += 4
        elif not case_hdr and _cmd_pos(cur) and _word_at(s, i, "case"):
            cur.append("case")
            case_hdr = True
            i += 4
        elif _cmd_pos(cur) and FN_RE.match(s, i) and (i == 0 or s[i - 1] in WORD_END):
            m = FN_RE.match(s, i)
            name = m.group(1) or m.group(2)
            err = _fn_name_err(name)
            if err:
                raise _Deny(err)
            cut()
            segs.append("")
            if meta is not None:
                meta.append({"piped": False, "procsub": False, "redir_in": False, "fndef": name})
            i = m.end()
        elif c == "#" and (i == 0 or s[i - 1] in " \t\n;|&("):
            j = s.find("\n", i)                             # комментарий оболочки — до конца строки
            i = len(s) if j < 0 else j
        elif s.startswith("&&", i) or s.startswith("||", i):
            cut()
            i += 2
        elif s.startswith("|&", i):                         # v3: |& = 2>&1 | (bash 3.2 его не знает — заменим)
            if pipeamp is not None:
                pipeamp.append(i)
            cut(True)
            i += 2
        elif c == "&":
            raise _Deny("background jobs ('&') are not allowed")
        elif c == "|":
            cut(True)
            i += 1
        elif c == "(":
            cut(st["piped"])                                # cmd | ( ... ): первая команда группы читает пайп
            i += 1
        elif c == "\n" and hd is not None and hd["pending"]:
            if depth:
                raise _Deny("a line break inside $(...) or `...` follows a here-document (<<) on the same line")
            cut()
            j = _bodies(s, i + 1, hd)
            hd["cuts"].append((i + 1, j))
            i = j
        elif c in ";\n)":
            cut()
            i += 1
        else:
            cur.append(c)
            i += 1
    if close:
        raise _Deny(f"unbalanced '{'$(' if close == ')' else close}'")
    if dbl:
        raise _Deny("unbalanced '[['")
    if case_depth or case_hdr:
        raise _Deny("unbalanced 'case': it must end with esac")
    cut()
    return i


def _strip_kw(w):
    while w and (w[0] in C.KEYWORDS or re.match(r"^[A-Za-z_]\w*=", w[0])):
        w = w[1:]
    return w


def _awk_bad(prog):
    """Есть ли в программе awk system(), getline или вывод print/printf в файл/команду (> >> |).
    Сравнение вне print ($3 > "a", if (x > y)) — можно; строки и /регэкспы/ пропускаются."""
    i, n = 0, len(prog)
    depth, in_print, pdepth, prev = 0, False, 0, ""
    while i < n:
        c = prog[i]
        if c == '"' or (c == "/" and (prev == "" or prev in "(,~!{;&|?:\n")):
            j = i + 1
            while j < n and prog[j] != c:
                j += 2 if prog[j] == "\\" else 1
            i, prev = j + 1, c
            continue
        if c == "#":
            j = prog.find("\n", i)
            i = n if j < 0 else j
            continue
        if c.isalpha() or c == "_":
            word = re.match(r"[A-Za-z_]\w*", prog[i:]).group(0)
            if word in ("system", "getline"):
                return word
            if word in ("print", "printf"):
                in_print, pdepth = True, depth
            i += len(word)
            prev = "a"
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c in "{};\n":
            in_print = False
        elif c in ">|" and in_print and depth == pdepth:
            if prog[i:i + 2] == "||":
                i += 2
                prev = "|"
                continue
            return "redirect"
        if not c.isspace():
            prev = c
        i += 1
    return None


def _awk_check(w):
    i = 1
    while i < len(w):
        x = w[i]
        if x == "--":
            i += 1
            break
        if x.startswith("-f"):
            return "awk -f (program from a file) is not allowed; give the program inline"
        if x in ("-F", "-v"):
            i += 2
        elif x.startswith("-") and len(x) > 1:
            i += 1
        else:
            break
    if i < len(w) and _awk_bad(w[i]):
        return "awk may only read and print (no system(), getline, or print/printf output to files or commands with > or |)"
    return None


XARGS_VAL = set("EIJLnPRsS")        # ключи xargs BSD со значением


def _xargs_cmd(w):
    """xargs [ключи] [программа арг...] -> программа с аргументами (без программы xargs запускает echo)."""
    i = 1
    while i < len(w) and w[i].startswith("-") and len(w[i]) > 1:
        x = w[i]
        i += 1
        if x == "--":
            break
        for k, ch in enumerate(x[1:]):
            if ch in XARGS_VAL:
                if k == len(x) - 2:
                    i += 1                                  # значение — следующее слово (-I {} / -n 1)
                break
    return w[i:] or ["echo"]


def _check_words(w, m, via_xargs=False):
    p = w[0]
    if p in ("report", "finish"):
        return (f"'{p}' is a separate tool, not a shell command: call the {p} tool directly instead of bash"
                + (", e.g. " + P.REPORT_EXAMPLE if p == "report" else "") + ".")
    if p in C.WRITE_PROGS:
        return f"'{p}' writes files: {readonly_msg()}"
    if p not in C.ALLOWED:
        return f"'{p}' is not allowed. Allowed programs: {', '.join(sorted(C.ALLOWED))}"
    if p == "command" and not (len(w) > 2 and w[1] in ("-v", "-V")):
        return "command works here only as command -v NAME (where a program is)"
    if via_xargs and (p in C.BUILTINS or p == "xargs"):
        return (f"xargs can only run a program from the list, not '{p}'; "
                "use a loop instead: ... | while read f; do ...; done")
    if p == "sed" and any(x.startswith("-i") or x.startswith("-I") or x.startswith("--in-place") for x in w[1:]):
        return f"sed -i is not allowed: {readonly_msg()}"
    if p == "awk":
        return _awk_check(w)
    if p == "find" and C.FIND_BAD & set(w):
        return "find actions like -exec/-delete are not allowed; pipe the file list into grep, head, xargs or a for loop"
    if p == "sort" and any(x == "-o" or x.startswith("--output") or x.startswith("--compress") for x in w):
        return f"sort -o is not allowed: {readonly_msg()}"
    if p == "diff" and (m.get("procsub") or m.get("piped") and "-" in w[1:]
                        or any(x in ("-", "/dev/stdin") or x.startswith("/dev/fd/") for x in w[1:])):
        return ("diff can only compare two files here (for piped input or <(...) it needs a temporary file, and "
                "nothing can be written). To compare command outputs use comm: comm -3 <(cmd1 | sort) <(cmd2 | sort)")
    if p == "xargs":
        return _check_words(_xargs_cmd(w), {}, via_xargs=True)
    return None


def _bq_msg(text, p):
    """01.12 (BR9): «'pythonn' is not allowed» о ``` внутри "…" 9B читала как «нужен python3», «нельзя ?: в regex»…
    Правило + состояние + верные всегда способы, без готовой правки."""
    t = " ".join(text.split())
    t = t if len(t) <= 60 else t[:57] + "..."
    return (f"bash runs the text between backticks as a command, also inside double quotes: here `{t}` would run, "
            f"and '{p}' is not a program from the list. Backticks are plain characters inside single quotes"
            + (" and in a here-document with a quoted word (python3 - <<'EOF' ... EOF)." if C.PYTHON else "."))


SUBST_CMD_MSG = ("the output of $(...) or `...` cannot be run as a command here; "
                 "run the program by its name, e.g. cat FILE, not $(echo cat) FILE")


def check_command(cmd, parsed=None, pipeamp=None, abs_scratch=None):
    """Проверка командной строки: каждая простая команда (в т.ч. внутри $(...), <(...), циклов, if/while и после
    xargs) — из белого списка. Безопасность держит sandbox-exec (запись, сеть, чтение вне вида); белый список не
    даёт запустить интерпретатор/eval. parsed (v3) <- [(слова, meta)] для подсказок. -> текст ошибки или None."""
    if "\x00" in cmd:
        return "the command contains a NUL byte (\\x00); shell commands cannot contain it"
    try:
        cmd.encode("utf-8")
    except UnicodeEncodeError:
        return "the command contains characters that are not valid UTF-8 (a lone surrogate); retype it"
    if len(cmd) > C.MAX_CMD:
        return f"the command is {len(cmd)} characters long; the limit is {C.MAX_CMD}. Split it into shorter commands"
    segs, meta = [], []
    try:
        _scan(cmd, 0, None, segs, meta, pipeamp, abs_scratch=abs_scratch)
    except _Deny as e:
        return str(e)
    fns = set()
    for s, m in zip(segs, meta):
        if m.get("fndef"):
            fns.add(m["fndef"])
            continue
        try:
            w = _strip_kw(shlex.split(s))
        except ValueError as e:
            return f"cannot parse: {e}"
        if not w:
            continue
        if w[0] == "case":
            if len(w) != 3 or w[2] != "in":
                return "case must look like: case \"$x\" in a*) echo yes;; *) echo no;; esac"
            continue
        if w[0] in fns or (fns and w[0] in FN_BUILTINS):
            if parsed is not None:
                parsed.append((w, m))
            continue
        if parsed is not None:
            parsed.append((w, m))
        if w[0] == "for":
            if len(w) < 3 or not re.fullmatch(r"[A-Za-z_]\w*", w[1]) or w[2] != "in":
                return "loops must look like: for f in logs/*; do head -n 3 \"$f\"; done"
            continue
        err = _check_words(w, m)
        if err:
            if err.startswith(f"'{w[0]}' is not allowed") and m.get("bq") is not None:
                return _bq_msg(m["bq"], w[0])
            if err.startswith("'X' is not allowed"):
                return SUBST_CMD_MSG
            return err
    return None
