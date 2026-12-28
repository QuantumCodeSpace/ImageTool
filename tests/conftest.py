import time

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from imagetool.style import theme
from imagetool.window import Window


@pytest.fixture(scope="session", autouse=True)
def app():
    a = QApplication.instance() or QApplication([])
    a.setQuitOnLastWindowClosed(False)
    theme(a)
    return a


def wait_for(predicate, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        QApplication.processEvents()
        if predicate():
            return
        QTest.qWait(10)
    raise AssertionError("Timed out")


@pytest.fixture
def win(app, tmp_path):
    w = Window(tmp_path, False)
    w.show()
    app.processEvents()
    yield w
    wait_for(lambda: not w.job)
    w.dirty = False
    w.closing = True
    w.close()
    app.processEvents()
