import pytest
from pytest_indigo import IndigoMock

from plugin import Plugin


@pytest.fixture()
def plugin(plugin) -> Plugin:
    return plugin


@pytest.fixture()
def indigo(indigo) -> IndigoMock[Plugin]:
    return indigo
