"""Pure-Python schema and round-trip TOML serialization for ksproject configs."""

from __future__ import annotations

import argparse
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_API = 36
DEFAULT_MIN_API = 24
DEFAULT_SDK = "36"
DEFAULT_NDK = "28c"
DEFAULT_NDK_API = 24
DEFAULT_IOS_MIN = "15.6"
DEFAULT_MACOS_MIN = "11.5"
DEFAULT_WIN_PYTHON = "3.13.5"
DEFAULT_TIMESTAMP_URL = "http://timestamp.digicert.com"


def resolve_module_name(name: str) -> str:
    return (
        name.lower()
        .replace("-", "_")
        .replace(".", "_")
        .replace(" ", "_")
        .strip("_")
        or "app"
    )


def parse_list_text(text: str) -> list[str]:
    """Parse newline- or comma-separated strings into a cleaned list."""
    out: list[str] = []
    for raw_line in text.splitlines():
        for part in raw_line.split(","):
            item = part.strip()
            if item and item not in out:
                out.append(item)
    return out


def format_list_text(items: list[str]) -> str:
    return "\n".join(str(x) for x in items if str(x).strip())


def parse_include_files(raw: Any) -> list[tuple[str, list[str]]]:
    """Parse ``include_files`` from TOML into ``[(dest, [sources...])]``."""
    result: list[tuple[str, list[str]]] = []
    if not isinstance(raw, (list, tuple)):
        return result
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            dest = str(item[0]).strip()
            if not dest:
                continue
            if len(item) == 2 and isinstance(item[1], (list, tuple)):
                sources = [str(x).strip() for x in item[1] if str(x).strip()]
            else:
                sources = [str(x).strip() for x in item[1:] if str(x).strip()]
            if sources:
                result.append((dest, sources))
    return result


def format_include_files_text(items: list[tuple[str, list[str]]]) -> str:
    lines: list[str] = []
    for dest, sources in items:
        if dest and sources:
            lines.append(f"{dest} = {', '.join(sources)}")
    return "\n".join(lines)


def parse_include_files_text(text: str) -> list[tuple[str, list[str]]]:
    items: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        dest, rhs = stripped.split("=", 1)
        dest = dest.strip()
        sources = [s.strip() for s in rhs.split(",") if s.strip()]
        if dest and sources:
            items.append((dest, sources))
    return items


def _coerce_scalar(raw: str) -> Any:
    val = raw.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        return val[1:-1]
    lower = val.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        return val


def format_kv_text(mapping: dict[str, Any] | None) -> str:
    if not mapping:
        return ""
    lines: list[str] = []
    for k, v in mapping.items():
        if isinstance(v, bool):
            val_str = "true" if v else "false"
        elif isinstance(v, (int, float)):
            val_str = str(v)
        else:
            val_str = str(v)
        lines.append(f"{k} = {val_str}")
    return "\n".join(lines)


