"""Starts Shikra from its folder, whatever folder you are in: python start.py [window | search | mcp | --no-open]"""
import sys

from shikra.__main__ import main

sys.exit(main())
