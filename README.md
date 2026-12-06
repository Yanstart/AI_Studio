# AI_Studio — Claude orchestre, Gemini exécute, un vérificateur valide

Dispositif pour [Claude Code](https://claude.com/claude-code) qui délègue des sous-tâches aux
modèles Gemini (Gemini 4, Nano Banana, Omni, TTS, agents Deep Research et Antigravity) **sans
jamais accepter une sortie non vérifiée**. Les règles ne reposent pas sur la discipline du modèle :
elles sont imposées par des hooks.

```
 Utilisateur
     │
 Claude (orchestrateur) ── découpe, choisit le modèle, rédige le brief, gère quota et budget
     │  orchestrator/orch.py run|api  ◄── seul point d'entrée (hook guard.py bloque le reste)
     ▼
 Gemini (exécutant) ── Antigravity CLI (quota du compte) ou API Gemini (clé dans le coffre Windows)
     │  registre runs/<id>/ : brief, réponse, patch ; statut "unverified"
     ▼
 Portes déterministes (orch.py gate) : périmètre, secrets, schéma JSON, tests
     ▼
 gemini-verificateur (sous-agent Claude, contexte vierge, sans droit d'écriture)
     │  seul autorisé à rendre verified / rejected
     ▼
 orch.py merge (orchestrateur uniquement) : patch appliqué à l'arbre de travail, non commité
     ▲
 hook Stop : bloque la fin du tour tant qu'une sortie reste "unverified"
```

## Garanties et leur mécanisme

| Garantie | Mécanisme |
|---|---|
| Pas d'appel à Gemini hors contrôle | `guard.py` refuse `agy`, `gemini -p`, l'API brute et la lecture de la clé |
| Quota et budget maîtrisés | `orch.py` lit `agy usage`, applique les seuils et budgets de `policy.json` ; agents payants sur accord explicite |
| Droits d'édition bornés | `--mode edit` : dépôt git + liste blanche `--allow` ; Gemini travaille dans un worktree séparé ; fichiers sensibles interdits |
| Pas de fuite de secrets | briefs, réponses et diffs scannés ; répertoire contenant `.env`/clés refusé sauf accord |
| Pas de données personnelles ou de santé | briefs scannés (NISS, IBAN, FHIR clinique, HL7) et répertoires (exports patients, DICOM…) : refus sauf accord explicite. Raisons : relecture humaine possible côté Antigravity, usage clinique interdit par les CGU de l'API, RGPD art. 9 (voir `skills/gemini-executant/references/conditions.md`) |
| Séparation des tâches | verdict `verified`/`rejected` réservé au sous-agent `gemini-verificateur` (`agent_type` du hook) ; `merge` réservé à l'orchestrateur |
| Pas d'oubli de vérification | hook `Stop` |
| Verdict périmé invalidé | si le diff change après le verdict, il est révoqué |
| Pas d'auto-assouplissement | toute modification de l'orchestrateur ou du prompt du vérificateur demande l'accord de l'utilisateur |

**Limite assumée** : `guard.py` analyse le texte des commandes. Il arrête les oublis et les dérives,
pas un contournement délibéré (un script qui appellerait `agy` en interne). C'est un garde-fou, pas
un bac à sable.

## Structure

```
orchestrator/        orch.py (CLI), policy.json (seuils, budgets, motifs de secrets), hooks/
skills/              gemini-executant : protocole + référence des modèles (references/modeles.md)
agents/              gemini-verificateur.md : prompt du vérificateur
tests/test_guard.py  banc de test du garde-fou (31 cas)
tests/test_policy.py motifs secrets / données personnelles et santé (18 cas)
install.ps1          liens symboliques vers ~/.claude + hooks dans settings.json
```

`orchestrator/runs/` (registre) et `orchestrator/worktrees/` restent locaux (`.gitignore`).

## Installation (Windows)

1. Mode développeur Windows activé (liens symboliques), Python 3.12+, git.
2. [Antigravity CLI](https://antigravity.google) installé et connecté (`agy`), pour la voie gratuite.
3. `pip install google-genai keyring jsonschema`
4. Optionnel, voie API : clé AI Studio dans le Gestionnaire d'identifiants Windows, **jamais dans un fichier** :
   `python -c "import keyring,getpass; keyring.set_password('gemini-api','default',getpass.getpass('Cle: '))"`
5. `./install.ps1`, puis redémarrer Claude Code.

## Usage

Dans Claude Code : « fais analyser ce dépôt par Gemini », « demande un second avis à Gemini Carbon »,
« génère une image avec Nano Banana »… La skill `gemini-executant` décrit le protocole complet.

```
python ~/.claude/gemini-orch/orch.py status     # quota, budget, exécutions en attente
python ~/.claude/gemini-orch/orch.py pending    # sorties non vérifiées
python tests/test_guard.py                      # le garde-fou fait-il toujours son travail ?
```

## Historique

Les décisions et leurs raisons sont dans les messages de commit (`git log`).