def parse_kv_text(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, raw_val = stripped.split("=", 1)
        key = key.strip().strip('"').strip("'")
        if key:
            out[key] = _coerce_scalar(raw_val)
    return out


def _opt_str(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s == "None" else s


def _opt_int(val: Any, default: int | None = None) -> int | None:
    if val is None or val == "":
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _clean_section(d: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for k, v in d.items():
        if v is None:
            continue
        if isinstance(v, str) and v == "":
            continue
        cleaned[k] = v
    return cleaned


@dataclass
class ServiceSpec:
    name: str = ""
    entrypoint: str = ""
    start_type: str = "START_NOT_STICKY"
    foreground: bool = False
    foreground_service_type: str = ""
    notification_title: str = ""
    notification_text: str = ""
    notification_icon: str = "stat_notify_sync"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ServiceSpec":
        return cls(
            name=_opt_str(data.get("name")),
            entrypoint=_opt_str(data.get("entrypoint")),
            start_type=_opt_str(data.get("start_type")) or "START_NOT_STICKY",
            foreground=bool(data.get("foreground", False)),
            foreground_service_type=_opt_str(data.get("foreground_service_type")),
            notification_title=_opt_str(data.get("notification_title")),
            notification_text=_opt_str(data.get("notification_text")),
            notification_icon=_opt_str(data.get("notification_icon")) or "stat_notify_sync",
        )

    def to_dict(self) -> dict[str, Any]:
        return _clean_section(
            {
                "name": self.name.strip(),
                "start_type": self.start_type or "START_NOT_STICKY",
                "entrypoint": self.entrypoint.strip(),
                "foreground": bool(self.foreground),
                "foreground_service_type": self.foreground_service_type.strip() or None,
                "notification_title": self.notification_title.strip() or None,
                "notification_text": self.notification_text.strip() or None,
                "notification_icon": self.notification_icon.strip() or None,
            }
        )


@dataclass
class AndroidConfig:
    enabled: bool = False
    package_name: str = ""
    version_name: str = "1.0"
    version_code: int = 1
    archs: list[str] = field(default_factory=lambda: ["arm64-v8a"])
    api: int | None = DEFAULT_API
    min_api: int | None = DEFAULT_MIN_API
    sdk: str = DEFAULT_SDK
    ndk: str = DEFAULT_NDK
    ndk_api: int | None = DEFAULT_NDK_API
    universal_apk: bool = True
    byte_compile_python: bool = True
    global_tools: bool = True
    global_tools_path: str = ""
    sdk_path: str = ""
    ndk_path: str = ""
    java_path: str = ""
    icon: str = ""
    presplash: str = ""
    presplash_color: str = "#FFFFFF"
    presplash_lottie: str = ""
    permissions: list[str] = field(default_factory=list)
    gradle_dependencies: list[str] = field(default_factory=list)
    gradle_plugins: list[str] = field(default_factory=list)
    meta_data: dict[str, str] = field(default_factory=dict)
    include_files: list[tuple[str, list[str]]] = field(default_factory=list)
    services: list[ServiceSpec] = field(default_factory=list)
    pre_build: str = ""
    post_build: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, module_name: str = "app") -> "AndroidConfig":
        if not isinstance(data, dict):
            return cls(enabled=False, package_name=f"org.example.{module_name}")
        return cls(
            enabled=True,
            package_name=_opt_str(data.get("package_name")) or f"org.example.{module_name}",
            version_name=_opt_str(data.get("version_name")) or "1.0",
            version_code=_opt_int(data.get("version_code"), 1) or 1,
            archs=[str(a) for a in (data.get("archs") or ["arm64-v8a"])],
            api=_opt_int(data.get("api"), DEFAULT_API),
            min_api=_opt_int(data.get("min_api"), DEFAULT_MIN_API),
            sdk=_opt_str(data.get("sdk")) or DEFAULT_SDK,
            ndk=_opt_str(data.get("ndk")) or DEFAULT_NDK,
            ndk_api=_opt_int(data.get("ndk_api"), DEFAULT_NDK_API),
            universal_apk=bool(data.get("universal_apk", True)),
            byte_compile_python=bool(data.get("byte_compile_python", True)),
            global_tools=bool(data.get("global_tools", False)),
            global_tools_path=_opt_str(data.get("global_tools_path")),
            sdk_path=_opt_str(data.get("sdk_path")),
            ndk_path=_opt_str(data.get("ndk_path")),
            java_path=_opt_str(data.get("java_path")),
            icon=_opt_str(data.get("icon")),
            presplash=_opt_str(data.get("presplash")),
            presplash_color=_opt_str(data.get("presplash_color")) or "#FFFFFF",
            presplash_lottie=_opt_str(data.get("presplash_lottie")),
            permissions=[str(p) for p in (data.get("permissions") or [])],
            gradle_dependencies=[str(d) for d in (data.get("gradle_dependencies") or [])],
            gradle_plugins=[str(p) for p in (data.get("gradle_plugins") or [])],
            meta_data={str(k): str(v) for k, v in (data.get("meta_data") or {}).items()},
            include_files=parse_include_files(data.get("include_files")),
            services=[
                ServiceSpec.from_dict(s)
                for s in (data.get("services") or [])
                if isinstance(s, dict)
            ],
            pre_build=_opt_str(data.get("pre_build")),
            post_build=_opt_str(data.get("post_build")),
        )

    def to_dict(self, existing: dict[str, Any] | None = None) -> dict[str, Any]:
        out = dict(existing) if isinstance(existing, dict) else {}
        managed_keys = (
            "package_name",
            "version_name",
            "version_code",
            "archs",
            "api",
            "min_api",
            "sdk",
            "ndk",
            "ndk_api",
            "universal_apk",
            "byte_compile_python",
            "global_tools",
            "global_tools_path",
            "sdk_path",
            "ndk_path",
            "java_path",
            "icon",
            "presplash",
            "presplash_color",
            "presplash_lottie",
            "permissions",
            "gradle_dependencies",
            "gradle_plugins",
            "meta_data",
            "include_files",
            "services",
            "pre_build",
            "post_build",
        )
        for k in managed_keys:
            out.pop(k, None)

        values: dict[str, Any] = {
            "package_name": self.package_name.strip(),
            "version_name": self.version_name.strip() or None,
            "version_code": int(self.version_code) if self.version_code else 1,
            "archs": list(self.archs) if self.archs else ["arm64-v8a"],
            "api": int(self.api) if self.api is not None else None,
            "min_api": int(self.min_api) if self.min_api is not None else None,
            "sdk": self.sdk.strip() or None,
            "ndk": self.ndk.strip() or None,
            "ndk_api": int(self.ndk_api) if self.ndk_api is not None else None,
            "universal_apk": bool(self.universal_apk),
            "byte_compile_python": bool(self.byte_compile_python),
            "global_tools": bool(self.global_tools),
            "global_tools_path": self.global_tools_path.strip() or None,
            "sdk_path": self.sdk_path.strip() or None,
            "ndk_path": self.ndk_path.strip() or None,
            "java_path": self.java_path.strip() or None,
            "icon": self.icon.strip() or None,
            "presplash": self.presplash.strip() or None,
            "presplash_color": self.presplash_color.strip() or None,
            "presplash_lottie": self.presplash_lottie.strip() or None,
            "permissions": list(self.permissions) if self.permissions else None,
            "gradle_dependencies": list(self.gradle_dependencies) if self.gradle_dependencies else None,
            "gradle_plugins": list(self.gradle_plugins) if self.gradle_plugins else None,
            "meta_data": dict(self.meta_data) if self.meta_data else None,
            "include_files": (
                [[dest, *sources] for dest, sources in self.include_files]
                if self.include_files
                else None
            ),
            "services": (
                [s.to_dict() for s in self.services if s.name.strip()]
                if self.services
                else None
            ),
            "pre_build": self.pre_build.strip() or None,
            "post_build": self.post_build.strip() or None,
        }
        out.update(_clean_section(values))
        return out


@dataclass
class IosConfig:
    enabled: bool = False
    bundle_id: str = ""
    minimum_deployment: str = DEFAULT_IOS_MIN
    developer_team: str = ""
    permissions: list[str] = field(default_factory=list)
    frameworks: list[str] = field(default_factory=list)
    site_frameworks: list[str] = field(default_factory=list)
    info_plist: dict[str, Any] = field(default_factory=dict)
    entitlements: dict[str, Any] = field(default_factory=dict)
    pre_build: str = ""
    post_build: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, module_name: str = "app") -> "IosConfig":
        if not isinstance(data, dict):
            return cls(enabled=False, bundle_id=f"org.example.{module_name}")
        return cls(
            enabled=True,
            bundle_id=_opt_str(data.get("bundle_id")) or f"org.example.{module_name}",
            minimum_deployment=_opt_str(data.get("minimum_deployment")) or DEFAULT_IOS_MIN,
            developer_team=_opt_str(data.get("developer_team")),
            permissions=[str(p) for p in (data.get("permissions") or [])],
            frameworks=[str(f) for f in (data.get("frameworks") or [])],
            site_frameworks=[str(f) for f in (data.get("site_frameworks") or [])],
            info_plist=dict(data.get("info_plist") or {}),
            entitlements=dict(data.get("entitlements") or {}),
            pre_build=_opt_str(data.get("pre_build")),
            post_build=_opt_str(data.get("post_build")),
        )

    def to_dict(self, existing: dict[str, Any] | None = None) -> dict[str, Any]:
        out = dict(existing) if isinstance(existing, dict) else {}
        for k in (
            "bundle_id",
            "minimum_deployment",
            "developer_team",
            "permissions",
            "frameworks",
            "site_frameworks",
            "info_plist",
            "entitlements",
            "pre_build",
            "post_build",
        ):
            out.pop(k, None)
        out.update(
            _clean_section(
                {
                    "bundle_id": self.bundle_id.strip(),
                    "minimum_deployment": self.minimum_deployment.strip() or None,
                    "developer_team": self.developer_team.strip() or None,
                    "permissions": list(self.permissions) if self.permissions else None,
                    "frameworks": list(self.frameworks) if self.frameworks else None,
                    "site_frameworks": list(self.site_frameworks) if self.site_frameworks else None,
                    "info_plist": dict(self.info_plist) if self.info_plist else None,
                    "entitlements": dict(self.entitlements) if self.entitlements else None,
                    "pre_build": self.pre_build.strip() or None,
                    "post_build": self.post_build.strip() or None,
                }
            )
        )
        return out


@dataclass
class MacosConfig:
    enabled: bool = False
    bundle_id: str = ""
    minimum_deployment: str = DEFAULT_MACOS_MIN
    developer_team: str = ""
    archs: list[str] = field(default_factory=lambda: ["arm64", "x86_64"])
    info_plist: dict[str, Any] = field(default_factory=dict)
    entitlements: dict[str, Any] = field(default_factory=dict)
    pre_build: str = ""
    post_build: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, module_name: str = "app") -> "MacosConfig":
        if not isinstance(data, dict):
            return cls(enabled=False, bundle_id=f"org.example.{module_name}")
        return cls(
            enabled=True,
            bundle_id=_opt_str(data.get("bundle_id")) or f"org.example.{module_name}",
            minimum_deployment=_opt_str(data.get("minimum_deployment")) or DEFAULT_MACOS_MIN,
            developer_team=_opt_str(data.get("developer_team")),
            archs=[str(a) for a in (data.get("archs") or ["arm64", "x86_64"])],
            info_plist=dict(data.get("info_plist") or {}),
            entitlements=dict(data.get("entitlements") or {}),
            pre_build=_opt_str(data.get("pre_build")),
            post_build=_opt_str(data.get("post_build")),
        )

    def to_dict(self, existing: dict[str, Any] | None = None) -> dict[str, Any]:
        out = dict(existing) if isinstance(existing, dict) else {}
        for k in (
            "bundle_id",
            "minimum_deployment",
            "developer_team",
            "archs",
            "info_plist",
            "entitlements",
            "pre_build",
            "post_build",
        ):
            out.pop(k, None)
        out.update(
            _clean_section(
                {
                    "bundle_id": self.bundle_id.strip(),
                    "minimum_deployment": self.minimum_deployment.strip() or None,
                    "developer_team": self.developer_team.strip() or None,
                    "archs": list(self.archs) if self.archs else ["arm64", "x86_64"],
                    "info_plist": dict(self.info_plist) if self.info_plist else None,
                    "entitlements": dict(self.entitlements) if self.entitlements else None,
                    "pre_build": self.pre_build.strip() or None,
                    "post_build": self.post_build.strip() or None,
                }
            )
        )
        return out


