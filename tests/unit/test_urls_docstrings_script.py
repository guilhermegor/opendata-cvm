"""Behaviour of ``bin/test_urls_docstrings.sh`` (issue #400), run offline against a fake curl."""

from __future__ import annotations

from collections.abc import Iterator
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest


pytestmark = pytest.mark.skipif(
	sys.platform == "win32",
	reason="the harness shadows curl through a POSIX PATH; the script is POSIX bash",
)

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "bin" / "test_urls_docstrings.sh"
URL = "https://example.invalid/some/path"


class _Run:
	"""Outcome of one script run plus the probe log and the dead-link report."""

	def __init__(self, int_returncode: int, int_probes: int, str_report: str) -> None:
		self.int_returncode = int_returncode
		self.int_probes = int_probes
		self.str_report = str_report


class _Harness:
	"""Runs the script with a curl whose status and exit code the test chooses."""

	def __init__(self, tmp_path: Path) -> None:
		self.tmp_path = tmp_path
		self.path_log = tmp_path / "curl.log"
		self.path_report = tmp_path / "report.tsv"
		path_bin = tmp_path / "fakebin"
		path_bin.mkdir()
		path_curl = path_bin / "curl"
		path_curl.write_text(
			f'#!/bin/bash\necho x >> "{self.path_log}"\nprintf "$FAKE_STATUS"\nexit "$FAKE_EXIT"\n'
		)
		path_curl.chmod(0o755)
		path_wget = path_bin / "wget"
		path_wget.write_text('#!/bin/bash\nexit "$FAKE_WGET_EXIT"\n')
		path_wget.chmod(0o755)
		self.dict_env = {
			**os.environ,
			"PATH": f"{path_bin}:{os.environ['PATH']}",
			"URL_CACHE_DIR": str(tmp_path / "cache"),
		}
		self.dict_env.pop("URL_REPORT_FILE", None)
		self.dict_report_env = {"URL_REPORT_FILE": str(self.path_report)}
		self.path_py = tmp_path / "mod.py"
		self.path_py.write_text(f'def f():\n\t"""\n\tSee {URL}\n\t"""\n')

	def age_cache(self, int_days: int) -> None:
		"""Back-date the only cache entry (one URL, one file) by ``int_days`` days."""
		path_entry = next((self.tmp_path / "cache").iterdir())
		float_stamp = time.time() - int_days * 86400
		os.utime(path_entry, (float_stamp, float_stamp))

	def run(
		self,
		path_target: Path,
		*,
		dict_extra_env: dict[str, str] | None = None,
		str_status: str = "404",
		int_curl_exit: int = 0,
	) -> _Run:
		"""Run the script on ``path_target``; ``dict_extra_env`` adds e.g. ``URL_REPORT_FILE``."""
		dict_env = {
			**self.dict_env,
			"FAKE_STATUS": str_status,
			"FAKE_EXIT": str(int_curl_exit),
			"FAKE_WGET_EXIT": "1",
			**(dict_extra_env or {}),
		}
		cls_proc = subprocess.run(  # noqa: S603  (fixed argv, no shell)
			["bash", str(SCRIPT), str(path_target)],  # noqa: S607
			env=dict_env,
			cwd=ROOT,
			capture_output=True,
			text=True,
			check=False,
		)
		int_probes = len(self.path_log.read_text().splitlines()) if self.path_log.exists() else 0
		str_report = self.path_report.read_text() if self.path_report.exists() else ""
		return _Run(cls_proc.returncode, int_probes, str_report)


@pytest.fixture
def harness(tmp_path: Path) -> _Harness:
	"""Build a fresh fake-curl harness."""
	return _Harness(tmp_path)


@pytest.fixture
def path_locked_scan(tmp_path: Path) -> Iterator[Path]:
	"""Build a scan directory with one readable ``.py`` file and one unreadable subdirectory."""
	path_scan = tmp_path / "scan"
	path_locked = path_scan / "locked"
	path_locked.mkdir(parents=True)
	(path_scan / "mod.py").write_text(f'def f():\n\t"""\n\tSee {URL}\n\t"""\n')
	path_locked.chmod(0)
	yield path_scan
	path_locked.chmod(0o755)


