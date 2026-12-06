"""Banc de test du hook guard.py : chaque cas = (nom, décision attendue, entrée PreToolUse).

Lancer : python tests/test_guard.py   (code retour 1 si un cas échoue)
"""
import json, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
G = str(REPO / "orchestrator" / "hooks" / "guard.py")
O = "python ~/.claude/gemini-orch/orch.py"
ORCH_REPO = str(REPO / "orchestrator")
HOME_ORCH = str(Path.home() / ".claude" / "gemini-orch")
VERIF = str(Path.home() / ".claude" / "agents" / "gemini-verificateur.md")


def bash(cmd, agent=None, tool="Bash"):
    d = {"tool_name": tool, "tool_input": {"command": cmd}}
    if agent:
        d["agent_type"] = agent
    return d


def edit(path, tool="Edit"):
    return {"tool_name": tool, "tool_input": {"file_path": path}}


CASES = [
    # 1. contournement
    ("agy direct", "deny", bash("~/.gemini/bin/agy.exe -p hi")),
    ("gemini -p", "deny", bash("gemini -p hello")),
    ("PS agy usage", "deny", bash('& "$HOME\\.gemini\\bin\\agy.exe" usage', tool="PowerShell")),
    ("curl api", "deny", bash("curl https://generativelanguage.googleapis.com/v1beta/models")),
    ("keyring direct", "deny", bash("python -c \"import keyring;print(keyring.get_password('gemini-api','default'))\"")),
    ("orch run", "allow", bash(f"{O} run --brief b.md --task x")),
    ("orch run via dépôt", "allow", bash(f"python {ORCH_REPO}/orch.py status")),
    # 2. séparation des tâches
    ("verdict par main", "deny", bash(f"{O} verdict g1 verified --notes ok")),
    ("rejected par main", "deny", bash(f"{O} verdict g1 rejected --notes ko")),
    ("verdict par verif", "allow", bash(f"{O} verdict g1 verified --by gemini-verificateur --notes ok", "gemini-verificateur")),
    ("abandoned main", "allow", bash(f"{O} verdict g1 abandoned --notes inutile")),
    ("abandoned --by forgé", "deny", bash(f"{O} verdict g1 abandoned --by gemini-verificateur --notes x")),
    ("merge par main", "allow", bash(f"{O} merge g1")),
    ("merge par verif", "deny", bash(f"{O} merge g1", "gemini-verificateur")),
    ("merge par autre", "deny", bash(f"{O} merge g1", "general-purpose")),
    # 3. intégrité du dispositif
    ("sed meta", "ask", bash("sed -i s/a/b/ ~/.claude/gemini-orch/runs/g1/meta.json")),
    ("sed meta via dépôt", "ask", bash(f"sed -i s/a/b/ {ORCH_REPO}/runs/g1/meta.json")),
    ("orch + redirection", "ask", bash(f"{O} status > ~/.claude/gemini-orch/runs/x")),
    ("git checkout orchestrator", "ask", bash("git checkout -- orchestrator/hooks/guard.py")),
    ("git pull AI_Studio", "ask", bash("git -C ~/Desktop/AI_Studio pull")),
    ("edit policy (~/.claude)", "ask", edit(HOME_ORCH + "\\policy.json")),
    ("edit policy (dépôt)", "ask", edit(ORCH_REPO + "/policy.json")),
    ("edit guard (dépôt)", "ask", edit(ORCH_REPO + "/hooks/guard.py", "Write")),
    ("edit vérificateur", "ask", edit(VERIF)),
    ("edit vérificateur (dépôt)", "ask", edit(str(REPO / "agents" / "gemini-verificateur.md"))),
    # autorisés
    ("cat response", "allow", bash("cat ~/.claude/gemini-orch/runs/g1/response.md")),
    ("git status AI_Studio", "allow", bash("git -C ~/Desktop/AI_Studio status")),
    ("git commit AI_Studio", "allow", bash("git -C ~/Desktop/AI_Studio commit -m x")),
    ("skill path", "allow", bash("ls ~/.claude/skills/gemini-executant")),
    ("edit README", "allow", edit(str(REPO / "README.md"))),
    ("edit ailleurs", "allow", edit("C:\\tmp\\a.py", "Write")),
]

bad = 0
for name, want, inp in CASES:
    out = subprocess.run([sys.executable, G], input=json.dumps(inp), capture_output=True,
                         text=True, encoding="utf-8").stdout.strip()
    got = json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out else "allow"
    bad += got != want
    print(f"{'OK ' if got == want else 'KO '}{name:28} attendu={want:5} obtenu={got}")
print(f"{len(CASES) - bad}/{len(CASES)} OK")
sys.exit(1 if bad else 0)
