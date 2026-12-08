import base64
import re
import shutil
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request

from app import probe

def _http(
    label: str,
    path: str,
    method: str = "GET",
    body: str = "",
    value_kind: str = "",
    value_min: float | None = None,
    value_max: float | None = None,
    value_step: float | None = None,
) -> dict:
    """Build a preset HTTP action definition."""
    return {
        "label": label,
        "kind": "http",
        "method": method,
        "path": path,
        "body": body,
        "value_kind": value_kind,
        "value_min": value_min,
        "value_max": value_max,
        "value_step": value_step,
    }


def _flux(label: str, method: str, path: str) -> dict:
    return {"label": label, "kind": "stream", "method": method, "path": path, "body": ""}


CATALOG = [
    (
        "Ouvertures",
        [
            ("volet", "Volet", [_http("Monter", "/up"), _http("Stop", "/stop"), _http("Descendre", "/down")]),
            ("store", "Store", [_http("Monter", "/up"), _http("Stop", "/stop"), _http("Descendre", "/down")]),
            ("portail", "Portail", [_http("Ouvrir", "/open"), _http("Stop", "/stop"), _http("Fermer", "/close")]),
            ("serrure", "Serrure", [_http("Verrouiller", "/lock"), _http("Déverrouiller", "/unlock")]),
        ],
    ),
    (
        "Éclairage et prises",
        [
            ("ampoule", "Ampoule", [_http("Marche", "/on"), _http("Arrêt", "/off"), _http("Varier", "/level", "POST")]),
            ("prise", "Prise", [_http("Marche", "/on"), _http("Arrêt", "/off"), _http("Consommation", "/meter")]),
            ("interrupteur", "Interrupteur", [_http("Marche", "/on"), _http("Arrêt", "/off")]),
        ],
    ),
    (
        "Chauffage et eau",
        [
            ("radiateur", "Radiateur", [_http("Confort", "/comfort"), _http("Éco", "/eco"), _http("Hors gel", "/frost"), _http("Température", "/temperature")]),
            ("climatisation", "Climatisation", [_http("Froid", "/cool"), _http("Chaud", "/heat"), _http("Arrêt", "/off"), _http("Température", "/temperature")]),
            ("chauffe-eau", "Chauffe-eau", [_http("Marche", "/on"), _http("Arrêt", "/off"), _http("Température", "/temperature")]),
            ("ventilation", "Ventilation", [_http("Marche", "/on"), _http("Arrêt", "/off"), _http("Vitesse", "/speed", "POST")]),
            ("arrosage", "Arrosage", [_http("Ouvrir", "/on"), _http("Fermer", "/off")]),
        ],
    ),
    (
        "Image et son",
        [
            ("camera", "Caméra", [_flux("Image", "mjpeg", "/video.mjpg")]),
            ("sonnette", "Sonnette", [_flux("Image", "snapshot", "/snapshot.jpg"), _http("État", "/status")]),
            ("television", "Télévision", [_http("Marche", "/on"), _http("Arrêt", "/off"), _http("Source", "/source", "POST")]),
            ("enceinte", "Enceinte", [_http("Lecture", "/play"), _http("Pause", "/pause"), _http("Volume", "/volume", "POST")]),
        ],
    ),
    (
        "Réseau et sécurité",
        [
            ("routeur", "Routeur", [_http("État", "/status"), _http("Redémarrer", "/reboot", "POST")]),
            ("capteur", "Capteur", [_http("Lire", "/status")]),
            ("alarme", "Alarme", [_http("Armer", "/arm"), _http("Désarmer", "/disarm"), _http("État", "/status")]),
            ("lecture", "Lecture simple", [_http("Lire", "/status")]),
        ],
    ),
    (
        "Marques courantes (local)",
        [
            (
                "shelly_gen1_switch",
                "Shelly Gen1 (Prise / Relais)",
                [
                    _http("Marche", "/relay/0?turn=on"),
                    _http("Arrêt", "/relay/0?turn=off"),
                    _http("Basculer", "/relay/0?turn=toggle"),
                    _http("État", "/relay/0"),
                ],
            ),
            (
                "shelly_gen1_roller",
                "Shelly Gen1 (Volet)",
                [
                    _http("Monter", "/roller/0?go=open"),
                    _http("Stop", "/roller/0?go=stop"),
                    _http("Descendre", "/roller/0?go=close"),
                    _http("Position", "/roller/0?go=to_pos&roller_pos={value}", value_kind="level", value_min=0, value_max=100, value_step=5),
                ],
            ),
            (
                "shelly_plus_switch",
                "Shelly Plus / Gen2 (Prise / Relais)",
                [
                    _http("Marche", "/rpc/Switch.Set?id=0&on=true"),
                    _http("Arrêt", "/rpc/Switch.Set?id=0&on=false"),
                    _http("Basculer", "/rpc/Switch.Toggle?id=0"),
                    _http("État", "/rpc/Switch.GetStatus?id=0"),
                ],
            ),
            (
                "shelly_plus_cover",
                "Shelly Plus / Gen2 (Volet)",
                [
                    _http("Monter", "/rpc/Cover.Open?id=0"),
                    _http("Stop", "/rpc/Cover.Stop?id=0"),
                    _http("Descendre", "/rpc/Cover.Close?id=0"),
                    _http("Position", "/rpc/Cover.GoToPosition?id=0&pos={value}", value_kind="level", value_min=0, value_max=100, value_step=5),
                ],
            ),
            (
                "tasmota_switch",
                "Tasmota (Prise / Relais)",
                [
                    _http("Marche", "/cm?cmnd=Power%20On"),
                    _http("Arrêt", "/cm?cmnd=Power%20Off"),
                    _http("Basculer", "/cm?cmnd=Power%20Toggle"),
                    _http("État", "/cm?cmnd=Status%208"),
                ],
            ),
            (
                "wled_light",
                "WLED (Ruban LED)",
                [
                    _http("Marche", "/json/state", "POST", '{"on":true}'),
                    _http("Arrêt", "/json/state", "POST", '{"on":false}'),
                    _http("Luminosité", "/json/state", "POST", '{"on":true,"bri":{value}}', value_kind="level", value_min=0, value_max=255, value_step=5),
                ],
            ),
            (
                "esphome_switch",
                "ESPHome (Relais Web)",
                [
                    _http("Marche", "/switch/relay/turn_on", "POST"),
                    _http("Arrêt", "/switch/relay/turn_off", "POST"),
                    _http("Basculer", "/switch/relay/toggle", "POST"),
                ],
            ),
            (
                "hue_bridge_light",
                "Philips Hue (Pont local)",
                [
                    _http("Marche", "/api/CLE_HUE/lights/1/state", "PUT", '{"on":true}'),
                    _http("Arrêt", "/api/CLE_HUE/lights/1/state", "PUT", '{"on":false}'),
                    _http("Luminosité", "/api/CLE_HUE/lights/1/state", "PUT", '{"on":true,"bri":{value}}', value_kind="level", value_min=1, value_max=254, value_step=5),
                ],
            ),
        ],
    ),
]

