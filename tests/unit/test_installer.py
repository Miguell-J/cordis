"""Persistent installer changes stay isolated, explicit, and repeatable."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from cordis import installer

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "isolated home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
    monkeypatch.setenv("PATH", str(home / "bin"))
    return home


def executable(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\nprintf 'test-client 1.0\\n'\n")
    path.chmod(0o755)
    return path


@pytest.mark.parametrize("present", [(), ("codex",), ("claude",), ("codex", "claude")])
def test_detection_selects_present_clients(
    present: tuple[str, ...], isolated_home: Path, tmp_path: Path
) -> None:
    installed = {name: executable(isolated_home / "bin" / name) for name in present}
    detected = {name: installer.detect_client(name, None, tmp_path) for name in ("codex", "claude")}
    assert detected == {name: installed.get(name) for name in ("codex", "claude")}


def test_detection_honors_exact_override_and_workspace_claude(
    isolated_home: Path, tmp_path: Path
) -> None:
    executable(isolated_home / "bin/codex")
    explicit = executable(tmp_path / "custom client/bin/codex")
    assert installer.detect_client("codex", str(explicit), tmp_path) == explicit
    missing = tmp_path / "missing override"
    try:
        detected = installer.detect_client("codex", str(missing), tmp_path)
    except installer.InstallerError:
        pass
    else:
        assert detected is None
    local = executable(tmp_path / ".tools/claude-code/node_modules/.bin/claude")
    assert installer.detect_client("claude", None, tmp_path) == local


def test_generated_plugin_uses_venv_launcher_and_absolute_state_paths(tmp_path: Path) -> None:
    install_dir = tmp_path / "installed Cordis"
    python = installer.runtime_python(install_dir)
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    manifest = tmp_path / "project files/manifest.json"
    runs = tmp_path / "project files/runs"
    marketplace = installer.prepare_marketplace(ROOT, install_dir, python, manifest, runs)
    server = json.loads((marketplace / "plugins/cordis/.mcp.json").read_text())["mcpServers"][
        "cordis"
    ]
    assert server["command"] == str(python)
    assert Path(server["command"]).is_absolute()
    assert server["command"] != str(python.resolve())
    assert server["args"] == [
        "-m",
        "cordis",
        "--runs-dir",
        str(runs),
        "--manifest",
        str(manifest),
        "mcp",
        "serve",
    ]
    for catalog in (".agents/plugins/marketplace.json", ".claude-plugin/marketplace.json"):
        assert json.loads((marketplace / catalog).read_text())["name"] == "cordis-setup"
    assert (marketplace / "plugins/cordis/skills/cordis/SKILL.md").is_file()


def test_manifest_defaults_to_empty_grants_and_preserves_operator_entries(tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"
    installer.prepare_manifest(path, gateway_url="http://127.0.0.1:8765/mcp")
    original = json.loads(path.read_text())
    assert original["servers"]["gateway"]["allow_tools"] == []
    assert original["servers"]["gateway"]["read_only_tools"] == []
    original["servers"]["gateway"]["allow_tools"] = ["operator.read"]
    original["servers"]["operator"] = {"url": "https://example.test/mcp", "enabled": False}
    path.write_text(json.dumps(original))
    installer.prepare_manifest(path)
    assert json.loads(path.read_text()) == original


@pytest.mark.parametrize("changed_endpoint", [False, True])
def test_explicit_gateway_replacement_scopes_credentials_and_grants_to_endpoint(
    changed_endpoint: bool, tmp_path: Path
) -> None:
    path = tmp_path / "manifest.json"
    original_url = "https://original.example/mcp"
    installer.prepare_manifest(path, original_url, "ORIGINAL_TOKEN", ["original.read"])
    selected_url = "https://replacement.example/mcp" if changed_endpoint else original_url
    installer.prepare_manifest(path, selected_url, allow_tools=["selected.read"])
    gateway = json.loads(path.read_text())["servers"]["gateway"]
    assert gateway["url"] == selected_url
    expected_grants = ["selected.read"] if changed_endpoint else ["original.read", "selected.read"]
    assert gateway["allow_tools"] == gateway["read_only_tools"] == expected_grants
    assert gateway.get("bearer_env") == (None if changed_endpoint else "ORIGINAL_TOKEN")


@pytest.mark.parametrize("manifest_source", ["existing", "trusted seed"])
def test_healthy_auto_stack_preserves_explicit_gateway_and_credential_routing(
    manifest_source: str,
    isolated_home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install_dir = tmp_path / "install"
    document = {
        "version": 1,
        "active_profiles": ["minimal"],
        "servers": {
            "gateway": {
                "url": "https://operator.example/mcp",
                "bearer_env": "OPERATOR_TOKEN",
                "enabled": True,
                "allow_tools": ["operator.read"],
                "read_only_tools": ["operator.read"],
            }
        },
    }
    selection: list[str] = []
    if manifest_source == "existing":
        install_dir.mkdir()
        (install_dir / "installation.json").write_text('{"owner":"cordis-installer","version":1}')
        manifest = install_dir / "manifest.json"
    else:
        manifest = tmp_path / "trusted manifest.json"
        selection = ["--manifest", str(manifest)]
    manifest.write_text(json.dumps(document))
    monkeypatch.setenv("OPERATOR_TOKEN", "secret-value-stays-in-environment")
    monkeypatch.setattr(
        installer, "install_runtime", lambda source, path: installer.runtime_python(path)
    )
    monkeypatch.setattr(installer, "verify_runtime", lambda *args: {"status": "ready"})
    monkeypatch.setattr(
        installer,
        "diagnose_gateway",
        lambda *args: {"servers": [{"id": "gateway", "status": "connected"}]},
    )
    monkeypatch.setattr(
        installer,
        "stack_configuration",
        lambda *args: {
            "status": "ready",
            "url": "http://127.0.0.1:9999/mcp",
            "token_env": "STACK_TOKEN",
        },
    )
    result = installer.main(
        [
            "--install-dir",
            str(install_dir),
            "--project-dir",
            str(tmp_path),
            "--client",
            "none",
            *selection,
        ],
        source=ROOT,
    )
    assert result == 0
    assert json.loads((install_dir / "manifest.json").read_text()) == document
    assert "secret-value-stays-in-environment" not in (install_dir / "status.json").read_text()
    assert "secret-value-stays-in-environment" not in capsys.readouterr().out


@pytest.mark.parametrize("ownership", ["foreign runtime", "root symlink", "runtime symlink"])
def test_unowned_installation_paths_are_rejected_before_runtime_sync(
    ownership: str, isolated_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_dir = tmp_path / "install"
    target = tmp_path / "operator environment"
    target.mkdir()
    sentinel = target / "operator.txt"
    sentinel.write_text("must survive exact uv sync")
    if ownership == "root symlink":
        install_dir.symlink_to(target, target_is_directory=True)
    else:
        install_dir.mkdir()
        if ownership == "foreign runtime":
            runtime = install_dir / "runtime"
            runtime.mkdir()
            (runtime / "operator.txt").write_text("unowned environment")
        else:
            (install_dir / "installation.json").write_text(
                '{"owner":"cordis-installer","version":1}'
            )
            (install_dir / "runtime").symlink_to(target, target_is_directory=True)

    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("unowned installation reached a persistent setup operation")

    monkeypatch.setattr(installer, "install_runtime", unexpected)
    monkeypatch.setattr(installer, "stack_configuration", unexpected)
    monkeypatch.setattr(installer, "run", unexpected)
    result = installer.main(
        ["--install-dir", str(install_dir), "--project-dir", str(tmp_path), "--client", "none"],
        source=ROOT,
    )
    assert result == 1
    assert sentinel.read_text() == "must survive exact uv sync"
    assert not (install_dir / "status.json").exists()
    if ownership == "foreign runtime":
        assert (install_dir / "runtime/operator.txt").read_text() == "unowned environment"


@pytest.mark.parametrize(
    "url",
    [
        "http://remote.example/mcp",
        "https://user:password@example.test/mcp",
        "https://example.test/mcp?token=secret",
        "https://example.test/mcp#fragment",
        "file:///tmp/mcp",
    ],
)
def test_manifest_rejects_unsafe_gateway_before_writing(tmp_path: Path, url: str) -> None:
    path = tmp_path / "not created/manifest.json"
    with pytest.raises(installer.InstallerError):
        installer.prepare_manifest(path, gateway_url=url)
    assert not path.parent.exists()


def test_marketplace_repeat_backs_up_owned_edits_and_rejects_unowned_directory(
    tmp_path: Path,
) -> None:
    install_dir = tmp_path / "install"
    arguments = (
        ROOT,
        install_dir,
        installer.runtime_python(install_dir),
        install_dir / "manifest.json",
        tmp_path / ".runs",
    )
    marketplace = installer.prepare_marketplace(*arguments)
    edited = marketplace / "plugins/cordis/.mcp.json"
    edited.write_text('{"operator":"preserve before replacement"}')
    installer.prepare_marketplace(*arguments)
    copies = list((install_dir / "backups").glob("*/plugins/cordis/.mcp.json"))
    assert any(json.loads(path.read_text()).get("operator") for path in copies)
    unowned = tmp_path / "unowned/marketplace"
    unowned.mkdir(parents=True)
    sentinel = unowned / "operator.txt"
    sentinel.write_text("unrelated state")
    with pytest.raises(installer.InstallerError):
        installer.prepare_marketplace(ROOT, unowned.parent, *arguments[2:])
    assert sentinel.read_text() == "unrelated state"


@pytest.mark.parametrize("client", ["codex", "claude"])
def test_native_setup_snapshots_config_and_repeats_only_owned_registration(
    client: str, isolated_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = isolated_home / f".{client}"
    root.mkdir()
    config = root / ("config.toml" if client == "codex" else "settings.json")
    original = 'operator = "retained"\n' if client == "codex" else '{"operator":"retained"}'
    config.write_text(original)
    metadata = (
        ["plugins/config.json", "plugins/marketplaces.json"]
        if client == "codex"
        else ["plugins/known_marketplaces.json", "plugins/installed_plugins.json"]
    )
    for relative in metadata:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{"operator":"retained metadata"}')
    native = executable(tmp_path / "client programs" / client)
    marketplace = tmp_path / "owned marketplace"
    install_dir = tmp_path / "install"
    commands: list[list[str]] = []
    registered = False

    def native_command(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        nonlocal registered
        commands.append(argv)
        # A snapshot must already exist before the first native command can mutate metadata.
        assert any(p.read_text() == original for p in (install_dir / "backups").rglob(config.name))
        assert config.read_text() == original
        assert argv[0] == str(native)
        output: object = {}
        if argv[1:] == ["--version"]:
            return subprocess.CompletedProcess(argv, 0, "client 1.0\n", "")
        if argv[1:4] == ["plugin", "marketplace", "list"]:
            entry = {
                "name": "cordis-setup",
                "path": str(marketplace),
                "marketplaceSource": {"source": str(marketplace)},
            }
            entries = [entry] if registered else []
            output = {"marketplaces": entries} if client == "codex" else entries
        elif argv[1:4] == ["plugin", "marketplace", "add"]:
            assert argv[4] == str(marketplace)
            registered = True
        elif argv[1:3] == ["plugin", "list"]:
            entries = [{"id": "cordis@cordis-setup", "enabled": True}]
            output = {"installed": entries} if client == "codex" else entries
        else:
            assert argv[1:4] == [
                "plugin",
                "add" if client == "codex" else "install",
                "cordis@cordis-setup",
            ]
            if client == "claude":
                assert argv[4:6] == ["--scope", "user"]
        return subprocess.CompletedProcess(argv, 0, json.dumps(output), "")

    monkeypatch.setattr(installer, "run", native_command)
    first = installer.configure_client(client, native, marketplace, install_dir)
    second = installer.configure_client(client, native, marketplace, install_dir)
    assert first["status"] == second["status"] == "configured"
    assert first["backup"] != second["backup"]
    assert (Path(first["backup"]) / config.name).read_text() == original
    for relative in metadata:
        assert (Path(first["backup"]) / relative).read_text() == (root / relative).read_text()
    assert config.read_text() == original
    assert sum(command[1:4] == ["plugin", "marketplace", "add"] for command in commands) == 2


@pytest.mark.parametrize("client", ["codex", "claude"])
def test_existing_foreign_marketplace_prevents_native_mutation(
    client: str, isolated_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    commands: list[list[str]] = []

    def native_command(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(argv)
        entry = {
            "name": "cordis-setup",
            "path": "/someone/else",
            "marketplaceSource": {"source": "/someone/else"},
        }
        document: object = {"marketplaces": [entry]} if client == "codex" else [entry]
        return subprocess.CompletedProcess(argv, 0, json.dumps(document), "")

    monkeypatch.setattr(installer, "run", native_command)
    with pytest.raises(installer.InstallerError, match="another source"):
        installer.configure_client(client, Path("/client"), tmp_path / "ours", tmp_path / "install")
    assert len(commands) == 1
    assert commands[0][1:4] == ["plugin", "marketplace", "list"]


def test_native_command_failure_does_not_expose_output(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "operator-token-must-not-be-logged"

    def failed(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, 7, secret, secret)

    monkeypatch.setattr(installer.subprocess, "run", failed)
    with pytest.raises(installer.InstallerError) as caught:
        installer.run(["client", "plugin", "list"])
    assert "exit 7" in str(caught.value)
    assert secret not in str(caught.value)


@pytest.mark.parametrize("client", ["codex", "claude"])
def test_unsupported_native_install_listing_has_actionable_failure(
    client: str, isolated_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def native_command(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if argv[1:] == ["--version"]:
            return subprocess.CompletedProcess(argv, 0, "client 1.0\n", "")
        if argv[1:4] == ["plugin", "marketplace", "list"]:
            document: object = {"marketplaces": []} if client == "codex" else []
        else:
            document = {"installed": [None]} if client == "codex" else [None]
        return subprocess.CompletedProcess(argv, 0, json.dumps(document), "")

    monkeypatch.setattr(installer, "run", native_command)
    with pytest.raises(installer.InstallerError):
        installer.configure_client(client, Path("/client"), tmp_path / "ours", tmp_path / "install")


def test_failed_client_does_not_prevent_independent_client_setup(
    isolated_home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(installer, "detect_client", lambda name, *args: Path(f"/clients/{name}"))
    monkeypatch.setattr(
        installer, "install_runtime", lambda source, path: installer.runtime_python(path)
    )
    monkeypatch.setattr(
        installer, "verify_runtime", lambda *args: {"status": "ready", "model_calls": 0}
    )
    monkeypatch.setattr(installer, "diagnose_gateway", lambda *args: {"servers": []})
    monkeypatch.setattr(installer, "stack_configuration", lambda *args: {"status": "unavailable"})

    def configure(name: str, *args: object) -> dict[str, str]:
        calls.append(name)
        if name == "codex":
            raise installer.InstallerError("unsupported Codex plugin command")
        return {"status": "configured"}

    monkeypatch.setattr(installer, "configure_client", configure)
    install_dir = tmp_path / "install"
    result = installer.main(["--install-dir", str(install_dir), "--client", "both"], source=ROOT)
    status = json.loads((install_dir / "status.json").read_text())
    assert result == 1
    assert calls == ["codex", "claude"]
    assert status["clients"]["codex"]["status"] == "failed"
    assert status["clients"]["claude"]["status"] == "configured"
    assert status["runtime"]["model_calls"] == 0
    assert json.loads(capsys.readouterr().out)["status"] == "failed"


@pytest.mark.parametrize(
    ("selection", "exit_code"),
    [([], 0), (["--client", "codex"], 1), (["--codex", "/missing/codex"], 1)],
)
def test_missing_clients_are_partial_unless_explicitly_requested(
    selection: list[str],
    exit_code: int,
    isolated_home: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(installer, "detect_client", lambda *args: None)
    monkeypatch.setattr(
        installer, "install_runtime", lambda source, path: installer.runtime_python(path)
    )
    monkeypatch.setattr(installer, "verify_runtime", lambda *args: {"status": "ready"})
    monkeypatch.setattr(installer, "diagnose_gateway", lambda *args: {"servers": []})
    monkeypatch.setattr(installer, "stack_configuration", lambda *args: {"status": "unavailable"})
    install_dir = tmp_path / "install"
    result = installer.main(["--install-dir", str(install_dir), *selection], source=ROOT)
    status = json.loads((install_dir / "status.json").read_text())
    assert result == exit_code
    assert status["status"] == ("failed" if exit_code else "partial")
    assert status["clients"]["codex"]["status"] == "missing"


def test_main_rejects_bad_gateway_before_installation(
    isolated_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("invalid explicit input reached setup")

    monkeypatch.setattr(installer, "install_runtime", unexpected)
    monkeypatch.setattr(installer, "run", unexpected)
    install_dir = tmp_path / "not created"
    assert (
        installer.main(
            ["--install-dir", str(install_dir), "--gateway-url", "http://remote.example/mcp"],
            source=ROOT,
        )
        == 1
    )
    assert not install_dir.exists()


@pytest.mark.parametrize("with_stack", [False, True])
def test_optional_stack_delegates_only_explicit_startup_and_preserves_sources(
    with_stack: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stack = tmp_path / "mcp stack"
    config = stack / "config/stack.yaml"
    config.parent.mkdir(parents=True)
    config.write_text("operator-controlled-config")
    pin = stack / "mcp-one-source-pin.json"
    pin.write_text('{"revision":"immutable"}')
    executable(stack / ".venv/bin/python")
    commands: list[list[str]] = []
    monkeypatch.setattr(installer.shutil, "which", lambda name: f"/tools/{name}")
    readiness = iter([False, True] if with_stack else [False])
    monkeypatch.setattr(installer, "gateway_ready", lambda url: next(readiness))

    def command(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        commands.append(argv)
        output = {"url": "http://127.0.0.1:8765/mcp", "token_env": None}
        return subprocess.CompletedProcess(argv, 0, json.dumps(output), "")

    monkeypatch.setattr(installer, "run", command)
    status = installer.stack_configuration(stack, with_stack)
    assert status["status"] == ("ready" if with_stack else "pending")
    make_commands = [argv for argv in commands if argv[0] == "make"]
    assert make_commands == ([["make", "bootstrap"], ["make", "up"]] if with_stack else [])
    assert (["docker", "compose", "version"] in commands) is with_stack
    assert config.read_text() == "operator-controlled-config"
    assert json.loads(pin.read_text()) == {"revision": "immutable"}


@pytest.mark.parametrize("missing", ["make", "git", "docker"])
def test_explicit_stack_requires_prerequisites_before_commands(
    missing: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "config/stack.yaml"
    config.parent.mkdir()
    config.write_text("preserved")
    monkeypatch.setattr(
        installer.shutil, "which", lambda name: None if name == missing else f"/bin/{name}"
    )

    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("Stack mutated before prerequisites were checked")

    monkeypatch.setattr(installer, "run", unexpected)
    with pytest.raises(installer.InstallerError, match=missing):
        installer.stack_configuration(tmp_path, True)
    assert config.read_text() == "preserved"


@pytest.mark.parametrize("mode", ["--dry-run", "--check"])
def test_read_only_modes_do_not_bootstrap_or_create_files(
    mode: str, isolated_home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected(*args: object, **kwargs: object) -> None:
        pytest.fail("read-only mode attempted installation or a client command")

    monkeypatch.setattr(installer, "run", unexpected)
    monkeypatch.setattr(installer, "install_runtime", unexpected)
    install_dir = tmp_path / "must remain absent"
    installer.main(
        [mode, "--install-dir", str(install_dir), "--project-dir", str(tmp_path)], source=ROOT
    )
    assert not install_dir.exists()
    assert sorted(path.relative_to(isolated_home) for path in isolated_home.rglob("*")) == []


def test_bootstrap_help_works_without_site_packages(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-S", str(ROOT / "install.py"), "--help"],
        cwd=tmp_path,
        env={"PATH": os.defpath},
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--with-stack" in result.stdout
    assert "--install-dir" in result.stdout


@pytest.mark.parametrize("mode", ["--dry-run", "--check"])
def test_bootstrap_read_only_modes_skip_installation(
    mode: str, isolated_home: Path, tmp_path: Path
) -> None:
    install_dir = tmp_path / "no runtime"
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            str(ROOT / "install.py"),
            mode,
            "--install-dir",
            str(install_dir),
            "--project-dir",
            str(tmp_path),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode in (0, 1), result.stderr
    assert "Traceback" not in result.stderr
    assert not install_dir.exists()
    assert list(isolated_home.iterdir()) == []
