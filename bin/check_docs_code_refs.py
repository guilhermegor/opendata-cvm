"""Resolve the symbols and import paths hand-written documentation cites against real code.

WHY THIS GATE. ``bin/check_docs_sections.py`` keys on page **slugs**; ``mkdocs build
--strict`` keys on **links**. Neither sees a **symbol**. A refactor renames or splits a
module, ``grep`` finds every importer, the test suite goes green — and a published docs page
keeps citing the deleted file, including a ``from … import …`` example that raises
``ModuleNotFoundError`` for anyone who copies it (blueprintx#159).

WHY SO NARROW. A docs<->code gate resolves free PROSE, which is exactly where a hand-rolled
gate turns into noise nobody can pay for — the trap this repo already hit at the ``bin/``
complexity ceiling (74% violating at ceiling 2, "a number nobody pays and therefore a gate
nobody keeps"). So this gate checks exactly one decidable shape: an ABSOLUTE
``from <dotted.path> import <Name[, ...]>`` statement inside a fenced ```python block, whose
top-level segment names a real first-party directory under ``<root>/src/``. Everything else
is deliberately out of scope:

- **Relative imports** (``from .foo import Bar``) — a docs page carries no real package
  context, so "relative to what" is undecidable from prose alone. The import regex below does
  not even match a leading dot, so these are never candidates.
- **A top segment that is not a real first-party directory under ``src/``** (stdlib,
  third-party, or a name this project does not own) — resolving those is either redundant
  (ruff/mypy already do it for real code) or actively unsafe: a tutorial page may legitimately
  narrate a HYPOTHETICAL feature (a "notes" walkthrough, say) whose class names were never
  meant to exist as real files.
- **Bare backtick mentions** (`` `apply_dtypes` ``) — a sentence, not a statement. The
  false-positive rate for prose mentions is far higher than for an executable-shaped block.
- **Bare ``import x.y``** (no ``from``) — the issue's own reported failure mode is the
  ``from … import …`` tutorial line; a bare import is rarer in docs and adds a second shape to
  get wrong for little real coverage.

RESOLUTION, two levels. (1) The MODULE must resolve to a real ``.py``/package under ``src/``
— this alone catches the ``ModuleNotFoundError`` case the issue reports. (2) Each imported
NAME must be defined at the module's top level (``def``/``class``/assignment/``__all__``/a
re-export) — catching a renamed export inside a file that still exists. Level 2 is skipped
for a module that already failed level 1 (no double-counting one defect), for a target file
that fails to parse (a defect for a *different* gate to catch), and for ``from x import *``
(nothing to check a wildcard against).

ZERO IS A LEGITIMATE STATE HERE, unlike the sibling gates' zero-discovery guard
(#111/#238's "a cwd-relative glob silently matching nothing reads as clean instead of
broken"). Those gates key on something structurally guaranteed to exist (a `.py` file
under `src/`, a canonical docs slug); this one keys on CONTENT — whether a doc happens to
show a fenced, first-party, absolute import — and a project can legitimately never do
that (measured: `lib-minimal`'s shipped docs carry zero fenced ```python blocks at all).
Forcing a non-zero floor here would fail every such project for a reason unrelated to any
defect — exactly the "gate nobody can pay" trap. So the printed success line always states
BOTH counts explicitly (raw import statements found, and the in-scope subset actually
checked against ``src/``) — a zero is visible, never silent, but it is not an error. Two
sub-cases of "0 in-scope candidates" are both normal: no ``src/`` exists at this
``--root`` (this gate travels with the template it polices, same precedent as the ``bin/``
complexity ceiling), or the docs only ever cite third-party/stdlib names.

Escape hatch, matching ``# complexity-ok: <reason>``: an HTML comment
``<!-- docs-refs-ok: <reason> -->`` on its own line, immediately before the opening ```` ```
```` fence (blank lines tolerated in between), exempts the WHOLE block — a "before" example,
a changelog entry naming a deleted file on purpose, or any other deliberately-wrong sample.
The reason is required; a bare marker does not match and is treated as ordinary prose.

Every finding is a hard error (exit 1).
"""

