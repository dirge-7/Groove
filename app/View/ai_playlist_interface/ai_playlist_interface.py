# coding:utf-8
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QAbstractItemView, QFrame, QHeaderView, QHBoxLayout,
                             QLabel, QPlainTextEdit, QPushButton, QSizePolicy,
                             QStackedWidget, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from common.ai.llm_client import ModelError
from common.ai.playlist_controller import AIPlaylistController
from common.ai.playlist_service import isLocalSong, songDuration
from common.config import Theme, config
from common.signal_bus import signalBus
from .ai_model_config_dialog import AIModelConfigDialog, modelOptions


class AIPlaylistInterface(QWidget):
    """ Generate, review, and use a playlist from the local library. """

    def __init__(self, library, parent=None):
        super().__init__(parent)
        self.library = library
        self.controller = AIPlaylistController(self)
        self.preview = None
        self.sessionKey = ''
        self.modelDialog = None

        self._createWidgets()
        self._connectSignals()
        self._updateDestination()
        self._renderPreview()

    def _createWidgets(self):
        self.setObjectName("aiPlaylistInterface")
        self.setAttribute(Qt.WA_StyledBackground)
        heading = QLabel(self.tr("AI Playlist Assistant"), self)
        heading.setObjectName("aiHeading")
        self.settingsButton = QPushButton(self.tr("Model settings"), self)
        self.settingsButton.setObjectName("aiSettings")
        header = QHBoxLayout()
        header.addWidget(heading, 1)
        header.addWidget(self.settingsButton)

        composer = QFrame(self)
        composer.setObjectName("aiComposer")
        self.destination = self._label()
        self.destination.setObjectName("aiDestination")
        self.input = QPlainTextEdit(self)
        self.input.setPlaceholderText(self.tr("For example, 8 songs for my commute, under 40 minutes"))
        self.input.setAccessibleName(self.tr("Describe your playlist"))
        self.input.setFixedHeight(78)
        self.generateButton = QPushButton(self.tr("Generate"), self)
        self.generateButton.setObjectName("aiGenerate")
        self.status = self._label()
        generation = QHBoxLayout()
        generation.addWidget(self.status, 1)
        generation.addWidget(self.generateButton)
        composeLayout = QVBoxLayout(composer)
        composeLayout.setContentsMargins(16, 12, 16, 12)
        composeLayout.setSpacing(8)
        composeLayout.addWidget(self.destination)
        composeLayout.addWidget(self.input)
        composeLayout.addLayout(generation)

        self.previewName = self._label()
        self.previewName.setObjectName("aiPreviewName")
        self.summary = self._label()
        self.summary.setObjectName("aiSummary")
        preview = QFrame(self)
        preview.setObjectName("aiPreview")
        previewLayout = QVBoxLayout(preview)
        previewLayout.setContentsMargins(16, 12, 16, 12)
        previewLayout.setSpacing(6)
        previewHeader = QHBoxLayout()
        previewHeader.addWidget(self.previewName, 1)
        previewHeader.addWidget(self.summary)

        self.resultStack = QStackedWidget(preview)
        empty = QWidget(self.resultStack)
        emptyLayout = QVBoxLayout(empty)
        emptyLayout.setContentsMargins(0, 0, 0, 0)
        note = QLabel("♫", empty)
        note.setObjectName("aiEmptyNote")
        note.setAlignment(Qt.AlignCenter)
        note.setFixedSize(58, 58)
        emptyLayout.addStretch()
        emptyLayout.addWidget(note, 0, Qt.AlignHCenter)
        emptyLayout.addStretch()
        self.resultStack.addWidget(empty)

        self.table = QTableWidget(0, 6, self)
        self.table.setHorizontalHeaderLabels([self.tr("No."), self.tr("Song"), self.tr("Artist"),
                                              self.tr("Duration"), self.tr("Reason"), ''])
        self.table.verticalHeader().hide()
        self.table.setFrameShape(QFrame.NoFrame)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.table.horizontalHeader().setMinimumSectionSize(28)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        for column in (0, 3):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeToContents)
        for column in (1, 2, 4):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.verticalHeader().setMinimumSectionSize(44)
        self.resultStack.addWidget(self.table)

        self.playButton = QPushButton(self.tr("Play now"), self)
        self.playButton.setObjectName("aiPlay")
        self.saveButton = QPushButton(self.tr("Save as playlist"), self)
        self.clearButton = QPushButton(self.tr("Clear preview"), self)
        self.clearButton.setObjectName("aiQuietButton")
        actions = QHBoxLayout()
        actions.addWidget(self.clearButton)
        actions.addStretch(1)
        actions.addWidget(self.playButton)
        actions.addWidget(self.saveButton)
        previewLayout.addLayout(previewHeader)
        previewLayout.addWidget(self.resultStack, 1)
        previewLayout.addLayout(actions)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 54, 30, 125)
        layout.setSpacing(14)
        layout.addLayout(header)
        layout.addWidget(composer)
        layout.addWidget(preview, 1)
        self._applyStyle()

    def _label(self):
        label = QLabel(self)
        label.setTextFormat(Qt.PlainText)
        label.setWordWrap(True)
        return label

    def _applyStyle(self):
        dark = config.theme == Theme.DARK
        if dark:
            text, muted, disabled = '#f2f5f5', '#b5c2c5', '#8a9699'
            panel, tint, surface, line = '#2a2e30', '#263b40', '#202527', '#414d51'
            hover, accent, selection = '#34494f', '#8ae0e5', '#28535a'
        else:
            text, muted, disabled = '#172d34', '#50666d', '#68777b'
            panel, tint, surface, line = '#ffffff', '#e9f6f6', '#f7fafa', '#dbe8e9'
            hover, accent, selection = '#e3f4f4', '#006878', '#d2edef'
        self.setStyleSheet(f"""
            QWidget#aiPlaylistInterface {{ background: {surface}; }}
            QLabel, QPlainTextEdit, QPushButton, QTableWidget, QHeaderView {{
                font: 14px 'Microsoft YaHei UI', 'Segoe UI', sans-serif;
                color: {text};
            }}
            QLabel#aiHeading {{ font-size: 31px; font-weight: 600; }}
            QLabel#aiPreviewName {{ font-size: 18px; font-weight: 600; }}
            QLabel#aiDestination, QLabel#aiSummary {{ color: {muted}; font-size: 12px; }}
            QFrame#aiComposer, QFrame#aiPreview {{
                border: 1px solid {line}; border-radius: 18px;
            }}
            QFrame#aiComposer {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {tint}, stop:1 {panel});
            }}
            QFrame#aiPreview {{ background: {panel}; }}
            QLabel#aiEmptyNote {{
                background: {tint}; border-radius: 29px;
                color: {accent}; font: 29px 'Segoe UI Symbol';
            }}
            QPlainTextEdit {{
                background: {panel}; border: 1px solid {line}; border-radius: 12px;
                padding: 8px 10px; selection-background-color: {selection};
                selection-color: {text};
            }}
            QPlainTextEdit:focus {{ border-color: {accent}; }}
            QTableWidget {{
                border: none; background: {panel}; alternate-background-color: {surface};
                selection-background-color: {selection}; selection-color: {text};
            }}
            QTableWidget::item {{ padding: 5px 7px; }}
            QHeaderView::section {{
                color: {muted}; background: {panel}; border: none;
                border-bottom: 1px solid {line}; padding: 6px 7px;
            }}
            QPushButton {{
                padding: 6px 12px; border: 1px solid {line}; border-radius: 12px;
                background: {panel};
            }}
            QPushButton:hover {{ background: {hover}; }}
            QPushButton:focus {{ border-color: {accent}; }}
            QPushButton:disabled {{ color: {disabled}; background: transparent; }}
            QPushButton#aiSettings, QPushButton#aiQuietButton {{
                border-color: transparent; background: transparent;
            }}
            QPushButton#aiSettings:hover, QPushButton#aiQuietButton:hover {{ background: {hover}; }}
            QPushButton#aiSettings:focus, QPushButton#aiQuietButton:focus {{ border-color: {accent}; }}
            QPushButton#aiGenerate:enabled, QPushButton#aiPlay:enabled {{
                background: #006878; color: white; border-color: #006878; font-weight: 600;
            }}
            QPushButton#aiGenerate:hover, QPushButton#aiPlay:hover {{ background: #005662; }}
            QPushButton#aiGenerate:focus, QPushButton#aiPlay:focus {{ border-color: #80d9de; }}
            QPushButton#aiRemove {{
                background: transparent; border-color: transparent; padding: 3px 6px;
                color: {muted}; font-size: 12px;
            }}
            QPushButton#aiRemove:hover {{ background: {hover}; color: {text}; }}
            QPushButton#aiRemove:focus {{ border-color: {accent}; }}
        """)

    def _connectSignals(self):
        self.settingsButton.clicked.connect(self._showSettings)
        self.generateButton.clicked.connect(self._generate)
        self.playButton.clicked.connect(self._play)
        self.saveButton.clicked.connect(self._save)
        self.clearButton.clicked.connect(self._clear)
        self.controller.busyChanged.connect(self._updateControls)
        self.controller.previewReady.connect(self._showPreview)
        self.controller.connectionReady.connect(self._connectionReady)
        self.controller.failed.connect(self._onFailure)

    def _updateDestination(self):
        try:
            endpoint, local = modelOptions(self.sessionKey).endpoint()
        except ModelError:
            self.destination.setText(self.tr("Configure a model before generating a playlist."))
            return

        if local:
            self.destination.setText(self.tr("Generation sends your request and song metadata to the local model."))
        else:
            self.destination.setText(self.tr("Generation sends your request and song metadata to {0}.").format(
                urlsplit(endpoint).hostname))

    def _showSettings(self):
        dialog = AIModelConfigDialog(self.sessionKey, self.window())
        dialog.testRequested.connect(self._testConnection)
        self.modelDialog = dialog
        if dialog.exec_():
            self.sessionKey = dialog.sessionKey
        self.modelDialog = None
        dialog.deleteLater()
        self._updateDestination()

    def _testConnection(self, options):
        try:
            options.endpoint()
        except ModelError:
            self._onFailure(True, 'configuration')
            return
        self.modelDialog.setConnectionStatus(self.tr("Testing the model connection…"), 'testing')
        self.controller.testConnection(options)

    def _generate(self):
        if self.controller.busy:
            return
        text = self.input.toPlainText().strip()
        if not text:
            self.status.setText(self.tr("Describe the playlist you want to make."))
            self.input.setFocus()
            return
        if len(text) > 2000:
            self.status.setText(self.tr("Keep your request within 2,000 characters."))
            return
        options = modelOptions(self.sessionKey)
        try:
            options.endpoint()
        except ModelError:
            self._onFailure(False, 'configuration')
            return

        self.status.setText(self.tr("Generating playlist…"))
        self.controller.generate(text, list(self.library.songInfos),
                                 int(config.get(config.aiMaxCandidates)), options)

    def _connectionReady(self):
        message = self.tr("Model connection succeeded.")
        if self.modelDialog is not None:
            self.modelDialog.setConnectionStatus(message, 'success')
        else:
            self.status.setText(message)

    def _onFailure(self, testing, code):
        messages = {
            'configuration': self.tr("Check the API base URL, model and API key in Model settings."),
            'network': self.tr("Could not connect to the model service."),
            'timeout': self.tr("The model request timed out. Try again."),
            'auth': self.tr("The model service rejected the API key or permissions."),
            'rate': self.tr("The model service rate limit was reached. Try again later."),
            'server': self.tr("The model service is unavailable. Try again later."),
            'http': self.tr("The model service rejected the request. Check the model settings."),
            'response': self.tr("The model returned an invalid response. Try generating again."),
            'no_candidates': self.tr("No usable local songs meet the requirements. Check your library and duration limit."),
            'empty': self.tr("The model did not return any usable songs. Try changing your request.")
        }
        message = messages.get(code, messages['response'])
        if testing and self.modelDialog is not None:
            self.modelDialog.setConnectionStatus(message, 'error')
        else:
            self.status.setText(message)

    def _showPreview(self, preview):
        self.preview = preview
        self.status.clear()
        self._renderPreview()

    def _clear(self):
        self.preview = None
        self.status.clear()
        self._renderPreview()

    def _remove(self, item):
        if self.controller.busy:
            return
        self.preview.songs.remove(item)
        self._renderPreview()

    def _renderPreview(self):
        songs = self.preview.songs if self.preview else []
        self.previewName.setText(self.preview.name if self.preview else self.tr("Playlist preview"))
        self.table.setRowCount(0)
        self.table.setRowCount(len(songs))
        for row, item in enumerate(songs):
            song = item.song
            seconds = songDuration(song)
            columns = (str(row + 1), song.title or Path(song.file).stem, song.singer or '',
                       self._formatDuration(seconds) if seconds else self.tr("Unknown"), item.reason)
            for column, text in enumerate(columns):
                cell = QTableWidgetItem(text)
                cell.setToolTip(f'<qt>{escape(text)}</qt>')
                self.table.setItem(row, column, cell)
            remove = QPushButton(self.tr("Remove"), self.table)
            remove.setObjectName("aiRemove")
            remove.clicked.connect(lambda checked, item=item: self._remove(item))
            self.table.setCellWidget(row, 5, remove)
            self.table.setColumnWidth(5, remove.sizeHint().width() + 10)

        self.resultStack.setCurrentIndex(1 if songs else 0)
        self.summary.setText(self._summary(songs) if self.preview else '')
        self.summary.setVisible(self.preview is not None)
        self._updateControls(self.controller.busy)

    def _summary(self, songs):
        durations = [songDuration(item.song) for item in songs]
        total = sum(seconds for seconds in durations if seconds is not None)
        stats = self.tr("{0} songs · {1}").format(len(songs), self._formatDuration(total))
        if None in durations:
            stats += ' · ' + self.tr("Some durations are unknown")
        if len(songs) < self.preview.desiredCount:
            stats += ' · ' + self.tr("Requested {0} songs").format(self.preview.desiredCount)
        target = self.preview.targetSeconds
        if target and None not in durations and abs(total - target) > target * 0.1:
            stats += ' · ' + self.tr("Differs from the requested duration")
        return stats

    @staticmethod
    def _formatDuration(seconds):
        minutes, seconds = divmod(int(seconds), 60)
        hours, minutes = divmod(minutes, 60)
        return f'{hours}:{minutes:02}:{seconds:02}' if hours else f'{minutes}:{seconds:02}'

    def _updateControls(self, busy):
        hasSongs = self.preview is not None and bool(self.preview.songs)
        self.settingsButton.setDisabled(busy)
        self.generateButton.setDisabled(busy)
        self.generateButton.setText(self.tr("Regenerate") if self.preview else self.tr("Generate"))
        self.input.setReadOnly(busy)
        self.table.setDisabled(busy)
        self.playButton.setEnabled(hasSongs and not busy)
        self.saveButton.setEnabled(hasSongs and not busy)
        self.clearButton.setEnabled(self.preview is not None and not busy)
        if self.modelDialog is not None:
            self.modelDialog.setBusy(busy)

    def _songsForAction(self):
        if self.controller.busy or self.preview is None:
            return []
        songs = [item for item in self.preview.songs if isLocalSong(item.song)]
        if len(songs) != len(self.preview.songs):
            self.preview.songs = songs
            self._renderPreview()
            self.status.setText(self.tr("Songs whose files are no longer available were removed."))
        return [item.song for item in songs]

    def _play(self):
        songs = self._songsForAction()
        if songs:
            signalBus.playPlaylistSig.emit(songs, 0)

    def _save(self):
        songs = self._songsForAction()
        if songs:
            signalBus.addSongsToNewCustomPlaylistSig.emit(songs)

    def shutdown(self):
        self.controller.shutdown()
        self.sessionKey = ''
