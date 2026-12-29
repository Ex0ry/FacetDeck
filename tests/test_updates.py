"""Exercise the update UI offline with temporary settings and synthetic replies."""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QApplication, QMenu, QVBoxLayout, QWidget

from facetdeck import updates


def release(tag, **fields):
    data = {
        "tag_name": tag,
        "prerelease": False,
        "draft": False,
        "html_url": "https://invalid.example/",
    }
    data.update(fields)
    return json.dumps(data).encode()


class Reply(QObject):
    finished = Signal()
    readyRead = Signal()

    def __init__(self):
        super().__init__()
        self.data = b""
        self.failed = False

    def abort(self):
        self.failed = True
        self.finished.emit()

    def error(self):
        return QNetworkReply.OperationCanceledError if self.failed else QNetworkReply.NoError

    def attribute(self, key):
        assert key == QNetworkRequest.HttpStatusCodeAttribute
        return 200

    def setReadBufferSize(self, size):
        self.limit = size

    def bytesAvailable(self):
        return len(self.data)

    def read(self, size):
        return self.data[:size]


def main():
    app = QApplication.instance() or QApplication([])
    with tempfile.TemporaryDirectory() as folder, patch.object(updates, "__version__", "1.9.9"):
        assert updates.newer_release(release("v1.10.0")) == "v1.10.0"
        assert updates.newer_release(release("v1.9.9")) is None
        assert updates.newer_release(release("v1.9.8")) is None
        for data in [
            b"invalid",
            b"[]",
            b"{}",
            release("v2.0.0", draft=True),
            release("v2.0.0", prerelease=True),
            release("v2.0.0-beta"),
            release("v2.0.0/../evil"),
            release("v02.0.0"),
            release(None),
        ]:
            try:
                updates.newer_release(data)
            except ValueError:
                continue
            raise AssertionError(data)

        path = str(Path(folder) / "settings.ini")
        window = QWidget()
        QVBoxLayout(window)
        window.resize(850, 500)
        window.show()
        checker = updates.Updates(window, QSettings(path, QSettings.IniFormat))
        menu = QMenu(window)
        checker.add_menu(menu)
        manual, automatic = menu.actions()
        with patch("PySide6.QtNetwork.QNetworkAccessManager") as manager:
            get = manager.return_value.get
            get.side_effect = lambda request: Reply()
            checker.start()
            request = get.call_args.args[0]
            assert request.url().toString() == updates.LATEST
            assert (
                request.attribute(QNetworkRequest.RedirectPolicyAttribute)
                == QNetworkRequest.ManualRedirectPolicy
            )
            assert checker.periodic.isActive() and checker.deadline.isActive()
            checker.deadline.timeout.emit()
            assert checker.banner is None and checker.reply is None
            checker.periodic.timeout.emit()
            reply = checker.reply
            manual.trigger()
            assert get.call_count == 2
            reply.data = b"x" * reply.limit
            reply.readyRead.emit()
            assert reply.failed and checker.banner.isVisible() and checker.download.isHidden()
            automatic.trigger()
            assert not checker.periodic.isActive()
            assert not QSettings(path, QSettings.IniFormat).value(
                "updates/automatic", type=bool
            )
            checker.start()
            assert checker.reply is None
            manual.trigger()
            checker.reply.data = release("v1.9.9")
            checker.reply.finished.emit()
            assert checker.label.text() == updates.tr("FacetDeck ist auf dem neuesten Stand.")
            automatic.trigger()
            checker.reply.data = release("v2.0.0")
            checker.reply.finished.emit()
            app.processEvents()
            assert checker.download.isVisible() and "2.0.0" in checker.label.text()
            with patch.object(updates.QDesktopServices, "openUrl") as open_url:
                checker.download.click()
                assert (
                    open_url.call_args.args[0].toString()
                    == "https://github.com/Ex0ry/FacetDeck/releases/tag/v2.0.0"
                )
            checker.close.click()
            assert checker.banner.isHidden()
            checker.periodic.timeout.emit()
            checker.reply.data = release("v2.0.0")
            checker.reply.finished.emit()
            assert checker.banner.isHidden()
            manual.trigger()
            checker.reply.data = release("v2.0.0")
            checker.reply.finished.emit()
            assert checker.download.isVisible()
            checker.close.click()
            checker.periodic.timeout.emit()
            automatic.trigger()
            assert checker.reply is None and checker.banner.isHidden()
            window.close()
    print("Update checks passed")


if __name__ == "__main__":
    main()
