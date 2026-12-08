# maMaisonConnectee

[![CI](https://github.com/hugodavion/maMaison/actions/workflows/ci.yml/badge.svg)](https://github.com/hugodavion/maMaison/actions/workflows/ci.yml)

Console locale et relais distant pour suivre et commander les appareils de la maison (réseau local + accès téléphone via Vercel).

| | |
|---|---|
| **Interface distante** | https://mamaisonconnectee.vercel.app |
| **Dépôt GitHub** | [github.com/hugodavion/maMaison](https://github.com/hugodavion/maMaison) |
| **Version courante** | `1.6.1` |

## Architecture

- **Agent local (`app/`, `lancer.py`)** : serveur FastAPI + SQLite (`app/db.py`), découverte réseau (`app/scanner.py`, `app/probe.py`), scènes et planification (`app/scenes.py`, `app/jobs.py`), MQTT (`paho-mqtt`), coffre local (`app/vault.py`) et interface bureau (`pywebview` / `pystray`).
- **Interface web (`static/`)** : application front-end légère sans framework (`index.html`, `app.js`, `app.css`), servie aussi bien en local que sur Vercel.
- **Relais distant (`api/`, `lib/`)** : fonctions serverless Vercel (`api/login.js`, `api/totp.js`, `api/pair.js`, `api/houses.js`, `api/agent.js`, `api/account.js`) avec authentification `scrypt`, TOTP, codes de secours HMAC-SHA256 et stockage `@vercel/blob`.

## Lancer en local

```bash
pip install -r requirements.txt
python lancer.py
```

Sous Windows, `lancer.bat` lance l'application directement ; sous Linux/macOS, `lancer.sh`.

## Tests

```bash
# Tests du relais Node.js (auth, sessions, téléphone)
npm test

# Tests du backend Python (FastAPI, base locale, scanner, relais)
python -m pytest tests/test_maison.py
```

## Packaging Windows

L'exécutable Windows est généré via PyInstaller (`maison.spec`) et signé optionnellement avec `sign.ps1`.
Les versions publiées sont disponibles dans les [GitHub Releases](https://github.com/hugodavion/maMaison/releases).

## Licence

[GNU GPL-3.0](LICENSE) — © 2026 Hugo Davion.
