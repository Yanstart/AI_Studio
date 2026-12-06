#!/usr/bin/env python
"""orch.py — point d'entrée UNIQUE de Claude (orchestrateur) vers Gemini (exécutant).

Toute délégation passe par ici : contrôle de quota/budget, droits d'édition (worktree git +
liste blanche), registre des exécutions, portes de vérification déterministes, verdict.
Les hooks Claude Code interdisent d'appeler agy/Gemini en direct.

Sous-commandes :
  status                         quota agy, budget API du jour, exécutions en attente
  run     --brief F [...]        tâche via Antigravity CLI (quota du compte Google)
  api     --brief F [...]        tâche via l'API Gemini (clé du coffre Windows, payant)
  gate    ID [--tests CMD]       portes déterministes (périmètre, secrets, schéma, tests)
  show    ID                     métadonnées + chemins des artefacts (pour le vérificateur)
  verdict ID verified|rejected|abandoned --notes TXT
  merge   ID                     applique le patch vérifié au dépôt (non commité)
  pending                        exécutions non vérifiées
"""
import argparse, base64, datetime as dt, fnmatch, json, os, re, secrets, shutil, subprocess, sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent
RUNS, WTS = BASE / "runs", BASE / "worktrees"
POLICY = json.loads((BASE / "policy.json").read_text(encoding="utf-8"))
AGY = Path(os.path.expanduser(POLICY["agy"]["bin"]))
OPEN = ("unverified",)


# ---------------------------------------------------------------- utilitaires
def now():
    return dt.datetime.now().astimezone()

def emit(obj, code=0):
    print(json.dumps(obj, ensure_ascii=False, indent=1, default=str))
    sys.exit(code)

def die(msg, **kw):
    emit({"ok": False, "error": msg, **kw}, 1)

def sh(args, cwd=None, timeout=120, check=False):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    if check and p.returncode != 0:
        die(f"commande échouée: {' '.join(map(str, args))}", stderr=p.stderr[-2000:])
    return p

def load(rid):
    f = RUNS / rid / "meta.json"
    if not f.exists():
        die(f"exécution inconnue: {rid}")
    return json.loads(f.read_text(encoding="utf-8"))

def save(meta):
    d = RUNS / meta["id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

def all_runs():
    if not RUNS.exists():
        return []
    out = []
    for d in RUNS.iterdir():
        f = d / "meta.json"
        if f.exists():
            out.append(json.loads(f.read_text(encoding="utf-8")))
    return sorted(out, key=lambda m: m["created"])

def today_runs(kind=None):
    t = now().date().isoformat()
    return [m for m in all_runs() if m["created"][:10] == t and (kind is None or m["kind"] == kind)]

def find_secrets(text):
    return [p for p in POLICY["secret_patterns"] if re.search(p, text or "")]

def match_any(path, patterns):
    path = path.replace("\\", "/")
    name = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(name, p) for p in patterns)

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "target"}

def sensitive_files(root: Path, limit=20000):
    hits, n = [], 0
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for f in fns:
            n += 1
            if match_any(f, POLICY["sensitive_files"]):
                hits.append(str(Path(dp, f).relative_to(root)))
            if n > limit:
                return hits
    return hits

def read_brief(a):
    text = Path(a.brief).read_text(encoding="utf-8")
    if not text.strip():
        die("brief vide")
    leaks = find_secrets(text)
    if leaks:
        die("le brief contient ce qui ressemble à un secret — retire-le avant d'envoyer à Gemini", patterns=leaks)
    # Données personnelles / de santé : refus par défaut (secrets = refus absolu, ici accord possible).
    personal = [k for k, p in POLICY.get("personal_patterns", {}).items() if re.search(p, text)]
    if personal and not getattr(a, "ack_sensitive", False):
        die("le brief semble contenir des données personnelles ou de santé. Antigravity : relecture humaine "
            "possible ; API : usage clinique interdit ; RGPD art. 9. Anonymise/synthétise les données, ou obtiens "
            "l'accord explicite de l'utilisateur puis relance avec --ack-sensitive.", detected=personal)
    return text

