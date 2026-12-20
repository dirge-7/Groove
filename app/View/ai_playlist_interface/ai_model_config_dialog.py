# coding:utf-8
import os

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                             QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout,
                             QWidget)

from common.ai import credentials as vault
from common.ai.llm_client import ModelError, ModelOptions
from common.config import Theme, config


def resolveKey(url, sessionKey):
    if sessionKey:
        return sessionKey
    try:
        saved = vault.read_key(url)
    except vault.VaultError:
        return ''
    return saved or os.environ.get('GROOVE_LLM_API_KEY', '').strip()


def modelOptions(sessionKey):
    return ModelOptions(config.get(config.aiBaseUrl), config.get(config.aiModel),
                        int(config.get(config.aiTimeout)), config.get(config.aiJsonMode),
                        resolveKey(config.get(config.aiBaseUrl), sessionKey))


class AIModelConfigDialog(QDialog):
    """ Edit persistent model settings and an optional Windows credential. """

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
        form.addRow("API 密钥", self.apiKey)
        self.remember = QCheckBox("记住 API 密钥（Windows 凭据管理器）", self)
        self.clearKey = QPushButton("清除密钥", self)
        self.clearKey.setAutoDefault(False)
        form.addRow(self.clearKey, self.remember)
        self.keyHint = QLabel(self, objectName="aiSettingHint")
        self.keyHint.setWordWrap(True)
        form.addRow(self.keyHint)
        self._address = None
        self._saved = ''
        self._readFailed = False
        self.baseUrl.textChanged.connect(self._changeAddress)
        self.remember.toggled.connect(self._keyHint)
        self.clearKey.clicked.connect(self._clearKey)
        self._changeAddress()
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

    def _changeAddress(self):
        url = self.baseUrl.text().strip().rstrip('/')
        if url == self._address:
            return
        if self._address is not None:
            self.apiKey.clear()
        self._address = url
        self._readFailed = False
        try:
            self._saved = vault.read_key(url)
        except vault.VaultError:
            self._saved = ''
            self._readFailed = True
        self.remember.setEnabled(bool(vault.win32cred) and not self._readFailed)
        self.remember.setChecked(bool(self._saved))
        self._keyHint()

    def _keyHint(self):
        if self._readFailed:
            hint = "无法读取 Windows 凭据，请重新打开设置或输入临时密钥。"
        elif self._saved and not self.remember.isChecked():
            hint = "保存后删除此地址的凭据，环境变量仍可用。"
        elif self._saved:
            hint = "已记住此地址的密钥。输入新密钥可替换。"
        elif self.remember.isChecked():
            hint = "请输入密钥，保存后可在此电脑上自动读取。"
        else:
            hint = "仅本次使用。留空时尝试读取 GROOVE_LLM_API_KEY。"
        self.keyHint.setText(hint)
        self.apiKey.setPlaceholderText("已保存，留空保留" if self._saved and
                                      self.remember.isChecked() else "GROOVE_LLM_API_KEY")

    def _clearKey(self):
        self.apiKey.clear()
        self.remember.setChecked(False)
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
                            self.sessionKey or (self._saved if self.remember.isChecked() else '') or
                            ('' if self._readFailed else os.environ.get('GROOVE_LLM_API_KEY', '').strip()))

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
        remember = self.remember.isChecked()
        if remember and (not options.baseUrl or not (self.sessionKey or self._saved)):
            self.setConnectionStatus("请填写服务地址、模型和要记住的密钥。", 'error')
            return
        try:
            if remember and self.sessionKey:
                vault.update_key(options.baseUrl, self.sessionKey)
            elif not remember and self._saved:
                vault.update_key(options.baseUrl, '')
        except vault.VaultError:
            self.setConnectionStatus("无法更新 Windows 凭据，请检查系统权限和密钥长度后重试。", 'error')
            return
        if remember:
            self.apiKey.clear()
        for item, value in (
                (config.aiBaseUrl, options.baseUrl), (config.aiModel, options.model),
                (config.aiTimeout, options.timeout), (config.aiMaxCandidates, self.limit.value()),
                (config.aiJsonMode, options.jsonMode)):
            config.set(item, value)
        self.accept()

    def setBusy(self, busy):
        for field in (self.baseUrl, self.model, self.apiKey, self.timeout, self.jsonMode):
            field.setDisabled(busy)
        self.remember.setEnabled(not busy and bool(vault.win32cred) and not self._readFailed)
        self.clearKey.setDisabled(busy)
        self.testButton.setDisabled(busy)
        self.buttons.button(QDialogButtonBox.Save).setDisabled(busy)
