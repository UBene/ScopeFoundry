from pathlib import Path

from qtpy import QtWidgets

from ScopeFoundry.tools.features.new_measurement import new_measure
from ScopeFoundry.tools.page import Page


class NewMeasurement(Page):
    def setup(self) -> None:
        self.name = "new measurement"
        self.settings.New("name", dtype=str, initial="my_measurement_name")
        project_folder = Path(self.app.settings["project folder"]).expanduser().resolve()
        self.settings.new_file(
            "measurement folder",
            initial=str(project_folder / "measurements"),
            is_dir=True,
            relative_to=project_folder,
        )
        self.settings.New(
            "import",
            str,
            initial="",
            default_widget_factory=QtWidgets.QTextEdit,
            is_clipboardable=True,
        )

        self.operations.new("create", self.new_measurement)
        self.procedure = (
            "define name and press create",
            "name",
            "measurement folder",
            "create",
            "copy paste to your apps setup function",
            # "run",
            "import",
        )

    def new_measurement(self) -> None:
        measurement_folder = self.settings.get_lq(
            "measurement folder"
        ).resolve_path()
        info = new_measure(
            self.settings["name"],
            measurement_folder,
        )
        self.settings["import"] = info["ADD_TO_APP"]
        # self.settings["run"] = "python"
