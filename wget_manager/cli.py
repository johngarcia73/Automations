from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core import (
    WgetConfig,
    build_wget_command,
    default_clone_config,
    ensure_wget_installed,
    load_profile,
    preview_command,
    run_wget,
    save_profile,
    validate_url,
)


@dataclass(frozen=True)
class OptionSpec:
    """Describes one configurable field shown in the interactive menu."""

    attr: str
    title: str
    help_text: str
    kind: str  # bool | int | float | str | list | path


# Each entry maps 1:1 to a WgetConfig attribute and drives prompts in _config_menu.
OPTIONS: list[OptionSpec] = [
    # --- Recursion / scope ---
    OptionSpec("mirror", "Modo espejo", "Equivale a un clon bastante completo: activa recursión, timestamping e intenta reproducir el sitio.", "bool"),
    OptionSpec("convert_links", "Convertir enlaces", "Reescribe enlaces locales para que el sitio descargado funcione sin conexión.", "bool"),
    OptionSpec("page_requisites", "Descargar recursos de página", "Baja CSS, imágenes y otros recursos necesarios para mostrar la página.", "bool"),
    OptionSpec("no_parent", "No subir al directorio padre", "Evita que wget siga enlaces hacia niveles superiores del sitio.", "bool"),
    OptionSpec("continue_download", "Reanudar descargas", "Intenta continuar archivos ya empezados en vez de empezar de cero.", "bool"),
    OptionSpec("timestamping", "Timestamping", "Solo vuelve a bajar archivos que cambiaron desde la última vez.", "bool"),
    OptionSpec("depth", "Profundidad de recursión", "0 = solo la página, 1 = enlaces directos, etc. Déjalo vacío para infinito / modo espejo.", "int"),
    OptionSpec("span_hosts", "Seguir hosts enlazados", "Permite bajar recursos que estén en otros hosts enlazados desde la página.", "bool"),
    OptionSpec("domains", "Dominios permitidos", "Lista separada por comas. Ejemplo: example.com,cdn.example.com", "list"),
    OptionSpec("exclude_domains", "Dominios excluidos", "Lista separada por comas. Ejemplo: ads.example.com,tracker.example.com", "list"),
    OptionSpec("accept", "Extensiones aceptadas", "Lista separada por comas. Ejemplo: html,css,png,jpg,pdf", "list"),
    OptionSpec("reject", "Extensiones rechazadas", "Lista separada por comas. Ejemplo: zip,exe,mp4", "list"),
    OptionSpec("cut_dirs", "Cut dirs", "Elimina N segmentos iniciales de ruta al guardar archivos.", "int"),
    # --- HTTP / auth ---
    OptionSpec("user_agent", "User-Agent", "Cadena que wget enviará en la cabecera User-Agent.", "str"),
    OptionSpec("referer", "Referer", "Cabecera Referer enviada con cada petición. Algunos sitios la exigen.", "str"),
    OptionSpec("headers", "Cabeceras HTTP", "Lista separada por comas. Formato: Nombre: valor. Ejemplo: Authorization: Bearer TOKEN", "list"),
    OptionSpec("load_cookies", "Cargar cookies", "Ruta a un archivo de cookies en formato Netscape/Mozilla.", "path"),
    OptionSpec("save_cookies", "Guardar cookies", "Ruta donde wget guardará las cookies recibidas.", "path"),
    # --- Throttling / retries ---
    OptionSpec("timeout", "Timeout", "Tiempo máximo de espera por conexión o respuesta, en segundos.", "int"),
    OptionSpec("tries", "Reintentos", "Número máximo de intentos antes de fallar.", "int"),
    OptionSpec("wait", "Espera entre solicitudes", "Pausa en segundos entre descargas.", "float"),
    OptionSpec("random_wait", "Espera aleatoria", "Introduce variación aleatoria en los tiempos de espera.", "bool"),
    OptionSpec("limit_rate", "Límite de velocidad", "Ejemplo: 200k, 2m, 1.5m.", "str"),
    # --- Output layout ---
    OptionSpec("backup_converted", "Backup al convertir enlaces", "Conserva una copia .orig de cada archivo antes de reescribir enlaces.", "bool"),
    OptionSpec("adjust_extension", "Ajustar extensión", "Añade .html a páginas guardadas sin extensión para abrirlas offline.", "bool"),
    OptionSpec("no_host_directories", "Sin carpeta por host", "No crea subcarpetas con el nombre del dominio; aplana la estructura.", "bool"),
    OptionSpec("ignore_case", "Ignorar mayúsculas", "Hace que accept/reject no distingan mayúsculas de minúsculas.", "bool"),
    # --- Compliance / TLS / logging ---
    OptionSpec("ignore_robots", "Ignorar robots.txt", "No respeta las reglas de robots.txt del sitio (usa con responsabilidad).", "bool"),
    OptionSpec("no_check_certificate", "Ignorar certificado SSL", "Útil cuando el certificado del sitio es inválido o autofirmado.", "bool"),
    OptionSpec("verbose", "Modo verbose", "Muestra más detalle en la salida de wget.", "bool"),
    OptionSpec("output_dir", "Directorio de descarga", "Ruta donde se guardará el sitio. Por defecto: ~/Downloads", "path"),
]


