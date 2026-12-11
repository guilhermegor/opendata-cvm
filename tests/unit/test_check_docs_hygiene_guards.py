"""Synthetic probes for the docs and hygiene guards imported from BlueprintX (#295).

Each guard passes on the real tree, so only a deliberately broken tree proves it is not a
placebo. ``bin/`` is not a package, so the scripts are loaded by path.
"""

import ast
import contextlib
import importlib.util
import os
from pathlib import Path
import tempfile

import pytest


_ROOT = Path(__file__).resolve().parents[2]


def _load(str_name: str):  # noqa: ANN202 - a dynamically loaded module has no static type
	"""Load ``bin/<str_name>.py`` as a module."""
	cls_spec = importlib.util.spec_from_file_location(str_name, _ROOT / "bin" / f"{str_name}.py")
	assert cls_spec is not None and cls_spec.loader is not None
	obj_module = importlib.util.module_from_spec(cls_spec)
	cls_spec.loader.exec_module(obj_module)
	return obj_module


refs = _load("check_docs_code_refs")
gap = _load("check_docs_gap")
mask = _load("check_identifier_masking")


def _project(tmp_path: Path, str_doc: str) -> Path:
	"""Build a tiny project: one real package under src/ and one docs page."""
	(tmp_path / "src" / "pkg").mkdir(parents=True)
	(tmp_path / "src" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
	(tmp_path / "src" / "pkg" / "real.py").write_text("def thing() -> None: ...\n", "utf-8")
	(tmp_path / "docs").mkdir()
	(tmp_path / "docs" / "index.md").write_text(str_doc, encoding="utf-8")
	return tmp_path


def test_docs_code_refs_accepts_a_real_import(tmp_path: Path) -> None:
	"""An import of a symbol that exists resolves cleanly."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import thing\n```\n")
	assert refs.main(["--root", str(path_root)]) == 0


def test_docs_code_refs_rejects_a_deleted_module(tmp_path: Path) -> None:
	"""A page citing a module that is gone fails."""
	path_root = _project(tmp_path, "```python\nfrom pkg.gone import thing\n```\n")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_rejects_a_renamed_symbol(tmp_path: Path) -> None:
	"""A page citing a name the module no longer defines fails."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import renamed\n```\n")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_honours_the_escape_hatch(tmp_path: Path) -> None:
	"""A reasoned ``docs-refs-ok`` marker exempts a deliberately wrong block."""
	str_doc = "<!-- docs-refs-ok: before example -->\n```python\nfrom pkg.gone import x\n```\n"
	path_root = _project(tmp_path, str_doc)
	assert refs.main(["--root", str(path_root)]) == 0


def test_docs_code_refs_splits_an_alias_on_any_whitespace(tmp_path: Path) -> None:
	"""A tab-separated ``as`` alias must resolve to the imported name, not fail as one name."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import thing\tas\talias\n```\n")
	assert refs.main(["--root", str(path_root)]) == 0


def test_docs_code_refs_rejects_a_root_that_is_not_a_directory(tmp_path: Path) -> None:
	"""A mistyped ``--root`` fails closed instead of reporting that there are no docs."""
	assert refs.main(["--root", str(tmp_path / "missing")]) == 1


def test_docs_code_refs_ignores_a_python_fence_nested_in_another_fence(tmp_path: Path) -> None:
	"""A ``python`` fence shown inside a markdown example is text, not a code block."""
	str_doc = "````markdown\n```python\nfrom pkg.gone import x\n```\n````\n"
	assert refs.main(["--root", str(_project(tmp_path, str_doc))]) == 0


def test_docs_code_refs_stops_a_name_list_at_a_semicolon(tmp_path: Path) -> None:
	"""``from m import a; b = 1`` imports ``a`` only."""
	str_doc = "```python\nfrom pkg.real import thing; x = 1\n```\n"
	assert refs.main(["--root", str(_project(tmp_path, str_doc))]) == 0


def test_docs_code_refs_scans_a_four_tilde_fence(tmp_path: Path) -> None:
	"""A fence longer than three markers is still a Python block."""
	path_root = _project(tmp_path, "~~~~python\nfrom pkg.gone import x\n~~~~\n")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_joins_backslash_continuations(tmp_path: Path) -> None:
	"""A name on a backslash-continued line is checked like any other."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import thing, \\\n    gone\n```\n")
	assert refs.main(["--root", str(path_root)]) == 1


