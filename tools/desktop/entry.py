"""Where the packaged app starts. Shikra.exe opens the window; shikra-cli.exe takes the same words as `python start.py`."""
import sys

if __name__ == "__main__":
    if len(sys.argv) == 1 and sys.stdin is None:  # the program without a console
        from shikra.desktop import main
    else:
        from shikra.__main__ import main
    sys.exit(main())
