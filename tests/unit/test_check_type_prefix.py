"""Unit tests for ``bin/check_type_prefix.py`` — the type-prefix naming gate.

Loaded by path (``bin/`` is not an importable package). Each case writes a tiny module to
``tmp_path`` and asserts the flagged names. Every exemption has a negative control: the same
source with the exemption withdrawn is reported.
"""

import ast
import functools
import importlib.util
import io
from pathlib import Path
import sys
import tokenize
import types
from unittest.mock import Mock

import pytest


_PATH_SCRIPT = Path(__file__).resolve().parents[2] / "bin" / "check_type_prefix.py"
_CLS_SPEC = importlib.util.spec_from_file_location("check_type_prefix", _PATH_SCRIPT)
assert _CLS_SPEC is not None and _CLS_SPEC.loader is not None
cls_ctp = importlib.util.module_from_spec(_CLS_SPEC)
_CLS_SPEC.loader.exec_module(cls_ctp)


@functools.cache
def _prefixes() -> tuple:
	"""Read the table lazily, so a missing table fails one test, not the whole module."""
	return cls_ctp.table_prefixes()


def _names(
	path_tmp: Path,
	str_src: str,
	tuple_fixtures: tuple = (),
	str_filename: str = "mod.py",
) -> list:
	"""Write ``str_src`` under ``path_tmp`` and return the flagged names."""
	path_file = path_tmp / str_filename
	path_file.parent.mkdir(parents=True, exist_ok=True)
	path_file.write_text(str_src, encoding="utf-8")
	path_root_saved = cls_ctp.PATH_ROOT
	cls_ctp.PATH_ROOT = path_tmp
	try:
		list_found = cls_ctp.file_findings(path_file, _prefixes(), tuple_fixtures)
	finally:
		cls_ctp.PATH_ROOT = path_root_saved
	return [tuple_item[1] for tuple_item in list_found]


def test_table_prefixes_reads_the_claude_md_table() -> None:
	"""The vocabulary comes from the table, including the bool aliases."""
	assert {"str", "df", "fn", "is", "has", "can"} <= set(_prefixes())


def test_table_prefixes_missing_section_raises(tmp_path: Path) -> None:
	"""A file without the section cannot make the gate pass vacuously."""
	path_md = tmp_path / "CLAUDE.md"
	path_md.write_text("# nothing here\n", encoding="utf-8")
	with pytest.raises(ValueError, match="no prefix table"):
		cls_ctp.table_prefixes(path_md)


def test_prefixed_assignment_passes(tmp_path: Path) -> None:
	"""A prefixed module-level name is clean."""
	assert _names(tmp_path, "str_name = 'a'\n") == []


def test_bare_assignment_is_flagged(tmp_path: Path) -> None:
	"""A bare name is reported."""
	assert _names(tmp_path, "name = 'a'\n") == ["name"]


def test_leading_underscores_are_stripped(tmp_path: Path) -> None:
	"""``_PATH_BIN`` passes: underscores and case are ignored."""
	assert _names(tmp_path, "_PATH_BIN = 1\n") == []


def test_prefix_must_be_the_first_token(tmp_path: Path) -> None:
	"""``_BIN`` fails: the stripped name has no prefix."""
	assert _names(tmp_path, "_BIN = 1\n") == ["_BIN"]


def test_prefix_without_underscore_is_flagged(tmp_path: Path) -> None:
	"""``string`` is not ``str_``."""
	assert _names(tmp_path, "string = 'a'\n") == ["string"]


def test_loop_target_is_flagged(tmp_path: Path) -> None:
	"""A ``for`` target is covered."""
	assert _names(tmp_path, "for x in []:\n\tpass\n") == ["x"]


def test_comprehension_target_is_flagged(tmp_path: Path) -> None:
	"""A comprehension target is covered."""
	assert _names(tmp_path, "list_a = [x for x in []]\n") == ["x"]


def test_with_target_is_flagged(tmp_path: Path) -> None:
	"""A ``with ... as`` target is covered."""
	assert _names(tmp_path, "with open('f') as h:\n\tpass\n") == ["h"]


def test_except_target_is_flagged(tmp_path: Path) -> None:
	"""An ``except ... as`` target is covered."""
	assert _names(tmp_path, "try:\n\tpass\nexcept OSError as e:\n\tpass\n") == ["e"]


def test_walrus_target_is_flagged(tmp_path: Path) -> None:
	"""A walrus target is covered."""
	assert _names(tmp_path, "if (n := 1):\n\tpass\n") == ["n"]


def test_class_attribute_is_flagged(tmp_path: Path) -> None:
	"""A class-body assignment is covered."""
	assert _names(tmp_path, "class A:\n\tx = 1\n") == ["x"]


def test_parameter_is_flagged(tmp_path: Path) -> None:
	"""A plain parameter is covered."""
	assert _names(tmp_path, "def f(a):\n\tpass\n") == ["a"]


def test_keyword_only_parameter_is_flagged(tmp_path: Path) -> None:
	"""A keyword-only parameter is covered."""
	assert _names(tmp_path, "def f(*, a):\n\tpass\n") == ["a"]


def test_variadic_parameters_are_flagged(tmp_path: Path) -> None:
	"""``*args`` and ``**kwargs`` are chosen by the code, so they are covered."""
	assert _names(tmp_path, "def f(*args, **kwargs):\n\tpass\n") == ["args", "kwargs"]


def test_lambda_parameter_is_flagged(tmp_path: Path) -> None:
	"""A lambda parameter is covered."""
	assert _names(tmp_path, "fn_a = lambda x: x\n") == ["x"]


def test_self_is_exempt(tmp_path: Path) -> None:
	"""The receiver ``self`` is not chosen by the code."""
	assert _names(tmp_path, "class A:\n\tdef m(self):\n\t\tpass\n") == []


def test_cls_receiver_is_exempt(tmp_path: Path) -> None:
	"""The receiver ``cls`` is not chosen by the code."""
	assert _names(tmp_path, "class A:\n\t@classmethod\n\tdef m(cls):\n\t\tpass\n") == []


def test_underscore_is_exempt(tmp_path: Path) -> None:
	"""``_`` is the discard name."""
	assert _names(tmp_path, "_ = 1\n") == []


def test_dunder_is_exempt(tmp_path: Path) -> None:
	"""Dunder module names are fixed by Python."""
	assert _names(tmp_path, "__all__ = []\n") == []


def test_receiver_exemption_has_a_negative_control(tmp_path: Path) -> None:
	"""A parameter merely named like a receiver, outside the set, is flagged."""
	assert _names(tmp_path, "def f(this):\n\tpass\n") == ["this"]


_STR_FIXTURE_TEST = "def test_a(monkeypatch):\n\tpass\n"


def test_injected_fixture_in_a_test_is_exempt(tmp_path: Path) -> None:
	"""A registry fixture requested by a ``test_*`` function is not chosen by the code."""
	assert _names(tmp_path, _STR_FIXTURE_TEST, ("monkeypatch",), "tests/t.py") == []


def test_injected_fixture_without_registry_is_flagged(tmp_path: Path) -> None:
	"""Negative control: withdraw the registry and the same parameter is reported."""
	assert _names(tmp_path, _STR_FIXTURE_TEST, (), "tests/t.py") == ["monkeypatch"]


def test_fixture_name_outside_tests_is_flagged(tmp_path: Path) -> None:
	"""Negative control: the same test function under ``src`` is not fixture-injected."""
	assert _names(tmp_path, _STR_FIXTURE_TEST, ("monkeypatch",), "src/t.py") == ["monkeypatch"]


def test_fixture_name_in_a_helper_is_flagged(tmp_path: Path) -> None:
	"""Negative control: a non-test helper passes the argument itself, so it chose the name."""
	assert _names(tmp_path, "def helper(tmp_path):\n\tpass\n", ("tmp_path",), "tests/t.py") == [
		"tmp_path"
	]


def test_fixture_function_param_is_exempt(tmp_path: Path) -> None:
	"""A ``@pytest.fixture`` function may request other registry fixtures."""
	str_src = "import pytest\n@pytest.fixture\ndef str_a(tmp_path):\n\treturn 1\n"
	assert _names(tmp_path, str_src, ("tmp_path",), "tests/t.py") == []


