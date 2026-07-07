from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from urllib.parse import urlparse


@dataclass
class WgetConfig:
    url: str = ""
    output_dir: str = "~/Downloads"

    mirror: bool = True
    recursive: bool = False
    convert_links: bool = True
    page_requisites: bool = True
    no_parent: bool = True
    continue_download: bool = True
    timestamping: bool = False

    depth: int | None = None
    span_hosts: bool = False
    domains: list[str] = field(default_factory=list)
    exclude_domains: list[str] = field(default_factory=list)

    accept: list[str] = field(default_factory=list)
    reject: list[str] = field(default_factory=list)
    cut_dirs: int | None = None

    user_agent: str | None = None
    timeout: int | None = None
    tries: int | None = None
    wait: float | None = None
    random_wait: bool = False
    limit_rate: str | None = None

    no_check_certificate: bool = False
    extra_args: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "WgetConfig":
        valid = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in data.items() if k in valid}
        return cls(**filtered)

    def to_dict(self) -> dict:
        return asdict(self)


def default_clone_config(url: str) -> WgetConfig:
    return WgetConfig(
        url=url,
        output_dir="~/Downloads",
        mirror=True,
        recursive=False,
        convert_links=True,
        page_requisites=True,
        no_parent=True,
        continue_download=True,
        timestamping=False,
    )


def validate_url(url: str) -> None:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https", "ftp"} or not parsed.netloc:
        raise ValueError("La URL debe incluir esquema válido, por ejemplo https://example.com")


def ensure_wget_installed() -> None:
    if shutil.which("wget") is None:
        raise RuntimeError("No se encontró 'wget' en el sistema. Instálalo antes de usar esta herramienta.")


def _add_list_arg(cmd: list[str], flag: str, values: list[str]) -> None:
    clean = [v.strip() for v in values if v.strip()]
    if clean:
        cmd.extend([flag, ",".join(clean)])


def build_wget_command(cfg: WgetConfig) -> list[str]:
    if not cfg.url.strip():
        raise ValueError("Falta la URL.")
    validate_url(cfg.url)

    cmd: list[str] = ["wget"]

    if cfg.mirror:
        cmd.append("--mirror")
    else:
        if cfg.recursive:
            cmd.append("--recursive")
        if cfg.depth is not None:
            cmd.extend(["--level", str(cfg.depth)])

    if cfg.convert_links:
        cmd.append("--convert-links")
    if cfg.page_requisites:
        cmd.append("--page-requisites")
    if cfg.no_parent:
        cmd.append("--no-parent")
    if cfg.continue_download:
        cmd.append("--continue")
    if cfg.timestamping:
        cmd.append("--timestamping")
    if cfg.span_hosts:
        cmd.append("--span-hosts")

    _add_list_arg(cmd, "--domains", cfg.domains)
    _add_list_arg(cmd, "--exclude-domains", cfg.exclude_domains)
    _add_list_arg(cmd, "--accept", cfg.accept)
    _add_list_arg(cmd, "--reject", cfg.reject)

    if cfg.cut_dirs is not None:
        cmd.extend(["--cut-dirs", str(cfg.cut_dirs)])

    if cfg.user_agent:
        cmd.extend(["--user-agent", cfg.user_agent])
    if cfg.timeout is not None:
        cmd.extend(["--timeout", str(cfg.timeout)])
    if cfg.tries is not None:
        cmd.extend(["--tries", str(cfg.tries)])
    if cfg.wait is not None:
        cmd.extend(["--wait", str(cfg.wait)])
    if cfg.random_wait:
        cmd.append("--random-wait")
    if cfg.limit_rate:
        cmd.extend(["--limit-rate", cfg.limit_rate])

    if cfg.no_check_certificate:
        cmd.append("--no-check-certificate")

    output_dir = Path(os.path.expanduser(cfg.output_dir)).expanduser()
    cmd.extend(["--directory-prefix", str(output_dir)])

    cmd.extend(cfg.extra_args)
    cmd.append(cfg.url.strip())
    return cmd


def preview_command(cmd: list[str]) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline(cmd)
    return shlex.join(cmd)


def run_wget(cfg: WgetConfig) -> int:
    ensure_wget_installed()
    cmd = build_wget_command(cfg)
    print("\nComando:")
    print(preview_command(cmd))
    print()

    return subprocess.call(cmd)


def save_profile(cfg: WgetConfig, path: str | Path) -> None:
    p = Path(path).expanduser().resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")


def load_profile(path: str | Path) -> WgetConfig:
    p = Path(path).expanduser().resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("El perfil no tiene un formato válido.")
    return WgetConfig.from_dict(data)