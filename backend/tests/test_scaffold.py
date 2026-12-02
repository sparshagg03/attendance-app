"""Smoke test: every Lambda function folder has a handler module and a requirements file."""

import pytest
from conftest import BACKEND_DIR

FUNCTIONS = [
    "authorizer",
    "mark_attendance",
    "my_attendance",
    "admin_report",
    "cors_preflight",
]


@pytest.mark.parametrize("name", FUNCTIONS)
def test_function_folder_is_scaffolded(name):
    folder = BACKEND_DIR / name
    assert (folder / "app.py").is_file()
    assert (folder / "requirements.txt").is_file()