def test_overridden_third_party_param_is_exempt(tmp_path: Path) -> None:
	"""A parameter of a method overriding an imported base's method is not chosen."""
	str_src = (
		"from json import JSONEncoder\n"
		"class E(JSONEncoder):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == []


def test_new_method_on_third_party_subclass_is_flagged(tmp_path: Path) -> None:
	"""Negative control: a method the base does not declare is the code's own."""
	str_src = (
		"from json import JSONEncoder\nclass E(JSONEncoder):\n\tdef mine(self, o):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == ["o"]


def test_parameter_added_to_an_override_is_flagged(tmp_path: Path) -> None:
	"""Negative control: only the names the base signature declares are the base's choice."""
	str_src = (
		"from json import JSONEncoder\n"
		"class E(JSONEncoder):\n\tdef default(self, o, extra):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == ["extra"]


def test_override_on_a_subscripted_base_is_exempt(tmp_path: Path) -> None:
	"""A subscripted base such as ``Base[T]`` resolves to ``Base`` before the lookup."""
	str_src = (
		"from json import JSONEncoder\n"
		"class E(JSONEncoder[int]):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == []


def test_override_on_a_dotted_submodule_base_is_exempt(tmp_path: Path) -> None:
	"""``import a.b`` then ``class X(a.b.C)`` follows the whole chain, importing ``a.b``."""
	str_src = (
		"import logging.handlers\n"
		"class H(logging.handlers.RotatingFileHandler):\n"
		"\tdef emit(self, record):\n\t\treturn None\n"
	)
	assert _names(tmp_path, str_src) == []


def test_local_base_override_is_flagged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
	"""Negative control: an override of a first-party class keeps the repository's naming rule.

	The first-party package is whatever lives under ``src/`` of the checked repository, not a
	hard-coded name, so the fake repository here is enough to make ``localpkg_411`` local.
	"""
	path_pkg = tmp_path / "src" / "localpkg_411"
	path_pkg.mkdir(parents=True)
	(path_pkg / "__init__.py").write_text(
		"class Base:\n\tdef default(self, o):\n\t\treturn 1\n", encoding="utf-8"
	)
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	monkeypatch.syspath_prepend(str(tmp_path / "src"))
	str_src = (
		"from localpkg_411 import Base\nclass E(Base):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == ["o"]


def test_report_area_follows_the_shipped_package_name() -> None:
	"""The ingestion bucket is keyed on the package under ``src/``, not a hard-coded name."""
	path_file = cls_ctp.PATH_ROOT / "src" / "any_pkg" / "ingestion" / "fi" / "doc" / "x.py"
	assert cls_ctp.area_of(path_file) == "src/any_pkg/ingestion/fi"


def test_init_of_a_third_party_subclass_is_flagged(tmp_path: Path) -> None:
	"""A dunder is never exempt: ``__init__`` parameters are the subclass's own choice."""
	str_src = "from abc import ABC\nclass E(ABC):\n\tdef __init__(self, path):\n\t\tpass\n"
	assert _names(tmp_path, str_src) == ["path"]


def test_init_of_a_class_defining_init_upstream_is_flagged(tmp_path: Path) -> None:
	"""Even when the base itself declares ``__init__``, the subclass's own parameters count."""
	str_src = (
		"from json import JSONEncoder\n"
		"class E(JSONEncoder):\n\tdef __init__(self, path):\n\t\tpass\n"
	)
	assert _names(tmp_path, str_src) == ["path"]


def test_override_through_a_submodule_import_is_exempt(tmp_path: Path) -> None:
	"""``from pkg import mod`` + ``mod.Base`` resolves ``pkg.mod``, not ``pkg.Base``."""
	str_src = (
		"from xml.etree import ElementTree\n"
		"class P(ElementTree.XMLPullParser):\n\tdef feed(self, data):\n\t\tpass\n"
	)
	assert _names(tmp_path, str_src) == []


def test_nested_helper_does_not_inherit_the_override_exemption(tmp_path: Path) -> None:
	"""Only the method itself overrides; a same-named helper nested in it does not."""
	str_src = (
		"from json import JSONEncoder\n"
		"class E(JSONEncoder):\n\tdef default(self, o):\n\t\tdef default(x):\n\t\t\treturn x\n"
		"\t\treturn default(o)\n"
	)
	assert _names(tmp_path, str_src) == ["x"]


def test_pytest_hook_parameters_are_exempt(tmp_path: Path) -> None:
	"""A hook's arguments are matched by name, so ``metafunc`` cannot be renamed."""
	str_src = "def pytest_generate_tests(metafunc):\n\tpass\n"
	assert _names(tmp_path, str_src, (), "tests/conftest.py") == []


@pytest.mark.parametrize(
	("str_src", "str_filename", "list_expected"),
	[
		("def pytest_generate_tests(metafunc):\n\tpass\n", "src/conftest.py", ["metafunc"]),
		("def helper(config):\n\tpass\n", "tests/conftest.py", ["config"]),
	],
)
def test_hook_exemption_has_negative_controls(
	tmp_path: Path, str_src: str, str_filename: str, list_expected: list
) -> None:
	"""Outside ``tests/``, or in a helper that is not a ``pytest_*`` function, it is reported."""
	assert _names(tmp_path, str_src, (), str_filename) == list_expected


@pytest.mark.parametrize("str_name", ["model_config", "pytestmark", "pytest_plugins"])
@pytest.mark.parametrize("str_shape", ["{name} = 1\n", "class A:\n\t{name} = 1\n"])
def test_framework_read_names_are_exempt_at_module_and_class_scope(
	tmp_path: Path, str_name: str, str_shape: str
) -> None:
	"""Names the framework reads by that exact spelling cannot take a prefix."""
	assert _names(tmp_path, str_shape.format(name=str_name)) == []


def test_framework_read_name_inside_a_function_is_flagged(tmp_path: Path) -> None:
	"""Negative control: a local of that name is the code's own."""
	assert _names(tmp_path, "def f():\n\tpytestmark = 1\n") == ["pytestmark"]


@pytest.mark.parametrize(
	("str_filename", "list_expected"),
	[("tests/t.py", []), ("src/t.py", ["monkeypatch"]), ("src/pkg/tests/t.py", ["monkeypatch"])],
)
def test_tests_directory_is_judged_from_the_repo_relative_path(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch, str_filename: str, list_expected: list
) -> None:
	"""A checkout below a directory named ``tests`` does not turn ``src/`` into test code."""
	path_root = tmp_path / "tests" / "proj"
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", path_root)
	assert _names(path_root, _STR_FIXTURE_TEST, ("monkeypatch",), str_filename) == list_expected


def test_tuple_unpacked_loop_targets_are_labelled_loop(tmp_path: Path) -> None:
	"""``for a, b in ...`` is a ``loop`` binding, not an ``assign`` one."""
	path_file = tmp_path / "m.py"
	path_file.write_text("for a, b in []:\n\tpass\n", encoding="utf-8")
	list_found = cls_ctp.file_findings(path_file, _prefixes(), ())
	assert [tuple_item[3] for tuple_item in list_found] == ["loop", "loop"]


def test_match_captures_are_flagged(tmp_path: Path) -> None:
	"""``case`` captures (as, star, mapping rest) are binding sites too."""
	str_src = "match 1:\n\tcase [x, *rest]:\n\t\tpass\n\tcase {'k': 1, **others}:\n\t\tpass\n"
	assert sorted(_names(tmp_path, str_src)) == ["others", "rest", "x"]


def test_non_utf8_file_does_not_crash_the_run(tmp_path: Path) -> None:
	"""An undecodable file is reported as unparsable instead of aborting the scan."""
	path_file = tmp_path / "bad.py"
	path_file.write_bytes(b"x = '\xff'\n")
	assert [tuple_item[1] for tuple_item in cls_ctp.file_findings(path_file, _prefixes(), ())] == [
		"<unparsable>"
	]


def test_unknown_flag_is_rejected_not_scanned() -> None:
	"""A mistyped option exits 2 instead of falling through to the blocking full scan."""
	assert cls_ctp.main(["--reprot"]) == 2


def test_fixture_alias_is_recorded_under_its_public_name(tmp_path: Path) -> None:
	"""``@pytest.fixture(name="foo")`` is requested as ``foo``, not by the function name."""
	path_file = tmp_path / "plug.py"
	path_file.write_text(
		"import pytest\n@pytest.fixture(name='foo')\ndef _impl():\n\treturn 1\n", encoding="utf-8"
	)
	assert cls_ctp.fixture_names_in(path_file) == ["foo"]


def test_fixture_names_in_reads_a_single_module_plugin(tmp_path: Path) -> None:
	"""A plugin that is one ``.py`` file, not a package, still contributes its fixtures."""
	path_file = tmp_path / "plug.py"
	path_file.write_text(
		"import pytest\n@pytest.fixture\ndef bar():\n\treturn 1\n", encoding="utf-8"
	)
	assert cls_ctp.fixture_names_in(path_file) == ["bar"]


def test_fixture_registry_contains_pytest_builtins() -> None:
	"""The registry is built from the installed pytest, not a hand list."""
	assert {"monkeypatch", "tmp_path", "capsys", "request"} <= set(
		cls_ctp.pytest_fixture_registry()
	)


def test_mismatch_is_reported(tmp_path: Path) -> None:
	"""``int_x: str`` is measured by ``mismatch_findings``."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def f(int_x: str):\n\tpass\n", encoding="utf-8")
	assert cls_ctp.mismatch_findings(path_file, _prefixes())[0][1] == "int_x"


def test_json_prefix_is_a_raw_string_not_a_parsed_dict(tmp_path: Path) -> None:
	"""``json_`` is a raw JSON string (``str``); a parsed ``dict`` takes ``dict_``."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def f(json_a: str, json_b: dict):\n\tpass\n", encoding="utf-8")
	assert [tuple_item[1] for tuple_item in cls_ctp.mismatch_findings(path_file, _prefixes())] == [
		"json_b"
	]


def test_variadic_annotation_is_not_a_mismatch(tmp_path: Path) -> None:
	"""``*tuple_args: str`` annotates the element type, so it agrees."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def f(*tuple_args: str):\n\tpass\n", encoding="utf-8")
	assert cls_ctp.mismatch_findings(path_file, _prefixes()) == []


def test_main_exit_code_on_finding(tmp_path: Path) -> None:
	"""``main`` exits 1 for an unprefixed file."""
	path_file = tmp_path / "m.py"
	path_file.write_text("x = 1\n", encoding="utf-8")
	assert cls_ctp.main([str(path_file)]) == 1


def test_main_exit_code_when_the_table_is_unreadable(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A missing or reworded table exits 3, never the 1 that means unprefixed names."""
	monkeypatch.setattr(cls_ctp, "table_prefixes", Mock(side_effect=ValueError("no prefix table")))
	path_file = tmp_path / "m.py"
	path_file.write_text("int_x = 1\n", encoding="utf-8")
	assert cls_ctp.main([str(path_file)]) == cls_ctp.INT_TABLE_UNREADABLE


def test_main_exit_code_when_clean(tmp_path: Path) -> None:
	"""``main`` exits 0 for a clean file."""
	path_file = tmp_path / "m.py"
	path_file.write_text("int_x = 1\n", encoding="utf-8")
	assert cls_ctp.main([str(path_file)]) == 0


def test_report_never_fails(tmp_path: Path) -> None:
	"""``--report`` exits 0 even on a dirty file."""
	path_file = tmp_path / "m.py"
	path_file.write_text("x = 1\n", encoding="utf-8")
	assert cls_ctp.main(["--report", str(path_file)]) == 0


def test_report_counts_the_dirty_file(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
	"""The report totals the unprefixed binding and labels it by scope and source."""
	path_file = tmp_path / "m.py"
	path_file.write_text("x = 1\n", encoding="utf-8")
	cls_ctp.print_report([path_file], _prefixes(), ())
	assert "TOTAL 1 across 1 file(s)" in capsys.readouterr().out


def test_report_breaks_the_dirty_file_down_by_kind(
	tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
	"""The kind breakdown carries exactly one ``module/assign`` finding for ``x = 1``."""
	path_file = tmp_path / "m.py"
	path_file.write_text("x = 1\n", encoding="utf-8")
	cls_ctp.print_report([path_file], _prefixes(), ())
	assert "      1  module/assign" in capsys.readouterr().out


def _fake_plugin(path_tmp: Path, cls_monkeypatch: pytest.MonkeyPatch) -> None:
	"""Create ``plug411/`` with ``__init__`` and ``plugin.py`` and put it on ``sys.path``."""
	path_pkg = path_tmp / "plug411"
	path_pkg.mkdir()
	(path_pkg / "__init__.py").write_text("", encoding="utf-8")
	(path_pkg / "plugin.py").write_text("", encoding="utf-8")
	cls_monkeypatch.syspath_prepend(str(path_tmp))


def test_entry_point_submodule_resolves_to_its_own_file(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""``pkg.plugin`` contributes its own file, not every ``@fixture`` in ``pkg``."""
	_fake_plugin(tmp_path, monkeypatch)
	assert cls_ctp.entry_point_path("plug411.plugin") == tmp_path / "plug411" / "plugin.py"


def test_entry_point_package_resolves_to_its_directory(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A package entry point keeps its fixtures in sibling modules, so the directory is parsed."""
	_fake_plugin(tmp_path, monkeypatch)
	assert cls_ctp.entry_point_path("plug411") == tmp_path / "plug411"


def test_registry_is_cached() -> None:
	"""The registry is built once per process, not once per ``main`` call."""
	assert cls_ctp.pytest_fixture_registry() is cls_ctp.pytest_fixture_registry()


def test_plain_dotted_import_maps_to_its_top_level_package() -> None:
	"""``import a.b`` binds ``a``, so ``a.Base`` must resolve against ``a``, not ``a.b``."""
	list_bindings = cls_ctp.scope_bindings(ast.parse("import os.path\n"))
	assert {tuple_item[1]: tuple_item[2] for tuple_item in list_bindings}["os"] == ("os", "")


def test_aliased_dotted_import_keeps_the_full_module() -> None:
	"""Control: ``import a.b as x`` binds ``x`` to ``a.b``."""
	list_bindings = cls_ctp.scope_bindings(ast.parse("import os.path as p\n"))
	assert {tuple_item[1]: tuple_item[2] for tuple_item in list_bindings}["p"] == ("os.path", "")


def test_tests_and_bin_modules_are_first_party() -> None:
	"""``tests`` and the sibling ``bin`` scripts are never imported to resolve a base."""
	tuple_local = cls_ctp.local_packages(cls_ctp.PATH_ROOT)
	assert {"tests", "check_type_prefix"} <= set(tuple_local)


def test_external_base_survives_system_exit_at_import(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A module that calls ``sys.exit`` when imported does not crash the guard."""
	import ast

	(tmp_path / "exits_411.py").write_text("raise SystemExit(3)\n", encoding="utf-8")
	monkeypatch.syspath_prepend(str(tmp_path))
	cls_base = ast.parse("class A(Base): pass").body[0].bases[0]
	assert cls_ctp.external_base(cls_base, {"Base": ("exits_411", "Base")}) is None


def test_unreadable_file_is_a_finding_not_a_crash(tmp_path: Path) -> None:
	"""A missing file yields a finding instead of a traceback."""
	list_found = cls_ctp.file_findings(tmp_path / "missing.py", _prefixes(), ())
	assert [tuple_item[1] for tuple_item in list_found] == ["<unreadable>"]


@pytest.mark.parametrize("str_flag", ["-h", "-x"])
def test_single_dash_token_is_rejected(str_flag: str) -> None:
	"""Only ``--`` options were rejected; ``-h`` used to pass as a filename."""
	assert cls_ctp.main([str_flag]) == 2


def test_explicit_file_outside_the_scan_dirs_is_skipped(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A real root ``conftest.py`` is outside ``TUPLE_SCAN_DIRS``: skipped, and not an error."""
	path_file = tmp_path / "conftest.py"
	path_file.write_text("x = 1\n", encoding="utf-8")
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	list_errors = []
	assert (cls_ctp.python_files([str(path_file)], list_errors), list_errors) == ([], [])


def test_async_for_target_is_labelled_loop(tmp_path: Path) -> None:
	"""``async for`` targets are loop bindings, not plain assignments."""
	path_file = tmp_path / "m.py"
	path_file.write_text(
		"async def int_f(list_x):\n\tasync for x in list_x:\n\t\tpass\n", encoding="utf-8"
	)
	list_found = cls_ctp.file_findings(path_file, _prefixes(), ())
	assert [tuple_item[3] for tuple_item in list_found] == ["loop"]


def test_fixture_alias_is_read_only_from_the_fixture_decorator() -> None:
	"""``name=`` on an unrelated decorator is not the fixture's public name."""
	import ast

	cls_func = ast.parse("@other(name='x')\n@fixture\ndef real(): pass").body[0]
	assert cls_ctp.fixture_public_name(cls_func) == "real"


def test_prefix_ok_marker_with_a_reason_exempts_the_line(tmp_path: Path) -> None:
	"""A public keyword the library publishes can opt out per line, with a reason."""
	str_src = "def int_f(date_ref):  # prefix-ok: public keyword of the published API\n\tpass\n"
	assert _names(tmp_path, str_src) == []


def test_prefix_ok_marker_without_a_reason_does_not_exempt(tmp_path: Path) -> None:
	"""Negative control: the marker must carry a reason, as ``dtype-ok:`` does."""
	assert _names(tmp_path, "def int_f(date_ref):  # prefix-ok:\n\tpass\n") == ["date_ref"]


def test_line_without_the_marker_is_still_flagged(tmp_path: Path) -> None:
	"""Negative control: the exemption is line-scoped."""
	assert _names(tmp_path, "def int_f(date_ref):\n\tpass\n") == ["date_ref"]


def test_opt_out_text_inside_a_string_does_not_exempt(tmp_path: Path) -> None:
	"""Only a real comment opts a line out; the marker inside a string literal is data."""
	assert _names(tmp_path, 'name = "# prefix-ok: not a comment"\n') == ["name"]


def test_import_in_an_unrelated_function_does_not_resolve_a_base(tmp_path: Path) -> None:
	"""A base is resolved in the class's own scope, not by an import elsewhere in the file."""
	str_src = (
		"class Base:\n\tdef default(self, str_value):\n\t\treturn 1\n"
		"def helper():\n\tfrom json import JSONEncoder as Base\n\treturn Base\n"
		"class E(Base):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == ["o"]


def test_local_class_shadowing_an_import_is_not_third_party(tmp_path: Path) -> None:
	"""A local definition after the import rebinds the name, so the base is first-party."""
	str_src = (
		"from json import JSONEncoder as Base\n"
		"class Base:\n\tdef default(self, str_value):\n\t\treturn 1\n"
		"class E(Base):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == ["o"]


def test_import_inside_the_enclosing_function_still_resolves(tmp_path: Path) -> None:
	"""Negative control: an import in the function that defines the class is in scope."""
	str_src = (
		"def build():\n\tfrom json import JSONEncoder\n"
		"\tclass E(JSONEncoder):\n\t\tdef default(self, o):\n\t\t\treturn 1\n\treturn E\n"
	)
	assert _names(tmp_path, str_src) == []


def test_parameter_shadowing_an_import_is_not_third_party(tmp_path: Path) -> None:
	"""A function parameter rebinds the imported name for a class defined in the body."""
	str_src = (
		"from json import JSONEncoder as cls_base\n"
		"class Local:\n\tdef default(self, str_value):\n\t\treturn 1\n"
		"def build(cls_base):\n"
		"\tclass E(cls_base):\n\t\tdef default(self, o):\n\t\t\treturn 1\n\treturn E\n"
	)
	assert _names(tmp_path, str_src) == ["o"]


@pytest.mark.parametrize(
	"str_annotation",
	["int | str", "str | int", "int | str | bool", "int | bool | str", "str | None | int"],
)
def test_multi_type_union_is_not_measured(tmp_path: Path, str_annotation: str) -> None:
	"""A union of distinct types names no single prefix, whatever the member order."""
	path_file = tmp_path / "m.py"
	path_file.write_text(f"def f(str_value: {str_annotation}):\n\tpass\n", encoding="utf-8")
	assert cls_ctp.mismatch_findings(path_file, _prefixes()) == []


def test_nullable_single_type_is_still_measured(tmp_path: Path) -> None:
	"""Negative control: ``str | None`` names one type, so ``int_x: str | None`` disagrees."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def f(int_x: str | None):\n\tpass\n", encoding="utf-8")
	assert cls_ctp.mismatch_findings(path_file, _prefixes())[0][1] == "int_x"


def test_this_test_file_passes_its_own_gate() -> None:
	"""The gate's own tests follow the rule they enforce, helpers included."""
	list_found = cls_ctp.file_findings(
		Path(__file__), _prefixes(), cls_ctp.pytest_fixture_registry()
	)
	assert list_found == []


def test_framework_name_in_a_class_nested_in_a_function_is_exempt(tmp_path: Path) -> None:
	"""The nearest scope decides: a class body inside a function is still a class body."""
	assert _names(tmp_path, "def int_f():\n\tclass M:\n\t\tmodel_config = 1\n") == []


def test_class_nested_in_a_function_is_labelled_class(tmp_path: Path) -> None:
	"""The reported scope kind is the nearest one, not ``function`` for any function ancestor."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def int_f():\n\tclass M:\n\t\tx = 1\n", encoding="utf-8")
	list_found = cls_ctp.file_findings(path_file, _prefixes(), ())
	assert [tuple_item[2] for tuple_item in list_found] == ["class"]


@pytest.mark.parametrize(
	("str_src", "list_expected"),
	[
		("for cls in []:\n\tpass\n", ["cls"]),
		("self = 1\n", ["self"]),
		("with open('f') as cls:\n\tpass\n", ["cls"]),
		("def f(self):\n\tpass\n", ["self"]),
		("class A:\n\tdef m(this, self):\n\t\tpass\n", ["this", "self"]),
		("class A:\n\tdef m(self):\n\t\tdef inner(self):\n\t\t\tpass\n", ["self"]),
		("for _ in []:\n\tpass\n", []),
	],
)
def test_receiver_is_exempt_only_as_the_first_method_parameter(
	tmp_path: Path, str_src: str, list_expected: list
) -> None:
	"""``self``/``cls`` bind only as a method's first parameter; ``_`` is always free."""
	assert _names(tmp_path, str_src) == list_expected


def test_relative_import_shadows_an_earlier_third_party_alias(tmp_path: Path) -> None:
	"""``from .local import Base`` rebinds ``Base`` to first-party code, so it is not resolved."""
	str_src = (
		"from json import JSONEncoder as Base\nfrom .local import Base\n"
		"class E(Base):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == ["o"]


def test_unknown_options_lists_only_undefined_dash_tokens() -> None:
	"""The query reports typos and single-dash tokens; filenames and known flags pass."""
	list_argv = ["--reprot", "-x", "a.py", "--report"]
	assert cls_ctp.unknown_options(list_argv) == ["--reprot", "-x"]


def test_clean_run_prints_ascii_only(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
	"""A non-UTF-8 stdout (cp1252) must not crash a clean run, so its line is plain ASCII."""
	path_file = tmp_path / "m.py"
	path_file.write_text("int_x = 1\n", encoding="utf-8")
	cls_ctp.main([str(path_file)])
	assert capsys.readouterr().out.isascii()


def test_find_spec_value_error_is_treated_as_absent(monkeypatch: pytest.MonkeyPatch) -> None:
	"""A ``sys.modules`` entry whose ``__spec__`` is ``None`` makes ``find_spec`` raise."""
	cls_broken = types.ModuleType("broken411")
	cls_broken.__spec__ = None
	monkeypatch.setitem(sys.modules, "broken411", cls_broken)
	assert cls_ctp.entry_point_path("broken411") is None


def test_opt_out_failure_is_a_finding_not_a_crash(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A tokenizer failure after a successful parse is reported as ``<unparsable>``."""
	monkeypatch.setattr(cls_ctp, "opt_out_lines", Mock(side_effect=tokenize.TokenError("x")))
	assert _names(tmp_path, "int_x = 1\n") == ["<unparsable>"]


def test_opt_out_lines_are_a_frozenset() -> None:
	"""Membership is O(1) per binding, not a tuple scan."""
	assert cls_ctp.opt_out_lines("x = 1  # prefix-ok: public\n") == frozenset({1})


def test_assignment_form_plugin_fixtures_are_collected(tmp_path: Path) -> None:
	"""``mocker = pytest.fixture()(_mocker)`` (pytest-mock's own form) registers its names."""
	path_file = tmp_path / "plug.py"
	path_file.write_text(
		"import pytest\nmocker = pytest.fixture()(_m)\n"
		"class_mocker = pytest.fixture(scope='class')(_m)\n",
		encoding="utf-8",
	)
	assert cls_ctp.fixture_names_in(path_file) == ["mocker", "class_mocker"]


def test_unrelated_call_assignment_is_not_a_fixture(tmp_path: Path) -> None:
	"""Negative control: only a ``fixture`` call, applied to a function, registers a name."""
	path_file = tmp_path / "plug.py"
	path_file.write_text("other = wrap()(_m)\nplain = fixture_like(_m)\n", encoding="utf-8")
	assert cls_ctp.fixture_names_in(path_file) == []


def test_broken_input_exits_with_its_own_code(tmp_path: Path) -> None:
	"""A file the gate cannot read is not a naming finding: it exits 4, never 1."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def (:\n", encoding="utf-8")
	assert cls_ctp.main([str(path_file)]) == cls_ctp.INT_INPUT_UNREADABLE


def test_broken_input_is_not_reported_as_a_missing_prefix(
	tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
	"""The message names the unreadable file instead of claiming it lacks a prefix."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def (:\n", encoding="utf-8")
	cls_ctp.main([str(path_file)])
	assert "lacks prefix" not in capsys.readouterr().out


def test_annotation_prefixes_are_a_subset_of_the_table() -> None:
	"""``--mismatches`` cannot measure against a prefix the table no longer defines."""
	list_used = [
		str_pre for tuple_pre in cls_ctp.DICT_ANNOTATION_PREFIX.values() for str_pre in tuple_pre
	]
	assert set(list_used) <= set(_prefixes())


_STR_CLASS_IN_METHOD = (
	"class Outer:\n\tfrom json import JSONEncoder\n"
	"\tdef m(self):\n\t\tclass E(JSONEncoder):\n"
	"\t\t\tdef default(self, o):\n\t\t\t\treturn 1\n"
)
_STR_CLASS_IN_CLASS = (
	"class Outer:\n\tfrom json import JSONEncoder\n"
	"\tclass E(JSONEncoder):\n\t\tdef default(self, o):\n\t\t\treturn 1\n"
)
_STR_CLASS_IN_CLASS_IN_CLASS = (
	"class A:\n\tfrom json import JSONEncoder\n\tclass B:\n"
	"\t\tclass E(JSONEncoder):\n\t\t\tdef default(self, o):\n\t\t\t\treturn 1\n"
)


def test_class_scope_is_not_visible_from_a_method(tmp_path: Path) -> None:
	"""An import in a class body does not resolve a base inside one of its methods."""
	assert _names(tmp_path, _STR_CLASS_IN_METHOD) == ["o"]


def test_class_scope_is_visible_to_a_class_statement_in_the_body(tmp_path: Path) -> None:
	"""Negative control: a class statement directly in the body evaluates its bases there."""
	assert _names(tmp_path, _STR_CLASS_IN_CLASS) == []


def test_class_scope_is_not_visible_through_a_nested_class(tmp_path: Path) -> None:
	"""Only the innermost class body counts: ``A``'s names are invisible to ``B``'s bases."""
	assert _names(tmp_path, _STR_CLASS_IN_CLASS_IN_CLASS) == ["o"]


def test_comprehension_target_does_not_shadow_an_import(tmp_path: Path) -> None:
	"""A comprehension has its own scope, so its target does not rebind the import."""
	str_src = (
		"from json import JSONEncoder as Base\nlist_x = [Base for Base in range(3)]\n"
		"class E(Base):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert "o" not in _names(tmp_path, str_src)


def test_loop_target_still_shadows_an_import(tmp_path: Path) -> None:
	"""Negative control: a ``for`` statement binds in the enclosing scope."""
	str_src = (
		"from json import JSONEncoder as Base\nfor Base in range(3):\n\tpass\n"
		"class E(Base):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert "o" in _names(tmp_path, str_src)


def test_method_under_an_if_in_a_class_keeps_its_receiver(tmp_path: Path) -> None:
	"""``if``/``try`` in a class body does not turn its methods into plain functions."""
	assert _names(tmp_path, "class A:\n\tif True:\n\t\tdef m(self):\n\t\t\tpass\n") == []


def test_method_under_a_try_in_a_class_keeps_its_override_exemption(tmp_path: Path) -> None:
	"""A third-party override defined under ``try`` still inherits the base's names."""
	str_src = (
		"from json import JSONEncoder\nclass E(JSONEncoder):\n\ttry:\n"
		"\t\tdef default(self, o):\n\t\t\treturn 1\n\texcept ValueError:\n\t\tpass\n"
	)
	assert _names(tmp_path, str_src) == []


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 needs Python 3.12")
def test_type_alias_statement_is_not_a_variable(tmp_path: Path) -> None:
	"""``type Alias = int`` names a type, like a class, so it carries no value prefix."""
	assert _names(tmp_path, "type Alias = int\n") == []


def test_entry_point_searches_every_namespace_location(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A namespace package spans directories; the plugin module may sit in a later one."""
	path_first = tmp_path / "a" / "nsplug411"
	path_second = tmp_path / "b" / "nsplug411"
	path_first.mkdir(parents=True)
	path_second.mkdir(parents=True)
	(path_second / "plugin.py").write_text("", encoding="utf-8")
	monkeypatch.syspath_prepend(str(tmp_path / "b"))
	monkeypatch.syspath_prepend(str(tmp_path / "a"))
	assert cls_ctp.entry_point_path("nsplug411.plugin") == path_second / "plugin.py"


def test_single_module_and_namespace_src_entries_are_first_party(tmp_path: Path) -> None:
	"""A ``src/foo.py`` and a ``src/ns/`` with no ``__init__`` are repository code."""
	(tmp_path / "src" / "ns").mkdir(parents=True)
	(tmp_path / "src" / "single411.py").write_text("", encoding="utf-8")
	(tmp_path / "src" / "pkg").mkdir()
	(tmp_path / "src" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
	assert {"single411", "ns", "pkg"} <= set(cls_ctp.local_packages(tmp_path))


def test_class_without_bases_never_resolves_imports(monkeypatch: pytest.MonkeyPatch) -> None:
	"""A base-less class cannot override anything, so no scope walk is paid for it."""
	import ast

	cls_class = ast.parse("class A:\n\tdef m(self, x): pass").body[0]
	fn_walk = Mock()
	monkeypatch.setattr(cls_ctp, "class_imports", fn_walk)
	cls_ctp.overridden_params(cls_class, "m", {})
	assert not fn_walk.called


def test_report_and_mismatches_together_run_both(
	tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
	"""``--report --mismatches`` prints both measurements instead of silently dropping one."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def f(int_x: str):\n\tpass\n", encoding="utf-8")
	cls_ctp.main(["--report", "--mismatches", str(path_file)])
	str_out = capsys.readouterr().out
	assert "TOTAL" in str_out and "mismatch(es)" in str_out


def test_type_declarations_are_not_variables(tmp_path: Path) -> None:
	"""``TypeAlias``, ``TypeVar``, ``ParamSpec``, ``TypeVarTuple`` and ``NewType`` name types."""
	str_src = (
		"from typing import TypeAlias, TypeVar, ParamSpec, TypeVarTuple, NewType\n"
		"import typing\nAlias: TypeAlias = int\nT = TypeVar('T')\nP = ParamSpec('P')\n"
		"Ts = TypeVarTuple('Ts')\nUserId = NewType('UserId', int)\nU = typing.TypeVar('U')\n"
	)
	assert _names(tmp_path, str_src) == []


def test_value_expression_alias_is_still_flagged(tmp_path: Path) -> None:
	"""Negative control: ``X = dict | list`` and an ordinary call are values."""
	assert _names(tmp_path, "Json = dict | list\nx = make('T')\n") == ["Json", "x"]


def test_collect_ignore_names_are_framework_names(tmp_path: Path) -> None:
	"""Pytest reads ``collect_ignore`` and ``collect_ignore_glob`` from a conftest by name."""
	assert _names(tmp_path, "collect_ignore = []\ncollect_ignore_glob = []\n") == []


def test_override_resolution_runs_once_per_class_and_method(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""Every unprefixed parameter of one override shares a single scope walk."""
	fn_spy = Mock(wraps=cls_ctp.class_imports)
	monkeypatch.setattr(cls_ctp, "class_imports", fn_spy)
	str_src = (
		"from json import JSONEncoder\nclass E(JSONEncoder):\n"
		"\tdef default(self, a, b, c):\n\t\treturn 1\n"
	)
	_names(tmp_path, str_src)
	assert fn_spy.call_count == 1


class _Hostile:
	"""A base whose ``__mro__`` lookup raises ``TypeError``."""

	@property
	def __mro__(self) -> tuple:
		raise TypeError("hostile")


def test_declares_method_survives_a_base_that_raises() -> None:
	"""An object whose ``__mro__`` lookup raises ``TypeError`` is no override source."""
	assert cls_ctp.declares_method(_Hostile(), "run") is False


def test_stored_decorator_factory_is_not_a_fixture(tmp_path: Path) -> None:
	"""``fixture(scope=...)`` with no function is a decorator factory, not a fixture name."""
	path_file = tmp_path / "plug.py"
	path_file.write_text("session_fixture = pytest.fixture(scope='session')\n", encoding="utf-8")
	assert cls_ctp.fixture_names_in(path_file) == []


def test_report_ignores_unparsable_sentinels(
	tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
	"""A broken file is not counted as an unprefixed binding in the report."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def (:\n", encoding="utf-8")
	cls_ctp.print_report([path_file], _prefixes(), ())
	assert "TOTAL 0" in capsys.readouterr().out


def test_the_gate_script_passes_its_own_gate() -> None:
	"""``bin/check_type_prefix.py`` is in a scanned directory, so it follows the rule too."""
	list_found = cls_ctp.file_findings(
		_PATH_SCRIPT, _prefixes(), cls_ctp.pytest_fixture_registry()
	)
	assert list_found == []


def test_report_names_the_file_it_could_not_measure(
	tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
	"""A broken file is listed as skipped, so ``TOTAL 0`` is never mistaken for a clean scan."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def (:\n", encoding="utf-8")
	cls_ctp.print_report([path_file], _prefixes(), ())
	assert "skipped (cannot read or parse)" in capsys.readouterr().err


def test_match_capture_shadows_an_import(tmp_path: Path) -> None:
	"""``case cls_base:`` rebinds the name, so a later base is local, not ``JSONEncoder``."""
	str_src = (
		"from json import JSONEncoder as cls_base\n"
		"match 1:\n\tcase cls_base:\n\t\tpass\n"
		"class E(cls_base):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert "o" in _names(tmp_path, str_src)


def test_union_flattening_survives_a_very_long_union() -> None:
	"""An annotation with thousands of ``|`` members is flattened without recursion."""
	import ast

	cls_union = functools.reduce(
		lambda cls_left, _: ast.BinOp(cls_left, ast.BitOr(), ast.Name("c")),
		range(3000),
		ast.BinOp(ast.Name("a"), ast.BitOr(), ast.Name("b")),
	)
	assert len(cls_ctp.union_members(cls_union)) == 3002


def test_ordinary_pytest_helper_is_not_a_hook(tmp_path: Path) -> None:
	"""``pytest_helper`` in a test module is the project's own function."""
	assert _names(tmp_path, "def pytest_helper(value):\n\tpass\n", (), "tests/t.py") == ["value"]


def test_real_hook_in_conftest_is_exempt(tmp_path: Path) -> None:
	"""Negative control: ``pytest_generate_tests(metafunc)`` in ``conftest.py`` is a hook."""
	str_src = "def pytest_generate_tests(metafunc):\n\tpass\n"
	assert _names(tmp_path, str_src, (), "tests/conftest.py") == []


def test_local_function_named_like_a_type_factory_is_a_value(tmp_path: Path) -> None:
	"""``def TypeVar`` is not ``typing.TypeVar``: its result is an ordinary value."""
	str_src = "def TypeVar(str_name):\n\treturn str_name\nvalue = TypeVar('a')\n"
	assert "value" in _names(tmp_path, str_src)


def test_aliased_typing_factory_is_a_type_declaration(tmp_path: Path) -> None:
	"""``from typing import TypeVar as TV`` still names a type."""
	assert _names(tmp_path, "from typing import TypeVar as TV\nT = TV('T')\n") == []


def test_staticmethod_first_parameter_is_not_a_receiver(tmp_path: Path) -> None:
	"""Python supplies no ``self`` to a static method, so the name is the code's own."""
	str_src = "class A:\n\t@staticmethod\n\tdef f(self):\n\t\tpass\n"
	assert _names(tmp_path, str_src) == ["self"]


def test_fixture_parameter_with_a_default_is_not_injected(tmp_path: Path) -> None:
	"""Pytest injects no fixture for ``tmp_path=None``, so the project chose that name."""
	str_src = "def test_a(tmp_path=None):\n\tpass\n"
	assert _names(tmp_path, str_src, ("tmp_path",), "tests/t.py") == ["tmp_path"]


def test_required_fixture_parameter_is_still_exempt(tmp_path: Path) -> None:
	"""Negative control: the same name without a default is injected."""
	assert _names(tmp_path, "def test_a(tmp_path):\n\tpass\n", ("tmp_path",), "tests/t.py") == []


_CLS_DENIED = PermissionError(13, "Permission denied", "locked")


def _walk_denied(path_top: Path, **dict_kwargs: object) -> object:
	"""Stand in for ``os.walk`` on a directory it cannot list: report it, yield nothing."""
	dict_kwargs["onerror"](_CLS_DENIED)
	return iter(())


def _files_with_error(list_argv: list, list_errors: list) -> list:
	"""Stand in for ``python_files`` on a scan that hit an unreadable directory."""
	list_errors.append(_CLS_DENIED)
	return []


def test_unreadable_directory_fails_the_full_scan(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A directory the walk cannot read lands in ``list_errors``, whatever the platform or user."""
	(tmp_path / "bin").mkdir()
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	monkeypatch.setattr(cls_ctp, "FN_WALK", _walk_denied)
	list_errors = []
	cls_ctp.python_files([], list_errors)
	assert list_errors == [_CLS_DENIED]


def test_gate_exits_4_when_the_scan_hit_an_unreadable_directory() -> None:
	"""``run_gate`` counts a scan error as broken input even with no file to parse."""
	list_errors = [PermissionError(13, "Permission denied", "bin/locked")]
	assert cls_ctp.run_gate([], _prefixes(), (), list_errors) == cls_ctp.INT_INPUT_UNREADABLE


def test_broken_input_wins_over_naming_findings(tmp_path: Path) -> None:
	"""A finding plus an unreadable file still exits 4, as the docs promise."""
	path_dirty = tmp_path / "a.py"
	path_dirty.write_text("x = 1\n", encoding="utf-8")
	path_broken = tmp_path / "b.py"
	path_broken.write_text("def (:\n", encoding="utf-8")
	assert cls_ctp.main([str(path_dirty), str(path_broken)]) == cls_ctp.INT_INPUT_UNREADABLE


def test_nested_pytest_helper_in_conftest_is_not_a_hook(tmp_path: Path) -> None:
	"""Pytest registers only module-level hooks, so a nested ``pytest_*`` helper keeps the rule."""
	str_src = "def fn_outer():\n\tdef pytest_helper(value):\n\t\treturn value\n"
	assert _names(tmp_path, str_src, (), "tests/conftest.py") == ["value"]


def test_module_level_rebinding_drops_an_imported_type_factory(tmp_path: Path) -> None:
	"""A later top-level ``def TypeVar`` replaces the import, so its result is a value."""
	str_src = (
		"from typing import TypeVar\ndef TypeVar(str_name):\n\treturn str_name\n"
		"value = TypeVar('a')\n"
	)
	assert "value" in _names(tmp_path, str_src)


def test_untouched_imported_type_factory_stays_a_type_declaration(tmp_path: Path) -> None:
	"""Negative control: with no rebinding the imported ``TypeVar`` still names a type."""
	assert _names(tmp_path, "from typing import TypeVar\nT = TypeVar('T')\n") == []


def test_assignment_form_fixture_uses_its_name_alias(tmp_path: Path) -> None:
	"""``mocker = fixture(name="m")(impl)`` is requested as ``m``, not ``mocker``."""
	path_file = tmp_path / "plug.py"
	path_file.write_text('mocker = pytest.fixture(name="m")(_impl)\n', encoding="utf-8")
	assert cls_ctp.fixture_names_in(path_file) == ["m"]


def test_comprehension_target_on_the_right_hand_side_is_not_a_rebinding(tmp_path: Path) -> None:
	"""Only assignment targets rebind; a comprehension variable in the value does not."""
	str_src = (
		"from typing import TypeVar\nlist_x = [TypeVar for TypeVar in range(2)]\n"
		"T = TypeVar('T')\n"
	)
	assert "T" not in _names(tmp_path, str_src)


def test_rebinding_under_a_module_level_if_drops_the_factory(tmp_path: Path) -> None:
	"""A ``def`` under a top-level ``if`` still rebinds the imported name."""
	str_src = (
		"from typing import TypeVar\nif True:\n\tdef TypeVar(str_name):\n\t\treturn str_name\n"
		"value = TypeVar('a')\n"
	)
	assert "value" in _names(tmp_path, str_src)


def test_rebinding_the_typing_module_alias_drops_the_factory(tmp_path: Path) -> None:
	"""``typing = something`` replaces the module, so ``typing.TypeVar(...)`` is a value."""
	str_src = "import typing\ntyping = object()\nvalue = typing.TypeVar('a')\n"
	assert "value" in _names(tmp_path, str_src)


def test_typing_import_inside_a_function_does_not_bind_the_module(tmp_path: Path) -> None:
	"""``from typing import TypeVar as TV`` in a function leaves ``TV`` unbound at module scope."""
	str_src = "def int_f():\n\tfrom typing import TypeVar as TV\nT = TV('T')\n"
	assert "T" in _names(tmp_path, str_src)


def test_mismatches_survive_a_recursion_error(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A pathological file does not abort ``--mismatches``: it is skipped like a syntax error."""
	path_file = tmp_path / "m.py"
	path_file.write_text("x = 1\n", encoding="utf-8")
	monkeypatch.setattr(cls_ctp, "FN_PARSE", Mock(side_effect=RecursionError))
	assert cls_ctp.mismatch_findings(path_file, _prefixes()) == []


def test_report_mode_prints_the_directories_it_could_not_read(
	monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
	"""``--report`` stays exit 0 but names an unreadable directory on stderr, like the registry."""
	monkeypatch.setattr(cls_ctp, "python_files", _files_with_error)
	cls_ctp.main(["--report"])
	assert "locked: cannot check (Permission denied)" in capsys.readouterr().err


_STR_FACTORY_IMPORT = "from typing import TypeVar\n"


@pytest.mark.parametrize(
	"str_rebinding",
	[
		"for TypeVar in (str,):\n\tpass\n",
		"with open('f') as TypeVar:\n\tpass\n",
		"try:\n\tpass\nexcept ValueError as TypeVar:\n\tpass\n",
		"(TypeVar := str)\n",
		"import json as TypeVar\n",
		"from json import loads as TypeVar\n",
		"match 1:\n\tcase TypeVar:\n\t\tpass\n",
		"del TypeVar\n",
		"TypeVar = str\n",
		"class TypeVar:\n\tpass\n",
	],
)
def test_every_module_scope_binding_form_rebinds_a_typing_factory(
	tmp_path: Path, str_rebinding: str
) -> None:
	"""Whatever rebinds ``TypeVar`` at module scope, a later call is an ordinary value."""
	str_src = _STR_FACTORY_IMPORT + str_rebinding + "value = TypeVar('a')\n"
	assert "value" in _names(tmp_path, str_src)


def test_loop_under_a_module_level_if_rebinds_a_typing_factory(tmp_path: Path) -> None:
	"""A ``for`` target under a module-level ``if`` rebinds the imported name too."""
	str_src = (
		_STR_FACTORY_IMPORT
		+ "if True:\n\tfor TypeVar in (str,):\n\t\tpass\nvalue = TypeVar('a')\n"
	)
	assert "value" in _names(tmp_path, str_src)


def test_import_after_a_local_definition_restores_the_factory(tmp_path: Path) -> None:
	"""Source order decides: the typing import that comes last wins."""
	str_src = (
		"def TypeVar(str_name):\n\treturn str_name\nfrom typing import TypeVar\nT = TypeVar('T')\n"
	)
	assert _names(tmp_path, str_src) == []


def test_typevar_call_before_a_later_local_rebinding_stays_exempt(tmp_path: Path) -> None:
	"""The factory in effect on the call's line decides, not the one left at the end."""
	str_src = (
		"from typing import TypeVar\nT = TypeVar('T')\ndef TypeVar(str_name):\n\treturn str_name\n"
	)
	assert _names(tmp_path, str_src) == []


def test_local_call_before_a_later_typing_import_is_flagged(tmp_path: Path) -> None:
	"""A call to the local function is a value even though the typing import comes later."""
	str_src = (
		"def TypeVar(str_name):\n\treturn str_name\nvalue = TypeVar('a')\n"
		"from typing import TypeVar\n"
	)
	assert _names(tmp_path, str_src) == ["value"]


def test_function_body_call_is_never_a_typing_factory(tmp_path: Path) -> None:
	"""A function binds its own names, so a call in its body is checked like any other."""
	str_src = "from typing import TypeVar\ndef fn_make():\n\tT = TypeVar('T')\n\treturn T\n"
	assert _names(tmp_path, str_src) == ["T"]


def _assign_targets(list_nodes: list) -> list:
	"""Name the target of every plain assignment among the nodes, in the order given."""
	return [cls_node.targets[0].id for cls_node in list_nodes if isinstance(cls_node, ast.Assign)]


def test_module_statements_lists_handler_and_case_bodies_once() -> None:
	"""A statement under ``except`` or ``case`` is visited exactly once."""
	cls_tree = ast.parse(
		"try:\n\tpass\nexcept ValueError:\n\tx = 1\nmatch 1:\n\tcase 1:\n\t\ty = 2\n"
	)
	assert _assign_targets(cls_ctp.module_statements(cls_tree)) == ["x", "y"]


def test_caches_are_empty_after_file_findings(tmp_path: Path) -> None:
	"""The id-keyed caches never outlive the tree they describe."""
	_names(tmp_path, "class Foo(Exception):\n\tdef fn_run(self, x):\n\t\treturn x\n")
	assert (cls_ctp.DICT_SCOPE_CACHE, cls_ctp.DICT_OVERRIDE_CACHE) == ({}, {})


def test_directory_argument_is_expanded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
	"""A directory argument checks its files instead of passing over zero of them."""
	path_dir = tmp_path / "bin"
	path_dir.mkdir()
	(path_dir / "a.py").write_text("x = 1\n", encoding="utf-8")
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	assert cls_ctp.python_files([str(path_dir)]) == [(path_dir / "a.py").resolve()]


def test_class_level_collect_ignore_keeps_the_rule(tmp_path: Path) -> None:
	"""Pytest reads ``collect_ignore`` only at module level; a class attribute is ours."""
	assert _names(tmp_path, "class Foo:\n\tcollect_ignore = []\n") == ["collect_ignore"]


class _ClsHostileMeta(type):
	"""A metaclass whose attribute lookup raises an exception ``getattr`` does not expect."""

	def __getattr__(cls, str_name: str) -> None:
		raise RuntimeError(str_name)


class _ClsHostile(metaclass=_ClsHostileMeta):
	"""A third-party-like base that crashes on introspection."""


def test_base_method_params_survives_any_exception() -> None:
	"""A base whose attribute lookup raises something odd exempts nothing, never crashes."""
	assert cls_ctp.base_method_params(_ClsHostile, "fn_missing") == frozenset()


def test_type_alias_without_a_typing_import_is_flagged(tmp_path: Path) -> None:
	"""A function-local ``data: TypeAlias = load()`` runs without any import: it is a value."""
	assert _names(tmp_path, "def int_f():\n\tdata: TypeAlias = load()\n") == ["data"]


def test_type_alias_through_the_typing_module_is_exempt(tmp_path: Path) -> None:
	"""Negative control: ``typing.TypeAlias`` resolves through the module import."""
	assert _names(tmp_path, "import typing\nAlias: typing.TypeAlias = int\n") == []


def test_type_alias_imported_under_another_name_is_exempt(tmp_path: Path) -> None:
	"""Negative control: ``from typing import TypeAlias as TA`` still resolves."""
	assert _names(tmp_path, "from typing import TypeAlias as TA\nAlias: TA = int\n") == []


def test_walrus_in_a_comprehension_rebinds_a_typing_factory(tmp_path: Path) -> None:
	"""A comprehension's walrus binds in the enclosing module scope, like the scope walker says."""
	str_src = (
		"from typing import TypeVar\nlist_x = [(TypeVar := str) for _ in range(1)]\n"
		"value = TypeVar('a')\n"
	)
	assert "value" in _names(tmp_path, str_src)


def test_unexpected_crash_exits_with_its_own_code(monkeypatch: pytest.MonkeyPatch) -> None:
	"""An uncaught exception would exit 1, the findings code; ``main`` maps it to 5."""
	monkeypatch.setattr(cls_ctp, "python_files", Mock(side_effect=RuntimeError("boom")))
	assert cls_ctp.main([]) == cls_ctp.INT_INTERNAL_ERROR


def test_unexpected_crash_is_reported_on_stderr(
	monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
	"""The crash message names the exception, so it is not mistaken for a naming finding."""
	monkeypatch.setattr(cls_ctp, "python_files", Mock(side_effect=RuntimeError("boom")))
	cls_ctp.main([])
	assert "internal error: RuntimeError: boom" in capsys.readouterr().err


def test_unreadable_subdirectory_of_an_explicit_directory_is_an_error(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""An explicit directory is walked with an error channel, so a skipped subtree is reported."""
	(tmp_path / "bin").mkdir()
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	monkeypatch.setattr(cls_ctp, "FN_WALK", _walk_denied)
	list_errors = []
	cls_ctp.python_files([str(tmp_path / "bin")], list_errors)
	assert list_errors == [_CLS_DENIED]


def test_explicit_directory_outside_the_scan_dirs_is_an_error(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""``docs/`` is not scanned, so naming it checks nothing and must not read as a pass."""
	(tmp_path / "docs").mkdir()
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	list_errors = []
	cls_ctp.python_files([str(tmp_path / "docs")], list_errors)
	assert len(list_errors) == 1


def test_fixture_registry_reports_a_directory_it_cannot_read(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
	"""Plugin directories are walked with an error channel instead of a bare ``rglob``."""
	monkeypatch.setattr(cls_ctp, "FN_WALK", _walk_denied)
	cls_ctp.fixture_names_in(tmp_path)
	assert "cannot read the directory" in capsys.readouterr().err


def test_mismatches_note_the_file_they_skipped(
	tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
	"""``--mismatches`` stays non-blocking but no longer skips a broken file in silence."""
	path_file = tmp_path / "m.py"
	path_file.write_text("def (:\n", encoding="utf-8")
	cls_ctp.mismatch_findings(path_file, _prefixes())
	assert "skipped" in capsys.readouterr().err


def test_repository_root_argument_is_a_scan_error_not_a_crash(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""``.`` is the repo root, which is not one of the scan directories: exit 4, never exit 5."""
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	assert cls_ctp.main([str(tmp_path)]) == cls_ctp.INT_INPUT_UNREADABLE


def test_area_of_the_repository_root_does_not_raise() -> None:
	"""``show`` returns ``.`` for the root, whose path has no components."""
	assert cls_ctp.area_of(cls_ctp.PATH_ROOT) == "."


def test_missing_argument_is_a_scan_error(tmp_path: Path) -> None:
	"""A mistyped ``srcc/`` names nothing, so it must not read as ``OK (0 file(s) checked)``."""
	assert cls_ctp.main([str(tmp_path / "srcc")]) == cls_ctp.INT_INPUT_UNREADABLE


def test_existing_non_python_file_is_still_skipped(tmp_path: Path) -> None:
	"""Control: a real file that is not ``.py`` (pre-commit may pass one) is not an error."""
	path_file = tmp_path / "notes.txt"
	path_file.write_text("x\n", encoding="utf-8")
	assert cls_ctp.main([str(path_file)]) == 0


def test_type_var_annotation_is_not_a_type_alias(tmp_path: Path) -> None:
	"""``x: TypeVar = load()`` annotates a value; only ``TypeAlias`` declares an alias."""
	str_src = "from typing import TypeVar\ndata: TypeVar = load()\n"
	assert _names(tmp_path, str_src) == ["data"]


def test_type_alias_call_is_not_a_factory(tmp_path: Path) -> None:
	"""``X = TypeAlias(...)`` is a call on a name that is not a type factory."""
	assert _names(tmp_path, "from typing import TypeAlias\nvalue = TypeAlias('a')\n") == ["value"]


def test_same_line_rebinding_is_ordered_by_column(tmp_path: Path) -> None:
	"""``import ... as B; B = None`` rebinds on one line: the later column wins."""
	str_src = (
		"from json import JSONEncoder as B; B = None\n"
		"class E(B):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert "o" in _names(tmp_path, str_src)


def test_findings_print_on_a_non_utf8_stdout(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A non-ASCII name on an ASCII stdout is a finding (exit 1), not an internal error."""
	path_file = tmp_path / "m.py"
	path_file.write_text("\u00e9 = 1\n", encoding="utf-8")
	monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="ascii"))
	assert cls_ctp.main([str(path_file)]) == 1


def test_class_name_binding_waits_for_the_end_of_its_own_body(tmp_path: Path) -> None:
	"""``class Outer`` rebinds the name after its body: ``Inner(Outer)`` still sees the import."""
	str_src = (
		"from json import JSONEncoder as Outer\n"
		"class Outer:\n\tclass Inner(Outer):\n\t\tdef default(self, o):\n\t\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == []


def test_completed_class_definition_still_shadows_an_import(tmp_path: Path) -> None:
	"""Negative control: a class that has finished rebinds the name for later classes."""
	str_src = (
		"from json import JSONEncoder as Outer\nclass Outer:\n\tpass\n"
		"class E(Outer):\n\tdef default(self, o):\n\t\treturn 1\n"
	)
	assert _names(tmp_path, str_src) == ["o"]


def test_annotation_key_unwraps_a_very_deep_subscript() -> None:
	"""Thousands of nested ``[...]`` reduce to the base name without recursion."""
	cls_deep = functools.reduce(
		lambda cls_inner, _: ast.Subscript(cls_inner, ast.Name("str")),
		range(3000),
		ast.Name("list"),
	)
	assert cls_ctp.annotation_key(cls_deep) == "list"


def test_missing_python_file_argument_is_a_scan_error(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A mistyped ``srcc.py`` is neither silently dropped by the scope filter nor a pass."""
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	assert cls_ctp.main([str(tmp_path / "srcc.py")]) == cls_ctp.INT_INPUT_UNREADABLE


def test_existing_out_of_scope_python_file_is_still_skipped(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""Control: a real ``.py`` outside the scan directories stays skipped, as documented."""
	path_file = tmp_path / "conftest.py"
	path_file.write_text("x = 1\n", encoding="utf-8")
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	assert cls_ctp.main([str(path_file)]) == 0


def test_parameter_named_like_the_typing_module_gets_no_exemption(tmp_path: Path) -> None:
	"""``def f(typing)`` shadows the module, so ``typing.NewType(...)`` is a value."""
	str_src = "import typing\ndef fn_f(typing):\n\tx = typing.NewType('x', int)\n"
	assert "x" in _names(tmp_path, str_src)


def test_local_rebinding_of_a_factory_in_a_function_gets_no_exemption(tmp_path: Path) -> None:
	"""A local ``TypeVar = make`` makes the following call an ordinary one."""
	str_src = (
		"from typing import TypeVar\ndef fn_f(make):\n\tTypeVar = make\n\tvalue = TypeVar('v')\n"
	)
	assert "value" in _names(tmp_path, str_src)


def test_function_local_typing_import_is_checked_like_any_call(tmp_path: Path) -> None:
	"""The local import is not modelled either, so the call is flagged: use ``# prefix-ok:``."""
	str_src = "def fn_f():\n\tfrom typing import TypeVar\n\tT = TypeVar('T')\n"
	assert _names(tmp_path, str_src) == ["T"]


def test_class_body_call_is_never_a_typing_factory(tmp_path: Path) -> None:
	"""A class body binds its own names too, so the module-scope state does not reach in."""
	str_src = "from typing import TypeVar\nclass A:\n\tT = TypeVar('T')\n"
	assert _names(tmp_path, str_src) == ["T"]


def test_module_scope_typing_import_keeps_the_exemption(tmp_path: Path) -> None:
	"""Negative control: the module-level declaration, the real-tree shape, stays exempt."""
	str_src = "from typing import ParamSpec, TypeVar\n_P = ParamSpec('_P')\n_R = TypeVar('_R')\n"
	assert _names(tmp_path, str_src) == []


def test_positional_only_base_parameter_is_not_exempt(tmp_path: Path) -> None:
	"""``XMLParser.feed(self, data, /)`` is positional-only: ``data`` is the override's name."""
	str_src = (
		"from xml.etree import ElementTree\n"
		"class P(ElementTree.XMLParser):\n\tdef feed(self, data):\n\t\tpass\n"
	)
	assert _names(tmp_path, str_src) == ["data"]


def test_variadic_base_parameter_is_not_exempt(tmp_path: Path) -> None:
	"""A base ``run(self, *args, **kwargs)`` cannot be called as ``run(args=...)``."""
	str_src = (
		"class B:\n\tdef run(self, *args, **kwargs):\n\t\tpass\n"
		"class C(B):\n\tdef run(self, args):\n\t\tpass\n"
	)
	assert _names(tmp_path, str_src) == ["args", "kwargs", "args"]


def test_generate_tests_hook_in_a_test_module_is_exempt(tmp_path: Path) -> None:
	"""Pytest collects ``pytest_generate_tests`` from test modules, so ``metafunc`` stays."""
	str_src = "def pytest_generate_tests(metafunc):\n\tpass\n"
	assert _names(tmp_path, str_src, (), "tests/unit/test_x.py") == []


def test_explicit_duplicates_are_checked_once(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A file named twice, or by its directory too, yields one entry."""
	(tmp_path / "src").mkdir()
	path_file = tmp_path / "src" / "m.py"
	path_file.write_text("x = 1\n", encoding="utf-8")
	monkeypatch.setattr(cls_ctp, "PATH_ROOT", tmp_path.resolve())
	list_argv = [str(path_file), str(path_file), str(tmp_path / "src")]
	assert cls_ctp.python_files(list_argv, []) == [path_file.resolve()]


def test_area_of_an_ingestion_file_is_its_root_not_the_file() -> None:
	"""``src/pkg/ingestion/file.py`` buckets under ``src/pkg/ingestion``, as before the guard."""
	path_file = cls_ctp.PATH_ROOT / "src" / "pkg" / "ingestion" / "_base_meta_reader.py"
	assert cls_ctp.area_of(path_file) == "src/pkg/ingestion"


def test_scan_error_message_does_not_claim_a_directory(
	capsys: pytest.CaptureFixture,
) -> None:
	"""A missing file argument must not read as an unreadable directory."""
	cls_ctp.report_scan_errors([OSError(2, "no such file or directory", "foo.py")])
	assert "foo.py: cannot check (no such file or directory)" in capsys.readouterr().err
