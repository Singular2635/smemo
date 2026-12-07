"""Tests für den Launcher (ohne GUI, Docker oder Netzwerk)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from launcher import actions as actions_module  # noqa: E402
from launcher.actions import CheckResult, LauncherActions  # noqa: E402
from launcher.commands import CommandResult  # noqa: E402
from launcher.config import (  # noqa: E402
    base_url,
    ensure_env,
    generate_token,
    read_env,
    write_env,
)


class FakeRunner:
    """Sammelt Befehle und liefert feste Rückgabecodes."""

    def __init__(self, codes: dict[str, int] | None = None) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.codes = codes or {}

    def run(self, command, **kwargs) -> CommandResult:
        argv = tuple(str(part) for part in command)
        self.calls.append(argv)
        return CommandResult(argv, self.codes.get(argv[0], 0), [])

    def has(self, *parts: str) -> bool:
        return any(all(part in " ".join(call) for part in parts) for call in self.calls)


class FakeProcess:
    pid = 4242


def make_actions(
    tmp_path: Path,
    *,
    runner: FakeRunner | None = None,
    capture=None,
    health=None,
    popen=None,
    browser=None,
    on_output=None,
) -> LauncherActions:
    return LauncherActions(
        root=tmp_path,
        runner=runner or FakeRunner(),
        capture=capture or (lambda command, **kwargs: CommandResult(tuple(command), 0, [])),
        health=health or (lambda url, token: (True, "ok")),
        popen=popen or (lambda command, **kwargs: FakeProcess()),
        browser=browser or (lambda url: url),
        sleep=lambda seconds: None,
        on_output=on_output,
    )


def capture_with(codes: dict[tuple[str, ...], int], *, default: int = 0):
    """``capture``-Stub, der je Befehl einen Rückgabecode liefert."""

    def capture(command, **kwargs) -> CommandResult:
        argv = tuple(str(part) for part in command)
        return CommandResult(argv, codes.get(argv, default), [])

    return capture


def capture_text(
    outputs: dict[tuple[str, ...], tuple[int, list[str]]],
    *,
    default: tuple[int, list[str]] = (0, []),
):
    """``capture``-Stub mit Ausgabe (z. B. für „permission denied")."""

    def capture(command, **kwargs) -> CommandResult:
        argv = tuple(str(part) for part in command)
        code, lines = outputs.get(argv, default)
        return CommandResult(argv, code, list(lines))

    return capture


# -- config ------------------------------------------------------------------
def test_tokens_are_random_and_long() -> None:
    first, second = generate_token(), generate_token()
    assert first != second
    assert len(first) >= 16 and first.isalnum()


def test_env_roundtrip_and_base_url(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    write_env({"SMEMO_PORT": "9090", "SMEMO_API_TOKEN": "abc"}, path)
    assert read_env(path) == {"SMEMO_PORT": "9090", "SMEMO_API_TOKEN": "abc"}
    assert base_url({"SMEMO_PORT": "9090"}) == "http://127.0.0.1:9090"
    assert base_url({}) == "http://127.0.0.1:8080"


def test_read_env_ignores_comments_and_quotes(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("# Kommentar\nSMEMO_PORT=8081\n\nSMEMO_API_TOKEN='x'\n", encoding="utf-8")
    assert read_env(path) == {"SMEMO_PORT": "8081", "SMEMO_API_TOKEN": "x"}


def test_ensure_env_creates_file_and_token(tmp_path: Path) -> None:
    example = tmp_path / ".env.example"
    example.write_text("SMEMO_PORT=9091\nSMEMO_API_TOKEN=\n", encoding="utf-8")
    target = tmp_path / ".env"

    settings, messages = ensure_env(target, example)
    assert target.is_file()
    assert settings["SMEMO_PORT"] == "9091"
    token = settings["SMEMO_API_TOKEN"]
    assert len(token) >= 32
    assert f"SMEMO_API_TOKEN={token}" in target.read_text(encoding="utf-8")
    assert any("Token" in message for message in messages)

    again, _ = ensure_env(target, example)
    assert again["SMEMO_API_TOKEN"] == token


# -- requirements ------------------------------------------------------------
def test_check_result_symbol() -> None:
    assert CheckResult("x", True).symbol == "✓"
    assert CheckResult("x", False).symbol == "✗"
    assert CheckResult("x", False, optional=True).symbol == "–"


def test_requirements_flags_missing_docker(tmp_path: Path) -> None:
    failing = lambda command, **kwargs: CommandResult(tuple(command), 1, [])  # noqa: E731
    actions = make_actions(tmp_path, capture=failing)
    checks = {check.name: check for check in actions.requirements()}
    assert {"Docker (CLI)", "Docker-Dienst", "docker compose", ".env + API-Token"} <= set(checks)
    assert checks["Docker (CLI)"].ok is False
    assert checks["Docker-Dienst"].ok is False
    assert checks["Sprecher-Modelle"].ok is False


# -- Starten -----------------------------------------------------------------
def test_start_backend_runs_compose_and_creates_env(tmp_path: Path) -> None:
    runner = FakeRunner()
    actions = make_actions(tmp_path, runner=runner)
    assert actions.start_backend() is True
    assert runner.has("docker", "compose", "up", "-d")
    assert (tmp_path / ".env").is_file()
    assert actions.token


def test_start_backend_adds_build_flag(tmp_path: Path) -> None:
    runner = FakeRunner()
    actions = make_actions(tmp_path, runner=runner)
    assert actions.start_backend(rebuild=True) is True
    assert runner.has("docker", "compose", "up", "-d", "--build")


def test_start_backend_stops_when_docker_missing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(actions_module, "WINDOWS", False)
    runner = FakeRunner()
    failing = lambda command, **kwargs: CommandResult(tuple(command), 1, [])  # noqa: E731
    actions = make_actions(tmp_path, runner=runner, capture=failing)
    assert actions.start_backend() is False
    assert not runner.has("docker", "compose", "up")


def test_docker_problem_reports_missing_cli(tmp_path: Path) -> None:
    actions = make_actions(tmp_path, capture=capture_with({}, default=1))
    problem = actions.docker_problem()
    assert problem is not None
    assert "nicht installiert" in problem


def test_docker_problem_reports_stopped_daemon(tmp_path: Path) -> None:
    actions = make_actions(tmp_path, capture=capture_with({("docker", "info"): 1}))
    problem = actions.docker_problem()
    assert problem is not None
    assert "läuft nicht" in problem


def test_docker_problem_is_none_when_ready(tmp_path: Path) -> None:
    assert make_actions(tmp_path).docker_problem() is None


# -- Docker-Socket ohne Zugriff (Gruppe "docker" noch nicht aktiv) ------------
SOCKET_DENIED = [
    "permission denied while trying to connect to the Docker daemon socket at "
    "unix:///var/run/docker.sock: Get \"http://%2Fvar%2Frun%2Fdocker.sock/v1.45/info\": "
    "dial unix /var/run/docker.sock: connect: permission denied"
]


def test_docker_problem_detects_missing_group(tmp_path: Path, monkeypatch) -> None:
    """Daemon läuft, aber ohne Socket-Zugriff – darf nicht 'läuft nicht' heißen."""
    monkeypatch.setattr(actions_module, "WINDOWS", False)
    actions = make_actions(
        tmp_path, capture=capture_text({("docker", "info"): (1, SOCKET_DENIED)})
    )
    problem = actions.docker_problem()
    assert problem is not None
    assert "usermod -aG docker" in problem
    assert "läuft nicht" not in problem


def test_start_docker_explains_group_problem(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(actions_module, "WINDOWS", False)
    lines: list[str] = []
    actions = make_actions(
        tmp_path,
        capture=capture_text({("docker", "info"): (1, SOCKET_DENIED)}),
        on_output=lines.append,
    )
    assert actions.start_docker() is False
    assert any("usermod -aG docker" in line for line in lines)
    assert not any("systemctl start docker" in line for line in lines)


def test_requirements_marks_socket_permission(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(actions_module, "WINDOWS", False)
    actions = make_actions(
        tmp_path, capture=capture_text({("docker", "info"): (1, SOCKET_DENIED)})
    )
    checks = {check.name: check for check in actions.requirements()}
    assert checks["Docker-Dienst"].ok is False
    assert "kein Zugriff" in checks["Docker-Dienst"].detail
    assert "usermod" in checks["Docker-Dienst"].hint


def test_status_contains_docker_problem(tmp_path: Path) -> None:
    actions = make_actions(tmp_path, capture=capture_with({("docker", "info"): 1}))
    status = actions.status()
    assert status["docker"] is False
    assert "läuft nicht" in str(status["docker_problem"])


def test_start_backend_explains_when_docker_cannot_start(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(actions_module, "WINDOWS", False)
    lines: list[str] = []
    runner = FakeRunner()
    actions = make_actions(
        tmp_path,
        runner=runner,
        capture=capture_with({}, default=1),
        on_output=lines.append,
    )
    assert actions.start_backend() is False
    assert any("weil Docker nicht gestartet werden kann" in line for line in lines)
    assert not runner.has("docker", "compose", "up")


def test_stop_backend_runs_compose_down(tmp_path: Path) -> None:
    runner = FakeRunner()
    actions = make_actions(tmp_path, runner=runner)
    assert actions.stop_backend() is True
    assert runner.has("docker", "compose", "down")


def test_wait_for_health_gives_up(tmp_path: Path) -> None:
    actions = make_actions(tmp_path, health=lambda url, token: (False, "offline"))
    assert actions.wait_for_health(timeout=0.01, interval=0) is False


# -- Client / Aufnahme -------------------------------------------------------
def test_ensure_client_installs_package(tmp_path: Path, monkeypatch) -> None:
    python = tmp_path / "venv" / "python.exe"
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    monkeypatch.setattr(actions_module, "venv_python", lambda: python)
    runner = FakeRunner()
    actions = make_actions(tmp_path, runner=runner)
    assert actions.ensure_client() is True
    assert runner.has("pip", "install", "-e", str(tmp_path / "client"))


def test_start_recorder_uses_client_venv(tmp_path: Path, monkeypatch) -> None:
    python = tmp_path / "venv" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    monkeypatch.setattr(actions_module, "venv_python", lambda: python)
    monkeypatch.setattr(actions_module, "venv_pythonw", lambda: None)
    monkeypatch.setattr(actions_module, "WINDOWS", False)

    captured: dict = {}

    def fake_popen(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return FakeProcess()

    actions = make_actions(tmp_path, popen=fake_popen)
    actions.start_recorder()

    assert captured["command"][-2:] == ["smemo_client", "gui"]
    assert captured["kwargs"]["env"]["SMEMO_API"] == actions.url
    assert captured["kwargs"]["env"]["SMEMO_ROOT"] == str(tmp_path)
    assert captured["kwargs"].get("start_new_session") is True


def test_start_recorder_without_client_raises(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(actions_module, "venv_python", lambda: tmp_path / "missing" / "python")
    actions = make_actions(tmp_path)
    with pytest.raises(RuntimeError, match="Client-Umgebung fehlt"):
        actions.start_recorder()


def test_open_frontend_opens_browser(tmp_path: Path) -> None:
    opened: list[str] = []
    actions = make_actions(tmp_path, browser=opened.append)
    assert actions.open_frontend() == actions.url
    assert opened == [actions.url]


def test_install_runs_setup_steps(tmp_path: Path) -> None:
    runner = FakeRunner()
    actions = make_actions(tmp_path, runner=runner)
    assert actions.install(rebuild=False, with_client=False) is True
    assert runner.has("docker", "compose", "up", "-d")
    assert (tmp_path / ".env").is_file()