def _docs_tree(tmp_path: Path, list_nav: list[str], list_pages: list[str]) -> Path:
	"""Build a docs tree whose nav lists ``list_nav`` and whose disk holds ``list_pages``."""
	(tmp_path / "docs").mkdir()
	[(tmp_path / "docs" / str_page).write_text("# x\n", "utf-8") for str_page in list_pages]
	str_nav = "".join(f"  - P{int_i}: {str_p}\n" for int_i, str_p in enumerate(list_nav))
	(tmp_path / "mkdocs.yml").write_text(f"docs_dir: docs\nnav:\n{str_nav}", encoding="utf-8")
	return tmp_path


def test_docs_gap_accepts_a_fully_registered_tree(tmp_path: Path) -> None:
	"""Every published page in the nav is clean."""
	path_root = _docs_tree(tmp_path, ["index.md"], ["index.md"])
	assert gap.main(["--root", str(path_root)]) == 0


def test_docs_gap_rejects_an_orphan_page(tmp_path: Path) -> None:
	"""A page MkDocs builds but the nav omits fails."""
	path_root = _docs_tree(tmp_path, ["index.md"], ["index.md", "lost.md"])
	assert gap.main(["--root", str(path_root)]) == 1


def test_docs_gap_rejects_a_root_that_is_not_a_directory(
	tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
	"""A mistyped ``--root`` is named as such, not reported as a broken docs discovery."""
	int_exit = gap.main(["--root", str(tmp_path / "missing")])
	assert (int_exit, "is not a directory" in capsys.readouterr().err) == (1, True)


def test_docs_gap_rejects_a_nav_over_the_ceiling(tmp_path: Path) -> None:
	"""More top-level nav entries than the ceiling fails."""
	list_pages = [f"p{i}.md" for i in range(gap.INT_NAV_TOP_LEVEL_CEILING + 1)]
	path_root = _docs_tree(tmp_path, list_pages, list_pages)
	assert gap.main(["--root", str(path_root)]) == 1


def test_docs_gap_fails_when_docs_is_missing(tmp_path: Path) -> None:
	"""Discovery collapsing to nothing must not read as clean."""
	(tmp_path / "mkdocs.yml").write_text("docs_dir: docs\nnav: []\n", encoding="utf-8")
	assert gap.main(["--root", str(tmp_path)]) == 1


@pytest.mark.parametrize(
	"str_line",
	[
		"query = \"SELECT 1 WHERE cnpj = '12.345.678/0001-95'\"\n",
		'ok = row.cpf == "123.456.789-01"\n',
		'frame.filter_by(cnpj="12.345.678/0001-95")\n',
	],
)
def test_identifier_masking_rejects_a_masked_literal(
	tmp_path: Path, str_line: str, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A masked CPF/CNPJ compared directly matches zero rows, so the gate fails."""
	(tmp_path / "src").mkdir()
	(tmp_path / "src" / "m.py").write_text(str_line, encoding="utf-8")
	monkeypatch.chdir(tmp_path)
	assert mask.main() == 1


@pytest.mark.parametrize(
	"str_doc",
	[
		"~~~python\nfrom pkg.gone import x\n~~~\n",
		"```py\nfrom pkg.gone import x\n```\n",
		'```python title="a"\nfrom pkg.gone import x\n```\n',
		"- item\n\n    ```python\n    from pkg.gone import x\n    ```\n",
	],
)
def test_docs_code_refs_checks_every_fence_shape(tmp_path: Path, str_doc: str) -> None:
	"""Tilde, ``py``, attributed and indented fences are scanned, not skipped."""
	assert refs.main(["--root", str(_project(tmp_path, str_doc))]) == 1


def test_docs_code_refs_sees_unpacked_and_conditional_bindings(tmp_path: Path) -> None:
	"""A name bound by tuple unpacking or inside ``try`` is a defined name."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import a, b, c\n```\n")
	str_src = "a, b = 1, 2\ntry:\n\tc = 3\nexcept ImportError:\n\tc = 4\n"
	(path_root / "src" / "pkg" / "real.py").write_text(str_src, encoding="utf-8")
	assert refs.main(["--root", str(path_root)]) == 0


@pytest.mark.parametrize(
	"str_line",
	[
		'x = df["CNPJ_FUNDO"] == "12.345.678/0001-95"\n',
		'x = df.cnpj != "12.345.678/0001-95"\n',
		"q = \"WHERE cnpj <> '12.345.678/0001-95'\"\n",
	],
)
def test_identifier_masking_catches_subscript_and_negated_forms(
	tmp_path: Path, str_line: str
) -> None:
	"""``df["col"]``, ``!=`` and SQL ``<>`` comparisons are flagged like ``==``."""
	(tmp_path / "src").mkdir()
	(tmp_path / "src" / "m.py").write_text(str_line, encoding="utf-8")
	assert mask.main(["--root", str(tmp_path)]) == 1


def test_identifier_masking_fails_when_src_is_missing(tmp_path: Path) -> None:
	"""A wrong working directory must not read as a pass."""
	assert mask.main(["--root", str(tmp_path)]) == 1


def test_identifier_masking_accepts_an_unmasked_literal(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""The unmasked form is what the column stores, so it is fine."""
	(tmp_path / "src").mkdir()
	(tmp_path / "src" / "m.py").write_text('ok = row.cnpj == "12345678000195"\n', "utf-8")
	monkeypatch.chdir(tmp_path)
	assert mask.main() == 0


def test_identifier_masking_honours_the_escape_hatch(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A reasoned ``identifier-mask-ok`` marker exempts the line."""
	(tmp_path / "src").mkdir()
	str_line = 'ok = row.cpf == "123.456.789-01"  # identifier-mask-ok: fixture\n'
	(tmp_path / "src" / "m.py").write_text(str_line, encoding="utf-8")
	monkeypatch.chdir(tmp_path)
	assert mask.main() == 0


def test_identifier_masking_rejects_a_bare_marker(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A marker with no reason is not a decision anyone made on purpose."""
	(tmp_path / "src").mkdir()
	str_line = 'ok = row.cpf == "123.456.789-01"  # identifier-mask-ok:\n'
	(tmp_path / "src" / "m.py").write_text(str_line, encoding="utf-8")
	monkeypatch.chdir(tmp_path)
	assert mask.main() == 1


@pytest.mark.parametrize(
	"str_import",
	["from pkg.real  import gone", "from pkg.real\timport gone", "from  pkg.real import gone"],
)
def test_docs_code_refs_checks_imports_with_irregular_whitespace(
	tmp_path: Path, str_import: str
) -> None:
	"""Python accepts any whitespace around ``import``, so the gate must too."""
	path_root = _project(tmp_path, f"```python\n{str_import}\n```\n")
	assert refs.main(["--root", str(path_root)]) == 1


@pytest.mark.parametrize(
	"str_module",
	[
		"try:\n\tpass\nexcept* ValueError:\n\tLate = 1\n",
		"match 1:\n\tcase 1:\n\t\tLate = 1\n",
		"for _ in (1,):\n\tLate = 1\n",
		"for Late in (1,):\n\tpass\n",
		"with open('x') as Late:\n\tpass\n",
		"from os.path import *\n__all__: list[str] = ['Late']\n",
		"from os.path import *\n__all__ = []\n__all__ += ['Late']\n",
	],
)
def test_docs_code_refs_sees_names_bound_in_every_block_and_all_form(
	tmp_path: Path, str_module: str
) -> None:
	"""Names bound in ``except*``, ``match`` or a loop, or in a typed or ``+=`` ``__all__``."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import Late\n```\n")
	(path_root / "src" / "pkg" / "real.py").write_text(str_module, "utf-8")
	assert refs.main(["--root", str(path_root)]) == 0


def test_docs_code_refs_reports_a_non_utf8_page_as_a_finding(tmp_path: Path) -> None:
	"""A page that is not UTF-8 fails readably instead of crashing with a traceback."""
	path_root = _project(tmp_path, "# x\n")
	(path_root / "docs" / "index.md").write_bytes(b"\xe9\xe9\n")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_reads_a_page_whose_first_line_is_a_fence_after_a_bom(
	tmp_path: Path,
) -> None:
	"""A BOM before a first-line python fence must not hide the block."""
	path_root = _project(tmp_path, "\ufeff```python\nfrom pkg.gone import x\n```\n")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_does_not_treat_inline_backticks_as_a_fence(tmp_path: Path) -> None:
	"""A line of inline code that starts with three backticks opens no fence."""
	str_doc = "```inline``` code\n\n```python\nfrom pkg.gone import x\n```\n"
	assert refs.main(["--root", str(_project(tmp_path, str_doc))]) == 1


def test_docs_code_refs_does_not_bind_a_value_less_annotation(tmp_path: Path) -> None:
	"""``X: int`` declares a type and binds no module-level name."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import X\n```\n")
	(path_root / "src" / "pkg" / "real.py").write_text("X: int\n", "utf-8")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_reads_a_module_with_a_utf8_bom(tmp_path: Path) -> None:
	"""A BOM must not make the module unparsable, which would skip the symbol check."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import Missing\n```\n")
	(path_root / "src" / "pkg" / "real.py").write_text("\ufeffOther = 1\n", "utf-8")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_does_not_bind_the_names_inside_a_subscript_target(tmp_path: Path) -> None:
	"""``cache[key] = 1`` binds ``cache``'s item, not a module-level ``key``."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import key\n```\n")
	(path_root / "src" / "pkg" / "real.py").write_text("cache = {}\ncache[key] = 1\n", "utf-8")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_rejects_a_stale_all_entry(tmp_path: Path) -> None:
	"""An ``__all__`` name nothing binds is not a defined name."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import Old\n```\n")
	(path_root / "src" / "pkg" / "real.py").write_text('__all__ = ["Old"]\n', "utf-8")
	assert refs.main(["--root", str(path_root)]) == 1


