from ScopeFoundry.tools.features.new_app import new_app
from ScopeFoundry.tools.page import Page


class NewApp(Page):
    def setup(self) -> None:
        self.name = "new app"
        self.settings.New("name", str, initial="fancy_app")
        self.operations.new("new app", self.new_app)

        self.settings.New("cmd", str, initial="", is_cmd=True, is_clipboardable=True)

        self.operations.new("create", self.new_app)
        self.procedure = ("name", "new app", "cmd")

    def new_app(self) -> None:
        print(f"Creating new application with name: {self.settings['name']}")
        print(f"Project folder: {self.app.project_folder}")

        print(f"Implementation path: {self.app.project_folder / self.settings['name']}")

        print("Calling new_app function...")
        self.settings["cmd"] = new_app(
            project_folder=self.app.project_folder,
            app_name=self.settings["name"],
        )
        self.app.implementation_path = self.app.project_folder / self.settings["name"]