import ast
import os
import pathlib
import re
import sys


PATH_DEFAULT_ROOT = pathlib.Path(__file__).resolve().parent.parent
PATH_ROOT = PATH_DEFAULT_ROOT

TUPLE_SKIP_DIRS = ("__pycache__", ".git", ".mypy_cache", ".pytest_cache", ".ruff_cache")

_RE_FENCE_OPEN = re.compile(r"^(\s*)(`{3,}|~{3,})\s*(?:python|py)(?:\s.*)?$")
_RE_FENCE_ANY = re.compile(r"^\s*(`{3,}(?=[^`]*$)|~{3,})")
_RE_ESCAPE_HATCH = re.compile(r"^\s*<!--\s*docs-refs-ok:\s*(\S.*?)\s*-->\s*$")
_RE_ABS_IMPORT = re.compile(r"^from\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s+import\s+(.+)$")


def first_party_roots(path_src: pathlib.Path) -> set[str]:
    """Return the real first-party top-level package/module names under ``src/``.

    Parameters
    ----------
    path_src : pathlib.Path
        The project's ``src/`` directory (may not exist).

    Returns
    -------
    set of str
        Directory names that are real packages (carry ``__init__.py``) plus top-level
        ``.py`` module stems. Empty when ``src/`` is absent — a legitimate state, not
        an error; see the module docstring.
    """
    if not path_src.is_dir():
        return set()
    set_names: set[str] = set()
    for path_child in path_src.iterdir():
        if path_child.name in TUPLE_SKIP_DIRS or path_child.name.startswith("."):
            continue
        if path_child.is_dir() and (path_child / "__init__.py").is_file():
            set_names.add(path_child.name)
        elif path_child.suffix == ".py":
            set_names.add(path_child.stem)
    return set_names


def in_scope_roots(path_src: pathlib.Path) -> set[str]:
    """Return the top-level names this gate will attempt to resolve.

    Parameters
    ----------
    path_src : pathlib.Path
        The project's ``src/`` directory (may not exist).

    Returns
    -------
    set of str
        The real first-party directories under ``src/`` — never a static list of
        template layer names (``utils``, ``config``, ...): a name with no directory here
        can only fail "module not found", which is noise, not a finding. Empty when
        ``src/`` does not exist: with nothing to resolve against, every candidate would
        fail identically regardless of the static list, which is noise, not a finding
        (the same reasoning `lint_deps.sh`/deptry documents for its own BlueprintX-side
        skip).
    """
    if not path_src.is_dir():
        return set()
    return first_party_roots(path_src)


def resolve_module(path_src: pathlib.Path, str_module: str) -> pathlib.Path | None:
    """Return the source file a dotted module path names, or ``None`` when it does not exist.

    Parameters
    ----------
    path_src : pathlib.Path
        The project's ``src/`` directory.
    str_module : str
        A dotted, absolute module path (e.g. ``chassis.db.domain.ports``).

    Returns
    -------
    pathlib.Path or None
        The resolved ``.py`` file, or ``None`` when neither a package nor a module matches.
    """
    path_candidate = path_src.joinpath(*str_module.split("."))
    path_init = path_candidate / "__init__.py"
    if path_init.is_file():
        return path_init
    path_module = path_candidate.with_suffix(".py")
    return path_module if path_module.is_file() else None