@dataclass
class WindowsConfig:
    enabled: bool = False
    python_version: str = DEFAULT_WIN_PYTHON
    icon: str = ""
    publisher: str = ""
    byte_compile_python: bool = True
    include_tkinter: bool = False
    require_admin: bool = False
    installer_path: str = ""
    include_files: list[tuple[str, list[str]]] = field(default_factory=list)
    sign_cert_thumbprint: str = ""
    sign_cert_file: str = ""
    sign_subject_name: str = ""
    sign_timestamp_url: str = DEFAULT_TIMESTAMP_URL
    sign_password_env: str = ""
    pre_build: str = ""
    post_build: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "WindowsConfig":
        if not isinstance(data, dict):
            return cls(enabled=False)
        return cls(
            enabled=True,
            python_version=_opt_str(data.get("python_version")) or DEFAULT_WIN_PYTHON,
            icon=_opt_str(data.get("icon")),
            publisher=_opt_str(data.get("publisher")),
            byte_compile_python=bool(data.get("byte_compile_python", True)),
            include_tkinter=bool(data.get("include_tkinter", False)),
            require_admin=bool(data.get("require_admin", False)),
            installer_path=_opt_str(data.get("installer_path")),
            include_files=parse_include_files(data.get("include_files")),
            sign_cert_thumbprint=_opt_str(data.get("sign_cert_thumbprint")),
            sign_cert_file=_opt_str(data.get("sign_cert_file")),
            sign_subject_name=_opt_str(data.get("sign_subject_name")),
            sign_timestamp_url=_opt_str(data.get("sign_timestamp_url")) or DEFAULT_TIMESTAMP_URL,
            sign_password_env=_opt_str(data.get("sign_password_env")),
            pre_build=_opt_str(data.get("pre_build")),
            post_build=_opt_str(data.get("post_build")),
        )

    def to_dict(self, existing: dict[str, Any] | None = None) -> dict[str, Any]:
        out = dict(existing) if isinstance(existing, dict) else {}
        for k in (
            "python_version",
            "icon",
            "publisher",
            "byte_compile_python",
            "include_tkinter",
            "require_admin",
            "installer_path",
            "include_files",
            "sign_cert_thumbprint",
            "sign_cert_file",
            "sign_subject_name",
            "sign_timestamp_url",
            "sign_password_env",
            "pre_build",
            "post_build",
        ):
            out.pop(k, None)
        ts_url = self.sign_timestamp_url.strip()
        out.update(
            _clean_section(
                {
                    "python_version": self.python_version.strip() or DEFAULT_WIN_PYTHON,
                    "icon": self.icon.strip() or None,
                    "publisher": self.publisher.strip() or None,
                    "byte_compile_python": bool(self.byte_compile_python),
                    "include_tkinter": bool(self.include_tkinter),
                    "require_admin": bool(self.require_admin),
                    "installer_path": self.installer_path.strip() or None,
                    "include_files": (
                        [[dest, list(sources)] for dest, sources in self.include_files]
                        if self.include_files
                        else None
                    ),
                    "sign_cert_thumbprint": self.sign_cert_thumbprint.strip() or None,
                    "sign_cert_file": self.sign_cert_file.strip() or None,
                    "sign_subject_name": self.sign_subject_name.strip() or None,
                    "sign_timestamp_url": (
                        ts_url if (ts_url and ts_url != DEFAULT_TIMESTAMP_URL) else None
                    ),
                    "sign_password_env": self.sign_password_env.strip() or None,
                    "pre_build": self.pre_build.strip() or None,
                    "post_build": self.post_build.strip() or None,
                }
            )
        )
        return out


