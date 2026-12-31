"""Structural gate: unnormalised identifier comparisons (blueprintx#355, item 4).

Sibling of ``check_sql_guards.py`` (WHERE-less mutations / ``WITH (NOLOCK)``) — split into
its own file per the issue's own instruction ("ship one per PR"; the sibling gate's own
docstring lists this as explicitly out of its scope, with its own false-positive shape).

**The failure mode**: a masked CPF/CNPJ literal (``"123.456.789-01"``) compared against a
``cpf``/``cnpj`` column that stores the UNMASKED value matches **zero rows and raises nothing** — not an error, an empty
result that reads as "no such customer". ``opendata_cvm._internal.utils.br_identifiers`` ships
``unmask_cpf``/``unmask_cnpj`` for exactly this; the gate catches the case where a masked
literal reaches a comparison without going through them. Some CVM columns are published
masked and returned as published (e.g. ``pj.CNPJ``); comparing those with a masked literal is
correct and takes the reasoned ``identifier-mask-ok`` escape hatch.

**Scope, deliberately narrow** (per the issue's own warning not to build the registry
first): CPF and CNPJ only — the two identifiers this codebase actually has ``unmask_*``
helpers for. CNH has no such helper yet, so there is nothing to normalise TO; adding a rule
for it now would be guessing at a fix that does not exist. A per-column-treatment registry
was considered and rejected here for the same reason the issue names: it needs a maintainer,
and a stale registry is worse than none.

Two shapes are decidable without dataflow tracking (which variable was or wasn't unmasked):

1. **A masked literal hardcoded into SQL text** — a raw ``.sql`` file, or a Python
   string/f-string used as a query — matching ``<column> = '<masked value>'``. Detected the
   same way the sibling gate finds ``NOLOCK``: walk string/f-string constant segments (AST
   for ``.py``, full text for ``.sql``), regex the segment.
2. **A masked literal in an ORM comparison or keyword** — ``Model.cpf == "123.456.789-01"``,
   ``.filter_by(cnpj="12.345.678/0001-95")``. Detected via AST ``Compare``/``keyword`` nodes.

A masked literal compared against a column that only *coincidentally* looks like an
identifier (unlikely — the mask formats are distinctive: 11-digit CPF punctuation, 14-char
CNPJ punctuation including the 2026 alphanumeric form) is the false-positive risk accepted
here; a column-name filter (``cpf``/``cnpj`` substring) narrows it further.

**Escape hatch**, same shape as ``sql-guard-ok:``/``dtype-ok:`` elsewhere in this tree::

    stmt = query.filter_by(cpf="123.456.789-01")  # identifier-mask-ok: <reason>

An empty or whitespace-only reason after the marker is rejected.

⚠️ **Zero findings on a real project tree is the expected result, not a broken gate** — the
templates' own code never hardcodes a masked identifier. The synthetic probes in this gate's
own test suite are what prove discovery actually works.
"""

from __future__ import annotations

import ast
import collections
import pathlib
import re
import sys


_ALLOW_MARKER = "identifier-mask-ok:"
_SRC_ROOT = "src"

_RE_MASKED_CPF = re.compile(r"^\d{3}\.\d{3}\.\d{3}-\d{2}$")
_RE_MASKED_CNPJ = re.compile(
    r"^[0-9A-Za-z]{2}\.[0-9A-Za-z]{3}\.[0-9A-Za-z]{3}/[0-9A-Za-z]{4}-\d{2}$"
)

_RE_TEXT_COMPARE = re.compile(
    r"\b(\w*(?:cpf|cnpj)\w*)[\"`\]]?\s*(?:==|!=|<>|=)\s*[Nn]?['\"]([0-9A-Za-z./-]+)['\"]",
    re.IGNORECASE,
)
_RE_IDENT_NAME = re.compile(r"cpf|cnpj", re.IGNORECASE)


def _is_masked_value(str_value: str) -> bool:
    """Return whether a string is a masked CPF or CNPJ literal.

    Parameters
    ----------
    str_value : str
        Candidate value.

    Returns
    -------
    bool
        ``True`` when it matches the CPF or CNPJ mask format.
    """
    return bool(_RE_MASKED_CPF.match(str_value) or _RE_MASKED_CNPJ.match(str_value))


