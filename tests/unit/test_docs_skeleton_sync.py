"""The BlueprintX docs skeleton and the docs-structure gate must name the same pages."""

import importlib.util
from pathlib import Path
import re


_ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location("cds", _ROOT / "bin" / "check_docs_sections.py")
assert _SPEC is not None and _SPEC.loader is not None
cds = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cds)


def _skeleton_pages() -> set[str]:
	"""Return the ``required_pages`` entries of ``docs/.docs-skeleton.yaml``."""
	text = (_ROOT / "docs" / ".docs-skeleton.yaml").read_text(encoding="utf-8")
	return {line.strip()[2:] for line in text.splitlines() if line.strip().startswith("- ")}


def test_skeleton_matches_canonical_slugs() -> None:
	"""The skeleton and ``CANONICAL_SLUGS`` list exactly the same pages."""
	assert _skeleton_pages() == {f"{slug}.md" for slug in cds.CANONICAL_SLUGS}


def test_skeleton_pages_exist() -> None:
	"""Every page the skeleton requires is on disk."""
	assert all((_ROOT / "docs" / page).is_file() for page in _skeleton_pages())


def test_api_reference_is_a_directory() -> None:
	"""The API reference never reverts to a single ``api.md`` (deep links would rot)."""
	assert not (_ROOT / "docs" / "api.md").exists()


def _ingestion_roots() -> list[str]:
	"""Return the portal-root package names under ``src/opendata_cvm/ingestion/``."""
	return sorted(
		path.name
		for path in (_ROOT / "src" / "opendata_cvm" / "ingestion").iterdir()
		if path.is_dir() and not path.name.startswith("_")
	)


def _api_index() -> str:
	"""Return the text of ``docs/api/index.md``."""
	return (_ROOT / "docs" / "api" / "index.md").read_text(encoding="utf-8")


def test_api_index_table_lists_every_ingestion_root() -> None:
	"""Every ``ingestion/`` root is named in a row of the ``docs/api/index.md`` table."""
	list_rows = [line for line in _api_index().splitlines() if line.startswith("| `")]
	set_listed = set(re.findall(r"`([a-z_]+)`", "".join(list_rows)))
	assert set_listed >= set(_ingestion_roots())


def test_api_index_root_count_matches_the_package() -> None:
	"""The "N roots" claim in ``docs/api/index.md`` equals the real number of roots."""
	assert f"Os {len(_ingestion_roots())} roots acima" in _api_index()
