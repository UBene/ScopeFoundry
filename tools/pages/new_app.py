from qtpy import QtWidgets

from ScopeFoundry.tools.features.new_app import new_app
from ScopeFoundry.tools.page import Page
from ScopeFoundry.widgets import StatusQLabel


class NewApp(Page):
    def setup(self) -> None:
        self.name = "new app"
        self.settings.New("app name", str, initial="fancy_app")
        self.operations.new("new app", self.new_app)
        self.settings.New(
            "status", str, initial="", default_widget_factory=StatusQLabel
        )
        self.settings.New("run", str, initial="", is_cmd=True, is_clipboardable=True)
        self.procedure = (
            "Enter the name for the new application",
            "app name",
            "new app",
            "To run the app",
            "run",
            "status",
        )

    def setup_figure(self) -> None:
        self.ui = QtWidgets.QWidget()
        self.layout = QtWidgets.QFormLayout(self.ui)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setFieldGrowthPolicy(
            QtWidgets.QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow
        )

        app_name = self.settings.get_lq("app name")
        self.app_name_widget = QtWidgets.QLineEdit(str(app_name.val))
        self.app_name_widget.textChanged.connect(
            lambda text: app_name.update_value(text, _from_ui=True)
        )
        self.layout.addRow("app name", self.app_name_widget)
        self.layout.addRow(
            "new app",
            self.operations.new_button("new app"),
        )
        self.layout.addRow(
            "run",
            self.settings.get_lq("run").new_default_widget(),
        )
        self.layout.addRow(
            "status",
            self.settings.get_lq("status").new_default_widget(),
        )

    def new_app(self) -> None:
        project_folder = self.app.settings["project folder"]
        app_name = self.settings["app name"]
        try:
            launch_command = new_app(
                project_folder=project_folder,
                app_name=app_name,
            )
        except (FileExistsError, ValueError) as error:
            self.settings["status"] = f"Error: Could not create application: {error}"
            return

        self.settings["run"] = launch_command
        self.settings["status"] = (
            f"Success: Application /{project_folder}/{app_name} created"
        )