def _hatch_reason(str_line: str) -> str | None:
    """Return the escape-hatch reason on a line, or ``None`` when there isn't one.

    Parameters
    ----------
    str_line : str
        The source line to inspect.

    Returns
    -------
    str or None
        The written reason, or ``None`` when the marker is absent OR the reason after it is
        empty/whitespace-only — a bare marker is not a decision anyone made on purpose.
    """
    if _ALLOW_MARKER not in str_line:
        return None
    return str_line.split(_ALLOW_MARKER, 1)[1].strip() or None


def _line_allowed(list_lines: list[str], int_line: int) -> bool:
    """Return whether a 1-indexed line carries a valid escape-hatch reason.

    Parameters
    ----------
    list_lines : list of str
        The source file, split into lines.
    int_line : int
        The 1-indexed line number to check.

    Returns
    -------
    bool
        ``True`` only when the line exists and carries a non-empty reason.
    """
    if not (1 <= int_line <= len(list_lines)):
        return False
    return _hatch_reason(list_lines[int_line - 1]) is not None


def _comment_prefix(path_file: pathlib.Path) -> str:
    """Return the line-comment opener of the file kind: ``--`` for SQL, ``#`` for Python.

    Parameters
    ----------
    path_file : pathlib.Path
        The file the finding is in.

    Returns
    -------
    str
        The comment opener to put before the escape-hatch marker.
    """
    return "--" if path_file.suffix == ".sql" else "#"


def _split_lines(str_text: str) -> list[str]:
    """Split on the line breaks Python's tokenizer knows, not on every Unicode separator.

    ``str.splitlines`` also breaks on form feed, ``\\x1c``-``\\x1e``, ``\\x85`` and the line and
    paragraph separators, which shifts every later line against ``ast`` line numbers.

    Parameters
    ----------
    str_text : str
        The source text.

    Returns
    -------
    list of str
        The lines, split on ``\\n``, ``\\r\\n`` and ``\\r`` only.
    """
    return str_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _mask_message(path_file: pathlib.Path, int_line: int, str_value: str) -> str:
    """Return the masked-identifier finding, naming the failure mode and the fix.

    Parameters
    ----------
    path_file : pathlib.Path
        The offending file.
    int_line : int
        The line carrying the literal.
    str_value : str
        The masked value found.

    Returns
    -------
    str
        A human-readable finding.
    """
    return (
        f"{path_file}:{int_line}: masked identifier literal '{str_value}' compared "
        f"directly - the literal's form must match the column's published form, or the "
        f"comparison matches ZERO rows and raises nothing. For a column stored unmasked, "
        f"pass it through unmask_cpf()/unmask_cnpj() "
        f"(opendata_cvm._internal.utils.br_identifiers) first. For a column CVM publishes "
        f"masked (e.g. pj.CNPJ), the masked literal is correct: annotate the line "
        f"{_comment_prefix(path_file)} {_ALLOW_MARKER} <reason>"
    )


def _text_problems(
    str_text: str, path_file: pathlib.Path, int_line_offset: int
) -> list[tuple[int, str]]:
    """Find every masked-identifier comparison in a block of SQL-shaped text.

    Parameters
    ----------
    str_text : str
        The text to scan (a raw ``.sql`` file, or one Python string/f-string segment).
    path_file : pathlib.Path
        The file the text came from, for the message (unused here, kept for symmetry).
    int_line_offset : int
        Line number the text's first line corresponds to in the source file (1-indexed).

    Returns
    -------
    list of (int, str)
        ``(source_line, masked_value)`` pairs for every match.
    """
    del path_file
    list_found: list[tuple[int, str]] = []
    for cls_match in _RE_TEXT_COMPARE.finditer(str_text):
        str_value = cls_match.group(2)
        if not _is_masked_value(str_value):
            continue
        int_line = int_line_offset + str_text.count("\n", 0, cls_match.start(2))
        list_found.append((int_line, str_value))
    return list_found


def _sql_file_problems(path_file: pathlib.Path) -> list[str]:
    """Report every masked-identifier comparison in a raw ``.sql`` file.

    Parameters
    ----------
    path_file : pathlib.Path
        The ``.sql`` file to scan.

    Returns
    -------
    list of str
        Human-readable findings; empty when the file complies.
    """
    try:
        str_text = path_file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as cls_exc:
        return [f"{path_file}: not UTF-8, cannot be scanned ({cls_exc.reason})"]
    list_lines = _split_lines(str_text)
    list_problems: list[str] = []
    for int_line, str_value in _text_problems(str_text, path_file, 1):
        if _line_allowed(list_lines, int_line):
            continue
        list_problems.append(_mask_message(path_file, int_line, str_value))
    return list_problems


