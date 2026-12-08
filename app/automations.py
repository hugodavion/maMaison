"""Conditional automation engine (If -> Then) evaluated during monitor cycles."""

import logging
from datetime import datetime

from app import commands, db, readings, scenes

log = logging.getLogger("maison")

TRIGGER_KINDS = {"offline", "online", "reading_gt", "reading_lt"}
TARGET_KINDS = {"scene", "action", "alert"}


def in_time_window(hhmm: str, start_hhmm: str, end_hhmm: str) -> bool:
    """Return True if hhmm falls inside [start_hhmm, end_hhmm], supporting overnight windows."""
    start = (start_hhmm or "").strip()
    end = (end_hhmm or "").strip()
    if not start or not end:
        return True
    if start <= end:
        return start <= hhmm <= end
    # Overnight window (e.g. 20:00 -> 07:00)
    return hhmm >= start or hhmm <= end


def cooldown_ready(last_triggered: str | None, cooldown_s: int, now_dt: datetime) -> bool:
    """Return True if enough time has elapsed since the rule last fired."""
    if not last_triggered:
        return True
    try:
        prev = datetime.fromisoformat(last_triggered)
    except ValueError:
        return True
    return (now_dt - prev).total_seconds() >= max(0, int(cooldown_s or 0))


def _matches_trigger(rule: dict, prev_state: str | None, device: dict) -> bool:
    kind = rule["trigger_kind"]
    state = device.get("state")
    if kind == "offline":
        return prev_state == "online" and state == "offline"
    if kind == "online":
        return prev_state in {"offline", "degraded", "unknown"} and state == "online"
    if kind in {"reading_gt", "reading_lt"}:
        threshold = rule.get("threshold")
        if threshold is None or state != "online":
            return False
        val = readings.extract_numeric(device.get("reading_kind") or "", device.get("reading") or "")
        if val is None:
            return False
        return val > float(threshold) if kind == "reading_gt" else val < float(threshold)
    return False


def _execute_target(rule: dict, device: dict) -> bool:
    target = rule["target_kind"]
    if target == "scene":
        scene_id = rule.get("scene_id")
        if not scene_id:
            return False
        # Use "horaire" source semantics so sensitive (tap/totp) actions are never bypassed automatically.
        result = scenes.run_scene(int(scene_id), source="horaire")
        return bool(result.get("ok"))
    if target == "action":
        target_dev_id = rule.get("target_device_id")
        target_act_id = rule.get("target_action_id")
        if not target_dev_id or not target_act_id:
            return False
        target_dev = db.get_device(int(target_dev_id))
        action = db.get_action(int(target_dev_id), int(target_act_id))
        if not target_dev or not action or action.get("kind") == "stream":
            return False
        if (action.get("confirm") or "") in {"totp", "tap"}:
            return False
        result = commands.run_http(target_dev, action)
        db.log_command(target_dev["id"], action["id"], action["label"], result, "automatisation")
        return bool(result.get("ok"))
    if target == "alert":
        msg = (rule.get("alert_message") or "").strip() or f"Automatisation « {rule['name']} » déclenchée ({device['name']})."
        db.add_alert(device["id"], msg)
        return True
    return False


def evaluate(previous_states: dict[int, str], current_devices: list[dict], now_dt: datetime | None = None) -> int:
    """Evaluate all enabled automations against state transitions and readings. Returns count triggered."""
    current = now_dt or datetime.now().replace(microsecond=0)
    stamp = current.isoformat()
    hhmm = stamp[11:16]
    by_id = {int(dev["id"]): dev for dev in current_devices}
    triggered = 0
    for rule in db.list_automations():
        if not rule.get("enabled"):
            continue
        device = by_id.get(int(rule["device_id"]))
        if not device:
            continue
        if not in_time_window(hhmm, rule.get("start_hhmm") or "", rule.get("end_hhmm") or ""):
            continue
        if not cooldown_ready(rule.get("last_triggered"), int(rule.get("cooldown_s") or 300), current):
            continue
        prev = previous_states.get(int(device["id"]))
        if not _matches_trigger(rule, prev, device):
            continue
        try:
            _execute_target(rule, device)
            db.mark_automation_triggered(int(rule["id"]), stamp)
            triggered += 1
        except Exception:
            log.exception("automatisation %s", rule.get("id"))
    return triggered