@pytest.mark.skipif(getattr(os, "geteuid", lambda: 1)() == 0, reason="root reads every directory")
def test_unreadable_subdirectory_fails_in_report_mode(
	harness: _Harness, path_locked_scan: Path
) -> None:
	"""A scan that could not look everywhere exits 2 instead of reporting what it did find."""
	cls_run = harness.run(path_locked_scan, dict_extra_env=harness.dict_report_env)
	assert cls_run.int_returncode == 2


def test_dead_link_fails_without_report_file(harness: _Harness) -> None:
	"""Without ``URL_REPORT_FILE`` a dead link exits 1."""
	assert harness.run(harness.path_py).int_returncode == 1


def test_report_mode_exits_zero_on_dead_link(harness: _Harness) -> None:
	"""With ``URL_REPORT_FILE`` a dead link is data, so the run exits 0."""
	cls_run = harness.run(harness.path_py, dict_extra_env=harness.dict_report_env)
	assert cls_run.int_returncode == 0


def test_report_mode_records_status_and_url(harness: _Harness) -> None:
	"""The report row carries the status and the URL."""
	cls_run = harness.run(harness.path_py, dict_extra_env=harness.dict_report_env)
	list_row = cls_run.str_report.splitlines()[0].split("\t")
	assert (list_row[0], list_row[2]) == ("404", URL)


def test_a_python_file_argument_is_probed(harness: _Harness) -> None:
	"""The fake curl is reached for a ``.py`` file, so the probe-count asserts are not vacuous."""
	assert harness.run(harness.path_py).int_probes > 0


def test_failure_is_cached_so_second_run_does_not_probe(harness: _Harness) -> None:
	"""A second run inside the failure TTL makes no further probe."""
	cls_first = harness.run(harness.path_py)
	assert harness.run(harness.path_py).int_probes == cls_first.int_probes


def test_server_error_is_not_cached(harness: _Harness) -> None:
	"""A 5xx may be transient, so the next run probes again."""
	cls_first = harness.run(harness.path_py, str_status="503")
	assert harness.run(harness.path_py, str_status="503").int_probes > cls_first.int_probes


def test_directory_argument_is_scanned(harness: _Harness) -> None:
	"""A directory argument (what the weekly workflow passes) scans its ``.py`` files."""
	cls_run = harness.run(harness.tmp_path, dict_extra_env=harness.dict_report_env)
	assert URL in cls_run.str_report


def test_missing_path_fails_in_report_mode(harness: _Harness) -> None:
	"""A path that does not exist exits 2 even in report mode, so the issue is never closed."""
	cls_run = harness.run(harness.tmp_path / "renamed_src", dict_extra_env=harness.dict_report_env)
	assert cls_run.int_returncode == 2


def test_directory_without_python_files_fails_in_report_mode(
	harness: _Harness, tmp_path: Path
) -> None:
	"""A directory holding no ``.py`` file is not a clean scan: it exits 2."""
	path_empty = tmp_path / "empty"
	path_empty.mkdir()
	cls_run = harness.run(path_empty, dict_extra_env=harness.dict_report_env)
	assert cls_run.int_returncode == 2


def test_clean_scan_of_a_directory_exits_zero(harness: _Harness) -> None:
	"""The other direction: files scanned and every link alive is a green run."""
	cls_run = harness.run(
		harness.tmp_path, dict_extra_env=harness.dict_report_env, str_status="200"
	)
	assert (cls_run.int_returncode, cls_run.str_report) == (0, "")


def test_curl_failure_is_reported_not_fatal(harness: _Harness) -> None:
	"""A curl that exits non-zero with ``000`` is a dead link in the report, not a crash."""
	cls_run = harness.run(
		harness.path_py,
		dict_extra_env=harness.dict_report_env,
		str_status="000",
		int_curl_exit=6,
	)
	assert cls_run.str_report.split("\t")[0] == "000"