def _source_segment(list_lines: list[str], cls_node: ast.expr) -> str:
    """Return the source text of a node from the cached lines, in O(node size).

    ``ast.get_source_segment`` re-splits the whole module on every call, which is quadratic
    over a module with many string constants.

    Parameters
    ----------
    list_lines : list of str
        The source, split into lines once by the caller.
    cls_node : ast.expr
        A node carrying ``lineno``/``end_lineno``/``col_offset``/``end_col_offset``.

    Returns
    -------
    str
        The node's source text; empty when the node has no end position.
    """
    if cls_node.end_lineno is None or cls_node.end_col_offset is None:
        return ""
    list_chunk = [
        str_line.encode("utf-8")
        for str_line in list_lines[cls_node.lineno - 1 : cls_node.end_lineno]
    ]
    list_chunk[-1] = list_chunk[-1][: cls_node.end_col_offset]
    list_chunk[0] = list_chunk[0][cls_node.col_offset :]
    return b"\n".join(list_chunk).decode("utf-8")


def _call_span_allowed(list_lines: list[str], cls_call: ast.Call) -> bool:
    """Return whether a marker sits on the call's own lines, not on its receiver's.

    ``a.f(x=1).g(y=2)``: the outer ``Call`` starts at ``a``, so its full span includes the
    first call's lines. A marker justifying ``x`` must not also excuse ``y``.

    Parameters
    ----------
    list_lines : list of str
        The source file, split into lines.
    cls_call : ast.Call
        The call whose own lines (callee name through closing parenthesis) are checked.

    Returns
    -------
    bool
        ``True`` when one of those lines carries a non-empty reason.
    """
    int_start = getattr(cls_call.func, "end_lineno", None) or cls_call.lineno
    int_end = cls_call.end_lineno or cls_call.lineno
    return any(_line_allowed(list_lines, int_line) for int_line in range(int_start, int_end + 1))


def _docstring_nodes(cls_tree: ast.Module) -> set[int]:
    """Return the ``id`` of every docstring constant, which is documentation and not a query.

    Parameters
    ----------
    cls_tree : ast.Module
        The parsed module.

    Returns
    -------
    set of int
        ``id()`` of the ``Constant`` node that is the docstring of the module, a class or a
        function.
    """
    set_ids: set[int] = set()
    for cls_node in ast.walk(cls_tree):
        if not isinstance(
            cls_node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
        ):
            continue
        cls_first = cls_node.body[0] if cls_node.body else None
        if isinstance(cls_first, ast.Expr) and isinstance(cls_first.value, ast.Constant):
            set_ids.add(id(cls_first.value))
    return set_ids


def _fstring_parts(cls_tree: ast.Module) -> set[int]:
    """Return the ``id`` of every node nested inside an f-string.

    Before Python 3.12 a literal part of an f-string carries the position of the WHOLE
    f-string, so scanning each part would re-report the same literal once per part. The
    f-string is scanned as one unit instead, on every version.

    Parameters
    ----------
    cls_tree : ast.Module
        The parsed module.

    Returns
    -------
    set of int
        ``id()`` of every descendant of an outermost ``JoinedStr`` (the f-string itself is
        not included). A string inside an interpolation is still covered, because the f-string's
        own source segment contains it.
    """
    set_ids: set[int] = set()
    for cls_node in ast.walk(cls_tree):
        if isinstance(cls_node, ast.JoinedStr) and id(cls_node) not in set_ids:
            set_ids.update(
                id(cls_child) for cls_child in ast.walk(cls_node) if cls_child is not cls_node
            )
    return set_ids


def _parsed_text(cls_node: ast.AST) -> str | None:
    """Return the text a string node holds, or ``None`` for any other node.

    An f-string yields its literal parts joined by NUL, which no regex whitespace matches, so
    a comparison cannot be stitched together across an interpolation.

    Parameters
    ----------
    cls_node : ast.AST
        Any node.

    Returns
    -------
    str or None
        The parsed text of a ``str`` constant or an f-string; ``None`` otherwise.
    """
    if isinstance(cls_node, ast.JoinedStr):
        return "\x00".join(
            cls_part.value
            for cls_part in cls_node.values
            if isinstance(cls_part, ast.Constant) and isinstance(cls_part.value, str)
        )
    if isinstance(cls_node, ast.Constant) and isinstance(cls_node.value, str):
        return cls_node.value
    return None


