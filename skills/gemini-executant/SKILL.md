---
name: gemini-executant
description: Claude orchestre, Gemini exécute, un vérificateur indépendant valide. Déléguer une sous-tâche à Gemini (Gemini 4 Hydrogen/Neon/Carbon/Argon, Flash-Lite, Nano Banana, Omni, TTS) ou à un agent géré Google (Antigravity, Deep Research) via l'orchestrateur ~/.claude/gemini-orch/orch.py, qui contrôle quota, budget et droits d'édition. À utiliser quand l'utilisateur demande de faire travailler Gemini, un second avis Gemini, une recherche approfondie, de la génération d'images/vidéo/voix, le traitement d'un très gros contexte (1M tokens), ou d'économiser le quota Claude sur des tâches d'exécution.
---

# Gemini exécutant — protocole d'orchestration

```
 Utilisateur
     │
 Claude (orchestrateur) ── découpe, choisit le modèle, rédige le brief, décide du budget
     │  python ~/.claude/gemini-orch/orch.py run|api        ◄── seul point d'entrée
     ▼                                                         (hook guard.py bloque le reste)
 Gemini (exécutant) ── agy (quota compte Google) ou API (clé du coffre, payant)
     │  registre runs/<id>/ : brief, réponse, patch, statut "unverified"
     ▼
 Portes déterministes (orch.py gate) : périmètre, secrets, schéma, tests
     ▼
 gemini-verificateur (sous-agent Claude, contexte vierge, sans droit d'écriture)
     │  seul autorisé à rendre verified/rejected (hook : agent_type)
     ▼
 orch.py merge (patch appliqué, NON commité) ── Claude répond à l'utilisateur
     ▲
 hook Stop : bloque la fin du tour tant qu'une sortie reste "unverified"
```

`O="python ~/.claude/gemini-orch/orch.py"`. Toutes les sorties sont du JSON.

## 1. Avant de déléguer

`$O status` → quota agy (%), budget API du jour, exécutions en attente.
Ne pas déléguer : tâche plus courte que son brief, décisions de l'utilisateur, secrets,
actions irréversibles ou tournées vers l'extérieur.

### Données : ce qui ne part jamais chez Gemini

Conditions d'utilisation lues le 2026-12-06 (détails : `references/conditions.md`) :
- **Antigravity** (voie `run`) : Google peut utiliser les interactions pour améliorer ses produits et
  les faire **relire par des humains** (télémétrie active par défaut). L'appel headless comme
  sous-agent est explicitement permis (§ 6) ; ne jamais toucher aux jetons OAuth d'Antigravity.
- **API** (voie `api`) : depuis l'EEE/Suisse/UK, pas d'entraînement même sur quota gratuit ;
  **usage clinique et conseil médical interdits** ; ne jamais contourner une confirmation humaine.

Donc : aucun secret (refus absolu), et aucune donnée personnelle ou de santé (NISS, IBAN,
ressources FHIR cliniques, HL7, DICOM, exports patients). `orch.py` refuse ces briefs et ces
répertoires ; `--ack-sensitive` seulement après accord **explicite** de l'utilisateur, de
préférence sur des données anonymisées ou synthétiques. Projet e-santé : Gemini peut aider sur
le code et des données synthétiques, jamais dans une décision clinique.

## 2. Choisir la voie et le modèle (détails : `references/modeles.md`)

**Voie agy (défaut, quota du compte, gratuit)** — `$O run` :

| Tâche                                            | `--model`                      |
|--------------------------------------------------|--------------------------------|
| Extraction, reformatage, résumé, mécanique       | `gemini-4-hydrogen-low`        |
| Code courant, analyse de dépôt (défaut)          | `gemini-4-hydrogen-medium`     |
| Feature, refactor, revue                         | `gemini-4-hydrogen-high` / `gemini-4-neon-medium` |
| Problème long, science, architecture             | `gemini-4-neon-high`           |
| Bug très dur, sécurité, second avis expert       | `gemini-4-carbon-high`         |

