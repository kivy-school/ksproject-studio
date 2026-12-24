# KSProject Studio

Desktop studio GUI (built with Kivy & CarbonKivy) for configuring, signing, building, and running `ksproject` applications across **Android**, **iOS**, **macOS**, and **Windows**.

## Features

- **Project Overview & Raw TOML Editor** — open existing projects, scaffold new ones with `ksproject init`, toggle/enable platforms, edit shared `[project]` / `[tool.kivy-school]` metadata, and validate/apply raw `pyproject.toml` directly (`Ctrl+S` to save).
- **Android** — full `[tool.kivy-school.android]` editor (`General`, `Branding` with live icon/presplash preview, `Permissions` with AOSP fetch + offline fallback, `Services` add/edit/delete modal, `Extras` for Gradle deps/plugins/meta-data/include_files), plus APK/AAB/AAR builds, template generation, Play Store workflow creation, APK/AAB signing, keystore generation, device/AVD listing & run, and SDK/NDK/emulator path checks.
- **Apple (iOS & macOS)** — full `[tool.kivy-school.ios]` and `[tool.kivy-school.macos]` editors (`bundle_id`, deployment targets, team ID, archs, permissions, frameworks, `info_plist`, `entitlements`, hooks), plus iOS/Sim/macOS/All builds, App Store Connect archives/uploads, GitHub Actions workflow generation, device/simulator listing & run, and Open in Xcode.
- **Windows (MSVC & CarbonInstaller)** — full `[tool.kivy-school.windows]` editor (`python_version`, `publisher`, `icon`, `byte_compile_python`, `include_tkinter`, `require_admin`, `installer_path`, `include_files`, Authenticode signing fields), plus `standalone` / `directory` / `payload` builds, CarbonInstaller setup EXE builds, and `run`.
- **Environment & Secrets (`.env`)** — preserves comments and unrelated keys while editing Android keystore vars, Windows `KSP_SIGN_*` vars, and Apple `ASC_*` vars.
- **Live Build Console** — collapsible bottom drawer streaming `ksproject` output in real time with status badge, Stop, Copy, and Clear (redacts keystore passwords).

## Install & Run

```bash
uv sync
uv run ksproject-studio                 # auto-loads cwd/pyproject.toml if present
uv run ksproject-studio path/to/my-app  # open a specific project
```

## Development

```bash
# Hot reload
uv run python src/ksproject_studio/app_hotreload.py

# Unit tests
uv run python -m unittest discover -s tests -v
```