def _string_literal_problems(
    cls_tree: ast.Module, path_file: pathlib.Path, list_lines: list[str]
) -> list[str]:
    """Report masked-identifier comparisons inside Python string/f-string literals.

    Same segment-walking approach as the sibling gate's ``NOLOCK`` check: matched against
    the literal's SOURCE segment (implicit concatenation can hide a newline that the parsed
    value does not carry), per match rather than per constant. The parsed value is matched
    too, because the source text can hide a comparison the other way: adjacent literals put
    ``" "`` between ``=`` and the value, and an escaped quote (``\\"cpf\\"``) sits between the
    identifier and ``=``. A parsed-value match the source pass already reported is skipped, so
    each literal yields one finding; the rest are reported at the literal's first line.

    Parameters
    ----------
    cls_tree : ast.Module
        The parsed module.
    path_file : pathlib.Path
        The module's path, for the message.
    list_lines : list of str
        The source, split into lines, for the escape-hatch check.

    Returns
    -------
    list of str
        Human-readable findings; empty when the file complies.
    """
    list_problems: list[str] = []
    set_skipped = _docstring_nodes(cls_tree) | _fstring_parts(cls_tree)
    for cls_node in ast.walk(cls_tree):
        if id(cls_node) in set_skipped:
            continue
        str_parsed = _parsed_text(cls_node)
        if str_parsed is None:
            continue
        str_segment = _source_segment(list_lines, cls_node)
        list_found = _text_problems(str_segment, path_file, cls_node.lineno)
        counter_seen = collections.Counter(str_value for _, str_value in list_found)
        for _, str_value in _text_problems(str_parsed, path_file, cls_node.lineno):
            if counter_seen[str_value] > 0:
                counter_seen[str_value] -= 1
                continue
            list_found.append((cls_node.lineno, str_value))
        for int_line, str_value in list_found:
            if _line_allowed(list_lines, int_line):
                continue
            list_problems.append(_mask_message(path_file, int_line, str_value))
    return list_problems


def _orm_name(cls_node: ast.expr) -> str | None:
    """Return the identifier name of an ``Attribute``, ``Name`` or ``df["col"]`` node, else ``None``.

    Parameters
    ----------
    cls_node : ast.expr
        The expression to name.

    Returns
    -------
    str or None
        ``cls_node.attr``/``cls_node.id``/the constant subscript key, or ``None`` otherwise.
    """
    if isinstance(cls_node, ast.Attribute):
        return cls_node.attr
    if isinstance(cls_node, ast.Subscript) and isinstance(cls_node.slice, ast.Constant):
        return str(cls_node.slice.value)
    if isinstance(cls_node, ast.Name):
        return cls_node.id
    return None


def _equality_runs(cls_node: ast.Compare) -> list[list[ast.expr]]:
    """Split a chained comparison into runs of operands linked by ``==``/``!=``.

    ``a == b != c`` is one run: equality is transitive, so ``c`` is effectively compared
    with ``a`` too. Any other operator (``<``, ``in``, ``is``, ...) ends the run, because it
    says nothing about equality - ``row.cpf < other == "<masked>"`` never compares the
    identifier with the literal.

    Parameters
    ----------
    cls_node : ast.Compare
        The comparison to split.

    Returns
    -------
    list of list of ast.expr
        The operand runs, in source order.
    """
    list_operands = [cls_node.left, *cls_node.comparators]
    list_runs = [[list_operands[0]]]
    for cls_op, cls_right in zip(cls_node.ops, list_operands[1:], strict=True):
        if isinstance(cls_op, ast.Eq | ast.NotEq):
            list_runs[-1].append(cls_right)
        else:
            list_runs.append([cls_right])
    return list_runs


