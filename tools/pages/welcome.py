from qtpy import QtWidgets

from ScopeFoundry.tools.page import Page

class WelcomePage(Page):
    def setup(self):
        self.name = "Welcome"

    def setup_figure(self):
        self.ui = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(self.ui)
        layout.addWidget(
            QtWidgets.QLabel(
                "ScopeFoundry.tools helps you create and manage Project Folders "
                "and Applications. Use the tabs to create components, analyze "
                "data, or publish hardware."
            )
        )
        layout.addStretch(1)
