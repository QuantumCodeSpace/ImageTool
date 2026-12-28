from PySide6.QtCore import QThread, Signal


class Job(QThread):
    result = Signal(object)
    failed = Signal(str)
    progress = Signal(int, str)

    def __init__(self, function, parent):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.result.emit(self.function(self))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc) or type(exc).__name__)
        finally:
            self.function = None