def _compare_problems(
    cls_tree: ast.Module, path_file: pathlib.Path, list_lines: list[str]
) -> list[str]:
    """Report ``Model.cpf == "<masked>"``-shaped ORM comparisons.

    Parameters
    ----------
    cls_tree : ast.Module
        The parsed module.
    path_file : pathlib.Path
        The module's path, for the message.
    list_lines : list of str
        The source, split into lines, for the escape-hatch check.

    Returns
    -------
    list of str
        Human-readable findings; empty when the file complies.
    """
    list_problems: list[str] = []
    for cls_node in ast.walk(cls_tree):
        if not isinstance(cls_node, ast.Compare):
            continue
        if not any(isinstance(cls_op, ast.Eq | ast.NotEq) for cls_op in cls_node.ops):
            continue
        for list_run in _equality_runs(cls_node):
            list_names = [_orm_name(cls_op) for cls_op in list_run]
            list_values = [
                cls_op.value
                for cls_op in list_run
                if isinstance(cls_op, ast.Constant) and isinstance(cls_op.value, str)
            ]
            bool_ident = any(
                str_name and _RE_IDENT_NAME.search(str_name) for str_name in list_names
            )
            list_masked = [str_v for str_v in list_values if _is_masked_value(str_v)]
            if not (bool_ident and list_masked):
                continue
            if not _span_allowed(list_lines, cls_node):
                list_problems.append(_mask_message(path_file, cls_node.lineno, list_masked[0]))
            break
    return list_problems


def _is_unmask_call(cls_call: ast.Call) -> bool:
    """Return whether a call is ``unmask_cpf``/``unmask_cnpj`` (bare or attribute).

    A masked literal handed to an ``unmask_*`` helper is the fix the gate recommends,
    not a comparison, so its keyword arguments are never findings.

    Parameters
    ----------
    cls_call : ast.Call
        The call node.

    Returns
    -------
    bool
        ``True`` when the called name starts with ``unmask_``.
    """
    cls_func = cls_call.func
    str_name = cls_func.id if isinstance(cls_func, ast.Name) else getattr(cls_func, "attr", "")
    return str_name.startswith("unmask_")


def _span_allowed(list_lines: list[str], cls_node: ast.expr) -> bool:
    """Return whether any line a node spans carries a valid escape-hatch reason.

    Parameters
    ----------
    list_lines : list of str
        The source file, split into lines.
    cls_node : ast.expr
        The node whose ``lineno``..``end_lineno`` span is checked.

    Returns
    -------
    bool
        ``True`` when one line of the span carries a non-empty reason.
    """
    int_end = cls_node.end_lineno or cls_node.lineno
    return any(
        _line_allowed(list_lines, int_line) for int_line in range(cls_node.lineno, int_end + 1)
    )


def _keyword_problems(
    cls_tree: ast.Module, path_file: pathlib.Path, list_lines: list[str]
) -> list[str]:
    """Report ``filter_by(cpf="<masked>")``-shaped keyword-argument comparisons.

    Parameters
    ----------
    cls_tree : ast.Module
        The parsed module.
    path_file : pathlib.Path
        The module's path, for the message.
    list_lines : list of str
        The source, split into lines, for the escape-hatch check.

    Returns
    -------
    list of str
        Human-readable findings; empty when the file complies.
    """
    list_problems: list[str] = []
    list_keywords = [
        (cls_call, cls_kw)
        for cls_call in ast.walk(cls_tree)
        if isinstance(cls_call, ast.Call) and not _is_unmask_call(cls_call)
        for cls_kw in cls_call.keywords
    ]
    for cls_call, cls_node in list_keywords:
        if cls_node.arg is None or not _RE_IDENT_NAME.search(cls_node.arg):
            continue
        cls_value = cls_node.value
        if not (isinstance(cls_value, ast.Constant) and isinstance(cls_value.value, str)):
            continue
        if not _is_masked_value(cls_value.value):
            continue
        if _call_span_allowed(list_lines, cls_call):
            continue
        list_problems.append(_mask_message(path_file, cls_value.lineno, cls_value.value))
    return list_problems


def check_python_file(path_file: pathlib.Path) -> list[str]:
    """Run every masked-identifier guard against one Python source file.

    Parameters
    ----------
    path_file : pathlib.Path
        The module to check.

    Returns
    -------
    list of str
        Human-readable findings; empty when the file complies.
    """
    try:
        str_source = path_file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as cls_exc:
        return [f"{path_file}: not UTF-8, cannot be scanned ({cls_exc.reason})"]
    try:
        cls_tree = ast.parse(str_source)
    except SyntaxError as cls_exc:
        return [f"{path_file}: could not parse ({cls_exc})"]

    list_lines = _split_lines(str_source)
    list_problems = _string_literal_problems(cls_tree, path_file, list_lines)
    list_problems += _compare_problems(cls_tree, path_file, list_lines)
    list_problems += _keyword_problems(cls_tree, path_file, list_lines)
    return list_problems


