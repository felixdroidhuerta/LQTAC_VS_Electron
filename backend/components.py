"""Build and install optional local engines for Voice Studio Light."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath


COMPONENTS = {
    "qwen": {
        "name": "Qwen3 Base · OpenVINO CPU",
        "paths": (
            "resources/LQTAC_VS/runtime/.venv_qwen",
            "resources/LQTAC_VS/runtime/models/qwen3-base-openvino",
        ),
        "checks": (
            "resources/LQTAC_VS/runtime/.venv_qwen/Scripts/python.exe",
            "resources/LQTAC_VS/runtime/models/qwen3-base-openvino/openvino_talker_model.xml",
            "resources/LQTAC_VS/runtime/models/qwen3-base-openvino/openvino_talker_model.bin",
            "resources/LQTAC_VS/runtime/models/qwen3-base-openvino/openvino_codec_decoder.xml",
        ),
    },
    "openvoice": {
        "name": "MeloTTS y OpenVoice V2",
        "paths": (
            "resources/LQTAC_VS/runtime/.venv_melo",
            "resources/LQTAC_VS/runtime/openvoice",
        ),
        "checks": (
            "resources/LQTAC_VS/runtime/.venv_melo/Scripts/python.exe",
            "resources/LQTAC_VS/runtime/openvoice/checkpoints_v2/converter/checkpoint.pth",
        ),
    },
    "stt": {
        "name": "Transcripción local",
        "paths": ("data/stt",),
        "checks": (
            "data/stt/bin/Release/whisper-cli.exe",
            "data/stt/models/ggml-small.bin",
        ),
    },
}
MAX_ARCHIVE_INPUT = 1500 * 1024 * 1024
CHUNK = 4 * 1024 * 1024


def default_root() -> Path:
    return Path(__file__).resolve().parents[3]


def manifest_path(root: Path) -> Path:
    return root / "resources" / "app" / "component_manifest.json"


def disk_path(path: Path) -> Path:
    return Path("\\\\?\\" + str(path)) if os.name == "nt" and not str(path).startswith("\\\\?\\") else path


def emit(event: str, **values: object) -> None:
    print(json.dumps({"event": event, **values}, ensure_ascii=False), flush=True)


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(CHUNK), b""):
            sha.update(block)
    return sha.hexdigest()


def component_status(root: Path, manifest: dict | None = None) -> list[dict]:
    available = (manifest or {}).get("components") or {}
    return [
        {
            "id": component_id,
            "name": spec["name"],
            "installed": all((root / relative).is_file() for relative in spec["checks"]),
            "downloadable": bool(available.get(component_id, {}).get("archives")),
            "download_bytes": sum(item["size"] for item in available.get(component_id, {}).get("archives", [])),
        }
        for component_id, spec in COMPONENTS.items()
    ]


def load_manifest(root: Path) -> dict:
    path = manifest_path(root)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def source_files(root: Path, component_id: str) -> list[tuple[Path, Path]]:
    files = []
    for relative in COMPONENTS[component_id]["paths"]:
        source = root / relative
        if not source.is_dir():
            raise FileNotFoundError(f"Falta {source}")
        files.extend((path, path.relative_to(root)) for path in source.rglob("*") if path.is_file() and not path.is_symlink())
    return sorted(files, key=lambda pair: pair[1].as_posix())


def build(root: Path, output: Path, base_url: str, version: str) -> None:
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"La carpeta de paquetes debe estar vacía: {output}")
    output.mkdir(parents=True, exist_ok=True)
    manifest = {"schema": 1, "version": version, "base_url": base_url.rstrip("/") + "/", "components": {}}
    for component_id, spec in COMPONENTS.items():
        files = source_files(root, component_id)
        archives = []
        groups: list[list[tuple[Path, Path]]] = []
        current: list[tuple[Path, Path]] = []
        current_bytes = 0
        for path, relative in files:
            size = path.stat().st_size
            if size > MAX_ARCHIVE_INPUT:
                raise ValueError(f"Un archivo supera 1,5 GiB y necesita una división propia: {relative}")
            if current and current_bytes + size > MAX_ARCHIVE_INPUT:
                groups.append(current)
                current, current_bytes = [], 0
            current.append((path, relative))
            current_bytes += size
        if current:
            groups.append(current)
        for index, group in enumerate(groups, 1):
            archive = output / f"voice-studio-{component_id}-{version}-{index:02d}.zip"
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as packed:
                for path, relative in group:
                    packed.write(path, relative.as_posix())
            with zipfile.ZipFile(archive) as packed:
                bad = packed.testzip()
                if bad:
                    raise RuntimeError(f"Archivo comprimido dañado: {archive.name} / {bad}")
            archives.append({"name": archive.name, "size": archive.stat().st_size, "sha256": digest(archive)})
            emit("built", component=component_id, archive=archive.name, bytes=archive.stat().st_size)
        manifest["components"][component_id] = {"name": spec["name"], "checks": list(spec["checks"]), "archives": archives}
    (output / "component_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    emit("complete", manifest=str(output / "component_manifest.json"))


def package_light(root: Path, output: Path, version: str) -> None:
    output.mkdir(parents=True, exist_ok=True)
    disk_root = disk_path(root)
    target = output / f"Voice_Studio_by_LQTAC_Light_v{version}.zip"
    if target.exists():
        raise FileExistsError(f"El ZIP Light ya existe: {target}")
    omitted = {"outputs", "projects", "voice_samples", "component-downloads", ".component-staging", "__pycache__", ".git", ".venv"}
    def included(path: Path) -> bool:
        parts = [part.lower() for part in path.relative_to(disk_root).parts]
        if any(part in omitted or part.startswith(".env") or ".bak" in part for part in parts):
            return False
        if path.suffix.lower() in {".pyc", ".log"}:
            return False
        if "config" in parts and path.suffix.lower() == ".json" and path.name != "voice_profiles.json":
            return False
        return True
    files = sorted(path for path in disk_root.rglob("*") if path.is_file() and not path.is_symlink() and included(path))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True) as packed:
        for path in files:
            relative = path.relative_to(disk_root).as_posix()
            if relative == "resources/LQTAC_VS/config/voice_profiles.json":
                packed.writestr(root.name + "/" + relative, "{}\n")
            else:
                packed.write(path, root.name + "/" + relative)
    with zipfile.ZipFile(target) as packed:
        bad = packed.testzip()
        if bad:
            raise RuntimeError(f"ZIP Light dañado: {bad}")
    if target.stat().st_size >= 2 * 1024 ** 3:
        raise RuntimeError("El ZIP Light supera el límite de 2 GiB por archivo de GitHub Releases.")
    hashes = {path.name: {"bytes": path.stat().st_size, "sha256": digest(path)}
              for path in sorted(output.glob("*.zip"))}
    (output / "SHA256SUMS_LIGHT.json").write_text(json.dumps(hashes, indent=2) + "\n", encoding="utf-8")
    emit("complete", archive=str(target), bytes=target.stat().st_size, sha256=hashes[target.name]["sha256"])


def valid_archive_name(name: str) -> bool:
    return bool(name) and name == Path(name).name and name.endswith(".zip") and "/" not in name and "\\" not in name


def download_archive(url: str, destination: Path, expected_size: int, expected_sha: str,
                     component_id: str, completed: int, total: int, allow_file: bool) -> None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" and not (allow_file and parsed.scheme == "file"):
        raise ValueError("La descarga de componentes exige HTTPS.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and destination.stat().st_size == expected_size and digest(destination) == expected_sha:
        emit("progress", component=component_id, phase="download", bytes=completed + expected_size, total=total)
        return
    partial = destination.with_suffix(destination.suffix + ".part")
    received = 0
    request = urllib.request.Request(url, headers={"User-Agent": "LQTAC-Voice-Studio-Light/1"})
    with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as output:
        final_scheme = urllib.parse.urlsplit(response.geturl()).scheme
        if final_scheme != "https" and not (allow_file and final_scheme == "file"):
            raise ValueError("La descarga fue redirigida fuera de HTTPS.")
        last_report = 0
        while True:
            block = response.read(CHUNK)
            if not block:
                break
            output.write(block)
            received += len(block)
            if received - last_report >= CHUNK:
                emit("progress", component=component_id, phase="download", bytes=completed + received, total=total)
                last_report = received
    if received != expected_size or digest(partial) != expected_sha:
        raise RuntimeError(f"La descarga de {destination.name} no coincide con su tamaño o SHA-256.")
    partial.replace(destination)
    emit("progress", component=component_id, phase="download", bytes=completed + received, total=total)


def safe_extract(archive: Path, staging: Path, component_id: str) -> None:
    allowed = COMPONENTS[component_id]["paths"]
    disk_staging = disk_path(staging)
    with zipfile.ZipFile(archive) as packed:
        for member in packed.infolist():
            path = PurePosixPath(member.filename)
            if (path.is_absolute() or ".." in path.parts or "\\" in member.filename
                    or not any(member.filename.startswith(prefix + "/") for prefix in allowed)):
                raise ValueError(f"Ruta no admitida en {archive.name}: {member.filename}")
            if member.is_dir():
                continue
            target = disk_staging.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with packed.open(member) as source, target.open("wb") as destination:
                shutil.copyfileobj(source, destination, CHUNK)


def install(root: Path, component_id: str, base_url_override: str | None = None) -> None:
    if component_id not in COMPONENTS:
        raise ValueError("Componente desconocido.")
    manifest = load_manifest(root)
    component = (manifest.get("components") or {}).get(component_id) or {}
    archives = component.get("archives") or []
    if not archives:
        raise RuntimeError("Este paquete todavía no tiene descargas publicadas.")
    if all((root / relative).is_file() for relative in COMPONENTS[component_id]["checks"]):
        emit("complete", component=component_id, installed=True)
        return
    base_url = (base_url_override or manifest.get("base_url") or "").rstrip("/") + "/"
    allow_file = bool(base_url_override)
    total = sum(int(item["size"]) for item in archives)
    downloaded = 0
    downloads = root / "data" / "component-downloads" / component_id
    staging = root / "data" / ".component-staging" / f"{component_id}-{os.getpid()}-{int(time.time())}"
    staging.mkdir(parents=True, exist_ok=False)
    try:
        for item in archives:
            name = str(item["name"])
            if not valid_archive_name(name):
                raise ValueError("Nombre de archivo de componente no válido.")
            archive = downloads / name
            download_archive(urllib.parse.urljoin(base_url, urllib.parse.quote(name)), archive,
                             int(item["size"]), str(item["sha256"]), component_id, downloaded, total, allow_file)
            downloaded += int(item["size"])
            emit("progress", component=component_id, phase="extract", archive=name)
            safe_extract(archive, staging, component_id)
        for relative in COMPONENTS[component_id]["paths"]:
            source = disk_path(staging / relative)
            if source.is_dir():
                destination = disk_path(root / relative)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(source, destination, dirs_exist_ok=True)
        if not all((root / relative).is_file() for relative in COMPONENTS[component_id]["checks"]):
            raise RuntimeError("La instalación terminó sin los archivos necesarios.")
        emit("complete", component=component_id, installed=True)
    finally:
        staging_root = (root / "data" / ".component-staging").resolve()
        if staging.resolve().is_relative_to(staging_root):
            shutil.rmtree(disk_path(staging), ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build")
    build_parser.add_argument("--source", type=Path, required=True)
    build_parser.add_argument("--output", type=Path, required=True)
    build_parser.add_argument("--base-url", required=True)
    build_parser.add_argument("--version", required=True)
    package_parser = commands.add_parser("package-light")
    package_parser.add_argument("--source", type=Path, required=True)
    package_parser.add_argument("--output", type=Path, required=True)
    package_parser.add_argument("--version", required=True)
    install_parser = commands.add_parser("install")
    install_parser.add_argument("component", choices=tuple(COMPONENTS))
    install_parser.add_argument("--root", type=Path, default=default_root())
    install_parser.add_argument("--base-url", default=None)
    args = parser.parse_args()
    if args.command == "build":
        build(args.source.resolve(), args.output.resolve(), args.base_url, args.version)
    elif args.command == "package-light":
        package_light(args.source.resolve(), args.output.resolve(), args.version)
    else:
        install(args.root.resolve(), args.component, args.base_url)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        emit("error", message=str(error))
        sys.exit(1)
