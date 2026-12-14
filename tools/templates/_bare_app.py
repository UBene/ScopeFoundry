import sys

from ScopeFoundry import BaseMicroscopeApp


class $APP_CLASS_NAME(BaseMicroscopeApp):

    name = "$APP_NAME"

    def setup(self):
        pass


if __name__ == "__main__":
    app = $APP_CLASS_NAME(sys.argv)
    sys.exit(app.exec_())