def test_docs_code_refs_trusts_all_when_the_module_star_imports(tmp_path: Path) -> None:
	"""A star-import binds names the gate cannot see, so ``__all__`` is accepted there."""
	path_root = _project(tmp_path, "```python\nfrom pkg.real import Lazy\n```\n")
	(path_root / "src" / "pkg" / "real.py").write_text(
		'from os.path import *\n__all__ = ["Lazy"]\n', "utf-8"
	)
	assert refs.main(["--root", str(path_root)]) == 0


def _can_symlink() -> bool:
	"""Return whether this host lets the process create a directory symlink."""
	with tempfile.TemporaryDirectory() as str_dir, contextlib.suppress(OSError):
		os.symlink(str_dir, os.path.join(str_dir, "probe"), target_is_directory=True)
		return True
	return False


@pytest.mark.skipif(not _can_symlink(), reason="directory symlinks are unavailable on this host")
def test_docs_code_refs_scans_pages_behind_a_directory_symlink(tmp_path: Path) -> None:
	"""MkDocs follows directory symlinks, so a broken import behind one must fail."""
	path_root = _project(tmp_path, "# clean\n")
	(tmp_path / "elsewhere").mkdir()
	(tmp_path / "elsewhere" / "page.md").write_text(
		"```python\nfrom pkg.gone import x\n```\n", encoding="utf-8"
	)
	(path_root / "docs" / "linked").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
	assert refs.main(["--root", str(path_root)]) == 1


