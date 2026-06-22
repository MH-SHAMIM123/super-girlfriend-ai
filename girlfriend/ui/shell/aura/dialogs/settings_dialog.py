"""Settings and configuration dialog for AURA."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QVBoxLayout,
)

from girlfriend.utils.config_manager import ConfigManager


class SettingsDialog(QDialog):
    def __init__(self, config: ConfigManager, parent=None, *, show_diagnostics: bool = False) -> None:
        super().__init__(parent)
        self._config = config
        self.setWindowTitle("AURA Settings" if not show_diagnostics else "AURA Configuration")
        self.resize(420, 220)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._theme = QComboBox(self)
        self._theme.addItems(["aura", "holographic", "cyberpunk_glass", "dark"])
        current = str(config.get("theme", "aura"))
        idx = self._theme.findText(current)
        if idx >= 0:
            self._theme.setCurrentIndex(idx)
        form.addRow("Theme", self._theme)
        self._model = QComboBox(self)
        self._model.addItems(["auto", "local", "gemini", "openai", "claude"])
        model = str(config.get("primary_model", "auto"))
        midx = self._model.findText(model)
        if midx >= 0:
            self._model.setCurrentIndex(midx)
        form.addRow("Primary model", self._model)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        self._config.set("theme", self._theme.currentText())
        self._config.set("primary_model", self._model.currentText())
        self.accept()