# Optional default reading endpoint applied when a brand preset is selected on an unconfigured device.
PRESET_READINGS = {
    "shelly_gen1_switch": ("on", "/relay/0"),
    "shelly_gen1_roller": ("position", "/roller/0"),
    "shelly_plus_switch": ("on", "/rpc/Switch.GetStatus?id=0"),
    "shelly_plus_cover": ("position", "/rpc/Cover.GetStatus?id=0"),
    "tasmota_switch": ("on", "/cm?cmnd=Power"),
    "wled_light": ("on", "/json/state"),
}

PRESETS = {
    key: commands
    for _group, items in CATALOG
    for key, _label, commands in items
}


def catalog() -> list[dict]:
    return [
        {
            "name": name,
            "items": [{"id": key, "label": label} for key, label, _commands in items],
        }
        for name, items in CATALOG
    ]

HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
STREAM_METHODS = {"mjpeg", "snapshot", "rtsp"}


class CommandError(Exception):
    pass


def clean_action(fields: dict) -> dict:
    label = " ".join((fields.get("label") or "").split())
    if not label or len(label) > 40:
        raise CommandError("Indique un nom de commande, 40 caractères au plus.")
    kind = fields.get("kind") or "http"
    if kind not in {"http", "stream", "mqtt"}:
        raise CommandError("Commande inconnue.")
    method = (fields.get("method") or "").strip()
    if kind == "mqtt":
        method = "PUB"
    elif kind == "http":
        method = method.upper() or "GET"
        if method not in HTTP_METHODS:
            raise CommandError("Méthode inconnue.")
    else:
        method = method.lower() or "mjpeg"
        if method not in STREAM_METHODS:
            raise CommandError("Flux inconnu. Choisis MJPEG, image ou RTSP.")
    path = (fields.get("path") or "/").strip() or "/"
    if "://" in path or path.startswith("//") or "\\" in path:
        raise CommandError("Le chemin reste sur l'appareil, par exemple /open.")
    if kind != "mqtt" and not path.startswith("/"):
        path = "/" + path
    if len(path) > 300:
        raise CommandError("Le chemin est trop long.")
    body = fields.get("body") or ""
    if len(body) > 2000:
        raise CommandError("Le corps de la commande est trop long.")
    auth_user = (fields.get("auth_user") or "").strip()
    auth_pass = fields.get("auth_pass") or ""
    if len(auth_user) > 80 or len(auth_pass) > 80:
        raise CommandError("L'identifiant ou le mot de passe est trop long.")
    return {
        "label": label,
        "kind": kind,
        "method": method,
        "path": path,
        "body": "" if kind == "stream" else body,
        "auth_user": auth_user,
        "auth_pass": auth_pass,
        "confirm": (fields.get("confirm") or "").strip(),
        "value_kind": (fields.get("value_kind") or "").strip(),
        "value_min": fields.get("value_min"),
        "value_max": fields.get("value_max"),
        "value_step": fields.get("value_step"),
    }


