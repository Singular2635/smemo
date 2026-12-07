"""Smemo-Launcher: startet Backend, Frontend und Aufnahme-Fenster per GUI.

Aufbau (bewusst getrennt, damit jeder Teil einzeln testbar bleibt):

* :mod:`launcher.paths`   – Projektpfade, Plattform, virtuelle Umgebung
* :mod:`launcher.docker_access` – Docker-Zugriff (Gruppe „docker“ ohne Neuanmeldung)
* :mod:`launcher.config`  – ``.env`` lesen/schreiben, Token, Basis-URL
* :mod:`launcher.commands`– Befehle ausführen und Ausgaben streamen
* :mod:`launcher.actions` – Fachlogik (Status, Installation, Start/Stopp)
* :mod:`launcher.theme`   – modernes Tk-Design (Fallback ohne Zusatzpaket)
* :mod:`launcher.app`     – Fenster mit Buttons und Protokoll
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "0.4.0"
