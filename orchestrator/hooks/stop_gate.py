#!/usr/bin/env python
"""Stop — empêche Claude de clore son tour tant qu'une sortie Gemini n'a pas été vérifiée."""
import datetime as dt, json, sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # sinon cp1252 sous Windows -> accents illisibles
data = json.load(sys.stdin)
if data.get("stop_hook_active"):
    sys.exit(0)  # déjà relancé une fois par ce hook : ne pas boucler

base = Path(__file__).resolve().parent.parent
policy = json.loads((base / "policy.json").read_text(encoding="utf-8"))
max_age = dt.timedelta(hours=policy["verification"]["pending_max_age_hours"])
now = dt.datetime.now().astimezone()

pending = []
for f in (base / "runs").glob("*/meta.json"):
    m = json.loads(f.read_text(encoding="utf-8"))
    if m.get("status") == "unverified" and now - dt.datetime.fromisoformat(m["created"]) < max_age:
        pending.append(f'{m["id"]} ({m.get("task")})')

if pending:
    print(json.dumps({"decision": "block", "reason":
        "Sorties Gemini non vérifiées : " + ", ".join(pending) +
        ". Délègue chacune au sous-agent gemini-verificateur (verdict verified/rejected), "
        "ou marque-la 'abandoned' avec une note si tu ne l'utilises pas. Ne présente pas un "
        "résultat Gemini non vérifié à l'utilisateur."}, ensure_ascii=False))
sys.exit(0)
