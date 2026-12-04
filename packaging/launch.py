"""Einstieg für das App-Bundle (PyInstaller braucht ein Skript, kein ``-m``)."""
from sonnensystem_app.__main__ import main

raise SystemExit(main())
