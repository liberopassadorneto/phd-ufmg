import pytest

from export_fixtures import write_collection


@pytest.fixture
def collection(tmp_path):
    return write_collection(tmp_path)
