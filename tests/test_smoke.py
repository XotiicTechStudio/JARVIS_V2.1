"""M1 smoke tests: the window builds and the chart library works with PySide6."""

from jarvis import __version__
from jarvis.ui.main_window import WINDOW_TITLE, MainWindow


def test_version() -> None:
    assert __version__ == "0.3.17"


def test_main_window_shows(qtbot) -> None:
    window = MainWindow()
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    assert window.windowTitle() == WINDOW_TITLE
    assert window.isVisible()


def test_pyqtgraph_uses_pyside6(qtbot) -> None:
    import pyqtgraph as pg
    from pyqtgraph.Qt import QT_LIB

    assert QT_LIB == "PySide6"
    plot = pg.PlotWidget()
    qtbot.addWidget(plot)
    curve = plot.plot([0, 1, 2], [3, 1, 2])
    _x, y = curve.getData()
    assert list(y) == [3, 1, 2]


def test_qasync_loop_runs(qtbot) -> None:
    import asyncio

    import qasync
    from PySide6.QtWidgets import QApplication

    loop = qasync.QEventLoop(QApplication.instance())

    async def answer() -> int:
        await asyncio.sleep(0.01)
        return 42

    with loop:
        assert loop.run_until_complete(answer()) == 42