**Voie API (payante, budget dans policy.json)** — `$O api`, seulement si agy ne sait pas faire :
médias (`gemini-nano-banana-2.1`, `gemini-3-pro-image`, `gemini-omni-1.2-flash`,
`gemini-3.8-flash-tts`), sortie structurée stricte à bas coût (`gemini-3.5-flash-lite`),
outils serveur (`--tools google_search url_context code_execution`), long decode, ou agents gérés :
- `--agent deep-research-preview-04-2026` (ou `deep-research-max-preview-04-2026`) : rapport sourcé.
- `--agent antigravity-preview-09-2026` : agent généraliste dans un bac à sable Linux Google
  (pas d'accès à tes fichiers locaux).
Les agents coûtent 100k à 3M tokens : **demander l'accord de l'utilisateur**, puis
`--confirm-cost --max-usd N`. L'orchestrateur refuse sinon.

## 3. Brief (fichier dans le scratchpad, `--brief`)

Gemini ne voit rien de la conversation :
```
CONTEXTE  : projet, objectif, contraintes (langage, versions, conventions)
TÂCHE     : une seule, livrable vérifiable
ENTRÉES   : chemins exacts relatifs à --dir, ou données inline
PÉRIMÈTRE : ce qu'il ne doit PAS faire
SORTIE    : format exact, langue
CRITÈRES  : comment on saura que c'est réussi (le vérificateur s'en sert)
```
Le brief est refusé s'il contient un motif de secret. `--criteria F` ajoute des critères à part.

## 4. Lancer

```bash
$O run --task "analyse auth" --dir <projet> --brief b.md                       # lecture seule
$O run --task "fix moyenne" --mode edit --allow "src/calc.py" --allow "tests/test_calc.py" \
       --dir <dépôt git> --brief b.md --model gemini-4-hydrogen-medium         # édition isolée
$O run --task "..." --continue <id> --brief suite.md                           # même conversation
$O api --task "logo" --model gemini-nano-banana-2.1 --brief b.md               # → runs/<id>/media/
$O api --task "veille" --agent deep-research-preview-04-2026 --brief b.md --confirm-cost --max-usd 3
```
Droits d'édition (imposés par orch.py) : `--mode edit` exige un dépôt git et une liste blanche
`--allow`. Gemini travaille dans un **worktree séparé** ; ton répertoire n'est pas touché.
Fichiers sensibles dans `--dir` (.env, clés…) : refus, sauf `--ack-sensitive` après accord de
l'utilisateur. Tâches indépendantes : plusieurs appels en parallèle (`run_in_background`).

## 5. Vérifier (OBLIGATOIRE, non contournable)

Après chaque exécution réussie, lancer l'agent **`gemini-verificateur`** avec l'id, la commande
de tests si elle existe, et les points d'attention. Il exécute `gate`, contrôle sur le fond et rend
le verdict. L'orchestrateur ne peut pas rendre `verified`/`rejected` lui-même (hook).
- **rejected** → lire les correctifs attendus, relancer (`--continue`) ou monter d'un modèle.
  Après deux rejets, Claude fait la tâche lui-même.
- **verified** + mode edit → `$O merge <id>` (réservé à l'orchestrateur, hook) : patch appliqué à
  l'arbre de travail, ni indexé ni commité. Si le fichier a bougé depuis la base, repli en fusion
  à 3 voies : la modification est alors indexée (la sortie le signale).
- Sortie écartée sans vérification : `$O verdict <id> abandoned --notes "raison"`.

Dans la réponse à l'utilisateur : ce qui a été délégué, à quel modèle, le coût (API), le verdict.

## 6. Pannes connues

- `gemini` CLI (login perso) : abandonné par Google → agy. `agy` en direct : bloqué par le hook.
- « authentication timed out » isolé : relancer une fois. Auth expirée : l'utilisateur lance `agy`.
- Quota sous le seuil du modèle : orch.py refuse → modèle plus léger ou attendre (`$O status`).
- Modifier policy.json, orch.py ou les hooks déclenche une demande d'accord : normal.