@dataclass
class ProjectConfig:
    project_name: str = ""
    project_version: str = "0.1.0"
    project_description: str = ""
    requires_python: str = ">=3.13"
    app_name: str = ""
    bootstrap: str = "kivy"
    android: AndroidConfig = field(default_factory=AndroidConfig)
    ios: IosConfig = field(default_factory=IosConfig)
    macos: MacosConfig = field(default_factory=MacosConfig)
    windows: WindowsConfig = field(default_factory=WindowsConfig)

    @property
    def module_name(self) -> str:
        return resolve_module_name(self.app_name or self.project_name or "app")


def load_project_dict(pyproject_path: Path) -> tuple[dict[str, Any], ProjectConfig]:
    """Load ``pyproject.toml`` into ``(raw_toml_dict, ProjectConfig)``."""
    with Path(pyproject_path).open("rb") as f:
        full = tomllib.load(f)

    proj = full.get("project") if isinstance(full.get("project"), dict) else {}
    ks = (
        full.get("tool", {}).get("kivy-school")
        if isinstance(full.get("tool", {}).get("kivy-school"), dict)
        else {}
    )

    project_name = _opt_str(proj.get("name")) or Path(pyproject_path).parent.name
    app_name = _opt_str(ks.get("app_name")) or project_name
    mod = resolve_module_name(app_name or project_name)

    cfg = ProjectConfig(
        project_name=project_name,
        project_version=_opt_str(proj.get("version")) or "0.1.0",
        project_description=_opt_str(proj.get("description")),
        requires_python=_opt_str(proj.get("requires-python")) or ">=3.13",
        app_name=app_name,
        bootstrap=_opt_str(ks.get("bootstrap")) or "kivy",
        android=AndroidConfig.from_dict(ks.get("android"), module_name=mod),
        ios=IosConfig.from_dict(ks.get("ios"), module_name=mod),
        macos=MacosConfig.from_dict(ks.get("macos"), module_name=mod),
        windows=WindowsConfig.from_dict(ks.get("windows")),
    )
    return full, cfg