def _masking_exit(tmp_path: Path, str_source: str, monkeypatch: pytest.MonkeyPatch) -> int:
	"""Run the masking gate over one source file and return its exit code."""
	(tmp_path / "src").mkdir()
	(tmp_path / "src" / "m.py").write_text(str_source, encoding="utf-8")
	monkeypatch.chdir(tmp_path)
	return mask.main()


@pytest.mark.parametrize(
	"str_source",
	[
		'query = """SELECT 1 WHERE "cpf" = \'123.456.789-01\'"""\n',
		'query = "SELECT 1 WHERE \\"cnpj\\" = \'12.345.678/0001-95\'"\n',
		"query = ('WHERE cpf = ' '\\'123.456.789-01\\'')\n",
		"query = ('WHERE cpf = '\n\t'\"123.456.789-01\"')\n",
		"query = \"SELECT 1 WHERE [cnpj] = '12.345.678/0001-95'\"\n",
		"query = \"SELECT 1 WHERE cnpj = N'12.345.678/0001-95'\"\n",
	],
)
def test_identifier_masking_rejects_quoted_and_adjacent_literals(
	tmp_path: Path, str_source: str, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A quoted identifier or split-up string literal still matches zero rows."""
	assert _masking_exit(tmp_path, str_source, monkeypatch) == 1


def test_identifier_masking_reports_a_literal_once(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
	"""The source and parsed passes must not both report the same literal."""
	str_source = "query = \"WHERE cpf = '123.456.789-01'\"\n"
	int_exit = _masking_exit(tmp_path, str_source, monkeypatch)
	assert (int_exit, capsys.readouterr().out.count("masked identifier literal")) == (1, 1)


def test_identifier_masking_ignores_a_docstring_example(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A docstring showing the recommended call is documentation, not a comparison."""
	str_source = 'def f():\n\t"""Example: unmask_cnpj(str_cnpj="12.345.678/0001-95")."""\n'
	assert _masking_exit(tmp_path, str_source, monkeypatch) == 0


def test_identifier_masking_reports_an_f_string_once(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
	"""Each part of an f-string must not re-report the whole literal."""
	str_source = "x = 1\nquery = f\"WHERE cpf = '123.456.789-01' AND y = {x} AND z = {x}\"\n"
	int_exit = _masking_exit(tmp_path, str_source, monkeypatch)
	assert (int_exit, capsys.readouterr().out.count("masked identifier literal")) == (1, 1)


def test_identifier_masking_reports_an_f_string_once_with_pre_312_positions() -> None:
	"""Before 3.12 each f-string part carries the whole f-string's position; still one finding."""
	str_source = "x = 1\nquery = f\"WHERE cpf = '123.456.789-01' AND y = {x} AND z = {x}\"\n"
	cls_tree = ast.parse(str_source)
	list_pinned = [
		ast.copy_location(cls_part, cls_joined)
		for cls_joined in ast.walk(cls_tree)
		if isinstance(cls_joined, ast.JoinedStr)
		for cls_part in cls_joined.values
	]
	list_found = mask._string_literal_problems(cls_tree, Path("m.py"), str_source.splitlines())
	assert (len(list_pinned) > 0, len(list_found)) == (True, 1)


def test_identifier_masking_reports_a_string_inside_an_f_string_interpolation_once(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
	"""A literal inside ``{...}`` is covered by the f-string's own segment, and only once."""
	str_source = "x = f'''{run(\"WHERE cpf = '123.456.789-01'\")}'''\n"
	int_exit = _masking_exit(tmp_path, str_source, monkeypatch)
	assert (int_exit, capsys.readouterr().out.count("masked identifier literal")) == (1, 1)


def test_identifier_masking_keeps_its_line_numbers_across_a_form_feed(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A form feed is not a line break for ``ast``; the hatch is still read on its own line."""
	str_source = (
		"x = 1\x0c\n"
		"query = \"WHERE cpf = '123.456.789-01'\"  # identifier-mask-ok: published masked\n"
	)
	assert _masking_exit(tmp_path, str_source, monkeypatch) == 0


def test_identifier_masking_advises_a_sql_comment_for_a_sql_file(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
	"""The hatch advice for a ``.sql`` finding must use ``--``, since ``#`` breaks the query."""
	(tmp_path / "src").mkdir()
	(tmp_path / "src" / "q.sql").write_text(
		"SELECT 1 WHERE CNPJ = '12.345.678/0001-95';\n", "utf-8"
	)
	monkeypatch.chdir(tmp_path)
	mask.main()
	assert "-- identifier-mask-ok:" in capsys.readouterr().out


def test_identifier_masking_reads_a_file_with_a_utf8_bom(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
	"""A BOM is not source: the file parses, so the finding is the literal itself."""
	str_source = "\ufeffquery = \"WHERE cpf = '123.456.789-01'\"\n"
	_masking_exit(tmp_path, str_source, monkeypatch)
	assert "masked identifier literal" in capsys.readouterr().out


def test_identifier_masking_reports_zero_files_on_stderr(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
	"""An empty ``src/`` fails and says so on stderr, like every other ``FAIL:`` of the gate."""
	(tmp_path / "src").mkdir()
	monkeypatch.chdir(tmp_path)
	int_exit = mask.main()
	assert (int_exit, "checked NOTHING" in capsys.readouterr().err) == (1, True)


def test_identifier_masking_honours_the_hatch_on_a_parsed_literal(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""The ``identifier-mask-ok`` marker suppresses the parsed-value pass too."""
	str_source = "query = ('WHERE cpf = ' '\\'123.456.789-01\\'')  # identifier-mask-ok: fixture\n"
	assert _masking_exit(tmp_path, str_source, monkeypatch) == 0


def test_identifier_masking_reports_a_parsed_only_match_at_the_literal_line(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""An escaped newline must not shift the finding onto a line carrying an unrelated marker."""
	str_source = (
		'query = ("SELECT 1\\nWHERE \\"cpf\\" = \'123.456.789-01\'"\n'
		"\t)  # identifier-mask-ok: marker on an unrelated line\n"
	)
	assert _masking_exit(tmp_path, str_source, monkeypatch) == 1


@pytest.mark.parametrize(
	("str_source", "int_expected"),
	[
		('ok = row.cpf == other == "123.456.789-01"\n', 1),
		('ok = row.cpf == other != "123.456.789-01"\n', 1),
		('ok = row.cpf < other == "123.456.789-01"\n', 0),
		('ok = row.cpf == other < "123.456.789-01"\n', 0),
	],
)
def test_identifier_masking_links_operands_only_through_equality(
	tmp_path: Path, str_source: str, int_expected: int, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""``==``/``!=`` chains compare the identifier with the literal; ordering ops do not."""
	assert _masking_exit(tmp_path, str_source, monkeypatch) == int_expected


def test_identifier_masking_accepts_a_masked_literal_passed_to_unmask(tmp_path: Path) -> None:
	"""The gate's own advice, ``unmask_cnpj(str_cnpj="<masked>")``, is not a finding."""
	(tmp_path / "src").mkdir()
	str_line = 'x = br_identifiers.unmask_cnpj(str_cnpj="12.345.678/0001-95")\n'
	(tmp_path / "src" / "m.py").write_text(str_line, encoding="utf-8")
	assert mask.main(["--root", str(tmp_path)]) == 0


def test_identifier_masking_honours_the_hatch_on_any_line_of_a_comparison(
	tmp_path: Path,
) -> None:
	"""A reasoned marker on a later line of a multi-line comparison exempts it."""
	(tmp_path / "src").mkdir()
	str_src = 'ok = (\n\trow.cpf\n\t== "123.456.789-01"  # identifier-mask-ok: fixture\n)\n'
	(tmp_path / "src" / "m.py").write_text(str_src, encoding="utf-8")
	assert mask.main(["--root", str(tmp_path)]) == 0


def test_docs_code_refs_ignores_template_layer_names_absent_here(tmp_path: Path) -> None:
	"""``from utils.x import y`` is out of scope when this project has no ``src/utils``."""
	path_root = _project(tmp_path, "```python\nfrom utils.helpers import thing\n```\n")
	assert refs.main(["--root", str(path_root)]) == 0


def test_docs_code_refs_drops_a_backslash_continuation() -> None:
	"""A trailing backslash is line continuation, never an imported name."""
	assert refs.parse_names("thing, \\") == ["thing"]


@pytest.mark.parametrize("str_guard", ["refs", "gap", "mask"])
@pytest.mark.parametrize("list_argv", [["--rooot", "x"], ["--root", "x", "extra"], ["-v"]])
def test_docs_guards_reject_an_unknown_argument(list_argv: list[str], str_guard: str) -> None:
	"""A mistyped flag exits 2 instead of silently scanning the script's own tree."""
	assert {"refs": refs, "gap": gap, "mask": mask}[str_guard].main(list_argv) == 2


def test_identifier_masking_honours_the_hatch_on_any_line_of_a_keyword_call(
	tmp_path: Path,
) -> None:
	"""A marker on the closing line of a multi-line call exempts its keyword argument."""
	(tmp_path / "src").mkdir()
	str_src = 'q.filter_by(\n\tcpf="123.456.789-01",\n)  # identifier-mask-ok: fixture\n'
	(tmp_path / "src" / "m.py").write_text(str_src, encoding="utf-8")
	assert mask.main(["--root", str(tmp_path)]) == 0


@pytest.mark.parametrize("str_name", ["m.py", "q.sql"])
def test_identifier_masking_reports_a_non_utf8_file(tmp_path: Path, str_name: str) -> None:
	"""An ISO-8859-1 source is a finding, not a traceback."""
	(tmp_path / "src").mkdir()
	(tmp_path / "src" / str_name).write_bytes("x = 'São'\n".encode("iso-8859-1"))
	assert mask.main(["--root", str(tmp_path)]) == 1


def test_identifier_masking_reads_the_marker_on_the_sql_literal_line(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A comparison split over two lines is annotated on the line of its literal."""
	(tmp_path / "src").mkdir()
	(tmp_path / "src" / "q.sql").write_text(
		"SELECT 1 WHERE CNPJ =\n  '12.345.678/0001-95'; -- identifier-mask-ok: published masked\n",
		encoding="utf-8",
	)
	monkeypatch.chdir(tmp_path)
	assert mask.main() == 0


def test_identifier_masking_marker_does_not_leak_to_a_chained_call(
	tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	"""A marker on the receiver call must not excuse the next call's literal."""
	str_source = (
		"q.filter_by(\n"
		"    cpf='123.456.789-01',  # identifier-mask-ok: CPF is published masked\n"
		").filter_by(\n"
		"    cnpj='12.345.678/0001-95',\n"
		")\n"
	)
	assert _masking_exit(tmp_path, str_source, monkeypatch) == 1
