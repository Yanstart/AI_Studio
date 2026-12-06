#!/usr/bin/env python
"""PreToolUse (Bash|PowerShell|Edit|Write) — garde-fou de l'orchestration Claude -> Gemini.

1. Interdit d'appeler Gemini en contournant orch.py (agy, gemini CLI, API brute, lecture de la clé).
2. Réserve les verdicts verified/rejected au sous-agent vérificateur (séparation des tâches).
3. Demande l'accord de l'utilisateur avant toute modification de l'orchestrateur lui-même
   (politique, script, registre, hooks) : Claude ne peut pas assouplir ses propres règles en silence.
"""
import json, os, re, sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # sinon cp1252 sous Windows -> accents illisibles
data = json.load(sys.stdin)
tool = data.get("tool_name", "")
inp = data.get("tool_input", {}) or {}
agent_type = data.get("agent_type") or ""
VERIFIER = "gemini-verificateur"

# L'orchestrateur est joignable par plusieurs chemins (~/.claude/gemini-orch est un lien symbolique
# vers le dépôt AI_Studio/orchestrator). On protège les CHEMINS RÉELS, pas une chaîne de caractères.
ORCH_DIR = Path(__file__).resolve().parent.parent
PROTECTED = [ORCH_DIR, (Path.home() / ".claude" / "agents" / f"{VERIFIER}.md").resolve()]
ORCH_TXT = r"(gemini-orch|ai_studio[/\\]orchestrator)"   # mentions textuelles dans une commande


def decide(decision, reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": decision,
                                             "permissionDecisionReason": reason}}, ensure_ascii=False))
    sys.exit(0)


def is_protected(p):
    try:
        real = Path(os.path.expanduser(p)).resolve()
    except (OSError, ValueError):
        return False
    return any(real == r or r in real.parents for r in PROTECTED)


if tool in ("Edit", "Write", "NotebookEdit"):
    if is_protected(inp.get("file_path") or inp.get("notebook_path") or ""):
        decide("ask", "Modification de l'orchestrateur Gemini ou du vérificateur "
                      "(politique/registre/hooks/prompt) : accord de l'utilisateur requis.")
    sys.exit(0)

if tool not in ("Bash", "PowerShell"):
    sys.exit(0)

cmd = inp.get("command", "") or ""
low = cmd.lower()
uses_orch = re.search(ORCH_TXT + r"[/\\]orch\.py", low) is not None

# 1. Contournement de l'orchestrateur
if re.search(r"(^|[\s;&|(\"'/\\])agy(\.exe)?([\s\"']|$)", low) or re.search(r"(^|[\s;&|(\"'])gemini(\.cmd|\.ps1)?\s+(-p|--prompt|-m|--model)\b", low):
    decide("deny", "Appel direct à Gemini interdit : passer par ~/.claude/gemini-orch/orch.py "
                   "(quota, droits d'édition, registre et vérification).")
if "generativelanguage.googleapis.com" in low or ("keyring" in low and "gemini-api" in low and not uses_orch):
    decide("deny", "Accès direct à l'API Gemini ou à la clé du coffre interdit : passer par orch.py api.")

# 2. Séparation des tâches : seul le vérificateur tranche
m = re.search(r"orch\.py\s+verdict\s+\S+\s+(verified|rejected)\b", low)
if m and agent_type != VERIFIER:
    decide("deny", f"Le verdict '{m.group(1)}' est réservé au sous-agent {VERIFIER} "
                   "(l'orchestrateur ne valide pas son propre travail délégué). "
                   "L'orchestrateur peut seulement 'abandoned' si la sortie est écartée. "
                   f"(agent_type observé : '{agent_type or 'aucun'}')")
if uses_orch and re.search(r"\bverdict\b.*--by\b", low) and agent_type != VERIFIER:
    decide("deny", "--by ne peut pas être forcé hors du vérificateur.")

# 2b. L'application au dépôt est réservée à l'orchestrateur (conversation principale, sans agent_type) :
#     ni le vérificateur ni un autre sous-agent ne peut fusionner, même un livrable vérifié.
if uses_orch and re.search(r"orch\.py\s+merge\b", low) and agent_type:
    decide("deny", "La fusion (orch.py merge) est réservée à l'orchestrateur, pas aux sous-agents. "
                   f"(agent_type observé : '{agent_type}')")

# 3. Pas d'altération silencieuse du dispositif
MUTATING = (r"(>|\brm\b|\bmv\b|\bcp\b|\bsed\b|\bdel\b|remove-item|set-content|out-file|add-content|"
            r"python\s+-c|\btee\b|move-item|copy-item|\btruncate\b|\bln\b|new-item|"
            r"\bgit\b[^;&|]*?\s(checkout|restore|reset|stash|apply|revert|rebase|merge|pull|cherry-pick)\b)")
mentions = re.search(ORCH_TXT, low) or re.search(r"(^|[\s\"'])\.?[/\\]?orchestrator([/\\]|\s|$)", low) \
    or re.search(r"(^|[\s\"'])agents[/\\]gemini-verificateur", low)
pure_orch_call = re.fullmatch(r"\s*(python|py)(\.exe)?\s+\S*" + ORCH_TXT + r"[/\\]orch\.py\s[^;&|>]*", cmd, re.I)
if mentions and not pure_orch_call and re.search(MUTATING, low):
    decide("ask", "Commande qui pourrait altérer l'orchestrateur Gemini ou le vérificateur : accord requis.")
# git pull / reset dans le dépôt AI_Studio peut réécrire l'orchestrateur sans le nommer.
if re.search(r"ai_studio", low) and re.search(r"\bgit\b[^;&|]*?\s(pull|reset|checkout|restore|stash|rebase|merge)\b", low):
    decide("ask", "Opération git qui peut réécrire l'orchestrateur (dépôt AI_Studio) : accord requis.")

sys.exit(0)