def new_run(kind, a, brief):
    rid = now().strftime("g%Y%m%d-%H%M%S-") + secrets.token_hex(2)
    d = RUNS / rid
    d.mkdir(parents=True)
    (d / "brief.md").write_text(brief, encoding="utf-8")
    if getattr(a, "criteria", None):
        shutil.copy(a.criteria, d / "criteria.md")
    if getattr(a, "schema", None):
        schema = Path(a.schema).read_text(encoding="utf-8") if Path(a.schema).exists() else a.schema
        json.loads(schema)  # doit être du JSON valide
        (d / "schema.json").write_text(schema, encoding="utf-8")
    return {"id": rid, "kind": kind, "created": now().isoformat(), "task": a.task,
            "status": "unverified", "gates": None, "verdict": None}


# ---------------------------------------------------------------- quota agy
def agy_quota():
    p = sh([str(AGY), "usage"], timeout=60)
    q = {}
    for line in p.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0].startswith("Gemini"):
            m = re.search(r"(\d+)%", parts[2])
            if m:
                q["weekly" if "Weekly" in parts[1] else "five_hour"] = int(m.group(1))
    return q

def floor_for(model):
    table = {k: v for k, v in POLICY["agy"]["quota_floor_pct"].items() if not k.startswith("_")}
    keys = sorted((k for k in table if model.startswith(k)), key=len, reverse=True)
    return table[keys[0]] if keys else 10


# ---------------------------------------------------------------- status / pending
def cmd_status(a):
    q = agy_quota()
    api_today = today_runs("api")
    emit({"ok": True,
          "agy_quota_pct": q,
          "agy_runs_today": f'{len(today_runs("agy"))}/{POLICY["agy"]["max_runs_per_day"]}',
          "api_spent_today_usd": round(sum(m.get("cost_usd") or 0 for m in api_today), 4),
          "api_daily_budget_usd": POLICY["api"]["daily_budget_usd"],
          "pending": [{"id": m["id"], "task": m["task"], "kind": m["kind"]} for m in all_runs() if m["status"] in OPEN]})

def cmd_pending(a):
    emit({"ok": True, "pending": [{"id": m["id"], "task": m["task"], "kind": m["kind"], "created": m["created"],
                                   "gates_ok": (m.get("gates") or {}).get("ok")}
                                  for m in all_runs() if m["status"] in OPEN]})