def test_report_mode_does_not_hide_a_crash(harness: _Harness) -> None:
	"""An unwritable report file fails the run even in report mode."""
	path_unwritable = harness.tmp_path / "missing_dir" / "report.tsv"
	dict_env = {"URL_REPORT_FILE": str(path_unwritable)}
	assert harness.run(harness.path_py, dict_extra_env=dict_env).int_returncode != 0


def test_non_python_argument_is_not_scanned(harness: _Harness) -> None:
	"""A non-``.py`` argument is skipped, so curl is never called."""
	path_txt = harness.tmp_path / "notes.txt"
	path_txt.write_text(URL)
	assert harness.run(path_txt).int_probes == 0


@pytest.mark.parametrize("str_status", ["403", "405"])
def test_forbidden_or_method_not_allowed_is_retried_with_get(
	harness: _Harness, str_status: str
) -> None:
	"""A 403/405 on the HEAD request triggers the second (GET) request, then is reported."""
	cls_run = harness.run(
		harness.path_py, dict_extra_env=harness.dict_report_env, str_status=str_status
	)
	assert (cls_run.int_probes, cls_run.str_report.split("\t")[0]) == (2, str_status)


def test_wget_rescue_clears_a_forbidden_link(harness: _Harness) -> None:
	"""A 403 that wget can fetch counts as alive, so nothing is reported."""
	dict_env = {**harness.dict_report_env, "FAKE_WGET_EXIT": "0"}
	cls_run = harness.run(harness.path_py, dict_extra_env=dict_env, str_status="403")
	assert (cls_run.int_returncode, cls_run.str_report) == (0, "")


def test_final_line_without_newline_is_scanned(harness: _Harness) -> None:
	"""A URL on an unterminated last line is still probed."""
	harness.path_py.write_text(f'def f():\n\t"""\n\tSee {URL}')
	assert harness.run(harness.path_py).int_probes > 0


def test_connection_failure_is_not_cached(harness: _Harness) -> None:
	"""A response with no status says nothing about the link, so it is probed again."""
	cls_first = harness.run(harness.path_py, str_status="000", int_curl_exit=6)
	cls_second = harness.run(harness.path_py, str_status="000", int_curl_exit=6)
	assert cls_second.int_probes > cls_first.int_probes


def test_old_failure_is_probed_again(harness: _Harness) -> None:
	"""A cached failure expires after a day."""
	cls_first = harness.run(harness.path_py)
	harness.age_cache(2)
	assert harness.run(harness.path_py).int_probes > cls_first.int_probes


def test_old_success_is_still_cached(harness: _Harness) -> None:
	"""A cached success outlives the failure TTL (it lasts a week)."""
	cls_first = harness.run(harness.path_py, str_status="200")
	harness.age_cache(2)
	assert harness.run(harness.path_py, str_status="200").int_probes == cls_first.int_probes


def test_same_url_twice_is_probed_once(harness: _Harness) -> None:
	"""A URL repeated within a run costs one probe."""
	harness.path_py.write_text(f'def f():\n\t"""\n\tSee {URL}\n\tAgain {URL}\n\t"""\n')
	assert harness.run(harness.path_py).int_probes == 1


def test_every_location_of_a_dead_url_is_reported(harness: _Harness) -> None:
	"""A dead URL found twice yields two report rows, one per ``file:line``."""
	harness.path_py.write_text(f'def f():\n\t"""\n\tSee {URL}\n\tAgain {URL}\n\t"""\n')
	cls_run = harness.run(harness.path_py, dict_extra_env=harness.dict_report_env)
	str_first, str_second = f"{harness.path_py}:3\t", f"{harness.path_py}:4\t"
	assert str_first in cls_run.str_report and str_second in cls_run.str_report


def test_report_is_truncated_on_each_run(harness: _Harness) -> None:
	"""Two runs with the same report file leave one row, not two."""
	harness.run(harness.path_py, dict_extra_env=harness.dict_report_env)
	cls_run = harness.run(harness.path_py, dict_extra_env=harness.dict_report_env)
	assert len(cls_run.str_report.splitlines()) == 1
