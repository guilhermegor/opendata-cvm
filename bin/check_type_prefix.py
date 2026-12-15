#!/usr/bin/env python
"""Enforce the type-prefix naming rule from ``.claude/CLAUDE.md`` ("Naming conventions").

Every variable name must start with a type prefix (``str_``, ``int_``, ``df_``, ...), leading
underscores ignored and case ignored, so ``_PATH_BIN`` passes and ``_BIN`` fails. The prefix
vocabulary is read from the Markdown table in ``.claude/CLAUDE.md`` at run time, so editing the
table changes the gate. The one restated part is ``DICT_ANNOTATION_PREFIX`` (annotation to
prefix), used only by the non-blocking ``--mismatches`` measurement: the table's Type column is
prose (``bool`` (or ``is_``/``has_``/``can_``)), not a parseable type name.

Covered binding sites, in ``src/``, ``tests/`` and ``bin/``: assignment targets (module, class
and function scope, annotated and walrus included), ``for`` / comprehension / ``with`` / ``except``
targets and every parameter (positional, keyword-only, ``*args``, ``**kwargs``, lambda).

Exempt, because the code does not choose the name:

- ``self`` / ``cls`` (the receiver), dunders and ``_``;
- a parameter of a ``test_*`` function or ``@pytest.fixture`` function in ``tests/`` whose name
  is a fixture shipped by pytest or by an installed pytest plugin (``pytest11`` entry point).
  The registry is built by parsing those packages for ``@fixture``-decorated functions, so it
  tracks the installed versions; fixtures defined in this repository are NOT exempt, because the
  repository chose those names;
- a module- or class-level ``model_config`` / ``pytestmark`` / ``pytest_plugins``, which pydantic
  and pytest read by that exact name;
- every parameter of a module-level ``pytest_*`` hook implementation in a ``conftest.py`` under
  ``tests/``, which pluggy matches by name;
- a module-level ``collect_ignore`` / ``collect_ignore_glob`` (pytest reads them by name;
  a class-level one is the repository's own name and keeps the rule), and a
  name that declares a type: ``X: TypeAlias = ...``, ``type X = ...`` and a call to the
  imported ``typing`` ``TypeVar`` / ``ParamSpec`` / ``TypeVarTuple`` / ``NewType``;
- a parameter of a method that directly overrides a non-dunder method declared (outside
  ``object``) by an imported third-party base class, resolved by importing the base, because
  the override must keep the parent's keyword names. Only names in the base method's own
  signature are exempt: a parameter the override adds is the repository's choice. Dunders
  such as ``__init__`` are not exempt: their parameters are the subclass's own choice.

A line-scoped opt-out, ``# prefix-ok: <reason>`` (the reason is required, as with
``# dtype-ok:`` in ``check_dtypes``), exempts every binding on that line: use it for a name the
library publishes, such as a public keyword parameter, whose rename would be a breaking change.

Not covered: instance attributes (``self.x = ...``), which are attribute stores, not names.

Prefix-vs-annotation mismatches (``int_x: str``) are measured by ``--mismatches`` and are not
part of the blocking check: the annotation only names a type for the unambiguous builtin and
library types in ``DICT_ANNOTATION_PREFIX``.

Usage::

    python bin/check_type_prefix.py [FILE | DIR ...]   # exit 1 on a naming finding
    python bin/check_type_prefix.py --report     # per-area counts, exit 0 on findings
    python bin/check_type_prefix.py --mismatches # prefix-vs-annotation disagreements

Exit codes: 0 clean, 1 naming findings in a readable scan, 2 unknown option, 3 prefix table
unreadable, 4 a file or directory could not be read or parsed (or an argument names a missing
path or a directory outside the scan directories), 5 the script itself crashed. Broken input
wins over naming findings: when both occur the findings are printed and the exit code is still
4, so a scan that could not look at everything never reads as a plain finding.

``--report`` and ``--mismatches`` are measurements: they print skipped inputs to stderr but
exit 0 for them and for findings, while an unknown option (2), an unreadable table (3) or a
crash (5) still fail them. Read an incomplete report from its ``skipped`` lines, not from the
exit code.
"""

import ast
import collections
import functools
import importlib
import importlib.machinery
import importlib.metadata
import importlib.util
import inspect
import io
import os
import pathlib
import re
import sys
import tokenize
import types


PATH_ROOT = pathlib.Path(__file__).resolve().parent.parent
PATH_TABLE = PATH_ROOT / ".claude" / "CLAUDE.md"
STR_TABLE_HEADING = "## Naming conventions"
TUPLE_SCAN_DIRS = ("src", "tests", "bin")
STR_PYTEST_PLUGIN_GROUP = "pytest11"
RE_TABLE_PREFIX = re.compile(r"`([a-z]+)_`")
TUPLE_PSEUDO_FIXTURES = ("request",)
TUPLE_RECEIVERS = ("self", "cls")
TUPLE_FLAGS = ("--report", "--mismatches")
INT_TABLE_UNREADABLE = 3
INT_INPUT_UNREADABLE = 4
TUPLE_UNREADABLE_SOURCES = ("io", "syntax")
TUPLE_TYPE_ALIAS = (getattr(ast, "TypeAlias", ()),)
RE_OPT_OUT = re.compile(r"#\s*prefix-ok:\s*\S")
TUPLE_FRAMEWORK_NAMES = (
	"model_config",
	"pytestmark",
	"pytest_plugins",
	"collect_ignore",
	"collect_ignore_glob",
)
TUPLE_MODULE_ONLY_NAMES = ("collect_ignore", "collect_ignore_glob")
TUPLE_TYPE_FACTORIES = ("TypeVar", "ParamSpec", "TypeVarTuple", "NewType")
TUPLE_TYPING_MODULES = ("typing", "typing_extensions")
STR_TYPE_ALIAS = "TypeAlias"
INT_INTERNAL_ERROR = 5
FN_WALK = os.walk
FN_PARSE = ast.parse
DICT_SCOPE_CACHE = {}
DICT_OVERRIDE_CACHE = {}
DICT_ANNOTATION_PREFIX = {
	"str": ("str", "json"),
	"int": ("int",),
	"float": ("float",),
	"bool": ("bool", "is", "has", "can"),
	"bytes": ("bytes",),
	"list": ("list",),
	"tuple": ("tuple",),
	"dict": ("dict",),
	"Decimal": ("decimal",),
	"Path": ("path",),
	"DataFrame": ("df",),
	"Series": ("series",),
	"ndarray": ("arr",),
	"Callable": ("fn",),
	"Pattern": ("re",),
	"datetime": ("dt",),
	"date": ("dt",),
}


def table_prefixes(path_table: pathlib.Path = PATH_TABLE) -> tuple:
	"""Read the prefix vocabulary from the naming-conventions table.

	Parameters
	----------
	path_table : pathlib.Path
		The ``CLAUDE.md`` holding the "Naming conventions" section.

	Returns
	-------
	tuple of str
		Every backticked ``xxx_`` token between the section heading and the next ``## `` heading,
		in order of appearance, without the trailing underscore.

	Raises
	------
	ValueError
		When the section or its table is missing, so the gate cannot pass vacuously.
	"""
	list_lines = path_table.read_text(encoding="utf-8").splitlines()
	list_found = []
	bool_inside = False
	for str_line in list_lines:
		if str_line.startswith(STR_TABLE_HEADING):
			bool_inside = True
			continue
		if bool_inside and str_line.startswith("## "):
			break
		if bool_inside and str_line.startswith("|"):
			list_found.extend(RE_TABLE_PREFIX.findall(str_line))
	if not list_found:
		raise ValueError(f"no prefix table found under '{STR_TABLE_HEADING}' in {path_table}")
	return tuple(dict.fromkeys(list_found))


def has_prefix(str_name: str, tuple_prefixes: tuple) -> bool:
	"""Return whether a name starts with a table prefix, ignoring underscores and case.

	Parameters
	----------
	str_name : str
		The identifier under test.
	tuple_prefixes : tuple of str
		Prefixes without the trailing underscore.

	Returns
	-------
	bool
		True when the name, stripped of leading underscores, begins with ``<prefix>_``.
	"""
	str_stripped = str_name.lstrip("_").lower()
	return any(str_stripped.startswith(f"{str_prefix}_") for str_prefix in tuple_prefixes)


