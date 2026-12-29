"""Check public GitHub release metadata without downloading installers."""

import json
import re

from PySide6.QtCore import QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from . import __version__
from .i18n import tr

LATEST = "https://api.github.com/repos/Ex0ry/FacetDeck/releases/latest"
RELEASE = "https://github.com/Ex0ry/FacetDeck/releases/tag/"
LIMIT = 256 * 1024
INTERVAL = 60 * 60 * 1000


def _version(number):
    return tuple(map(int, number.split(".")))


def newer_release(data):
    release = json.loads(data.decode("utf-8"))
    if (
        not isinstance(release, dict)
        or release.get("draft") is not False
        or release.get("prerelease") is not False
    ):
        raise ValueError("Expected a published stable release")
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not re.fullmatch(
        r"v(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", tag
    ):
        raise ValueError("Invalid version tag")
    if _version(tag[1:]) > _version(__version__):
        return tag
    return None


class Updates(QObject):
    def __init__(self, window, settings):
        super().__init__(window)
        self.settings = settings
        self.periodic = QTimer(self)
        self.periodic.setInterval(INTERVAL)
        self.periodic.timeout.connect(self.start)
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self._abort)
        self.manager = self.reply = self.banner = None
        self.tag = self.message = None
        self.manual = False

    def add_menu(self, menu):
        menu.addAction(tr("Nach Updates suchen"), self._manual)
        automatic = menu.addAction(tr("Automatisch nach Updates suchen"))
        automatic.setCheckable(True)
        automatic.setChecked(self.settings.value("updates/automatic", True, type=bool))
        automatic.toggled.connect(self._toggle)

    def _toggle(self, enabled):
        self.settings.setValue("updates/automatic", enabled)
        if enabled:
            self.start()
        else:
            self.periodic.stop()
            if not self.manual:
                self._abort()

    def start(self):
        if self.settings.value("updates/automatic", True, type=bool):
            self.periodic.start()
            self._check()

    def _manual(self):
        self.manual = True
        self._show("Suche nach Updates …")
        self._check()

    def _check(self):
        if self.reply is not None:
            return
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

        if self.manager is None:
            self.manager = QNetworkAccessManager(self)
        request = QNetworkRequest(QUrl(LATEST))
        request.setAttribute(
            QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy
        )
        request.setRawHeader(b"User-Agent", b"FacetDeck")
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        self.reply = self.manager.get(request)
        self.reply.setReadBufferSize(LIMIT + 1)
        self.reply.readyRead.connect(self._limit)
        self.reply.finished.connect(self._finished)
        self.deadline.start(8000)

    def _limit(self):
        if self.reply.bytesAvailable() > LIMIT:
            self._abort()

    def _abort(self):
        if self.reply is not None:
            self.reply.abort()

    def _finished(self):
        from PySide6.QtNetwork import QNetworkReply, QNetworkRequest

        self.deadline.stop()
        reply, self.reply = self.reply, None
        manual, self.manual = self.manual, False
        reply.deleteLater()
        try:
            if (
                reply.error() != QNetworkReply.NoError
                or reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) != 200
                or reply.bytesAvailable() > LIMIT
            ):
                raise ValueError("Release unavailable")
            tag = newer_release(bytes(reply.read(LIMIT)))
        except (ValueError, RecursionError):
            if manual:
                self._show("Update-Prüfung fehlgeschlagen. Bitte versuche es später erneut.")
            return
        if tag and (manual or self.settings.value("updates/dismissed") != tag):
            self._show("FacetDeck {version} ist verfügbar.", tag)
        elif manual:
            self._show("FacetDeck ist auf dem neuesten Stand.")

    def _show(self, message, tag=None):
        if self.banner is None:
            self.banner = QWidget(self.parent())
            self.banner.setObjectName("releaseNotice")
            self.banner.setAttribute(Qt.WA_StyledBackground)
            row = QHBoxLayout(self.banner)
            row.setContentsMargins(20, 6, 20, 6)
            self.label = QLabel()
            self.label.setWordWrap(True)
            row.addWidget(self.label, 1)
            self.download = QPushButton()
            self.download.setObjectName("open")
            self.download.clicked.connect(self._open)
            row.addWidget(self.download)
            self.close = QPushButton()
            self.close.clicked.connect(self._dismiss)
            row.addWidget(self.close)
            self.parent().layout().insertWidget(1, self.banner)
        self.message, self.tag = message, tag
        self.retranslate()
        self.banner.show()

    def _dismiss(self):
        if self.tag:
            self.settings.setValue("updates/dismissed", self.tag)
        self.banner.hide()

    def _open(self):
        if self.tag and not QDesktopServices.openUrl(QUrl(RELEASE + self.tag)):
            self.label.setText(RELEASE + self.tag)

    def retranslate(self):
        if self.banner is not None:
            self.label.setText(tr(self.message).format(version=self.tag))
            self.download.setText(tr("Download auf GitHub"))
            self.download.setVisible(bool(self.tag))
            self.close.setText(tr("Schließen"))