# ---------------------------------------------------------------- run (agy)
def cmd_run(a):
    brief = read_brief(a)
    model = a.model or POLICY["agy"]["default_model"]
    workdir = Path(a.dir).resolve()
    if not workdir.is_dir():
        die(f"répertoire introuvable: {workdir}")

    prev = load(a.continue_run) if a.continue_run else None
    if prev and prev["kind"] != "agy":
        die("--continue ne s'applique qu'à une exécution agy")

    # Données sensibles visibles par Gemini ?
    if not a.ack_sensitive:
        hits = sensitive_files(workdir)
        if hits:
            die("des fichiers sensibles sont lisibles dans ce répertoire ; Gemini pourrait les envoyer chez Google. "
                "Restreins -d à un sous-dossier, ou obtiens l'accord de l'utilisateur puis passe --ack-sensitive.",
                files=hits[:20])

    # Quota
    if len(today_runs("agy")) >= POLICY["agy"]["max_runs_per_day"]:
        die("plafond quotidien d'exécutions agy atteint (policy.json)")
    q = agy_quota()
    left = min(q.values()) if q else None
    if left is None:
        die("impossible de lire le quota agy (`agy usage`) — authentification ?")
    if left < floor_for(model):
        die(f"quota restant {left}% < seuil {floor_for(model)}% pour {model}. Choisis un modèle plus léger "
            "ou attends la réinitialisation.", quota=q)

    meta = new_run("agy", a, brief)
    meta.update(model=model, mode=a.mode, dir=str(workdir), quota_before=q,
                parent=prev["id"] if prev else None)

    # Droits d'édition : worktree isolé + liste blanche
    cwd = workdir
    agy_mode = "plan"
    if a.mode == "edit":
        if not a.allow:
            die("--mode edit exige au moins un --allow GLOB (fichiers que Gemini a le droit de modifier)")
        bad = [g for g in a.allow if match_any(g, POLICY["edit"]["never_allow"])]
        if bad:
            die("liste blanche refusée : motifs interdits par la politique", globs=bad)
        top = sh(["git", "-C", str(workdir), "rev-parse", "--show-toplevel"])
        if top.returncode != 0:
            die("--mode edit exige un dépôt git (isolation par worktree)")
        root = Path(top.stdout.strip()).resolve()
        if prev and prev.get("worktree"):
            wt = Path(prev["worktree"])
            base = prev["base"]
        else:
            base = sh(["git", "-C", str(root), "rev-parse", "HEAD"], check=True).stdout.strip()
            wt = WTS / meta["id"]
            WTS.mkdir(parents=True, exist_ok=True)
            sh(["git", "-C", str(root), "worktree", "add", "--detach", str(wt), base], check=True)
        cwd = wt / workdir.relative_to(root)
        agy_mode = "accept-edits"
        meta.update(root=str(root), worktree=str(wt), base=base, allow=a.allow)
        dirty = sh(["git", "-C", str(root), "status", "--porcelain"]).stdout.strip()
        if dirty:
            meta["warning"] = "le dépôt a des modifications non commitées : le worktree part du dernier commit (HEAD)"
        brief += ("\n\n---\nRÈGLE D'ÉDITION : tu ne peux créer ou modifier QUE des fichiers correspondant à : "
                  + ", ".join(a.allow) + ". Toute autre modification sera rejetée automatiquement. "
                  "Ne lance aucune commande git, réseau ou d'installation.")

    prompt = brief
    extra = []
    if len(prompt) > 24000:  # limite de ligne de commande Windows
        f = RUNS / meta["id"] / "brief_full.md"
        f.write_text(prompt, encoding="utf-8")
        extra += ["--add-dir", str(f.parent)]
        prompt = f"Ton brief complet est dans le fichier {f}. Lis-le intégralement puis exécute-le."
    args = [str(AGY), "-p", prompt, "--model", model, "--mode", agy_mode, "--output-format", "json",
            "--print-timeout", f"{a.timeout}s", *extra]
    if meta.get("schema") or (RUNS / meta["id"] / "schema.json").exists():
        args += ["--json-schema", str(RUNS / meta["id"] / "schema.json")]
    if prev and prev.get("conversation_id"):
        args += ["--conversation", prev["conversation_id"]]

    save(meta)
    try:
        p = sh(args, cwd=str(cwd), timeout=a.timeout + 60)
    except subprocess.TimeoutExpired:
        meta["status"] = "failed"; meta["error"] = "timeout"; save(meta)
        die("délai dépassé", id=meta["id"])
    line = next((l for l in reversed(p.stdout.strip().splitlines()) if l.startswith("{")), None)
    res = json.loads(line) if line else {"status": "ERROR", "error": (p.stderr or p.stdout)[-1500:]}
    (RUNS / meta["id"] / "output.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    (RUNS / meta["id"] / "response.md").write_text(res.get("response") or "", encoding="utf-8")
    meta.update(conversation_id=res.get("conversation_id"), usage=res.get("usage"),
                agy_status=res.get("status"), duration_s=res.get("duration_seconds"))
    if res.get("status") != "SUCCESS":
        meta["status"] = "failed"; meta["error"] = res.get("error"); save(meta)
        die("Gemini a échoué", id=meta["id"], detail=res.get("error"))
    save(meta)
    gates = run_gates(meta) if a.mode == "edit" else None
    finish(meta, res.get("response") or "", res.get("structured_output"), gates)


# ---------------------------------------------------------------- api (clé du coffre)
def api_client():
    import keyring
    from google import genai
    key = keyring.get_password("gemini-api", "default")
    if not key:
        die("clé API absente du coffre (Gestionnaire d'identifiants Windows, service 'gemini-api')")
    return genai.Client(api_key=key, http_options={"api_version": "v1beta"})

def price(name):
    t = POLICY["api"]["prices_per_mtok"]
    for k in sorted((k for k in t if not k.startswith("_")), key=len, reverse=True):
        if name.startswith(k):
            return t[k]
    return t["_unknown"]

def cmd_api(a):
    brief = read_brief(a)
    if bool(a.model) == bool(a.agent):
        die("donne soit --model soit --agent")
    spent = sum(m.get("cost_usd") or 0 for m in today_runs("api"))
    budget = POLICY["api"]["daily_budget_usd"]
    if a.agent:
        if POLICY["api"]["agents_require_confirm"] and not a.confirm_cost:
            die("un agent géré consomme typiquement 100k à 3M tokens (≈0,15 à 20 $). Demande l'accord "
                "explicite de l'utilisateur, puis relance avec --confirm-cost et --max-usd.")
        est = a.max_usd
    else:
        pin, pout = price(a.model)
        est = (len(brief) / 3.5 * pin + a.max_output * pout) / 1e6
        if est > POLICY["api"]["per_call_max_usd"] and not a.confirm_cost:
            die(f"coût estimé {est:.3f} $ > plafond par appel {POLICY['api']['per_call_max_usd']} $ "
                "(accord utilisateur + --confirm-cost requis)")
    if spent + est > budget:
        die(f"budget API du jour dépassé : dépensé {spent:.3f} $ + estimé {est:.3f} $ > {budget} $ (policy.json)")

    meta = new_run("api", a, brief)
    meta.update(model=a.model, agent=a.agent, mode="remote" if a.agent else "read", est_usd=round(est, 4))
    save(meta)

    client = api_client()
    kw = {"input": brief}
    if a.agent:
        kw["agent"] = a.agent
        if a.agent.startswith("antigravity"):
            kw["environment"] = "remote"
    else:
        kw["model"] = a.model
        gen = {"max_output_tokens": a.max_output}
        if a.thinking:
            gen["thinking_level"] = a.thinking
        kw["generation_config"] = gen
    sp = RUNS / meta["id"] / "schema.json"
    if sp.exists():
        kw["response_format"] = {"type": "text", "mime_type": "application/json",
                                 "schema": json.loads(sp.read_text(encoding="utf-8"))}
    if a.tools:
        kw["tools"] = [{"type": t} for t in a.tools]
    background = bool(a.agent) or a.background
    if background:
        kw["background"] = True

    import time
    try:
        it = client.interactions.create(**kw)
        meta["interaction_id"] = it.id; save(meta)
        t0 = time.time()
        while background and it.status in ("in_progress", "queued", None):
            if time.time() - t0 > a.timeout:
                meta["status"] = "failed"; meta["error"] = "timeout (interaction toujours en cours côté serveur)"
                save(meta); die("délai dépassé", id=meta["id"], interaction_id=it.id)
            time.sleep(10)
            it = client.interactions.get(it.id)
    except Exception as e:  # erreur API (quota, modèle inconnu...)
        meta["status"] = "failed"; meta["error"] = str(e)[:2000]; save(meta)
        die("appel API échoué", id=meta["id"], detail=str(e)[:800])

    if it.status not in ("completed", None):
        meta["status"] = "failed"; meta["error"] = f"status={it.status}"; save(meta)
        die(f"interaction terminée avec le statut {it.status}", id=meta["id"])

    # Texte + médias
    texts, media = [], []
    outdir = RUNS / meta["id"] / "media"
    ext = {"image": "png", "audio": "wav", "video": "mp4"}
    for step in (it.steps or []):
        if getattr(step, "type", None) != "model_output":
            continue
        for c in (step.content or []):
            if c.type == "text":
                texts.append(c.text)
            elif c.type in ext and getattr(c, "data", None):
                outdir.mkdir(exist_ok=True)
                f = outdir / f"{c.type}_{len(media) + 1}.{ext[c.type]}"
                f.write_bytes(base64.b64decode(c.data))
                media.append(str(f))
    text = "\n".join(texts) or (getattr(it, "output_text", None) or "")
    u = getattr(it, "usage", None)
    tin = getattr(u, "total_input_tokens", 0) or 0
    tout = (getattr(u, "total_output_tokens", 0) or 0) + (getattr(u, "total_thought_tokens", 0) or 0)
    pin, pout = price(a.model or "_agent")
    if a.agent:
        pin, pout = POLICY["api"]["prices_per_mtok"]["_agent_default"]
    cost = (tin * pin + tout * pout) / 1e6
    meta.update(usage={"input": tin, "output_and_thinking": tout}, cost_usd=round(cost, 5), media=media)
    (RUNS / meta["id"] / "response.md").write_text(text, encoding="utf-8")
    save(meta)
    structured = None
    if sp.exists():
        try:
            structured = json.loads(text)
        except ValueError:
            pass
    finish(meta, text, structured, None)


def finish(meta, text, structured, gates):
    leaks = find_secrets(text)
    emit({"ok": True, "id": meta["id"], "status": meta["status"], "model": meta.get("model") or meta.get("agent"),
          "mode": meta.get("mode"), "cost_usd": meta.get("cost_usd"), "usage": meta.get("usage"),
          "media": meta.get("media"), "worktree": meta.get("worktree"), "warning": meta.get("warning"),
          "secret_patterns_in_output": leaks or None, "gates": gates,
          "structured_output": structured,
          "response": text if len(text) <= 8000 else text[:8000] + f"\n[... tronqué, complet dans {RUNS / meta['id'] / 'response.md'}]",
          "next": f"VÉRIFICATION OBLIGATOIRE : déléguer à l'agent gemini-verificateur avec l'id {meta['id']} "
                  "(il exécute `orch.py gate` puis rend son verdict)."})


# ---------------------------------------------------------------- portes déterministes
ARTIFACTS = ["__pycache__", "*.pyc", ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules",
             ".coverage", "htmlcov", "*.egg-info", ".tox"]

def changed_files(meta):
    # Les artefacts produits en LANÇANT les tests (gate --tests) ne sont pas des modifications de Gemini :
    # on les exclut du périmètre et du patch, sinon la vérification se sabote elle-même.
    wt = meta["worktree"]
    sh(["git", "-C", wt, "reset", "-q"])
    excl = [f":(exclude,glob)**/{p}" for p in ARTIFACTS] + [f":(exclude,glob)**/{p}/**" for p in ARTIFACTS]
    sh(["git", "-C", wt, "add", "-A", "--", "."] + excl)
    names = sh(["git", "-C", wt, "diff", "--cached", "--name-only", meta["base"]]).stdout.split()
    # En OCTETS : le mode texte de Python convertirait LF -> CRLF sous Windows et casserait le patch.
    raw = subprocess.run(["git", "-C", wt, "diff", "--cached", "--binary", meta["base"]],
                         capture_output=True, timeout=120).stdout
    return names, raw

def run_gates(meta, tests=None, test_timeout=600):
    d = RUNS / meta["id"]
    g = {"at": now().isoformat(), "checks": {}}
    text = (d / "response.md").read_text(encoding="utf-8") if (d / "response.md").exists() else ""
    g["checks"]["secrets_in_output"] = {"ok": not find_secrets(text), "patterns": find_secrets(text)}
    if (d / "schema.json").exists():
        import jsonschema
        try:
            jsonschema.validate(json.loads(text), json.loads((d / "schema.json").read_text(encoding="utf-8")))
            g["checks"]["schema"] = {"ok": True}
        except Exception as e:
            g["checks"]["schema"] = {"ok": False, "error": str(e)[:500]}
    if meta.get("mode") == "edit":
        names, raw = changed_files(meta)
        diff = raw.decode("utf-8", errors="replace")
        out_of_scope = [n for n in names if not match_any(n, meta["allow"])]
        forbidden = [n for n in names if match_any(n, POLICY["edit"]["never_allow"])]
        g["changed_files"] = names
        g["checks"]["scope"] = {"ok": not out_of_scope and not forbidden,
                                "out_of_scope": out_of_scope, "forbidden": forbidden}
        g["checks"]["non_empty_diff"] = {"ok": bool(names)}
        g["checks"]["secrets_in_diff"] = {"ok": not find_secrets(diff), "patterns": find_secrets(diff)}
        pf = d / "changes.patch"
        if meta["status"] == "verified" and pf.exists() and pf.read_bytes() != raw:
            # Le livrable a changé après le verdict : le verdict ne vaut plus, re-vérification obligatoire.
            meta["status"] = "unverified"
            meta["verdict_revoked"] = {"at": now().isoformat(), "previous": meta.get("verdict"),
                                       "reason": "diff modifié après vérification"}
            meta["verdict"] = None
        pf.write_bytes(raw)
    if tests:
        cwd = meta.get("worktree") or meta.get("dir")
        try:
            p = subprocess.run(tests, cwd=cwd, shell=True, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=test_timeout)
            g["checks"]["tests"] = {"ok": p.returncode == 0, "cmd": tests, "rc": p.returncode,
                                    "tail": (p.stdout + p.stderr)[-3000:]}
        except subprocess.TimeoutExpired:
            g["checks"]["tests"] = {"ok": False, "cmd": tests, "error": "timeout"}
    g["ok"] = all(c["ok"] for c in g["checks"].values())
    meta["gates"] = g
    save(meta)
    return g

def cmd_gate(a):
    meta = load(a.id)
    emit({"ok": True, "id": a.id, "gates": run_gates(meta, a.tests, a.test_timeout)})

def cmd_show(a):
    meta = load(a.id)
    d = RUNS / a.id
    emit({"ok": True, "meta": meta, "files": sorted(str(p) for p in d.rglob("*") if p.is_file())})


# ---------------------------------------------------------------- verdict / merge
def cleanup_worktree(meta):
    wt = meta.get("worktree")
    if wt and Path(wt).exists() and not any(m.get("worktree") == wt and m["status"] in OPEN and m["id"] != meta["id"]
                                            for m in all_runs()):
        sh(["git", "-C", meta["root"], "worktree", "remove", "--force", wt])

def cmd_verdict(a):
    meta = load(a.id)
    if meta["status"] not in OPEN:
        die(f"exécution déjà close (statut {meta['status']})")
    if a.verdict == "verified":
        g = meta.get("gates")
        if not g:
            die("aucune porte exécutée : lance `orch.py gate ID` avant un verdict 'verified'")
        if not g["ok"]:
            die("les portes ont échoué : verdict 'verified' impossible", gates=g)
    meta["status"] = a.verdict
    meta["verdict"] = {"by": a.by, "at": now().isoformat(), "notes": a.notes}
    save(meta)
    if a.verdict in ("rejected", "abandoned"):
        cleanup_worktree(meta)
    emit({"ok": True, "id": a.id, "status": meta["status"]})

def cmd_merge(a):
    meta = load(a.id)
    if meta.get("mode") != "edit":
        die("rien à fusionner : exécution sans édition")
    if meta["status"] != "verified":
        die(f"fusion refusée : statut {meta['status']} (il faut 'verified' par le vérificateur)")
    patch = RUNS / a.id / "changes.patch"
    names, raw = changed_files(meta)
    if raw != patch.read_bytes():
        die("le worktree a changé depuis la vérification : relancer gate + vérification")
    root = meta["root"]
    # 1er choix : `git apply` simple -> arbre de travail SEULEMENT, l'index de l'utilisateur reste intact.
    if sh(["git", "-C", root, "apply", "--check", str(patch)]).returncode == 0:
        sh(["git", "-C", root, "apply", str(patch)], check=True)
        how, note = "apply", ("modifications appliquées à l'arbre de travail, ni indexées ni commitées : "
                              "relire `git diff` avant de committer")
    else:
        # Repli : fusion à 3 voies (le fichier a bougé depuis la base). --3way écrit forcément dans l'index.
        chk = sh(["git", "-C", root, "apply", "--3way", "--check", str(patch)])
        if chk.returncode != 0:
            die("le patch ne s'applique pas au dépôt, même en fusion à 3 voies", stderr=chk.stderr[-1500:])
        sh(["git", "-C", root, "apply", "--3way", str(patch)], check=True)
        how, note = "apply --3way", ("fichiers modifiés depuis la base : fusion à 3 voies, les modifications sont "
                                     "INDEXÉES (pas commitées). `git restore --staged <fichiers>` pour les désindexer.")
    # Seul l'orchestrateur peut arriver ici (hook guard.py) : on le consigne.
    meta.update(status="merged", merged_at=now().isoformat(), merged_by="orchestrateur", merge_method=how)
    save(meta)
    cleanup_worktree(meta)
    emit({"ok": True, "id": a.id, "applied_files": names, "method": how, "note": note})


# ---------------------------------------------------------------- CLI
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("status"); sp.add_parser("pending")

    r = sp.add_parser("run")
    r.add_argument("--brief", required=True); r.add_argument("--task", required=True, help="libellé court")
    r.add_argument("--model"); r.add_argument("--mode", choices=["read", "edit"], default="read")
    r.add_argument("--dir", default="."); r.add_argument("--allow", action="append")
    r.add_argument("--schema"); r.add_argument("--criteria"); r.add_argument("--timeout", type=int, default=600)
    r.add_argument("--continue", dest="continue_run"); r.add_argument("--ack-sensitive", action="store_true")

    p = sp.add_parser("api")
    p.add_argument("--brief", required=True); p.add_argument("--task", required=True)
    p.add_argument("--model"); p.add_argument("--agent"); p.add_argument("--thinking")
    p.add_argument("--schema"); p.add_argument("--criteria"); p.add_argument("--tools", nargs="*")
    p.add_argument("--max-output", type=int, default=8192); p.add_argument("--background", action="store_true")
    p.add_argument("--timeout", type=int, default=1800); p.add_argument("--confirm-cost", action="store_true")
    p.add_argument("--max-usd", type=float, default=1.0); p.add_argument("--ack-sensitive", action="store_true")

    g = sp.add_parser("gate"); g.add_argument("id"); g.add_argument("--tests")
    g.add_argument("--test-timeout", type=int, default=600)
    s = sp.add_parser("show"); s.add_argument("id")
    v = sp.add_parser("verdict"); v.add_argument("id")
    v.add_argument("verdict", choices=["verified", "rejected", "abandoned"])
    v.add_argument("--notes", required=True); v.add_argument("--by", default="orchestrateur")
    m = sp.add_parser("merge"); m.add_argument("id")

    a = ap.parse_args()
    {"status": cmd_status, "pending": cmd_pending, "run": cmd_run, "api": cmd_api, "gate": cmd_gate,
     "show": cmd_show, "verdict": cmd_verdict, "merge": cmd_merge}[a.cmd](a)

if __name__ == "__main__":
    main()
