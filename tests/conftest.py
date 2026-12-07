"""Gemeinsame Einstellungen der Tests."""
import os

# Hauptfenster in der vollen Ansicht (nicht Einsteiger) – und die gespeicherte Wahl des Nutzers bleibt unberührt
os.environ.setdefault("SONNENSYSTEM_UI", "expert")