def _all_entries(cls_assign: ast.Assign | ast.AnnAssign | ast.AugAssign) -> list[str]:
    """Return the string literals of an ``__all__ = [...]`` (or ``:``-annotated, or ``+=``) line.

    Parameters
    ----------
    cls_assign : ast.Assign or ast.AnnAssign or ast.AugAssign
        A top-level assignment node.

    Returns
    -------
    list of str
        The listed export names, or an empty list when this assignment is not ``__all__``.
    """
    list_targets = (
        cls_assign.targets if isinstance(cls_assign, ast.Assign) else [cls_assign.target]
    )
    bool_is_all = any(
        isinstance(cls_t, ast.Name) and cls_t.id == "__all__" for cls_t in list_targets
    )
    if not bool_is_all or not isinstance(cls_assign.value, ast.List | ast.Tuple):
        return []
    return [
        cls_elt.value
        for cls_elt in cls_assign.value.elts
        if isinstance(cls_elt, ast.Constant) and isinstance(cls_elt.value, str)
    ]


def _target_names(cls_target: ast.expr) -> set[str]:
    """Return the plain names an assignment target binds.

    ``a, (b, *c) = ...`` binds ``a``, ``b`` and ``c``. ``cache[key] = v`` and ``obj.attr = v``
    bind nothing at module level, so the names inside them are not collected.

    Parameters
    ----------
    cls_target : ast.expr
        One target of an assignment.

    Returns
    -------
    set of str
        The names bound by the target.
    """
    if isinstance(cls_target, ast.Name):
        return {cls_target.id}
    if isinstance(cls_target, ast.Starred):
        return _target_names(cls_target.value)
    if isinstance(cls_target, ast.Tuple | ast.List):
        return {str_n for cls_e in cls_target.elts for str_n in _target_names(cls_e)}
    return set()


def _loop_and_with_names(cls_node: ast.stmt) -> set[str]:
    """Return the names a ``for`` target or the ``as`` parts of a ``with`` statement bind.

    Parameters
    ----------
    cls_node : ast.stmt
        A top-level statement.

    Returns
    -------
    set of str
        The bound names, or an empty set for any other statement.
    """
    if isinstance(cls_node, ast.For | ast.AsyncFor):
        return _target_names(cls_node.target)
    if isinstance(cls_node, ast.With | ast.AsyncWith):
        return {
            str_n
            for cls_item in cls_node.items
            if cls_item.optional_vars is not None
            for str_n in _target_names(cls_item.optional_vars)
        }
    return set()


