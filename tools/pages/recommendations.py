from qtpy import QtGui, QtWidgets

from ScopeFoundry.tools.page import Page


class RecommendationsPage(Page):
    def setup(self):
        self.name = "Recommendations"

    def _severity_color(self, severity: str) -> str:
        background = self.ui.palette().color(QtGui.QPalette.ColorRole.Window)
        dark = background.lightness() < 128
        colors = {
            "blue": ("#0057B8", "#70BFFF"),
            "orange": ("#A64B00", "#FFB74D"),
            "red": ("#B71C1C", "#EF5350"),
            "dismissed": ("#666666", "#B0BEC5"),
            "stale": ("#666666", "#B0BEC5"),
        }
        light, alternate = colors.get(severity, ("#666666", "#B0BEC5"))
        return alternate if dark else light

    def setup_figure(self):
        self.ui = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(self.ui)
        self.label = QtWidgets.QLabel("No recommendation data loaded.")
        self.label.setWordWrap(True)
        layout.addWidget(self.label)
        self.show_dismissed = QtWidgets.QCheckBox("Show dismissed")
        self.show_dismissed.setChecked(False)
        self.show_dismissed.toggled.connect(self.refresh)
        layout.addWidget(self.show_dismissed)
        self.refresh_button = QtWidgets.QPushButton("Refresh recommendations")
        self.refresh_button.clicked.connect(self.refresh)
        layout.addWidget(self.refresh_button)
        self.action_layout = QtWidgets.QVBoxLayout()
        layout.addLayout(self.action_layout)
        layout.addStretch(1)

    def refresh(self):
        engine = getattr(self.app, "recommendation_engine", None)
        if engine is None:
            self.label.setText("Recommendations are unavailable.")
            return
        records = engine.refresh()
        if not self.show_dismissed.isChecked():
            records = tuple(
                record
                for record in records
                if record.state != "dismissed"
            )
        while self.action_layout.count():
            item = self.action_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not records:
            self.label.setText("No recommendations to show.")
            return
        self.label.setText(f"{len(records)} recommendation(s) apply.")
        for record in records:
            severity_key = (
                record.state
                if record.state in ("dismissed", "stale")
                else record.severity
            )
            accent = self._severity_color(severity_key)
            box = QtWidgets.QGroupBox(
                record.title
            )
            box.setStyleSheet(
                "QGroupBox {"
                f" border: 2px solid {accent};"
                " border-radius: 6px;"
                " margin-top: 10px;"
                " padding: 8px;"
                "}"
                "QGroupBox::title {"
                f" color: {accent};"
                " font-weight: bold;"
                " subcontrol-origin: margin;"
                " left: 8px;"
                " padding: 0 4px;"
                "}"
            )
            form = QtWidgets.QVBoxLayout(box)
            message = QtWidgets.QLabel(record.message)
            message.setWordWrap(True)
            form.addWidget(message)
            status = QtWidgets.QLabel(record.state.upper())
            status.setStyleSheet(f"color: {accent}; font-weight: bold")
            form.addWidget(status)
            for action in record.actions:
                button = QtWidgets.QPushButton(action.label)
                button.clicked.connect(
                    lambda checked=False, rec=record, act=action:
                    self._resolve(rec, act)
                )
                form.addWidget(button)
            self.action_layout.addWidget(box)

    def _resolve(self, record, action):
        engine = getattr(self.app, "recommendation_engine", None)
        if engine is None:
            return
        parameters = {"recommendation_id": record.id}
        if action.id in ("select-project-folder", "create-project-marker"):
            selected = QtWidgets.QFileDialog.getExistingDirectory(
                self.ui,
                "Select Project Folder",
                str(self.app.settings["project folder"]),
            )
            if not selected:
                return
            parameters["project_folder"] = selected
        if action.id in ("dismiss", "restore-dismissed"):
            result = engine.resolve(record.id, action.id, parameters)
        else:
            result = engine.resolve(record.id, action.id, parameters)
        if result.changed:
            self.refresh()