def fixture_public_name(cls_func: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
	"""Return the name a fixture is requested by: its ``name=`` alias, else the function name.

	Parameters
	----------
	cls_func : ast.FunctionDef or ast.AsyncFunctionDef
		A function carrying a ``fixture`` decorator.

	Returns
	-------
	str
		The literal ``name=`` keyword of the decorator call when present, otherwise the
		function's own name.
	"""
	for cls_dec in cls_func.decorator_list:
		if not isinstance(cls_dec, ast.Call) or not is_fixture_decorator(cls_dec):
			continue
		for cls_kw in cls_dec.keywords:
			if cls_kw.arg == "name" and isinstance(cls_kw.value, ast.Constant):
				return str(cls_kw.value.value)
	return cls_func.name


def note_unreadable(cls_error: OSError) -> None:
	"""Tell stderr that a directory could not be listed while walking.

	Parameters
	----------
	cls_error : OSError
		The error ``os.walk`` hands to its ``onerror`` callback.
	"""
	print(
		f"{cls_error.filename}: cannot read the directory ({cls_error.strerror})", file=sys.stderr
	)


def walk_python_files(path_root: pathlib.Path, fn_onerror: object) -> list:
	"""List the ``.py`` files under a directory, reporting every subtree the walk cannot read.

	Parameters
	----------
	path_root : pathlib.Path
		The directory to walk.
	fn_onerror : callable
		Receives the ``OSError`` of each directory that cannot be listed, so none is skipped
		in silence (``Path.rglob`` has no such channel).

	Returns
	-------
	list of pathlib.Path
		Every ``.py`` file found, unsorted.
	"""
	return [
		pathlib.Path(str_root, str_name)
		for str_root, _, list_names in FN_WALK(path_root, onerror=fn_onerror)
		for str_name in list_names
		if str_name.endswith(".py")
	]


def fixture_names_in(path_dir: pathlib.Path) -> list:
	"""Collect the names of ``@fixture`` / ``@pytest.fixture`` functions under a directory.

	Parameters
	----------
	path_dir : pathlib.Path
		A package directory, parsed statically (never imported).

	Returns
	-------
	list of str
		Function names carrying a ``fixture`` decorator, bare, attribute or called.
	"""
	list_names = []
	for path_file in (
		[path_dir] if path_dir.is_file() else walk_python_files(path_dir, note_unreadable)
	):
		try:
			cls_tree = FN_PARSE(path_file.read_text(encoding="utf-8"))
		except (OSError, SyntaxError, UnicodeDecodeError, ValueError, RecursionError):
			print(f"fixture registry: skipped unparsable {path_file}", file=sys.stderr)
			continue
		for cls_node in ast.walk(cls_tree):
			if isinstance(cls_node, ast.FunctionDef | ast.AsyncFunctionDef) and any(
				is_fixture_decorator(cls_dec) for cls_dec in cls_node.decorator_list
			):
				list_names.append(fixture_public_name(cls_node))
			elif isinstance(cls_node, ast.Assign) and is_fixture_application(cls_node.value):
				list_names.extend(assignment_fixture_names(cls_node))
	return list_names


def assignment_fixture_names(cls_assign: ast.Assign) -> list:
	"""Return the names a ``name = fixture(...)(fn)`` assignment is requested by.

	Parameters
	----------
	cls_assign : ast.Assign
		An assignment whose value applies ``fixture``.

	Returns
	-------
	list of str
		The literal ``name=`` of the fixture call when present, else the assignment targets.
	"""
	cls_value = cls_assign.value
	cls_fixture = cls_value if is_fixture_decorator(cls_value) else cls_value.func
	for cls_kw in cls_fixture.keywords:
		if cls_kw.arg == "name" and isinstance(cls_kw.value, ast.Constant):
			return [str(cls_kw.value.value)]
	return [cls_target.id for cls_target in cls_assign.targets if isinstance(cls_target, ast.Name)]


def is_fixture_application(cls_value: ast.expr) -> bool:
	"""Return whether an expression applies ``fixture`` to a function: ``fixture(...)(fn)``.

	Parameters
	----------
	cls_value : ast.expr
		The right-hand side of an assignment.

	Returns
	-------
	bool
		True for ``pytest.fixture()(fn)`` and ``pytest.fixture(fn)``, the assignment forms a plugin
		uses to publish one function under several names (pytest-mock's ``mocker`` family).
	"""
	if not isinstance(cls_value, ast.Call):
		return False
	return (is_fixture_decorator(cls_value) and bool(cls_value.args)) or (
		isinstance(cls_value.func, ast.Call) and is_fixture_decorator(cls_value.func)
	)


def is_fixture_decorator(cls_dec: ast.expr) -> bool:
	"""Return whether a decorator expression is ``fixture`` or ``pytest.fixture``.

	Parameters
	----------
	cls_dec : ast.expr
		One entry of a function's ``decorator_list``.

	Returns
	-------
	bool
		True for ``@fixture``, ``@pytest.fixture`` and their called forms.
	"""
	cls_target = cls_dec.func if isinstance(cls_dec, ast.Call) else cls_dec
	if isinstance(cls_target, ast.Attribute):
		return cls_target.attr == "fixture"
	return isinstance(cls_target, ast.Name) and cls_target.id == "fixture"


def find_module_spec(str_name: str) -> importlib.machinery.ModuleSpec | None:
	"""Locate a top-level module without importing it, treating a broken spec as absent.

	Parameters
	----------
	str_name : str
		A top-level module name.

	Returns
	-------
	importlib.machinery.ModuleSpec or None
		The spec, or ``None`` when the module is missing or ``find_spec`` raises ``ValueError``
		(a ``sys.modules`` entry whose ``__spec__`` is ``None``).
	"""
	try:
		return importlib.util.find_spec(str_name)
	except ValueError:
		return None


def entry_point_path(str_value: str) -> pathlib.Path | None:
	"""Locate, without importing, what a ``pytest11`` entry point names.

	Parameters
	----------
	str_value : str
		The entry point value, ``package.module[:attr]``.

	Returns
	-------
	pathlib.Path or None
		The package directory when the entry point is a package (its fixtures live in sibling
		modules), the single ``.py`` file when it is a submodule, ``None`` when not found.
	"""
	list_parts = str_value.split(":")[0].split(".")
	cls_spec = find_module_spec(list_parts[0])
	if cls_spec is None:
		return None
	if len(list_parts) == 1:
		if cls_spec.submodule_search_locations:
			return pathlib.Path(next(iter(cls_spec.submodule_search_locations)))
		return pathlib.Path(cls_spec.origin) if cls_spec.origin else None
	if not cls_spec.submodule_search_locations:
		return None
	for str_loc in cls_spec.submodule_search_locations:
		path_sub = pathlib.Path(str_loc, *list_parts[1:])
		if path_sub.with_suffix(".py").is_file():
			return path_sub.with_suffix(".py")
		if path_sub.is_dir():
			return path_sub
	return None


@functools.cache
def pytest_fixture_registry() -> tuple:
	"""Build the set of fixture names pytest and installed pytest plugins inject.

	Returns
	-------
	tuple of str
		Names defined by ``_pytest`` (plus ``request``, which pytest injects without a
		``@fixture`` function, hence ``TUPLE_PSEUDO_FIXTURES``) plus the module or package
		behind a ``pytest11``
		entry point (the entry-point module, never its whole top-level package), so the set
		follows the installed versions without a hand list. Cached per process.
	"""
	list_names = []
	list_dirs = []
	cls_spec = find_module_spec("_pytest")
	if cls_spec and cls_spec.submodule_search_locations:
		list_dirs.extend(pathlib.Path(str_loc) for str_loc in cls_spec.submodule_search_locations)
	for cls_entry in importlib.metadata.entry_points(group=STR_PYTEST_PLUGIN_GROUP):
		path_plugin = entry_point_path(cls_entry.value)
		if path_plugin is not None:
			list_dirs.append(path_plugin)
	for path_dir in list_dirs:
		list_names.extend(fixture_names_in(path_dir))
	return tuple(dict.fromkeys([*list_names, *TUPLE_PSEUDO_FIXTURES]))


TUPLE_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
TUPLE_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def import_bindings(cls_node: ast.AST) -> list:
	"""List the aliases one import statement binds; any other node binds none here.

	Parameters
	----------
	cls_node : ast.AST
		Any statement or expression node.

	Returns
	-------
	list of tuple
		``(lineno, name, (module, attribute))`` per alias; ``attribute`` is ``""`` for
		``import a.b as x``. A relative import binds its aliases with origin ``None``: first-party,
		never resolved, but it still shadows an earlier third-party alias of the same name.
	"""
	if isinstance(cls_node, ast.ImportFrom):
		bool_absolute = bool(cls_node.module) and cls_node.level == 0
		return [
			(
				cls_node.lineno,
				cls_alias.asname or cls_alias.name,
				(cls_node.module, cls_alias.name) if bool_absolute else None,
			)
			for cls_alias in cls_node.names
		]
	if not isinstance(cls_node, ast.Import):
		return []
	return [
		(
			cls_node.lineno,
			cls_alias.asname or cls_alias.name.split(".")[0],
			(cls_alias.name if cls_alias.asname else cls_alias.name.split(".")[0], ""),
		)
		for cls_alias in cls_node.names
	]


def match_bindings(cls_node: ast.AST) -> list:
	"""List the name a ``match`` pattern captures, which rebinds it like an assignment.

	Parameters
	----------
	cls_node : ast.AST
		Any node.

	Returns
	-------
	list of tuple
		``(lineno, name, None)`` for a capture (``case x``, ``*x``, ``**x``), else empty.
	"""
	if isinstance(cls_node, ast.MatchAs | ast.MatchStar) and cls_node.name:
		return [(cls_node.lineno, cls_node.name, None)]
	if isinstance(cls_node, ast.MatchMapping) and cls_node.rest:
		return [(cls_node.lineno, cls_node.rest, None)]
	return []


def scope_bindings(cls_scope: ast.AST) -> list:
	"""List the names one scope binds by import or definition, without entering nested scopes.

	Parameters
	----------
	cls_scope : ast.AST
		A module, function or class node.

	Returns
	-------
	list of tuple
		``(lineno, name, origin, col_offset)`` per binding; ``origin`` is ``(module, attribute)``
		for an import (``attribute`` is ``""`` for ``import a.b as x``) and ``None`` for any other
		binding, which shadows an earlier import of the same name. A function's parameters
		bind at its own line, so a parameter shadows an enclosing import for every class
		defined in the body.
	"""
	list_bindings = []
	cls_arguments = getattr(cls_scope, "args", None)
	if isinstance(cls_arguments, ast.arguments):
		list_bindings.extend(
			(cls_scope.lineno, cls_arg.arg, None, 0)
			for cls_arg in (
				*cls_arguments.posonlyargs,
				*cls_arguments.args,
				*cls_arguments.kwonlyargs,
				*filter(None, (cls_arguments.vararg, cls_arguments.kwarg)),
			)
		)
	list_stack = list(ast.iter_child_nodes(cls_scope))
	while list_stack:
		cls_node = list_stack.pop()
		list_bindings.extend(
			(*tuple_item, cls_node.col_offset)
			for tuple_item in (*import_bindings(cls_node), *match_bindings(cls_node))
		)
		if isinstance(cls_node, ast.Name) and isinstance(cls_node.ctx, ast.Store):
			list_bindings.append((cls_node.lineno, cls_node.id, None, cls_node.col_offset))
		if isinstance(cls_node, TUPLE_COMPREHENSIONS):
			list_bindings.extend(
				(cls_walrus.lineno, cls_walrus.target.id, None, cls_walrus.col_offset)
				for cls_walrus in ast.walk(cls_node)
				if isinstance(cls_walrus, ast.NamedExpr)
			)
			continue
		if isinstance(cls_node, TUPLE_SCOPE_NODES):
			if not isinstance(cls_node, ast.Lambda):
				list_bindings.append((cls_node.lineno, cls_node.name, None, cls_node.col_offset))
			continue
		list_stack.extend(ast.iter_child_nodes(cls_node))
	return list_bindings


def ordered_bindings(cls_scope: ast.AST) -> list:
	"""Return one scope's bindings in source order, computed once per file.

	Parameters
	----------
	cls_scope : ast.AST
		A module, function or class node.

	Returns
	-------
	list of tuple
		``scope_bindings`` sorted by line; cached until the next ``file_findings`` call.
	"""
	if id(cls_scope) not in DICT_SCOPE_CACHE:
		DICT_SCOPE_CACHE[id(cls_scope)] = sorted(
			scope_bindings(cls_scope), key=lambda tuple_item: (tuple_item[0], tuple_item[3])
		)
	return DICT_SCOPE_CACHE[id(cls_scope)]


def own_class_bindings(cls_class: ast.ClassDef, dict_parents: dict) -> tuple:
	"""Name the ``(line, name)`` bindings of the class statements whose bodies enclose a class.

	Parameters
	----------
	cls_class : ast.ClassDef
		The class whose bases are resolved.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	tuple of tuple
		A class name binds only after its body has run, so inside the body it still means
		whatever it meant before (``class Outer: class Inner(Outer)`` sees an earlier import).
	"""
	list_found = []
	cls_node = dict_parents.get(cls_class)
	while cls_node is not None:
		if isinstance(cls_node, ast.ClassDef):
			list_found.append((cls_node.lineno, cls_node.name))
		cls_node = dict_parents.get(cls_node)
	return tuple(list_found)


def class_imports(cls_class: ast.ClassDef, dict_parents: dict) -> dict:
	"""Map each imported alias visible where a class statement runs to its origin.

	Only the scopes enclosing the class count, innermost last so it wins, and only bindings
	made before the class statement. A class body is visible only to a class statement written
	directly in it, never from a method or a nested class body, as at runtime. An import inside
	an unrelated function, or one shadowed by a later local definition, does not resolve the
	class's bases.

	Parameters
	----------
	cls_class : ast.ClassDef
		The class whose bases are resolved.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	dict
		``alias -> (module, attribute)``; ``attribute`` is ``""`` for ``import a.b as x``.
	"""
	list_scopes = []
	cls_node = dict_parents.get(cls_class)
	while cls_node is not None:
		if isinstance(cls_node, ast.Module | ast.FunctionDef | ast.AsyncFunctionDef) or (
			isinstance(cls_node, ast.ClassDef) and not list_scopes
		):
			list_scopes.append(cls_node)
		cls_node = dict_parents.get(cls_node)
	tuple_own = own_class_bindings(cls_class, dict_parents)
	dict_map = {}
	for cls_scope in reversed(list_scopes):
		for int_line, str_name, tuple_origin, _ in ordered_bindings(cls_scope):
			if int_line >= cls_class.lineno:
				break
			if (int_line, str_name) in tuple_own:
				continue
			if tuple_origin is None:
				dict_map.pop(str_name, None)
			else:
				dict_map[str_name] = tuple_origin
	return dict_map


@functools.cache
def local_packages(path_root: pathlib.Path) -> tuple:
	"""Name the first-party modules: every ``src/`` entry, ``tests`` and the ``bin/`` scripts.

	Parameters
	----------
	path_root : pathlib.Path
		The repository root.

	Returns
	-------
	tuple of str
		Importable names; ``tests`` and ``bin/*.py`` stems count because running a script puts
		``bin/`` first on ``sys.path`` and importing them would execute repository code.
	"""
	path_src = path_root / "src"
	list_names = ["tests"]
	list_names.extend(path_bin.stem for path_bin in (path_root / "bin").glob("*.py"))
	if path_src.is_dir():
		list_names.extend(
			path_entry.stem if path_entry.is_file() else path_entry.name
			for path_entry in path_src.iterdir()
			if (path_entry.suffix == ".py" and path_entry.is_file())
			or (path_entry.is_dir() and not path_entry.name.startswith((".", "__")))
		)
	return tuple(sorted(list_names))


def import_origin(str_module: str, str_attr: str) -> object:
	"""Import what ``from str_module import str_attr`` binds: a re-exported name or a submodule.

	Parameters
	----------
	str_module : str
		The dotted module.
	str_attr : str
		The imported name, ``""`` for a plain ``import str_module``.

	Returns
	-------
	object
		The module, the attribute, or the submodule ``str_module.str_attr``.
	"""
	cls_module = importlib.import_module(str_module)
	if not str_attr:
		return cls_module
	if hasattr(cls_module, str_attr):
		return getattr(cls_module, str_attr)
	return importlib.import_module(f"{str_module}.{str_attr}")


def base_path(cls_base: ast.expr) -> tuple:
	"""Return a base expression as its root name followed by its attribute chain.

	A subscript is unwrapped first, so ``Generic[T]`` resolves as ``Generic`` and
	``logging.handlers.RotatingFileHandler`` as ``("logging", "handlers", "RotatingFileHandler")``.

	Parameters
	----------
	cls_base : ast.expr
		One entry of a ``ClassDef.bases``.

	Returns
	-------
	tuple of str
		The dotted path, root first; empty when the base is not a name, attribute or subscript.
	"""
	while isinstance(cls_base, ast.Subscript):
		cls_base = cls_base.value
	list_attrs = []
	while isinstance(cls_base, ast.Attribute):
		list_attrs.insert(0, cls_base.attr)
		cls_base = cls_base.value
	if not isinstance(cls_base, ast.Name):
		return ()
	return (cls_base.id, *list_attrs)


def member_of(cls_obj: object, str_member: str) -> object:
	"""Return one step of a dotted base path: an attribute, or a not-yet-imported submodule.

	``import logging.handlers`` binds ``logging``, and ``logging.handlers`` is an attribute only
	once that submodule has been imported, so a module falls back to importing it.

	Parameters
	----------
	cls_obj : object
		A module or class, or ``None`` when an earlier step failed.
	str_member : str
		The next name in the path.

	Returns
	-------
	object
		The member, or ``None`` when it does not exist.
	"""
	if hasattr(cls_obj, str_member):
		return getattr(cls_obj, str_member)
	if not isinstance(cls_obj, types.ModuleType):
		return None
	return importlib.import_module(f"{cls_obj.__name__}.{str_member}")


def external_base(cls_base: ast.expr, dict_imports: dict) -> object:
	"""Import and return a third-party base class, or ``None`` when it is local or unresolvable.

	Parameters
	----------
	cls_base : ast.expr
		One entry of a ``ClassDef.bases``.
	dict_imports : dict
		The class's ``class_imports``.

	Returns
	-------
	object
		The imported class, or ``None`` for local bases and for imports that fail.
	"""
	tuple_path = base_path(cls_base)
	if not tuple_path:
		return None
	tuple_origin = dict_imports.get(tuple_path[0])
	if not tuple_origin or (len(tuple_path) == 1 and not tuple_origin[1]):
		return None
	str_module, str_attr = tuple_origin
	if str_module.split(".")[0] in local_packages(PATH_ROOT):
		return None
	try:
		cls_origin = import_origin(str_module, str_attr)
		return functools.reduce(member_of, tuple_path[1:], cls_origin)
	except (Exception, SystemExit):  # noqa: BLE001
		return None


def declares_method(cls_base_type: object, str_method: str) -> bool:
	"""Return whether a method name is declared by a base class or its ancestors, ``object`` apart.

	Parameters
	----------
	cls_base_type : object
		The imported base.
	str_method : str
		The method name.

	Returns
	-------
	bool
		False for dunders (a constructor's or operator's parameters are the subclass's own
		choice) and for names only ``object`` provides; True when some other class in the
		MRO defines the name in its own body.
	"""
	if str_method.startswith("__") and str_method.endswith("__"):
		return False
	try:
		return any(
			str_method in vars(cls_mro)
			for cls_mro in getattr(cls_base_type, "__mro__", ())
			if cls_mro is not object
		)
	except Exception:  # noqa: BLE001
		return False


def base_method_params(cls_base_type: object, str_method: str) -> frozenset:
	"""Return the parameter names a base class's method declares, empty when unreadable.

	Parameters
	----------
	cls_base_type : object
		The imported base.
	str_method : str
		The method name.

	Returns
	-------
	frozenset of str
		The names in the base method's signature that a caller can pass by keyword; a
		positional-only parameter (``feed(self, data, /)``) is not bound by name, so the override
		may name it freely and it stays under the rule. Empty when the signature cannot be read, so
		an unreadable base exempts nothing.
	"""
	try:
		return frozenset(
			str_param
			for str_param, cls_param in inspect.signature(
				getattr(cls_base_type, str_method)
			).parameters.items()
			if cls_param.kind
			not in (
				inspect.Parameter.POSITIONAL_ONLY,
				inspect.Parameter.VAR_POSITIONAL,
				inspect.Parameter.VAR_KEYWORD,
			)
		)
	except Exception:  # noqa: BLE001 - a base's descriptor or __getattr__ may raise anything
		return frozenset()


def overridden_params(cls_class: ast.ClassDef, str_method: str, dict_parents: dict) -> frozenset:
	"""Return the parameter names a method inherits from an overridden third-party method.

	Only the names the base signature declares are the base's choice: a parameter the subclass
	adds to the override is the repository's own name and keeps the naming rule.

	Parameters
	----------
	cls_class : ast.ClassDef
		The class holding the method.
	str_method : str
		The method name.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	frozenset of str
		The union of the parameter names of every third-party base method of that name.
	"""
	if not cls_class.bases:
		return frozenset()
	tuple_key = (id(cls_class), str_method)
	if tuple_key not in DICT_OVERRIDE_CACHE:
		dict_imports = class_imports(cls_class, dict_parents)
		list_types = [external_base(cls_base, dict_imports) for cls_base in cls_class.bases]
		DICT_OVERRIDE_CACHE[tuple_key] = frozenset().union(
			*(
				base_method_params(cls_base_type, str_method)
				for cls_base_type in list_types
				if cls_base_type is not None and declares_method(cls_base_type, str_method)
			)
		)
	return DICT_OVERRIDE_CACHE[tuple_key]


def union_members(cls_annotation: ast.expr) -> list:
	"""Flatten a ``|`` union into its leaf members, however it is nested.

	Parameters
	----------
	cls_annotation : ast.expr
		An annotation, possibly a chain of ``ast.BinOp`` with ``ast.BitOr``.

	Returns
	-------
	list of ast.expr
		Every non-union member, so ``a | b | c`` yields three members in any grouping.
	"""
	list_members = []
	list_stack = [cls_annotation]
	while list_stack:
		cls_cur = list_stack.pop()
		if isinstance(cls_cur, ast.BinOp) and isinstance(cls_cur.op, ast.BitOr):
			list_stack.extend((cls_cur.right, cls_cur.left))
		else:
			list_members.append(cls_cur)
	return list_members


def annotation_key(cls_annotation: ast.expr | None) -> str:
	"""Reduce an annotation to the single type name used to look up expected prefixes.

	Parameters
	----------
	cls_annotation : ast.expr or None
		A parameter or variable annotation.

	Returns
	-------
	str
		The base name (``list[str]`` -> ``list``, ``X | None`` -> ``X``), or ``""`` when absent,
		not a plain type reference, or a union of more than one distinct type (``int | str``
		names no single expected prefix).
	"""
	if cls_annotation is None:
		return ""
	if isinstance(cls_annotation, ast.BinOp) and isinstance(cls_annotation.op, ast.BitOr):
		tuple_keys = tuple(
			{annotation_key(cls_member) for cls_member in union_members(cls_annotation)}
			- {"", "None"}
		)
		return tuple_keys[0] if len(tuple_keys) == 1 else ""
	while isinstance(cls_annotation, ast.Subscript):
		cls_annotation = cls_annotation.value
	if isinstance(cls_annotation, ast.Attribute):
		return cls_annotation.attr
	if isinstance(cls_annotation, ast.Name):
		return cls_annotation.id
	return ""


def scope_kind(cls_node: ast.AST, dict_parents: dict) -> str:
	"""Return the kind of the NEAREST scope enclosing a node.

	Parameters
	----------
	cls_node : ast.AST
		A binding node.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	str
		``function`` (a def or lambda), ``class`` or ``module``, from the first scope node met
		walking outwards; a class body nested in a function is ``class``, not ``function``.
	"""
	cls_cur = dict_parents.get(cls_node)
	while cls_cur is not None:
		if isinstance(cls_cur, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
			return "function"
		if isinstance(cls_cur, ast.ClassDef):
			return "class"
		cls_cur = dict_parents.get(cls_cur)
	return "module"


def is_fixture_consumer(
	cls_func: ast.FunctionDef | ast.AsyncFunctionDef, path_file: pathlib.Path
) -> bool:
	"""Return whether pytest injects this function's parameters by name.

	Parameters
	----------
	cls_func : ast.FunctionDef or ast.AsyncFunctionDef
		The function owning a parameter.
	path_file : pathlib.Path
		The file holding it; only files under a ``tests`` directory qualify.

	Returns
	-------
	bool
		True for ``test_*`` functions and ``@fixture`` functions inside ``tests/``.
	"""
	if not under_tests(path_file):
		return False
	return cls_func.name.startswith("test_") or any(
		is_fixture_decorator(cls_dec) for cls_dec in cls_func.decorator_list
	)


def under_tests(path_file: pathlib.Path) -> bool:
	"""Return whether a file sits under the repository's ``tests`` directory.

	Parameters
	----------
	path_file : pathlib.Path
		A file path.

	Returns
	-------
	bool
		True when ``tests`` is the FIRST component of the repo-relative path, so neither a checkout
		below some directory named ``tests`` nor a nested ``src/.../tests/`` makes code test code.
	"""
	return pathlib.Path(show(path_file)).parts[:1] == ("tests",)


def is_pytest_hook(
	cls_func: ast.FunctionDef | ast.AsyncFunctionDef, path_file: pathlib.Path, dict_parents: dict
) -> bool:
	"""Return whether a function is a pytest hook implementation, matched by name by pluggy.

	Parameters
	----------
	cls_func : ast.FunctionDef or ast.AsyncFunctionDef
		The function owning a parameter.
	path_file : pathlib.Path
		The file holding it.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	bool
		True for a module-level ``pytest_*`` function in a ``conftest.py`` under ``tests/``, or a
		``pytest_generate_tests`` in any module there (pytest collects it from test modules): its
		argument names are the hook specification's, and renaming one raises
		``PluginValidationError``.
		An ordinary ``pytest_helper`` elsewhere is not a hook, so it keeps the rule.
	"""
	return (
		cls_func.name.startswith("pytest_")
		and (path_file.name == "conftest.py" or cls_func.name == "pytest_generate_tests")
		and under_tests(path_file)
		and isinstance(dict_parents.get(cls_func), ast.Module)
	)


def binding_kind(cls_name: ast.Name, dict_parents: dict) -> str:
	"""Label a stored name by the statement that binds it, looking through tuple unpacking.

	Parameters
	----------
	cls_name : ast.Name
		A ``Store`` name.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	str
		``loop``, ``comp``, ``with`` or ``assign``.
	"""
	dict_source = {
		ast.For: "loop",
		ast.AsyncFor: "loop",
		ast.comprehension: "comp",
		ast.withitem: "with",
	}
	cls_parent = dict_parents.get(cls_name)
	while isinstance(cls_parent, ast.Tuple | ast.List | ast.Starred):
		cls_parent = dict_parents.get(cls_parent)
	return dict_source.get(type(cls_parent), "assign")


def module_statements(cls_tree: ast.Module) -> list:
	"""List, in source order, the nodes that bind names at module scope.

	Parameters
	----------
	cls_tree : ast.Module
		A parsed source file.

	Returns
	-------
	list of ast.AST
		Every statement not nested in a function or class body (the ``def``/``class`` itself
		is included), descending into ``if``/``try``/``with``/``for``/``while``/``match``, plus
		the ``except`` handlers and ``match`` cases, which bind names without being statements.
	"""
	list_found = []
	list_stack = list(reversed(cls_tree.body))
	while list_stack:
		cls_node = list_stack.pop()
		list_found.append(cls_node)
		if isinstance(cls_node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
			continue
		list_children = []
		for cls_child in ast.iter_child_nodes(cls_node):
			if isinstance(cls_child, ast.stmt | ast.ExceptHandler | ast.match_case):
				list_children.append(cls_child)
		list_stack.extend(reversed(list_children))
	return list_found


def own_nodes(cls_root: ast.AST) -> list:
	"""List the expression-level nodes a statement evaluates itself.

	Parameters
	----------
	cls_root : ast.AST
		A module-scope statement, handler or ``match`` case.

	Returns
	-------
	list of ast.AST
		Descendants, minus nested statements (listed on their own) and lambdas. A comprehension's
		own targets live in its scope, but its walrus targets bind here, so only those are kept.
	"""
	list_found = []
	list_stack = list(ast.iter_child_nodes(cls_root))
	while list_stack:
		cls_node = list_stack.pop()
		if isinstance(cls_node, TUPLE_COMPREHENSIONS):
			list_found.extend(
				cls_walrus.target
				for cls_walrus in ast.walk(cls_node)
				if isinstance(cls_walrus, ast.NamedExpr)
			)
			continue
		if isinstance(cls_node, ast.stmt | ast.Lambda | ast.ExceptHandler | ast.match_case):
			continue
		list_found.append(cls_node)
		list_stack.extend(ast.iter_child_nodes(cls_node))
	return list_found


def bound_name(cls_node: ast.AST) -> str | None:
	"""Return the name an expression-level node binds or deletes, if any.

	Parameters
	----------
	cls_node : ast.AST
		A node from ``own_nodes``.

	Returns
	-------
	str or None
		The identifier for a stored or deleted ``Name`` (assignment, ``for``, ``with ... as``,
		walrus, ``del``) and for a ``match`` capture; otherwise ``None``.
	"""
	if isinstance(cls_node, ast.Name) and isinstance(cls_node.ctx, ast.Store | ast.Del):
		return cls_node.id
	if isinstance(cls_node, ast.MatchAs | ast.MatchStar):
		return cls_node.name
	return cls_node.rest if isinstance(cls_node, ast.MatchMapping) else None


def statement_bindings(cls_node: ast.AST) -> list:
	"""List the names one module-scope node binds or deletes.

	Parameters
	----------
	cls_node : ast.AST
		A node from ``module_statements``.

	Returns
	-------
	list of str
		``def``/``class`` names, import aliases, ``except ... as`` names, and every stored or
		deleted name of the statement's own expressions.
	"""
	if isinstance(cls_node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
		return [cls_node.name]
	if isinstance(cls_node, ast.Import):
		return [cls_alias.asname or cls_alias.name.split(".")[0] for cls_alias in cls_node.names]
	if isinstance(cls_node, ast.ImportFrom):
		return [cls_alias.asname or cls_alias.name for cls_alias in cls_node.names]
	list_names = (
		[cls_node.name] if isinstance(cls_node, ast.ExceptHandler) and cls_node.name else []
	)
	list_names.extend(filter(None, map(bound_name, own_nodes(cls_node))))
	return list_names


def typing_import_names(cls_node: ast.AST) -> tuple:
	"""Name what one import statement binds to the typing factories and the typing modules.

	Parameters
	----------
	cls_node : ast.AST
		A node from ``module_statements``.

	Returns
	-------
	tuple
		``(factory aliases, TypeAlias aliases, typing module aliases)``; all empty for any
		other node.
	"""
	if (
		isinstance(cls_node, ast.ImportFrom)
		and cls_node.level == 0
		and cls_node.module in TUPLE_TYPING_MODULES
	):
		return (
			[
				cls_alias.asname or cls_alias.name
				for cls_alias in cls_node.names
				if cls_alias.name in TUPLE_TYPE_FACTORIES
			],
			[
				cls_alias.asname or cls_alias.name
				for cls_alias in cls_node.names
				if cls_alias.name == STR_TYPE_ALIAS
			],
			[],
		)
	if isinstance(cls_node, ast.Import):
		return (
			[],
			[],
			[
				cls_alias.asname or cls_alias.name
				for cls_alias in cls_node.names
				if cls_alias.name in TUPLE_TYPING_MODULES
			],
		)
	return [], [], []


def typing_factory_states(cls_tree: ast.Module) -> dict:
	"""Record which names mean the typing type factories before each module-scope statement.

	Parameters
	----------
	cls_tree : ast.Module
		A parsed source file.

	Returns
	-------
	dict
		Maps each ``module_statements`` node to the ``(factory aliases, TypeAlias aliases, typing
		module aliases)`` in effect when it runs. Only module scope is modelled, so nothing here
		speaks for a function or class body.
	"""
	dict_states = {}
	list_state = [[], [], []]
	for cls_node in module_statements(cls_tree):
		dict_states[cls_node] = tuple(map(tuple, list_state))
		list_bound = statement_bindings(cls_node)
		list_state = [
			[str_name for str_name in list_names if str_name not in list_bound] + list_added
			for list_names, list_added in zip(
				list_state, typing_import_names(cls_node), strict=True
			)
		]
	return dict_states


def factories_at(cls_node: ast.AST, dict_parents: dict, dict_states: dict) -> tuple:
	"""Return the typing-factory state a node sees when it runs, empty outside module scope.

	Parameters
	----------
	cls_node : ast.AST
		Any node of the tree.
	dict_parents : dict
		Child-to-parent mapping for the tree.
	dict_states : dict
		``typing_factory_states`` of the file.

	Returns
	-------
	tuple
		The state before the nearest enclosing module-scope statement, so a later rebinding
		cannot reach back. Inside a function, lambda or class body the state is empty: those
		scopes bind their own parameters, locals and imports, which this model does not track,
		so a call there is never taken for a typing factory and is checked like any other name.
	"""
	cls_current = cls_node
	while cls_current is not None:
		if isinstance(cls_current, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
			break
		if isinstance(cls_current, ast.ClassDef):
			break
		if cls_current in dict_states:
			return dict_states[cls_current]
		cls_current = dict_parents.get(cls_current)
	return ((), (), ())


def is_type_alias_annotation(cls_annotation: ast.expr, tuple_factories: tuple) -> bool:
	"""Return whether an annotation is the typing ``TypeAlias`` as the file's imports bind it.

	Parameters
	----------
	cls_annotation : ast.expr
		The annotation of an annotated assignment.
	tuple_factories : tuple
		The ``(factory aliases, TypeAlias aliases, typing module aliases)`` in effect where the
		assignment runs.

	Returns
	-------
	bool
		True for ``TypeAlias`` (or its ``as`` alias) imported from ``typing``, and for
		``typing.TypeAlias``. Never true by spelling alone: a function-local
		``data: TypeAlias = load()`` runs without any import, so it stays a value.
	"""
	_, list_type_aliases, list_typing_modules = tuple_factories
	if isinstance(cls_annotation, ast.Name):
		return cls_annotation.id in list_type_aliases
	return (
		isinstance(cls_annotation, ast.Attribute)
		and cls_annotation.attr == "TypeAlias"
		and isinstance(cls_annotation.value, ast.Name)
		and cls_annotation.value.id in list_typing_modules
	)


def is_type_declaration(cls_name: ast.Name, dict_parents: dict, tuple_factories: tuple) -> bool:
	"""Return whether a stored name declares a type, not a value.

	Parameters
	----------
	cls_name : ast.Name
		A ``Store`` name.
	dict_parents : dict
		Child-to-parent mapping for the tree.
	tuple_factories : tuple
		The ``(factory aliases, TypeAlias aliases, typing module aliases)`` in effect where the
		assignment runs (``factories_at``), so only a call that really resolves to the typing
		factory there counts, never a local function that happens to share its name.

	Returns
	-------
	bool
		True for ``X: TypeAlias = ...`` and for ``X = TypeVar(...)`` / ``ParamSpec`` /
		``TypeVarTuple`` / ``NewType``, the pre-PEP 695 spellings of what ``type X = ...`` names.
		A plain ``X = dict | list`` is a value expression and keeps the rule: opt out per line.
	"""
	cls_parent = dict_parents.get(cls_name)
	if isinstance(cls_parent, ast.AnnAssign):
		return is_type_alias_annotation(cls_parent.annotation, tuple_factories)
	if not (isinstance(cls_parent, ast.Assign) and isinstance(cls_parent.value, ast.Call)):
		return False
	cls_func = cls_parent.value.func
	list_aliases, _, list_typing_modules = tuple_factories
	if isinstance(cls_func, ast.Name):
		return cls_func.id in list_aliases
	return (
		isinstance(cls_func, ast.Attribute)
		and cls_func.attr in TUPLE_TYPE_FACTORIES
		and isinstance(cls_func.value, ast.Name)
		and cls_func.value.id in list_typing_modules
	)


def binding_sites(cls_tree: ast.Module) -> list:
	"""List every name the source binds, with its line and node context.

	Parameters
	----------
	cls_tree : ast.Module
		A parsed source file.

	Returns
	-------
	list of tuple
		``(name, lineno, source, node, dict_parents)``; ``source`` is ``param``, ``assign``,
		``loop``, ``comp``, ``with``, ``except`` or ``match``.
	"""
	dict_parents = {
		cls_child: cls_parent
		for cls_parent in ast.walk(cls_tree)
		for cls_child in ast.iter_child_nodes(cls_parent)
	}
	list_sites = []
	dict_states = typing_factory_states(cls_tree)
	for cls_node in ast.walk(cls_tree):
		if isinstance(cls_node, ast.Name) and isinstance(cls_node.ctx, ast.Store):
			if isinstance(dict_parents.get(cls_node), TUPLE_TYPE_ALIAS) or is_type_declaration(
				cls_node, dict_parents, factories_at(cls_node, dict_parents, dict_states)
			):
				continue
			str_source = binding_kind(cls_node, dict_parents)
			list_sites.append((cls_node.id, cls_node.lineno, str_source, cls_node))
		elif isinstance(cls_node, ast.arg):
			list_sites.append((cls_node.arg, cls_node.lineno, "param", cls_node))
		elif isinstance(cls_node, ast.ExceptHandler) and cls_node.name:
			list_sites.append((cls_node.name, cls_node.lineno, "except", cls_node))
		elif isinstance(cls_node, ast.MatchAs | ast.MatchStar) and cls_node.name:
			list_sites.append((cls_node.name, cls_node.lineno, "match", cls_node))
		elif isinstance(cls_node, ast.MatchMapping) and cls_node.rest:
			list_sites.append((cls_node.rest, cls_node.lineno, "match", cls_node))
	return [(*tuple_site, dict_parents) for tuple_site in list_sites]


def owner_function(cls_arg: ast.arg, dict_parents: dict) -> ast.AST | None:
	"""Return the function or lambda whose signature declares a parameter.

	Parameters
	----------
	cls_arg : ast.arg
		A parameter node.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	ast.AST or None
		The ``arguments`` node's parent.
	"""
	return dict_parents.get(dict_parents.get(cls_arg))


def enclosing_class(cls_func: ast.AST, dict_parents: dict) -> ast.ClassDef | None:
	"""Return the class whose body defines a function, looking through ``if``/``try``/``with``.

	Parameters
	----------
	cls_func : ast.AST
		A function definition.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	ast.ClassDef or None
		The class when no scope sits between it and the function, otherwise ``None``.
	"""
	cls_cur = dict_parents.get(cls_func)
	while cls_cur is not None and not isinstance(cls_cur, (ast.Module, *TUPLE_SCOPE_NODES)):
		cls_cur = dict_parents.get(cls_cur)
	return cls_cur if isinstance(cls_cur, ast.ClassDef) else None


def is_receiver(str_name: str, str_source: str, cls_node: ast.AST, dict_parents: dict) -> bool:
	"""Return whether a binding is the receiver the language injects, not a name the code chooses.

	Parameters
	----------
	str_name : str
		The bound name.
	str_source : str
		The binding kind from ``binding_sites``.
	cls_node : ast.AST
		The binding node.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	bool
		True only for ``self`` / ``cls`` as the first parameter of a function defined directly in
		a class body; a loop, ``with`` or assignment target of that name is the code's own.
	"""
	if str_name not in TUPLE_RECEIVERS or str_source != "param":
		return False
	cls_owner = owner_function(cls_node, dict_parents)
	if not isinstance(cls_owner, ast.FunctionDef | ast.AsyncFunctionDef):
		return False
	if enclosing_class(cls_owner, dict_parents) is None:
		return False
	if any(
		isinstance(cls_dec, ast.Name) and cls_dec.id == "staticmethod"
		for cls_dec in cls_owner.decorator_list
	):
		return False
	list_params = [*cls_owner.args.posonlyargs, *cls_owner.args.args]
	return bool(list_params) and list_params[0] is cls_node


def has_default(cls_func: ast.FunctionDef | ast.AsyncFunctionDef, cls_arg: ast.arg) -> bool:
	"""Return whether a parameter has a default value, which pytest never injects a fixture for.

	Parameters
	----------
	cls_func : ast.FunctionDef or ast.AsyncFunctionDef
		The function owning the parameter.
	cls_arg : ast.arg
		The parameter.

	Returns
	-------
	bool
		True when the parameter is positional with a default or keyword-only with a default.
	"""
	cls_args = cls_func.args
	list_positional = [*cls_args.posonlyargs, *cls_args.args]
	int_defaults = len(cls_args.defaults)
	if int_defaults and cls_arg in list_positional[len(list_positional) - int_defaults :]:
		return True
	return any(
		cls_kwonly is cls_arg and cls_default is not None
		for cls_kwonly, cls_default in zip(cls_args.kwonlyargs, cls_args.kw_defaults, strict=True)
	)


def is_framework_name(str_name: str, cls_node: ast.AST, dict_parents: dict) -> bool:
	"""Return whether an assigned name is one a framework reads by that exact name.

	Parameters
	----------
	str_name : str
		The bound name.
	cls_node : ast.AST
		The binding node.
	dict_parents : dict
		Child-to-parent mapping for the tree.

	Returns
	-------
	bool
		True for ``collect_ignore``/``collect_ignore_glob`` at module scope (the only place
		pytest reads them) and for the other framework names at module or class scope.
	"""
	str_scope = scope_kind(cls_node, dict_parents)
	if str_name in TUPLE_MODULE_ONLY_NAMES:
		return str_scope == "module"
	return str_name in TUPLE_FRAMEWORK_NAMES and str_scope != "function"


def is_exempt(
	str_name: str,
	str_source: str,
	cls_node: ast.AST,
	dict_parents: dict,
	path_file: pathlib.Path,
	tuple_fixtures: tuple,
) -> bool:
	"""Return whether a name is one the code does not choose.

	Parameters
	----------
	str_name : str
		The bound name.
	str_source : str
		The binding kind from ``binding_sites``.
	cls_node : ast.AST
		The binding node.
	dict_parents : dict
		Child-to-parent mapping for the tree.
	path_file : pathlib.Path
		The file under test.
	tuple_fixtures : tuple of str
		The pytest-injected fixture names.

	Returns
	-------
	bool
		True for receivers, dunders, injected fixtures and overridden third-party parameters.
	"""
	if str_name == "_" or (str_name.startswith("__") and str_name.endswith("__")):
		return True
	if is_receiver(str_name, str_source, cls_node, dict_parents):
		return True
	if str_source == "assign":
		return is_framework_name(str_name, cls_node, dict_parents)
	if str_source != "param":
		return False
	cls_owner = owner_function(cls_node, dict_parents)
	if not isinstance(cls_owner, ast.FunctionDef | ast.AsyncFunctionDef):
		return False
	if is_pytest_hook(cls_owner, path_file, dict_parents):
		return True
	if (
		str_name in tuple_fixtures
		and is_fixture_consumer(cls_owner, path_file)
		and not has_default(cls_owner, cls_node)
	):
		return True
	cls_class = enclosing_class(cls_owner, dict_parents)
	return cls_class is not None and str_name in overridden_params(
		cls_class, cls_owner.name, dict_parents
	)


def opt_out_lines(str_src: str) -> frozenset:
	"""Return the line numbers carrying a ``# prefix-ok: <reason>`` comment.

	Read from comment tokens, so the same text inside a string literal opts nothing out.

	Parameters
	----------
	str_src : str
		A parsed file's source.

	Returns
	-------
	frozenset of int
		1-based line numbers.
	"""
	return frozenset(
		cls_token.start[0]
		for cls_token in tokenize.generate_tokens(io.StringIO(str_src).readline)
		if cls_token.type == tokenize.COMMENT and RE_OPT_OUT.search(cls_token.string)
	)


def file_findings(path_file: pathlib.Path, tuple_prefixes: tuple, tuple_fixtures: tuple) -> list:
	"""Return every unprefixed, non-exempt binding in one file.

	Parameters
	----------
	path_file : pathlib.Path
		A ``.py`` file.
	tuple_prefixes : tuple of str
		The table vocabulary.
	tuple_fixtures : tuple of str
		The pytest-injected fixture names.

	Returns
	-------
	list of tuple
		``(lineno, name, scope_kind, source)`` per finding.
	"""
	try:
		return tree_findings(path_file, tuple_prefixes, tuple_fixtures)
	finally:
		DICT_OVERRIDE_CACHE.clear()
		DICT_SCOPE_CACHE.clear()


def tree_findings(path_file: pathlib.Path, tuple_prefixes: tuple, tuple_fixtures: tuple) -> list:
	"""Parse one file and list its findings; ``file_findings`` scopes the id-keyed caches.

	Parameters
	----------
	path_file : pathlib.Path
		A ``.py`` file.
	tuple_prefixes : tuple of str
		The table vocabulary.
	tuple_fixtures : tuple of str
		The pytest-injected fixture names.

	Returns
	-------
	list of tuple
		``(lineno, name, scope_kind, source)`` per finding.
	"""
	try:
		str_src = path_file.read_text(encoding="utf-8")
		cls_tree = FN_PARSE(str_src, filename=str(path_file))
		dict_opt_out = dict.fromkeys(opt_out_lines(str_src))
	except OSError:
		return [(0, "<unreadable>", "module", "io")]
	except (SyntaxError, UnicodeDecodeError, ValueError, RecursionError, tokenize.TokenError):
		return [(0, "<unparsable>", "module", "syntax")]
	list_found = []
	for str_name, int_line, str_source, cls_node, dict_parents in binding_sites(cls_tree):
		if has_prefix(str_name, tuple_prefixes):
			continue
		if int_line in dict_opt_out:
			continue
		if is_exempt(str_name, str_source, cls_node, dict_parents, path_file, tuple_fixtures):
			continue
		str_kind = "function" if str_source == "param" else scope_kind(cls_node, dict_parents)
		list_found.append((int_line, str_name, str_kind, str_source))
	return list_found


def note_skipped(path_file: pathlib.Path) -> None:
	"""Tell stderr that a measurement mode could not read or parse a file.

	Parameters
	----------
	path_file : pathlib.Path
		The skipped file.
	"""
	print(f"skipped (cannot read or parse): {show(path_file)}", file=sys.stderr)


def mismatch_findings(path_file: pathlib.Path, tuple_prefixes: tuple) -> list:
	"""Return annotated bindings whose prefix disagrees with their annotation.

	Parameters
	----------
	path_file : pathlib.Path
		A ``.py`` file.
	tuple_prefixes : tuple of str
		The table vocabulary.

	Returns
	-------
	list of tuple
		``(lineno, name, annotation_type)`` for each prefixed name annotated with a different
		known type.
	"""
	try:
		cls_tree = FN_PARSE(path_file.read_text(encoding="utf-8"))
	except (OSError, SyntaxError, UnicodeDecodeError, ValueError, RecursionError):
		note_skipped(path_file)
		return []
	list_found = []
	dict_variadic = dict.fromkeys(
		id(cls_var)
		for cls_args in ast.walk(cls_tree)
		if isinstance(cls_args, ast.arguments)
		for cls_var in (cls_args.vararg, cls_args.kwarg)
		if cls_var is not None
	)
	for cls_node in ast.walk(cls_tree):
		if id(cls_node) in dict_variadic:
			continue
		if isinstance(cls_node, ast.arg):
			str_name, cls_ann, int_line = cls_node.arg, cls_node.annotation, cls_node.lineno
		elif isinstance(cls_node, ast.AnnAssign) and isinstance(cls_node.target, ast.Name):
			str_name, cls_ann, int_line = cls_node.target.id, cls_node.annotation, cls_node.lineno
		else:
			continue
		str_key = annotation_key(cls_ann)
		tuple_expected = DICT_ANNOTATION_PREFIX.get(str_key)
		if not tuple_expected or not has_prefix(str_name, tuple_prefixes):
			continue
		str_stripped = str_name.lstrip("_").lower()
		if not any(str_stripped.startswith(f"{str_pre}_") for str_pre in tuple_expected):
			list_found.append((int_line, str_name, str_key))
	return list_found


def python_files(list_argv: list, list_errors: list | None = None) -> list:
	"""Resolve the files to check.

	Parameters
	----------
	list_argv : list of str
		Explicit filenames (as pre-commit passes them) or directories, which are expanded to
		their ``.py`` files so a directory argument is never a vacuous pass; empty means every
		``.py`` under ``src/``, ``tests/`` and ``bin/``.
	list_errors : list or None
		Receives the ``OSError`` of every directory the full scan could not read, so the gate
		can fail instead of silently passing over files it never saw.

	Returns
	-------
	list of pathlib.Path
		Sorted ``.py`` paths.
	"""
	if list_errors is None:
		list_errors = []
	if list_argv:
		list_paths = explicit_files(list_argv, list_errors)
	else:
		list_paths = []
		for str_dir in TUPLE_SCAN_DIRS:
			if (PATH_ROOT / str_dir).is_dir():
				list_paths.extend(walk_python_files(PATH_ROOT / str_dir, list_errors.append))
	return sorted({path_file for path_file in list_paths if "__pycache__" not in path_file.parts})


def expand_directory(path_dir: pathlib.Path, list_errors: list) -> list:
	"""Expand one directory argument, or record why it cannot be checked.

	Parameters
	----------
	path_dir : pathlib.Path
		An existing directory.
	list_errors : list
		Receives the ``OSError`` of an unreadable subtree, or one for a directory outside
		``TUPLE_SCAN_DIRS``: naming it would check nothing and read as a pass.

	Returns
	-------
	list of pathlib.Path
		The ``.py`` files under it, empty for a directory outside the scan directories.
	"""
	if in_scan_dirs(path_dir):
		return walk_python_files(path_dir, list_errors.append)
	list_errors.append(
		OSError(0, "outside the scan directories, nothing was checked", str(path_dir))
	)
	return []


def explicit_files(list_argv: list, list_errors: list) -> list:
	"""Expand the command-line arguments into the files the gate will check.

	Parameters
	----------
	list_argv : list of str
		Filenames and directories.
	list_errors : list
		Receives an ``OSError`` for every directory that cannot be read, and for a directory
		outside ``TUPLE_SCAN_DIRS``: naming it would check nothing and read as a pass.

	Returns
	-------
	list of pathlib.Path
		The ``.py`` files inside the scan directories.
	"""
	list_given = []
	for str_arg in list_argv:
		path_arg = pathlib.Path(str_arg).resolve()
		if path_arg.is_dir():
			list_given.extend(expand_directory(path_arg, list_errors))
		elif not path_arg.exists():
			list_errors.append(OSError(2, "no such file or directory", str_arg))
		elif str_arg.endswith(".py"):
			list_given.append(path_arg)
	return list(dict.fromkeys(path_file for path_file in list_given if in_scan_dirs(path_file)))


def in_scan_dirs(path_file: pathlib.Path) -> bool:
	"""Return whether an explicit file is one a full scan would also check.

	Parameters
	----------
	path_file : pathlib.Path
		An absolute file path.

	Returns
	-------
	bool
		False for a file inside the repository but outside ``TUPLE_SCAN_DIRS`` (a root
		``conftest.py``, ``docs/``); True for any file outside the repository.
	"""
	str_shown = show(path_file)
	if str_shown == str(path_file):
		return True
	return pathlib.Path(str_shown).parts[:1] in [(str_dir,) for str_dir in TUPLE_SCAN_DIRS]


def area_of(path_file: pathlib.Path) -> str:
	"""Name the report bucket a file belongs to.

	Parameters
	----------
	path_file : pathlib.Path
		An absolute file path under the repository root.

	Returns
	-------
	str
		``src/<package>/ingestion/<root>``, ``src/<package>/<section>``, ``tests/<kind>`` or
		``bin``; ``<package>`` is whatever the file's repository ships under ``src/``.
	"""
	tuple_parts = pathlib.Path(show(path_file)).parts
	if not tuple_parts:
		return "."
	if tuple_parts[0] == "src" and tuple_parts[2:3] == ("ingestion",) and len(tuple_parts) > 4:
		return "/".join(tuple_parts[:4])
	if tuple_parts[0] == "src":
		return "/".join(tuple_parts[:3])
	if tuple_parts[0] == "tests":
		return "/".join(tuple_parts[:2])
	return tuple_parts[0]


def show(path_file: pathlib.Path) -> str:
	"""Return a repo-relative path when possible, the absolute one otherwise.

	Parameters
	----------
	path_file : pathlib.Path
		A file path.

	Returns
	-------
	str
		The path text used in findings.
	"""
	try:
		return str(path_file.relative_to(PATH_ROOT))
	except ValueError:
		return str(path_file)


def print_report(list_paths: list, tuple_prefixes: tuple, tuple_fixtures: tuple) -> None:
	"""Print unprefixed counts per area and per binding kind.

	Parameters
	----------
	list_paths : list of pathlib.Path
		Files to measure.
	tuple_prefixes : tuple of str
		The table vocabulary.
	tuple_fixtures : tuple of str
		The pytest-injected fixture names.
	"""
	dict_area = collections.Counter()
	dict_kind = collections.Counter()
	list_skipped = []
	for path_file in list_paths:
		for _, _, str_kind, str_source in file_findings(path_file, tuple_prefixes, tuple_fixtures):
			if str_source in TUPLE_UNREADABLE_SOURCES:
				list_skipped.append(path_file)
				continue
			dict_area[area_of(path_file)] += 1
			dict_kind[f"{str_kind}/{str_source}"] += 1
	print("unprefixed bindings per area")
	for str_area, int_count in sorted(dict_area.items()):
		print(f"{int_count:7}  {str_area}")
	print("\nunprefixed bindings per kind")
	for str_kind, int_count in sorted(dict_kind.items()):
		print(f"{int_count:7}  {str_kind}")
	print(
		f"\nTOTAL {sum(dict_area.values())} across {len(list_paths) - len(list_skipped)} file(s)"
	)
	for path_file in list_skipped:
		note_skipped(path_file)


def print_mismatches(list_paths: list, tuple_prefixes: tuple) -> None:
	"""Print every prefix-vs-annotation disagreement and their count.

	Parameters
	----------
	list_paths : list of pathlib.Path
		Files to measure.
	tuple_prefixes : tuple of str
		The table vocabulary.
	"""
	int_total = 0
	for path_file in list_paths:
		for int_line, str_name, str_key in mismatch_findings(path_file, tuple_prefixes):
			print(f"{show(path_file)}:{int_line}: {str_name} annotated {str_key}")
			int_total += 1
	print(f"{int_total} mismatch(es)")


def unknown_options(list_argv: list) -> list:
	"""List the ``-`` / ``--`` options the script does not define, so a typo cannot scan.

	Parameters
	----------
	list_argv : list of str
		The command-line arguments.

	Returns
	-------
	list of str
		The unknown options, empty when every option is known.
	"""
	return [
		str_arg for str_arg in list_argv if str_arg.startswith("-") and str_arg not in TUPLE_FLAGS
	]


def report_scan_errors(list_errors: list) -> int:
	"""Print each directory the full scan could not read and count them.

	Parameters
	----------
	list_errors : list of OSError
		Errors collected by ``python_files``.

	Returns
	-------
	int
		How many directories were unreadable.
	"""
	for cls_error in list_errors:
		print(
			f"{cls_error.filename}: cannot check ({cls_error.strerror})",
			file=sys.stderr,
		)
	return len(list_errors)


def run_gate(
	list_paths: list, tuple_prefixes: tuple, tuple_fixtures: tuple, list_errors: list
) -> int:
	"""Print every finding and return the gate's exit code.

	Parameters
	----------
	list_paths : list of pathlib.Path
		Files to check.
	tuple_prefixes : tuple of str
		The table vocabulary.
	tuple_fixtures : tuple of str
		The pytest-injected fixture names.
	list_errors : list
		The directories the full scan could not read.

	Returns
	-------
	int
		4 when a file or directory cannot be read or parsed (broken input is never a naming
		finding), 1 when a name lacks its prefix, otherwise 0.
	"""
	int_total = 0
	int_broken = report_scan_errors(list_errors)
	for path_file in list_paths:
		for int_line, str_name, str_kind, str_source in file_findings(
			path_file, tuple_prefixes, tuple_fixtures
		):
			if str_source in TUPLE_UNREADABLE_SOURCES:
				print(f"{show(path_file)}: cannot read or parse the file ({str_source})")
				int_broken += 1
				continue
			print(
				f"{show(path_file)}:{int_line}: {str_name} ({str_kind} {str_source}) lacks prefix"
			)
			int_total += 1
	if int_broken:
		return INT_INPUT_UNREADABLE
	if int_total:
		print(f"\n{int_total} unprefixed name(s). Prefixes come from .claude/CLAUDE.md.")
		return 1
	print(f"type prefixes OK ({len(list_paths)} file(s) checked)")
	return 0


def soften_stdout() -> None:
	"""Make findings printable on a non-UTF-8 stdout instead of crashing on a non-ASCII name.

	Identifiers may be non-ASCII; a ``UnicodeEncodeError`` while printing a finding would
	otherwise surface as an internal error and hide the finding.
	"""
	if hasattr(sys.stdout, "reconfigure"):
		sys.stdout.reconfigure(errors="backslashreplace")


def main(list_argv: list) -> int:
	"""Run the gate, the report or the mismatch measurement, never exiting 1 by accident.

	Parameters
	----------
	list_argv : list of str
		``--report``, ``--mismatches``, filenames or directories.

	Returns
	-------
	int
		1 when the check finds an unprefixed name, 2 for an unknown option, 3 when the prefix
		table cannot be read, 4 when a scanned file or directory cannot be read or parsed (so
		broken input never looks like a finding), 5 when the script itself crashes (an uncaught
		exception would otherwise exit 1, the findings code), otherwise 0.
	"""
	soften_stdout()
	try:
		return run_main(list_argv)
	except Exception as cls_exc:  # noqa: BLE001
		print(f"internal error: {type(cls_exc).__name__}: {cls_exc}", file=sys.stderr)
		return INT_INTERNAL_ERROR


def run_main(list_argv: list) -> int:
	"""Dispatch the command line to the gate, the report or the mismatch measurement.

	Parameters
	----------
	list_argv : list of str
		``--report``, ``--mismatches``, filenames or directories.

	Returns
	-------
	int
		The exit code, as documented on ``main``.
	"""
	bool_report = "--report" in list_argv
	bool_mismatches = "--mismatches" in list_argv
	list_unknown = unknown_options(list_argv)
	if list_unknown:
		print(f"unknown option(s): {' '.join(list_unknown)}", file=sys.stderr)
		return 2
	list_files = [str_arg for str_arg in list_argv if not str_arg.startswith("-")]
	try:
		tuple_prefixes = table_prefixes()
	except (OSError, ValueError) as cls_exc:
		print(f"cannot read the prefix table: {cls_exc}", file=sys.stderr)
		return INT_TABLE_UNREADABLE
	tuple_fixtures = () if bool_mismatches and not bool_report else pytest_fixture_registry()
	list_errors = []
	list_paths = python_files(list_files, list_errors)
	if bool_report:
		print_report(list_paths, tuple_prefixes, tuple_fixtures)
	if bool_mismatches:
		print_mismatches(list_paths, tuple_prefixes)
	if bool_report or bool_mismatches:
		report_scan_errors(list_errors)
		return 0
	return run_gate(list_paths, tuple_prefixes, tuple_fixtures, list_errors)


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
