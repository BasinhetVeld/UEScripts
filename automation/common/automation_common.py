from pathlib import Path
import configparser
import ctypes
import json


PROJECT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "project.config"

def get_project_root() -> Path:
    return Path(__file__).resolve().parents[3]

def find_uproject(project_root: Path) -> Path:
    uproject_files = list(project_root.glob("*.uproject"))
    if not uproject_files:
        raise RuntimeError(f"No .uproject file found in project root: {project_root}")
    return uproject_files[0]

def _load_project_config() -> configparser.ConfigParser:
    config = configparser.ConfigParser()
    try:
        with PROJECT_CONFIG_PATH.open() as config_file:
            config.read_file(config_file)
    except (OSError, UnicodeError, configparser.Error) as exc:
        raise RuntimeError(f"Could not read {PROJECT_CONFIG_PATH}: {exc}") from exc
    return config


def _legacy_ue_root(config: configparser.ConfigParser) -> Path:
    try:
        return Path(config["Paths"]["ue_root"])
    except (KeyError, configparser.Error) as exc:
        raise RuntimeError("Could not read 'ue_root' from [Paths] in project.config") from exc


def load_ue_root() -> Path:
    ue_root = _legacy_ue_root(_load_project_config())
    if not ue_root.exists():
        raise RuntimeError(f"ue_root path does not exist: {ue_root}")

    return ue_root


def load_ue_installs() -> dict[str, Path]:
    config = _load_project_config()
    if not config.has_section("UnrealEngine"):
        return {"Default Unreal Engine": _legacy_ue_root(config)}

    setting = "[UnrealEngine] installs in project.config"
    raw_installs = config.get("UnrealEngine", "installs", raw=True, fallback="")
    try:
        entries = json.loads(raw_installs)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{setting} must be a JSON list of [name, path] pairs: {exc}") from exc

    if not isinstance(entries, list) or not entries:
        raise RuntimeError(f"{setting} must be a non-empty list of [name, path] pairs.")

    installs: dict[str, Path] = {}
    for index, entry in enumerate(entries, start=1):
        if (
            not isinstance(entry, list)
            or len(entry) != 2
            or not all(isinstance(value, str) and value.strip() for value in entry)
        ):
            raise RuntimeError(f"Entry {index} in {setting} must contain a name and a path.")
        name, path = (value.strip() for value in entry)
        if name in installs:
            raise RuntimeError(f"Duplicate engine name {name!r} in {setting}.")
        installs[name] = PROJECT_CONFIG_PATH.parent / path

    return installs

def bring_console_to_front():
    kernel32 = ctypes.WinDLL('kernel32')
    user32 = ctypes.WinDLL('user32')

    hWnd = kernel32.GetConsoleWindow()
    if hWnd:
        user32.ShowWindow(hWnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hWnd)
