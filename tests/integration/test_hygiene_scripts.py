"""Integration tests for the hygiene shell guards imported from BlueprintX (#295).

``bin/check_clean_index.sh`` and ``bin/check_secrets.sh`` are driven through ``subprocess`` and
asserted on observable behaviour (exit code), with a negative control for each. POSIX only: the
guards run on a developer box and the Linux CI job.
"""

import os
from pathlib import Path
import shutil
import subprocess

import pytest


pytestmark = pytest.mark.skipif(os.name != "posix", reason="bash guards run on POSIX hosts")

_BIN = Path(__file__).resolve().parents[2] / "bin"
_BASH = shutil.which("bash") or "bash"
_GIT = shutil.which("git") or "git"
_SYSTEM_PATH = "/usr/bin:/bin"


def _git_env() -> dict[str, str]:
	"""Return an environment with no inherited ``GIT_*`` variables."""
	return {
		str_key: str_value
		for str_key, str_value in os.environ.items()
		if not str_key.startswith("GIT_")
	}


def _run_in(path_cwd: Path, str_script: str, *list_args: str, dict_env: dict[str, str]) -> int:
	"""Run a ``bin/`` script from ``path_cwd`` and return its exit code."""
	list_cmd = [_BASH, str(_BIN / str_script), *list_args]
	return subprocess.run(  # noqa: S603 - constant, trusted argv
		list_cmd, cwd=path_cwd, env=dict_env, capture_output=True, text=True, check=False
	).returncode


def _output_in(path_cwd: Path, str_script: str, *list_args: str) -> tuple[int, str]:
	"""Run a ``bin/`` script with no inherited ``GIT_*``; return its exit code and its output."""
	list_cmd = [_BASH, str(_BIN / str_script), *list_args]
	cls_done = subprocess.run(  # noqa: S603 - constant, trusted argv
		list_cmd, cwd=path_cwd, env=_git_env(), capture_output=True, text=True, check=False
	)
	return cls_done.returncode, cls_done.stdout + cls_done.stderr


def _repo(path_dir: Path) -> Path:
	"""Create an empty git repository and return its path."""
	subprocess.run([_GIT, "init", "-q"], cwd=path_dir, env=_git_env(), check=True)  # noqa: S603
	return path_dir


def test_clean_index_passes_when_nothing_is_staged(tmp_path: Path) -> None:
	"""An empty index lets the push through."""
	assert _run_in(_repo(tmp_path), "check_clean_index.sh", dict_env=_git_env()) == 0


def test_clean_index_blocks_a_staged_but_uncommitted_file(tmp_path: Path) -> None:
	"""A populated index means a commit was rejected, so the push is blocked."""
	path_repo = _repo(tmp_path)
	(path_repo / "a.txt").write_text("x\n", encoding="utf-8")
	subprocess.run([_GIT, "add", "a.txt"], cwd=path_repo, env=_git_env(), check=True)  # noqa: S603
	assert _run_in(path_repo, "check_clean_index.sh", dict_env=_git_env()) == 1


def test_clean_index_is_a_no_op_outside_a_work_tree(tmp_path: Path) -> None:
	"""Outside a repository there is no index to inspect."""
	dict_env = {**_git_env(), "GIT_CEILING_DIRECTORIES": str(tmp_path.parent)}
	assert _run_in(tmp_path, "check_clean_index.sh", dict_env=dict_env) == 0


def test_clean_index_reads_the_not_a_repository_message_in_the_c_locale(tmp_path: Path) -> None:
	"""A git that translates its errors must not turn 'not a repository' into a block."""
	path_stub = tmp_path / "stub"
	path_stub.mkdir()
	path_git = path_stub / "git"
	path_git.write_text(
		"#!/bin/sh\n"
		'if [ "$LC_ALL" = C ]; then echo "fatal: not a git repository" >&2\n'
		'else echo "fatal: nao e um repositorio git" >&2; fi\n'
		"exit 128\n"
	)
	path_git.chmod(0o755)
	dict_env = {**_git_env(), "PATH": f"{path_stub}:{os.environ['PATH']}", "LANG": "pt_BR.UTF-8"}
	assert _run_in(tmp_path, "check_clean_index.sh", dict_env=dict_env) == 0