def http_origin(device: dict) -> str:
    if device.get("protocol") == "https":
        port = device.get("port") or 443
        scheme = "https"
    elif device.get("protocol") == "http" and device.get("port"):
        port = device["port"]
        scheme = "http"
    else:
        port = 80
        scheme = "http"
    return f"{scheme}://{device['ip']}:{int(port)}"


_NUMBER = re.compile(r"^[0-9]{1,8}([.][0-9]{1,4})?$")
_MQTT = re.compile(r"^[A-Za-z0-9._:-]{1,32}$")


def clean_command_value(value: str | None) -> str:
    text = str(value or "").strip()
    if not text:
        raise CommandError("Indique une consigne.")
    if not _NUMBER.fullmatch(text):
        raise CommandError("La consigne doit être un nombre.")
    return text


def clean_mqtt_value(value: str | None) -> str:
    text = str(value or "").strip()
    if not text or not _MQTT.fullmatch(text):
        raise CommandError("La consigne MQTT n'est pas acceptée.")
    return text


def fill_value(text: str, value: str | None) -> str:
    raw = text or ""
    if "{value}" not in raw:
        return raw
    return raw.replace("{value}", clean_command_value(value))


def target_url(device: dict, action: dict) -> str:
    path = fill_value(action["path"], action.get("value"))
    if action["kind"] == "stream" and action["method"] == "rtsp":
        port = device.get("port") if device.get("protocol") == "rtsp" and device.get("port") else 554
        auth = ""
        if action.get("auth_user"):
            user = urllib.parse.quote(action["auth_user"], safe="")
            password = urllib.parse.quote(action.get("auth_pass") or "", safe="")
            auth = f"{user}:{password}@"
        return f"rtsp://{auth}{device['ip']}:{int(port)}{path}"
    return http_origin(device) + path


def _opener():
    context = ssl._create_unverified_context()

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    return urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=context),
        _NoRedirect,
        urllib.request.ProxyHandler({}),
    )


def _request(device: dict, action: dict, timeout: float):
    url = target_url(device, action)
    data = None
    method = action["method"] if action["kind"] == "http" else "GET"
    if action["kind"] == "http" and method not in {"GET", "DELETE"}:
        data = fill_value(action.get("body") or "", action.get("value")).encode("utf-8")
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("User-Agent", "maMaisonConnectee/1.0")
    request.add_header("Connection", "close")
    if action.get("auth_user"):
        token = base64.b64encode(
            f"{action['auth_user']}:{action.get('auth_pass') or ''}".encode("utf-8")
        ).decode("ascii")
        request.add_header("Authorization", f"Basic {token}")
    return _opener().open(request, timeout=timeout)


