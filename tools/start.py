"""What the finished program runs."""

import sys

import velopack

# This has to come first. While it installs, updates or uninstalls the app, Velopack
# starts the program for a moment and this line ends it again.
velopack.App().run()


def check() -> int:
    """Opens everything once and quits, to see whether a build is complete."""
    from PySide6.QtCore import QTimer

    from poe2_companion import app

    problems = []
    make = app.Companion

    def opened(settings):
        companion = make(settings)

        def look() -> None:
            companion.open_settings()
            companion.guide.open(0)
            QTimer.singleShot(5000, done)

        def done() -> None:
            if not companion.guide.isVisible() or not companion.settings_window.isVisible():
                problems.append("a window didn't open")
            companion.quit()

        QTimer.singleShot(1000, look)
        return companion

    app.Companion = opened
    app.main()
    return len(problems)


def update_from(feed: str) -> int:
    """Updates from a folder instead of GitHub, to test it before a release."""
    from poe2_companion import updates

    updater = updates.Updater(lambda: None, lambda: velopack.UpdateManager(feed))
    updater.manager = updater.make()
    updater.look()
    updater.install()
    updater.load()
    return 0 if updater.state == updates.READY else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(check())
    if len(sys.argv) == 3 and sys.argv[1] == "--update-from":
        sys.exit(update_from(sys.argv[2]))
    from poe2_companion.app import main

    sys.exit(main())