def test_clean_index_fails_closed_when_git_itself_errors(tmp_path: Path) -> None:
	"""A git failure that is not 'not a repository' must block, not read as an empty index."""
	path_stub = tmp_path / "stub"
	path_stub.mkdir()
	path_git = path_stub / "git"
	path_git.write_text('#!/bin/sh\necho "fatal: detected dubious ownership" >&2\nexit 128\n')
	path_git.chmod(0o755)
	dict_env = {**_git_env(), "PATH": f"{path_stub}:{os.environ['PATH']}"}
	assert _run_in(tmp_path, "check_clean_index.sh", dict_env=dict_env) == 1


_GITLEAKS_IN_SYSTEM_DIR = shutil.which("gitleaks", path=_SYSTEM_PATH) is not None
_ENV_WITHOUT_GITLEAKS = {
	**{
		str_key: str_value
		for str_key, str_value in os.environ.items()
		if str_key != "GITLEAKS_REQUIRED"
	},
	"PATH": _SYSTEM_PATH,
}
_needs_no_system_gitleaks = pytest.mark.skipif(
	_GITLEAKS_IN_SYSTEM_DIR, reason="gitleaks lives in a system directory here"
)


@_needs_no_system_gitleaks
def test_secrets_skips_when_gitleaks_is_absent(tmp_path: Path) -> None:
	"""Locally, a missing scanner is a warning and exit 0."""
	assert _run_in(tmp_path, "check_secrets.sh", dict_env=_ENV_WITHOUT_GITLEAKS) == 0


@_needs_no_system_gitleaks
def test_secrets_fails_when_gitleaks_is_required_but_absent(tmp_path: Path) -> None:
	"""In CI a skipped scanner reads as clean, so GITLEAKS_REQUIRED makes it a failure."""
	dict_env = {**_ENV_WITHOUT_GITLEAKS, "GITLEAKS_REQUIRED": "1"}
	assert _run_in(tmp_path, "check_secrets.sh", dict_env=dict_env) == 1


def test_secrets_rejects_an_unknown_argument(tmp_path: Path) -> None:
	"""A typo in a flag must not silently scan nothing."""
	assert _run_in(tmp_path, "check_secrets.sh", "--bogus", dict_env=dict(os.environ)) == 2


_needs_gitleaks = pytest.mark.skipif(
	shutil.which("gitleaks") is None, reason="gitleaks not installed"
)


def _commit_a_secret(path_repo: Path) -> None:
	"""Commit a file holding a well-formed AWS access key id, which gitleaks must catch."""
	str_key = "AKIA" + "IOSFODNN7ABCDEFG"
	(path_repo / "leak.txt").write_text(f'aws_access_key_id = "{str_key}"\n', "utf-8")
	list_git = [_GIT, "-c", "user.name=t", "-c", "user.email=t@example.com"]
	subprocess.run([*list_git, "add", "leak.txt"], cwd=path_repo, env=_git_env(), check=True)  # noqa: S603
	subprocess.run(  # noqa: S603
		[*list_git, "commit", "-q", "-m", "x", "--no-verify"],
		cwd=path_repo,
		env=_git_env(),
		check=True,
	)


@_needs_gitleaks
def test_secrets_reports_a_committed_secret_as_a_leak(tmp_path: Path) -> None:
	"""Positive control: a planted key must fail the scan and be named a leak."""
	path_repo = _repo(tmp_path)
	_commit_a_secret(path_repo)
	int_rc, str_out = _output_in(path_repo, "check_secrets.sh", "--root", str(path_repo))
	assert (int_rc, "potential secret" in str_out) == (1, True)


@_needs_gitleaks
def test_secrets_loads_the_repo_config_and_still_reports_a_leak(tmp_path: Path) -> None:
	"""The committed ``.gitleaks.toml`` must parse (a bad one is a tool error) and keep rules."""
	path_repo = _repo(tmp_path)
	shutil.copy(_BIN.parent / ".gitleaks.toml", path_repo / ".gitleaks.toml")
	_commit_a_secret(path_repo)
	int_rc, str_out = _output_in(path_repo, "check_secrets.sh", "--root", str(path_repo))
	assert (int_rc, "potential secret" in str_out) == (1, True)


@_needs_gitleaks
def test_secrets_reports_a_tool_error_as_a_failure_not_a_leak(tmp_path: Path) -> None:
	"""A scan that cannot run must not claim it found a secret."""
	int_rc, str_out = _output_in(tmp_path, "check_secrets.sh", "--root", str(tmp_path / "missing"))
	assert (int_rc, "failed to scan" in str_out) == (1, True)
