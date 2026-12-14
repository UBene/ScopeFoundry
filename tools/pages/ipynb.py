from pathlib import Path

from ScopeFoundry.h5_analyze_with_ipynb import analyze_with_ipynb
from ScopeFoundry.tools.page import Page

ROOT = Path(__file__).parent.parent.parent
ICONS_PATH = ROOT / "base_app/icons"


class IPynbPage(Page):
    def setup(self):
        self.name = "ipynb"

        self.settings.new_file(
            "ipynb_folder",
            initial=str(self.app.settings["project folder"]),
            is_dir=True,
            relative_to=Path(self.app.settings["project folder"]).expanduser().resolve(),
        )
        self.settings.New(
            "ipynb_option",
            str,
            initial="all",
            choices=["all", "last", "remaining"],
        )
        self.operations.new(
            "analyze with ipynb",
            self.h5_analyze_with_ipynb,
            icon_path=str(ICONS_PATH / "jupyter_logo.png"),
        )
        self.procedure = ("ipynb_folder", "ipynb_option", "analyze with ipynb")

    def h5_analyze_with_ipynb(self):
        analyze_with_ipynb(
            str(self.settings.get_lq("ipynb_folder").resolve_path()),
            option=self.settings["ipynb_option"],
        )