def _discovered_files(path_src: pathlib.Path) -> tuple[list[pathlib.Path], list[pathlib.Path]]:
    """Return every Python and ``.sql`` file under ``path_src``.

    Parameters
    ----------
    path_src : pathlib.Path
        The ``src/`` directory to walk.

    Returns
    -------
    tuple of (list of pathlib.Path, list of pathlib.Path)
        ``(list_py, list_sql)``, both sorted; empty when ``src/`` has no such files.
    """
    list_py = sorted(
        path_py for path_py in path_src.rglob("*.py") if "__pycache__" not in path_py.parts
    )
    list_sql = sorted(path_src.rglob("*.sql"))
    return list_py, list_sql


_INT_FLAG_WITH_VALUE = 2


def has_unknown_argument(list_argv: list[str]) -> bool:
    """Return whether ``list_argv`` holds anything but an optional ``--root <dir>``.

    Parameters
    ----------
    list_argv : list of str
        The command-line arguments after the script name.

    Returns
    -------
    bool
        ``True`` for a mistyped flag or a surplus argument, which ``main`` rejects with exit 2
        rather than silently scanning the working directory.
    """
    return list_argv[:1] not in ([], ["--root"]) or len(list_argv) > _INT_FLAG_WITH_VALUE


def _resolve_src(list_argv: list[str]) -> pathlib.Path | None:
    """Return the ``src/`` directory to check, or ``None`` after printing why it is unusable.

    Parameters
    ----------
    list_argv : list of str
        ``["--root", <dir>]`` or empty (the working directory).

    Returns
    -------
    pathlib.Path or None
        The existing ``src/`` directory, else ``None``.
    """
    path_root = pathlib.Path(".")
    if list_argv[:1] == ["--root"]:
        if len(list_argv) < 2:
            print("FAIL: --root needs a directory", file=sys.stderr)
            return None
        path_root = pathlib.Path(list_argv[1])
    path_src = path_root / _SRC_ROOT
    if not path_src.is_dir():
        print(
            f"FAIL: no {path_src}/ directory - the identifier masking check checked NOTHING.",
            file=sys.stderr,
        )
        return None
    return path_src


def main(list_argv: list[str] | None = None) -> int:
    """Check every Python and ``.sql`` file under ``src/`` for masked-identifier comparisons.

    Parameters
    ----------
    list_argv : list of str, optional
        ``["--root", <dir>]`` to check a tree other than the working directory.

    Returns
    -------
    int
        ``0`` when the tree complies, ``1`` when it does not or ``src/`` is missing
        (a wrong working directory must not read as a pass).
        ``2`` on an unknown argument.
    """
    if has_unknown_argument(list_argv or []):
        print(
            f"FAIL: unknown argument(s) {list_argv!r}; only --root <dir> is accepted",
            file=sys.stderr,
        )
        return 2
    path_src = _resolve_src(list_argv or [])
    if path_src is None:
        return 1

    list_py, list_sql = _discovered_files(path_src)
    if not list_py and not list_sql:
        print(
            f"FAIL: 0 Python and 0 .sql files discovered under {_SRC_ROOT}/ - the identifier masking "
            f"check checked NOTHING. A wrong working directory or a broken glob reporting "
            f"success for having checked nothing is the exact failure this gate exists to "
            f"prevent.",
            file=sys.stderr,
        )
        return 1

    list_problems: list[str] = []
    for path_file in list_py:
        list_problems += check_python_file(path_file)
    for path_file in list_sql:
        list_problems += _sql_file_problems(path_file)

    for str_problem in list_problems:
        print(f"FAIL: {str_problem}")
    if list_problems:
        print(f"\n{len(list_problems)} identifier masking violation(s).")
        return 1

    print(
        f"OK: Identifier masking OK ({len(list_py)} Python file(s), {len(list_sql)} SQL "
        f"file(s) checked)."
    )
    return 0


if __name__ == "__main__":
    for cls_stream in (sys.stdout, sys.stderr):
        if hasattr(cls_stream, "reconfigure"):
            cls_stream.reconfigure(encoding="utf-8", errors="replace")

    sys.exit(main(sys.argv[1:]))