def fingerprint(device: dict) -> str:
    if device.get("protocol") != "https":
        return ""
    import hashlib
    import socket as sockmod

    host = device["ip"]
    port = int(device.get("port") or 443)
    try:
        raw = ssl.get_server_certificate((host, port), timeout=3)
        der = ssl.PEM_cert_to_DER_cert(raw)
        return hashlib.sha256(der).hexdigest()
    except Exception:
        try:
            with sockmod.create_connection((host, port), 3) as sock:
                ctx = ssl._create_unverified_context()
                with ctx.wrap_socket(sock, server_hostname=host) as tls:
                    der = tls.getpeercert(True) or b""
            return hashlib.sha256(der).hexdigest() if der else ""
        except Exception:
            return ""


def run_http(device: dict, action: dict) -> dict:
    if device.get("transport") == "mqtt" or action.get("kind") == "mqtt":
        from app import bus

        return bus.publish_mqtt(device, action, action.get("value"))
    if device.get("protocol") == "https":
        if not device.get("cert_fp"):
            return {"ok": False, "detail": "Confirme le certificat dans la fiche."}
        current = fingerprint(device)
        if current and current != device.get("cert_fp"):
            return {"ok": False, "detail": "Le certificat de l'appareil a changé. Confirme-le dans la fiche."}
    timeout = probe.timeouts()["http_timeout_s"]
    try:
        with _request(device, action, timeout) as response:
            if 300 <= response.status < 400:
                return {"ok": False, "detail": "L'appareil a renvoyé ailleurs."}
            excerpt = response.read(800).decode("utf-8", errors="replace").strip()
            detail = f"HTTP {response.status}"
            if excerpt:
                detail = f"{detail}. {excerpt[:180]}"
            return {"ok": 200 <= response.status < 300, "detail": detail}
    except urllib.error.HTTPError as exc:
        if 300 <= exc.code < 400:
            return {"ok": False, "detail": "L'appareil a renvoyé ailleurs."}
        return {"ok": 200 <= exc.code < 300, "detail": f"HTTP {exc.code}"}
    except CommandError as exc:
        return {"ok": False, "detail": str(exc)}
    except (TimeoutError, urllib.error.URLError):
        return {"ok": False, "detail": "Appareil injoignable"}
    except Exception:
        return {"ok": False, "detail": "La commande a échoué"}


def stream_response(device: dict, action: dict):
    if action["kind"] != "stream":
        raise CommandError("Cette commande n'est pas un flux.")
    if action["method"] == "rtsp":
        if shutil.which("ffmpeg") is None:
            raise CommandError(
                "Pour un flux RTSP, ffmpeg doit être installé sur cet ordinateur. "
                "Un flux MJPEG ou une image fonctionne sans."
            )
        url = target_url(device, action)
        command = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-rtsp_transport",
            "tcp",
            "-i",
            url,
            "-an",
            "-f",
            "mpjpeg",
            "-q:v",
            "8",
            "-r",
            "8",
            "pipe:1",
        ]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )

        def chunks():
            try:
                assert proc.stdout is not None
                while True:
                    block = proc.stdout.read(16384)
                    if not block:
                        break
                    yield block
            finally:
                proc.kill()
                proc.wait(timeout=3)

        return chunks(), "multipart/x-mixed-replace; boundary=ffmpeg"

    timeout = max(probe.timeouts()["http_timeout_s"], 4)
    try:
        response = _request(device, action, timeout)
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        raise CommandError("Flux injoignable") from exc
    content_type = response.headers.get("Content-Type") or "image/jpeg"
    if action["method"] == "mjpeg" and "multipart" not in content_type.lower():
        content_type = "multipart/x-mixed-replace"

    def chunks():
        try:
            while True:
                block = response.read(16384)
                if not block:
                    break
                yield block
        finally:
            response.close()

    return chunks(), content_type


def capture_jpeg(device: dict, action: dict) -> dict:
    timeout = max(probe.timeouts()["http_timeout_s"], 6)
    try:
        response = _request(device, {**action, "kind": "http", "method": "GET"}, timeout)
        data = response.read(450000)
        response.close()
    except Exception as exc:
        raise CommandError("Image injoignable") from exc
    if data[:3] != b"\xff\xd8":
        start = data.find(b"\xff\xd8")
        end = data.find(b"\xff\xd9")
        if start >= 0 and end > start:
            data = data[start:end + 2]
        else:
            raise CommandError("Cette page n'est pas une image.")
    if len(data) > 400000:
        raise CommandError("L'image est trop lourde.")
    return {
        "ok": True,
        "detail": "Image reçue.",
        "image": base64.b64encode(data).decode("ascii"),
        "mime": "image/jpeg",
    }