def apply_config_to_toml(full_toml: dict[str, Any], cfg: ProjectConfig) -> dict[str, Any]:
    """Apply ``cfg`` onto ``full_toml`` while preserving all unrelated keys."""
    out = dict(full_toml) if isinstance(full_toml, dict) else {}

    proj = dict(out.get("project")) if isinstance(out.get("project"), dict) else {}
    if cfg.project_name.strip():
        proj["name"] = cfg.project_name.strip()
    if cfg.project_version.strip():
        proj["version"] = cfg.project_version.strip()
    proj["description"] = cfg.project_description.strip()
    if cfg.requires_python.strip():
        proj["requires-python"] = cfg.requires_python.strip()
    out["project"] = proj

    tool = dict(out.get("tool")) if isinstance(out.get("tool"), dict) else {}
    existing_ks = (
        dict(tool.get("kivy-school"))
        if isinstance(tool.get("kivy-school"), dict)
        else {}
    )
    existing_ks["app_name"] = cfg.app_name.strip() or cfg.project_name.strip()
    existing_ks["bootstrap"] = cfg.bootstrap.strip() or "kivy"

    if cfg.android.enabled:
        existing_ks["android"] = cfg.android.to_dict(existing_ks.get("android"))
    if cfg.ios.enabled:
        existing_ks["ios"] = cfg.ios.to_dict(existing_ks.get("ios"))
    if cfg.macos.enabled:
        existing_ks["macos"] = cfg.macos.to_dict(existing_ks.get("macos"))
    if cfg.windows.enabled:
        existing_ks["windows"] = cfg.windows.to_dict(existing_ks.get("windows"))

    tool["kivy-school"] = existing_ks
    out["tool"] = tool
    return out


def parse_studio_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ksproject-studio",
        description="Desktop studio GUI for ksproject apps.",
    )
    parser.add_argument(
        "project",
        nargs="?",
        default=None,
        help="Optional project directory containing pyproject.toml",
    )
    ns, _ = parser.parse_known_args(argv)
    return ns