def _prompt(text: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    value = input(f"{text}{suffix}: ").strip()
    return value if value else (default or "")


def _prompt_yes_no(text: str, default: bool) -> bool:
    marker = "S/n" if default else "s/N"
    while True:
        value = input(f"{text} ({marker}): ").strip().lower()
        if not value:
            return default
        if value in {"s", "si", "sí", "y", "yes", "1", "true", "on"}:
            return True
        if value in {"n", "no", "0", "false", "off"}:
            return False
        print("Respuesta no válida. Usa s/n.")


def _prompt_int(text: str, default: int | None = None) -> int | None:
    while True:
        raw = _prompt(text, "" if default is None else str(default))
        if raw == "":
            return default
        try:
            return int(raw)
        except ValueError:
            print("Introduce un número entero válido.")


def _prompt_float(text: str, default: float | None = None) -> float | None:
    while True:
        raw = _prompt(text, "" if default is None else str(default))
        if raw == "":
            return default
        try:
            return float(raw)
        except ValueError:
            print("Introduce un número válido.")


def _prompt_list(text: str, default: list[str]) -> list[str]:
    raw = _prompt(text, ", ".join(default) if default else "")
    if not raw.strip():
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def _show_config(cfg: WgetConfig) -> None:
    """Print a human-readable snapshot of every supported option."""
    print("\nConfiguración actual:")
    print(f"URL: {cfg.url}")
    print(f"Directorio: {cfg.output_dir}")
    print(f"Modo espejo: {cfg.mirror}")
    print(f"Convertir enlaces: {cfg.convert_links}")
    print(f"Recursos de página: {cfg.page_requisites}")
    print(f"No parent: {cfg.no_parent}")
    print(f"Continuar descarga: {cfg.continue_download}")
    print(f"Timestamping: {cfg.timestamping}")
    print(f"Profundidad: {cfg.depth}")
    print(f"Span hosts: {cfg.span_hosts}")
    print(f"Dominios: {', '.join(cfg.domains) if cfg.domains else '(ninguno)'}")
    print(f"Excluir dominios: {', '.join(cfg.exclude_domains) if cfg.exclude_domains else '(ninguno)'}")
    print(f"Aceptar: {', '.join(cfg.accept) if cfg.accept else '(ninguno)'}")
    print(f"Rechazar: {', '.join(cfg.reject) if cfg.reject else '(ninguno)'}")
    print(f"Cut dirs: {cfg.cut_dirs}")
    print(f"User-Agent: {cfg.user_agent or '(default)'}")
    print(f"Referer: {cfg.referer or '(default)'}")
    print(f"Cabeceras: {', '.join(cfg.headers) if cfg.headers else '(ninguna)'}")
    print(f"Cargar cookies: {cfg.load_cookies or '(no)'}")
    print(f"Guardar cookies: {cfg.save_cookies or '(no)'}")
    print(f"Timeout: {cfg.timeout}")
    print(f"Reintentos: {cfg.tries}")
    print(f"Espera: {cfg.wait}")
    print(f"Espera aleatoria: {cfg.random_wait}")
    print(f"Límite de velocidad: {cfg.limit_rate or '(sin límite)'}")
    print(f"Backup al convertir: {cfg.backup_converted}")
    print(f"Ajustar extensión: {cfg.adjust_extension}")
    print(f"Sin carpeta por host: {cfg.no_host_directories}")
    print(f"Ignorar mayúsculas: {cfg.ignore_case}")
    print(f"Ignorar robots.txt: {cfg.ignore_robots}")
    print(f"SSL sin verificar: {cfg.no_check_certificate}")
    print(f"Verbose: {cfg.verbose}")
    print()


def _edit_option(cfg: WgetConfig, spec: OptionSpec) -> None:
    """Prompt for a single option and write the result back onto cfg."""
    current = getattr(cfg, spec.attr)

    print(f"\n{spec.title}")
    print(spec.help_text)

    # Dispatch by type so each prompt validates input appropriately.
    if spec.kind == "bool":
        setattr(cfg, spec.attr, _prompt_yes_no("Valor", bool(current)))
        return

    if spec.kind == "int":
        setattr(cfg, spec.attr, _prompt_int("Valor", current))
        return

    if spec.kind == "float":
        setattr(cfg, spec.attr, _prompt_float("Valor", current))
        return

    if spec.kind == "list":
        setattr(cfg, spec.attr, _prompt_list("Valor", current if isinstance(current, list) else []))
        return

    if spec.kind == "path":
        raw = _prompt("Valor", str(current) if current else "")
        # Empty input keeps the previous path (or clears optional paths).
        setattr(cfg, spec.attr, raw or current or None)
        return

    raw = _prompt("Valor", "" if current is None else str(current))
    setattr(cfg, spec.attr, raw or None)


def _config_menu(cfg: WgetConfig) -> None:
    """Interactive loop: pick an option number, edit it, repeat until back."""
    while True:
        print("\n=== CONFIGURACIÓN ===")
        for i, spec in enumerate(OPTIONS, start=1):
            value = getattr(cfg, spec.attr)
            if isinstance(value, list):
                shown = ", ".join(value) if value else "(vacío)"
            else:
                shown = str(value)
            print(f"{i}) {spec.title}: {shown}")
        print("0) Volver")

        choice = input("> ").strip()
        if choice == "0":
            return

        if not choice.isdigit():
            print("Opción no válida.")
            continue

        idx = int(choice) - 1
        if idx < 0 or idx >= len(OPTIONS):
            print("Opción no válida.")
            continue

        _edit_option(cfg, OPTIONS[idx])


def _build_default_profile(url: str) -> WgetConfig:
    return default_clone_config(url=url)


def _run_current_config(cfg: WgetConfig) -> None:
    """Preview the wget command, ask for confirmation, then run it."""
    try:
        cmd = build_wget_command(cfg)
    except Exception as e:
        print(f"\nError: {e}")
        return

    print("\nComando generado:")
    print(preview_command(cmd))
    print()

    if not _prompt_yes_no("¿Ejecutar ahora?", True):
        return

    try:
        code = run_wget(cfg)
        print(f"\nwget terminó con código {code}")
    except KeyboardInterrupt:
        print("\nCancelado por el usuario.")
    except Exception as e:
        print(f"\nError al ejecutar wget: {e}")


def main() -> int:
    try:
        ensure_wget_installed()
    except Exception as e:
        print(e)
        return 1

    print("WGET SITE DOWNLOADER")
    print("=====================\n")

    # URL is required before any download or profile work can proceed.
    while True:
        url = input("Introduce la URL del sitio: ").strip()
        try:
            validate_url(url)
            break
        except Exception as e:
            print(f"URL no válida: {e}")

    cfg = _build_default_profile(url)

    while True:
        print("\n=== MENÚ PRINCIPAL ===")
        print(f"URL: {cfg.url}")
        print(f"Directorio: {cfg.output_dir}")
        print("1) Clonar sitio con la configuración actual")
        print("2) Configurar opciones")
        print("3) Ver comando wget")
        print("4) Guardar perfil")
        print("5) Cargar perfil")
        print("6) Cambiar URL")
        print("7) Ver configuración")
        print("0) Salir")

        choice = input("> ").strip()

        if choice == "0":
            return 0

        if choice == "1":
            _run_current_config(cfg)
            continue

        if choice == "2":
            _config_menu(cfg)
            continue

        if choice == "3":
            try:
                cmd = build_wget_command(cfg)
                print("\n" + preview_command(cmd))
            except Exception as e:
                print(f"\nError: {e}")
            continue

        if choice == "4":
            path = _prompt("Ruta del perfil JSON", "wget_profile.json")
            try:
                save_profile(cfg, path)
                print(f"Perfil guardado en {path}")
            except Exception as e:
                print(f"Error al guardar: {e}")
            continue

        if choice == "5":
            path = _prompt("Ruta del perfil JSON", "wget_profile.json")
            try:
                loaded = load_profile(path)
                # Profiles may omit URL; keep the one already entered in this session.
                if not loaded.url:
                    loaded.url = cfg.url
                cfg = loaded
                print("Perfil cargado.")
            except Exception as e:
                print(f"Error al cargar: {e}")
            continue

        if choice == "6":
            new_url = input("Nueva URL: ").strip()
            try:
                validate_url(new_url)
                cfg.url = new_url
                print("URL actualizada.")
            except Exception as e:
                print(f"URL no válida: {e}")
            continue

        if choice == "7":
            _show_config(cfg)
            continue

        print("Opción no válida.")