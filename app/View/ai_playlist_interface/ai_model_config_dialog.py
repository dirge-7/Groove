# coding:utf-8
import os

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                             QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout,
                             QWidget)

from common.ai.llm_client import ModelError, ModelOptions
from common.config import Theme, config


def modelOptions(sessionKey):
    return ModelOptions(config.get(config.aiBaseUrl), config.get(config.aiModel),
                        int(config.get(config.aiTimeout)), config.get(config.aiJsonMode),
                        sessionKey or os.environ.get('GROOVE_LLM_API_KEY', '').strip())


class AIModelConfigDialog(QDialog):
    """ Edit persistent model settings and an optional session-only key. """

    testRequested = pyqtSignal(object)

    def __init__(self, sessionKey, parent=None):
        super().__init__(parent)
        self.setWindowTitle(self.tr("Model settings"))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setObjectName("aiModelSettings")
        self.setMinimumWidth(440)
        self.baseUrl = QLineEdit(str(config.get(config.aiBaseUrl) or ''), self)
        self.baseUrl.setPlaceholderText('https://provider.example/v1')
        self.model = QLineEdit(str(config.get(config.aiModel) or ''), self)
        self.apiKey = QLineEdit(sessionKey, self)
        self.apiKey.setEchoMode(QLineEdit.Password)
        self.apiKey.setPlaceholderText('GROOVE_LLM_API_KEY')
        self.timeout = QSpinBox(self)
        self.timeout.setRange(*config.aiTimeout.range)
        self.timeout.setValue(int(config.get(config.aiTimeout)))
        self.limit = QSpinBox(self)
        self.limit.setRange(*config.aiMaxCandidates.range)
        self.limit.setValue(int(config.get(config.aiMaxCandidates)))
        self.jsonMode = QCheckBox(self.tr("Request JSON output"), self)
        self.jsonMode.setChecked(config.get(config.aiJsonMode))

        form = QFormLayout()
        form.addRow(self.tr("API base URL"), self.baseUrl)
        form.addRow(self.tr("Model"), self.model)
        form.addRow(self.tr("API key for this session"), self.apiKey)
        self.advancedToggle = QPushButton(self.tr("Advanced settings"), self)
        self.advancedToggle.setCheckable(True)
        self.advanced = QWidget(self)
        advancedForm = QFormLayout(self.advanced)
        advancedForm.setContentsMargins(0, 0, 0, 0)
        advancedForm.addRow(self.tr("Read timeout (seconds)"), self.timeout)
        advancedForm.addRow(self._hint(self.tr("Increase this if your model often takes longer to respond.")))
        advancedForm.addRow(self.tr("Maximum candidates"), self.limit)
        advancedForm.addRow(self._hint(self.tr("Limits how many local songs the model can consider per request.")))
        advancedForm.addRow(self.jsonMode)
        self.advanced.hide()

        self.testHint = self.tr("The connection test sends a short message without songs.")
        self.status = QLabel(self, objectName="aiConnectionStatus")
        self.status.setWordWrap(True)
        self.testButton = QPushButton(self.tr("Test connection"), self)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel, self)
        self.buttons.button(QDialogButtonBox.Save).setText(self.tr("Save"))
        self.buttons.button(QDialogButtonBox.Save).setObjectName("aiSave")
        self.buttons.button(QDialogButtonBox.Cancel).setText(self.tr("Cancel"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addLayout(form)
        layout.addWidget(self.advancedToggle, 0, Qt.AlignLeft)
        layout.addWidget(self.advanced)
        layout.addWidget(self.testButton)
        layout.addWidget(self.status)
        layout.addWidget(self.buttons)
        self.advancedToggle.toggled.connect(self._toggleAdvanced)
        self.buttons.accepted.connect(self._save)
        self.buttons.rejected.connect(self.reject)
        self.testButton.clicked.connect(self._test)
        for field in (self.baseUrl, self.model, self.apiKey):
            field.textChanged.connect(self._resetStatus)
        self.timeout.valueChanged.connect(self._resetStatus)
        self.jsonMode.toggled.connect(self._resetStatus)
        self._applyStyle()
        self._resetStatus()

    def _hint(self, text):
        label = QLabel(text, self.advanced, objectName="aiSettingHint")
        label.setWordWrap(True)
        return label

    def _toggleAdvanced(self, expanded):
        self.advanced.setVisible(expanded)
        self.adjustSize()

    def _applyStyle(self):
        dark = config.theme == Theme.DARK
        background, text, muted, line = (
            ('#272e30', '#f2f5f5', '#b5c2c5', '#526268') if dark else
            ('#f7fafa', '#172d34', '#50666d', '#ccdfe1'))
        self.setStyleSheet(f"""
            QDialog#aiModelSettings {{ background: {background}; }}
            QLabel, QLineEdit, QSpinBox, QCheckBox, QPushButton {{
                font: 14px 'Microsoft YaHei UI', 'Segoe UI', sans-serif;
                color: {text};
            }}
            QLabel#aiSettingHint {{ color: {muted}; font-size: 12px; }}
            QLineEdit, QSpinBox, QPushButton {{
                background: transparent; border: 1px solid {line};
                border-radius: 9px; padding: 6px 10px;
            }}
            QLineEdit:focus, QSpinBox:focus, QPushButton:focus, QPushButton:hover {{
                border-color: #268c98;
            }}
            QPushButton#aiSave:enabled {{ background: #006878; color: white; }}
            QPushButton:disabled {{ color: {muted}; }}
        """)

    def _resetStatus(self):
        self.setConnectionStatus(self.testHint)

    def setConnectionStatus(self, message, state='idle'):
        colors = {
            'idle': ('#e9f2f3', '#35545c', '#34484c', '#e2f1f3'),
            'testing': ('#daedf8', '#164963', '#25485a', '#d8efff'),
            'success': ('#ddf4e6', '#175537', '#244b39', '#d1f5df'),
            'error': ('#fbe5e1', '#852a24', '#573634', '#ffdcd7')
        }
        lightBg, lightText, darkBg, darkText = colors[state]
        bg, text = (darkBg, darkText) if config.theme == Theme.DARK else (lightBg, lightText)
        self.status.setStyleSheet(
            f"background: {bg}; color: {text}; border-radius: 9px; padding: 9px 11px; "
            f"font-weight: {'400' if state == 'idle' else '600'};")
        self.status.setText(message)

    @property
    def sessionKey(self):
        return self.apiKey.text().strip()

    def _options(self):
        return ModelOptions(self.baseUrl.text().strip(), self.model.text().strip(),
                            self.timeout.value(), self.jsonMode.isChecked(),
                            self.sessionKey or os.environ.get('GROOVE_LLM_API_KEY', '').strip())

    def _test(self):
        self.testRequested.emit(self._options())

    def _save(self):
        options = self._options()
        if options.baseUrl or options.model:
            try:
                options.endpoint(requireKey=False)
            except ModelError:
                self.setConnectionStatus(
                    self.tr("Enter a valid API base URL and model. Remote URLs must use HTTPS."), 'error')
                return
        for item, value in (
                (config.aiBaseUrl, options.baseUrl), (config.aiModel, options.model),
                (config.aiTimeout, options.timeout), (config.aiMaxCandidates, self.limit.value()),
                (config.aiJsonMode, options.jsonMode)):
            config.set(item, value)
        self.accept()

    def setBusy(self, busy):
        for field in (self.baseUrl, self.model, self.apiKey, self.timeout, self.jsonMode):
            field.setDisabled(busy)
        self.testButton.setDisabled(busy)
        self.buttons.button(QDialogButtonBox.Save).setDisabled(busy)