def _bound_names(cls_node: ast.stmt) -> set[str]:
    """Return the names one top-level statement binds.

    Parameters
    ----------
    cls_node : ast.stmt
        A top-level statement of a module.

    Returns
    -------
    set of str
        The ``def``/``class`` name, imported (or ``*``) names, or assignment targets.
    """
    if isinstance(cls_node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return {cls_node.name}
    if isinstance(cls_node, ast.Import):
        return {cls_alias.asname or cls_alias.name.split(".")[0] for cls_alias in cls_node.names}
    if isinstance(cls_node, ast.ImportFrom):
        return {cls_alias.asname or cls_alias.name for cls_alias in cls_node.names}
    if isinstance(cls_node, ast.Assign):
        return {str_n for cls_t in cls_node.targets for str_n in _target_names(cls_t)}
    if (
        isinstance(cls_node, ast.AnnAssign)
        and cls_node.value is not None
        and isinstance(cls_node.target, ast.Name)
    ):
        return {cls_node.target.id}
    return _loop_and_with_names(cls_node)


def _flatten_blocks(list_body: list[ast.stmt]) -> list[ast.stmt]:
    """Return the statements of a module body, descending into ``if``/``try``/``with`` blocks.

    Parameters
    ----------
    list_body : list of ast.stmt
        The statements to flatten.

    Returns
    -------
    list of ast.stmt
        The statements themselves plus those nested in top-level conditionals, so an optional
        import fallback or a ``TYPE_CHECKING`` import counts as a binding.
    """
    list_flat: list[ast.stmt] = []
    for cls_node in list_body:
        list_flat.append(cls_node)
        if isinstance(cls_node, ast.If | ast.With | ast.AsyncWith | ast.For | ast.While):
            list_flat += _flatten_blocks(cls_node.body + getattr(cls_node, "orelse", []))
        elif isinstance(cls_node, ast.Match):
            list_flat += _flatten_blocks(
                [cls_s for cls_c in cls_node.cases for cls_s in cls_c.body]
            )
        elif isinstance(cls_node, ast.Try | ast.TryStar):
            list_flat += _flatten_blocks(
                cls_node.body
                + [cls_stmt for cls_handler in cls_node.handlers for cls_stmt in cls_handler.body]
                + cls_node.orelse
                + cls_node.finalbody
            )
    return list_flat


def defined_names(path_module: pathlib.Path) -> set[str] | None:
    """Return every top-level name a module defines, exports, or re-exports.

    Parameters
    ----------
    path_module : pathlib.Path
        A resolved ``.py`` source file.

    Returns
    -------
    set of str or None
        Top-level ``def``/``class``/assignment targets, re-exported import names, and any
        ``__all__`` string entries - the latter only when the module star-imports, because
        then a name may be bound where this gate cannot see it; with no star-import an
        ``__all__`` entry that nothing binds is stale and is not a defined name. ``None``
        when the file cannot be parsed - a defect for a different gate (ruff/the syntax
        itself) to catch, not this one; the caller must then skip level-2 checking rather
        than report a false symbol mismatch.
    """
    try:
        cls_tree = ast.parse(
            path_module.read_text(encoding="utf-8-sig"), filename=str(path_module)
        )
    except (SyntaxError, UnicodeDecodeError):
        return None

    set_names: set[str] = set()
    for cls_node in _flatten_blocks(cls_tree.body):
        set_names |= _bound_names(cls_node)
    if "*" in set_names:
        for cls_node in cls_tree.body:
            if isinstance(cls_node, ast.Assign | ast.AnnAssign | ast.AugAssign):
                set_names.update(_all_entries(cls_node))
    return set_names


def strip_inline_comment(str_line: str) -> str:
    """Return ``str_line`` with any trailing ``# comment`` removed.

    Safe to cut at the first ``#``: the only text this module feeds here is an import
    statement's module path and name list, and neither can contain a string literal — so no
    ``#`` is ever inside one.

    Parameters
    ----------
    str_line : str
        A line, or fragment, of an import statement.

    Returns
    -------
    str
        ``str_line`` up to the first ``#``, right-stripped.
    """
    return str_line.split("#")[0].rstrip()


def parse_names(str_names: str) -> list[str]:
    """Split an import statement's name list into individual imported names.

    Parameters
    ----------
    str_names : str
        Everything after ``import `` — e.g. ``"Foo, Bar as Baz"`` or a joined
        multi-line ``"(Foo, Bar,)"`` group. A trailing ``# comment`` is dropped: docs
        routinely annotate an example import, and keeping the comment turns the name into
        one that no module can define.

    Returns
    -------
    list of str
        Imported names with ``as`` aliases, a trailing comma and any inline comment
        stripped; ``*`` dropped.
    """
    str_clean = strip_inline_comment(str_names).replace("\\", " ").split(";")[0].strip()
    if str_clean.startswith("("):
        str_clean = str_clean[1:]
    if str_clean.endswith(")"):
        str_clean = str_clean[:-1]
    list_names = []
    for str_part in str_clean.split(","):
        str_name = re.split(r"\s+as\s+", str_part.strip(), maxsplit=1)[0].strip()
        if str_name and str_name != "*":
            list_names.append(str_name)
    return list_names


def _closes_fence(str_line: str, str_marker: str) -> bool:
    """Return whether a line closes a fence opened with ``str_marker``.

    Parameters
    ----------
    str_line : str
        The candidate closing line.
    str_marker : str
        The opening run of backticks or tildes.

    Returns
    -------
    bool
        ``True`` for a run of the same character at least as long as the opener.
    """
    str_run = str_line.strip()
    return len(str_run) >= len(str_marker) and set(str_run) == {str_marker[0]}


def fenced_python_blocks(path_md: pathlib.Path) -> list[tuple[int, list[str], bool]]:
    """Return every fenced ```python block in a markdown file, with its escape-hatch state.

    Parameters
    ----------
    path_md : pathlib.Path
        The markdown file to scan.

    Returns
    -------
    list of tuple
        ``(first_code_lineno, body_lines, exempt)`` per block. ``exempt`` is ``True`` when
        a ``<!-- docs-refs-ok: <reason> -->`` comment sat immediately before the opening
        fence (blank lines tolerated in between).
    """
    list_lines = path_md.read_text(encoding="utf-8-sig").splitlines()
    list_blocks: list[tuple[int, list[str], bool]] = []
    bool_exempt_next = False
    int_i = 0
    while int_i < len(list_lines):
        str_line = list_lines[int_i]
        if _RE_ESCAPE_HATCH.match(str_line):
            bool_exempt_next = True
        elif _RE_FENCE_OPEN.match(str_line):
            str_indent, str_marker = _RE_FENCE_OPEN.match(str_line).groups()
            int_j = int_i + 1
            while int_j < len(list_lines) and not _closes_fence(list_lines[int_j], str_marker):
                int_j += 1
            list_body = [
                str_body[len(str_indent) :] if str_body.startswith(str_indent) else str_body
                for str_body in list_lines[int_i + 1 : int_j]
            ]
            list_blocks.append((int_i + 2, list_body, bool_exempt_next))
            bool_exempt_next = False
            int_i = int_j
        elif cls_other := _RE_FENCE_ANY.match(str_line):
            int_i += 1
            while int_i < len(list_lines) and not _closes_fence(
                list_lines[int_i], cls_other.group(1)
            ):
                int_i += 1
            bool_exempt_next = False
        elif str_line.strip():
            bool_exempt_next = False
        int_i += 1
    return list_blocks


def import_statements(list_body: list[str], int_first_lineno: int) -> list[tuple[int, str, str]]:
    """Return every top-level absolute ``from … import …`` line in a code block.

    Parameters
    ----------
    list_body : list of str
        The block's code lines (fence markers excluded).
    int_first_lineno : int
        1-based file line number of ``list_body[0]``.

    Returns
    -------
    list of tuple
        ``(lineno, module, names)`` per statement. A parenthesised multi-line name group is
        joined onto one string before it is returned.
    """
    list_found: list[tuple[int, str, str]] = []
    int_i = 0
    while int_i < len(list_body):
        cls_match = _RE_ABS_IMPORT.match(list_body[int_i])
        if not cls_match:
            int_i += 1
            continue
        str_module, str_names = cls_match.group(1), cls_match.group(2)
        int_lineno = int_first_lineno + int_i
        str_names = strip_inline_comment(str_names)
        while str_names.rstrip().endswith("\\") and int_i + 1 < len(list_body):
            int_i += 1
            str_names = str_names.rstrip()[:-1] + " " + strip_inline_comment(list_body[int_i])
        if str_names.strip().startswith("(") and ")" not in str_names:
            int_i += 1
            while int_i < len(list_body):
                str_fragment = strip_inline_comment(list_body[int_i])
                str_names += " " + str_fragment
                if ")" in str_fragment:
                    break
                int_i += 1
        list_found.append((int_lineno, str_module, str_names))
        int_i += 1
    return list_found


def candidate_problem(
    path_src: pathlib.Path, str_module: str, list_names: list[str]
) -> str | None:
    """Return a finding message for one in-scope import candidate, or ``None`` when it is fine.

    Parameters
    ----------
    path_src : pathlib.Path
        The project's ``src/`` directory.
    str_module : str
        The dotted module path the docs cite.
    list_names : list of str
        The names the docs import from it.

    Returns
    -------
    str or None
        A human-readable finding, or ``None`` when the module resolves and every named
        symbol is defined (or the target could not be parsed, in which case level 2 is
        skipped rather than guessed at). A name that is not defined in the module but
        resolves as a **submodule** of it is accepted: ``from chassis import widgets`` is
        valid Python whether or not ``chassis/__init__.py`` re-exports the name.
    """
    path_module = resolve_module(path_src, str_module)
    if path_module is None:
        return f"module not found: {str_module}"
    set_defined = defined_names(path_module)
    if set_defined is None:
        return None
    list_missing = [
        str_name
        for str_name in list_names
        if str_name not in set_defined
        and resolve_module(path_src, f"{str_module}.{str_name}") is None
    ]
    if list_missing:
        str_rel = path_module.relative_to(path_src.parent)
        return f"{', '.join(list_missing)} not defined in {str_module} ({str_rel})"
    return None


def _walk_markdown(path_docs: pathlib.Path) -> list[pathlib.Path]:
    """Return every ``*.md`` under ``path_docs``, descending into directory symlinks.

    MkDocs walks ``docs/`` with ``followlinks=True``, so a page behind a directory symlink
    is published; ``Path.rglob`` does not descend into one and would leave it unchecked. A
    directory whose real path is an ancestor on its own branch is pruned so a symlink loop
    terminates (``check_docs_gap.py`` is the gate that reports the loop).

    Parameters
    ----------
    path_docs : pathlib.Path
        The docs directory.

    Returns
    -------
    list of pathlib.Path
        Markdown files, unsorted.
    """
    list_found: list[pathlib.Path] = []
    dict_ancestors: dict[str, frozenset[str]] = {str(path_docs): frozenset()}
    for str_dir, list_dirs, list_names in os.walk(path_docs, followlinks=True):
        str_real = os.path.realpath(str_dir)
        set_ancestors = dict_ancestors[str_dir]
        if str_real in set_ancestors:
            list_dirs.clear()
            continue
        for str_sub in list_dirs:
            dict_ancestors[os.path.join(str_dir, str_sub)] = set_ancestors | {str_real}
        list_found.extend(
            pathlib.Path(str_dir) / str_name for str_name in list_names if str_name.endswith(".md")
        )
    return list_found


def doc_files(path_root: pathlib.Path) -> list[pathlib.Path]:
    """Return every markdown file this gate scans: ``docs/**/*.md`` plus a root ``README.md``.

    Parameters
    ----------
    path_root : pathlib.Path
        The project root.

    Returns
    -------
    list of pathlib.Path
        Sorted markdown files, empty when the project ships neither.
    """
    path_docs = path_root / "docs"
    list_files = sorted(_walk_markdown(path_docs)) if path_docs.is_dir() else []
    path_readme = path_root / "README.md"
    if path_readme.is_file():
        list_files.append(path_readme)
    return list_files


def scan_file(
    path_md: pathlib.Path, path_src: pathlib.Path, set_first_party: set[str]
) -> tuple[int, int, list[str]]:
    """Scan one markdown file; return its candidate counts and any findings.

    Parameters
    ----------
    path_md : pathlib.Path
        The markdown file to scan.
    path_src : pathlib.Path
        The project's ``src/`` directory (for resolving in-scope candidates).
    set_first_party : set of str
        Real first-party top-level names, from :func:`first_party_roots`.

    Returns
    -------
    tuple of (int, int, list of str)
        Raw candidate count (scope filter not applied), in-scope candidate count, and
        findings — each already formatted as ``path:line: message``. See the module
        docstring for why the two counts are tracked separately.
    """
    int_raw = 0
    int_scoped = 0
    list_problems = []
    try:
        list_blocks = fenced_python_blocks(path_md)
    except UnicodeDecodeError as cls_exc:
        return 0, 0, [f"{path_md}: not UTF-8, cannot be scanned ({cls_exc.reason})"]
    for int_start, list_body, bool_exempt in list_blocks:
        if bool_exempt:
            continue
        for int_lineno, str_module, str_names in import_statements(list_body, int_start):
            int_raw += 1
            if str_module.split(".")[0] not in set_first_party:
                continue
            int_scoped += 1
            str_problem = candidate_problem(path_src, str_module, parse_names(str_names))
            if str_problem:
                list_problems.append(f"{path_md}:{int_lineno}: {str_problem}")
    return int_raw, int_scoped, list_problems


_INT_FLAG_WITH_VALUE = 2


def has_unknown_argument(list_argv: list) -> bool:
    """Return whether ``list_argv`` holds anything but an optional ``--root <dir>``.

    Parameters
    ----------
    list_argv : list of str
        The command-line arguments after the script name.

    Returns
    -------
    bool
        ``True`` for a mistyped flag or a surplus argument, which ``main`` rejects with exit 2
        rather than silently scanning this script's own tree.
    """
    return list_argv[:1] not in ([], ["--root"]) or len(list_argv) > _INT_FLAG_WITH_VALUE


def argv_problem(list_argv: list) -> tuple[int, str]:
    """Return the exit code and message for a bad command line, or ``(0, "")``.

    Parameters
    ----------
    list_argv : list of str
        The command-line arguments after the script name.

    Returns
    -------
    tuple of (int, str)
        ``2`` for an unknown argument, ``1`` for a ``--root`` with no directory or one that
        is not a directory, ``0`` with an empty message when the arguments are usable.
    """
    if has_unknown_argument(list_argv):
        return 2, f"FAIL: unknown argument(s) {list_argv!r}; only --root <dir> is accepted"
    if list_argv and len(list_argv) < _INT_FLAG_WITH_VALUE:
        return 1, "FAIL: --root needs a directory"
    if list_argv and not pathlib.Path(list_argv[1]).is_dir():
        return 1, f"FAIL: --root {list_argv[1]} is not a directory"
    return 0, ""


def main(list_argv: list) -> int:
    """Resolve every in-scope docs import against the project's ``src/`` tree.

    Parameters
    ----------
    list_argv : list of str
        ``["--root", <dir>]`` to check a tree other than this file's own project, else empty.

    Returns
    -------
    int
        0 when the docs check out (or the project ships no docs at all, or no in-scope
        import statement, both legitimate — see the module docstring), 1 on any finding,
        2 on an unknown argument.
    """
    global PATH_ROOT  # noqa: PLW0603 — same documented seam as check_function_length.py
    int_rc, str_message = argv_problem(list_argv)
    if int_rc:
        print(str_message)
        return int_rc
    PATH_ROOT = pathlib.Path(list_argv[1]).resolve() if list_argv else PATH_DEFAULT_ROOT

    list_docs = doc_files(PATH_ROOT)
    if not list_docs:
        print("No docs/ or README.md - skipping docs-code-refs check.")
        return 0

    path_src = PATH_ROOT / "src"
    set_first_party = in_scope_roots(path_src)
    int_raw_total = 0
    int_scoped_total = 0
    list_problems: list[str] = []
    for path_md in list_docs:
        int_raw, int_scoped, list_file_problems = scan_file(path_md, path_src, set_first_party)
        int_raw_total += int_raw
        int_scoped_total += int_scoped
        list_problems.extend(list_file_problems)

    for str_problem in list_problems:
        print(str_problem)
    if list_problems:
        print(
            f"\n{len(list_problems)} finding(s). A docs page citing a deleted module or a "
            f"renamed symbol is a broken tutorial, not a broken build - fix the citation, "
            f"or add `<!-- docs-refs-ok: <reason> -->` above the block if it is deliberate."
        )
        return 1

    print(
        f"OK: docs-code-refs OK ({len(list_docs)} doc file(s) scanned, {int_raw_total} import "
        f"statement(s) found, {int_scoped_total} first-party candidate(s) checked against "
        f"{path_src})"
    )
    return 0


if __name__ == "__main__":
    for cls_stream in (sys.stdout, sys.stderr):
        if hasattr(cls_stream, "reconfigure"):
            cls_stream.reconfigure(encoding="utf-8", errors="replace")

    sys.exit(main(sys.argv[1:]))
