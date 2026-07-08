from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
RELEASE_DIR = ROOT / "release"
PYINSTALLER_DIST = RELEASE_DIR / "dist"
PYINSTALLER_BUILD = RELEASE_DIR / "build" / "pyinstaller"
PYINSTALLER_CONFIG = RELEASE_DIR / "build" / "pyinstaller-config"
APP_NAME = "Local Data Toolbench"
SLUG = "Local-Data-Toolbench"


def run(command: list[str], *, cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    print(f"$ {' '.join(command)}")
    subprocess.run(command, cwd=cwd, env=env, check=True)


def frontend_version() -> str:
    package_json = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
    return str(package_json["version"])


def platform_label() -> str:
    system = platform.system()
    machine = platform.machine().lower()
    if system == "Darwin":
        return "macOS-arm64" if machine in {"arm64", "aarch64"} else "macOS-x64"
    if system == "Windows":
        return "Windows-x64" if "64" in machine or machine in {"amd64", "x86_64"} else "Windows"
    return f"{system}-{machine}"


def ensure_pyinstaller() -> None:
    try:
        run([sys.executable, "-m", "PyInstaller", "--version"])
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            "PyInstaller is not installed. Run `pip install -r backend/requirements.txt` "
            "inside your release Python environment, then retry."
        ) from exc


def build_frontend(version: str, manifest_url: str | None) -> None:
    env = os.environ.copy()
    env["VITE_APP_VERSION"] = version
    if manifest_url:
        env["VITE_UPDATE_MANIFEST_URL"] = manifest_url
    run(["npm", "run", "build"], cwd=FRONTEND, env=env)


def build_desktop_app() -> None:
    RELEASE_DIR.mkdir(exist_ok=True)
    env = os.environ.copy()
    env["PYINSTALLER_CONFIG_DIR"] = str(PYINSTALLER_CONFIG)
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--clean",
            "--noconfirm",
            "--distpath",
            str(PYINSTALLER_DIST),
            "--workpath",
            str(PYINSTALLER_BUILD),
            str(ROOT / "packaging" / "local_data_toolbench.spec"),
        ],
        env=env,
    )


def built_app_path() -> Path:
    if platform.system() == "Darwin":
        return PYINSTALLER_DIST / f"{APP_NAME}.app"
    if platform.system() == "Windows":
        return PYINSTALLER_DIST / APP_NAME
    return PYINSTALLER_DIST / APP_NAME


def zip_artifact(version: str, app_path: Path) -> Path:
    label = platform_label()
    archive_base = RELEASE_DIR / f"{SLUG}-{version}-{label}"
    archive_path = Path(f"{archive_base}.zip")
    if archive_path.exists():
        archive_path.unlink()

    if platform.system() == "Darwin":
        shutil.make_archive(str(archive_base), "zip", root_dir=app_path.parent, base_dir=app_path.name)
    else:
        shutil.make_archive(str(archive_base), "zip", root_dir=app_path.parent, base_dir=app_path.name)
    return archive_path


def create_dmg(version: str, app_path: Path) -> Path | None:
    if platform.system() != "Darwin" or shutil.which("hdiutil") is None:
        return None

    dmg_path = RELEASE_DIR / f"{SLUG}-{version}-{platform_label()}.dmg"
    staging = RELEASE_DIR / "dmg-staging"
    try:
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)

        shutil.copytree(app_path, staging / app_path.name, symlinks=True)
        applications_link = staging / "Applications"
        if not applications_link.exists():
            applications_link.symlink_to("/Applications")
        if dmg_path.exists():
            dmg_path.unlink()

        run(
            [
                "hdiutil",
                "create",
                "-volname",
                APP_NAME,
                "-srcfolder",
                str(staging),
                "-ov",
                "-format",
                "UDZO",
                str(dmg_path),
            ]
        )
        return dmg_path
    except subprocess.CalledProcessError:
        print("DMG creation failed. The zip artifact is still ready for release.")
        return None
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a GitHub Release artifact.")
    parser.add_argument("--version", default=frontend_version(), help="Release version.")
    parser.add_argument(
        "--update-manifest-url",
        default=None,
        help="URL baked into the frontend for update checks.",
    )
    parser.add_argument(
        "--skip-frontend-build",
        action="store_true",
        help="Reuse the existing frontend/dist directory.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    ensure_pyinstaller()

    if not args.skip_frontend_build:
        build_frontend(args.version, args.update_manifest_url)

    if not (FRONTEND / "dist" / "index.html").exists():
        raise SystemExit("frontend/dist/index.html was not found. Build the frontend first.")

    build_desktop_app()
    app_path = built_app_path()
    if not app_path.exists():
        raise SystemExit(f"Expected app output was not found: {app_path}")

    zip_path = zip_artifact(args.version, app_path)
    dmg_path = create_dmg(args.version, app_path)

    print("\nRelease artifacts:")
    print(f"- {zip_path.relative_to(ROOT)}")
    if dmg_path:
        print(f"- {dmg_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
