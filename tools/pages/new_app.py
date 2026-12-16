from pathlib import Path

from qtpy import QtWidgets

from ScopeFoundry.tools.features.new_app import new_app
from ScopeFoundry.tools.page import Page


class NewApp(Page):
    def setup(self) -> None:
        self.name = "new app"
        self.settings.New("app name", str, initial="fancy_app")
        self.operations.new("new app", self.new_app)
        self.settings.New("cmd", str, initial="", is_cmd=True, is_clipboardable=True)
        self.procedure = ("app name", "new app", "cmd")

    def setup_figure(self) -> None:
        self.ui = QtWidgets.QWidget()
        self.layout = QtWidgets.QFormLayout(self.ui)

        app_name_lq = self.settings.get_lq("app name")
        app_name_widget = app_name_lq.new_default_widget()
        self.app_name_widget = app_name_widget
        app_name_widget.textChanged.connect(
            lambda text: app_name_lq.update_value(text, _from_ui=True)
        )

        cmd_widget = self.settings.get_lq("cmd").new_default_widget()

        self.layout.addRow("app name", app_name_widget)
        self.layout.addRow(self.operations.new_button("new app"))
        self.layout.addRow("cmd", cmd_widget)

    def new_app(self) -> None:
        project_folder = self.app.settings["project folder"]
        app_name = self.settings["app name"]
        try:
            launch_command = new_app(
                project_folder=project_folder,
                app_name=app_name,
            )
        except (FileExistsError, ValueError) as error:
            print(f"Could not create application: {error}")
            return

        self.settings["cmd"] = launch_command
        self.settings.get_lq("cmd").cwd = str(Path(project_folder).expanduser().resolve())
