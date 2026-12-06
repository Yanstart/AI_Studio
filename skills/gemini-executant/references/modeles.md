# Modèles Gemini — référence (relevée le 2026-12-06)

Sources : documentation officielle via le MCP `geminiDocs` (`gemini-api-guides/latest-model.md`)
et `agy models` sur le compte de l'utilisateur. **Les noms changent vite** : en cas de doute,
relancer `~/.gemini/bin/agy.exe models` et `gemini_search_docs("latest models")`.

## A. Accessibles maintenant via Antigravity CLI (`agy`), compte Google, sans clé API

Quota partagé "Gemini Models" : fenêtre de 5 h + plafond hebdomadaire (`agy usage`).
Le suffixe = niveau de réflexion (thinking level). Plus haut = meilleur raisonnement, plus lent, plus de quota.

| Modèle (famille)  | IDs agy                                   | Profil                                                   |
|-------------------|-------------------------------------------|----------------------------------------------------------|
| Gemini 4 Hydrogen | `gemini-4-hydrogen-{low,medium,high,xhigh}` | Rapide, polyvalent : code courant, agentique, multimodal. **Défaut.** |
| Gemini 4 Neon     | `gemini-4-neon-{low,medium,high,xhigh}`     | Frontier, vitesse modérée : génie logiciel complexe, sciences, travail de fond. |
| Gemini 4 Carbon   | `gemini-4-carbon-{low,medium,high}`         | Le plus fort en raisonnement, délibéré (lent) : bugs durs, preuves, sécurité, précision multimodale. |
| Orchestrator      | `gemini-pro-orchestrator[-neon,-argon]`     | Mode agent orchestrateur côté Google. Ne pas l'utiliser ici : c'est Claude qui orchestre. |

(agy liste aussi des modèles Claude : inutiles ici, on délègue *vers* Gemini.)

## B. Gamme complète de l'API Gemini (nécessite une clé `GEMINI_API_KEY` d'AI Studio)

Texte / code / raisonnement (tous : 1M tokens de contexte, entrées texte+image+audio+vidéo+PDF,
Google Search grounding, code execution, function calling, computer use, structured output) :

| ID API                  | Prix /1M (in/out) | Vitesse    | Thinking (défaut en gras)          |
|-------------------------|-------------------|------------|------------------------------------|
| `gemini-4-carbon`       | 2.00 / 10.00      | Délibéré   | low, **medium**, high              |
| `gemini-4-neon`         | 3.00 / 15.00      | Modéré     | low, medium, **high**, xhigh       |
| `gemini-4-hydrogen`     | 1.50 / 7.50       | Rapide     | low, medium, **high**, xhigh       |
| `gemini-4-argon`        | —                 | Plus rapide que Carbon, intelligence Gemini 4 | — |
| `gemini-3.5-flash-lite` | 0.30 / 2.50       | Le plus rapide | **minimal**, low, medium, high |

Sortie max 64K, jusqu'à 1M en *long decode* (Gemini 4).

Modèles spécialisés (API uniquement, pas via agy) :

| Besoin                         | Modèle                                   |
|--------------------------------|------------------------------------------|
| Image (génération/édition)     | `gemini-nano-banana-2.1` (défaut), `gemini-3-pro-image` (4K, mises en page), `gemini-3.1-flash-lite-image` (latence minimale). Imagen est arrêté. |
| Vidéo (génération/édition 4K + audio) | `gemini-omni-1.2-flash`           |
| Voix temps réel / vidéo live   | `gemini-3.8-live`                        |
| Synthèse vocale (130 langues)  | `gemini-3.8-flash-tts`                   |
| Transcription (diarisation)    | `gemini-3.5-transcribe`                  |
| Recherche approfondie (agent)  | `deep-research-preview-04-2026` (Interactions API, exécution en arrière-plan) |

## C. Agents gérés (API, Interactions API, `background=True`, preview)

| Agent                                | Rôle                                                              |
|--------------------------------------|-------------------------------------------------------------------|
| `antigravity-preview-09-2026`        | Généraliste sur Gemini 4 Hydrogen, bac à sable Linux Google (code, fichiers, web). `environment="remote"`. Personnalisable (instructions, skills, données) et sauvegardable (`client.agents.create`). |
| `deep-research-preview-04-2026`      | Recherche multi-étapes, rapport cité. Rapide.                     |
| `deep-research-max-preview-04-2026`  | Idem, exhaustivité maximale.                                      |
| CodeMender (`CodeMenderAgentConfig`) | Recherche/correction de vulnérabilités. Présent dans le SDK, pas dans les guides : accès probablement restreint. |

Coût : 100k à 3M tokens par interaction (calcul du bac à sable gratuit pendant la preview).
Le bac à sable a un accès réseau sortant illimité par défaut (allowlist possible).

Vérifié avec la clé de l'utilisateur le 2026-12-06 : 67 modèles visibles, dont tous ceux cités ici
(+ `gemini-4-live`, `gemini-4-live-translate`, `nano-banana-pro-preview`, `gemini-omni-1.1-flash`).

Fonctions de plateforme utiles : Interactions API (état côté serveur), File API (2 Go, gratuite),
File Search (RAG géré), URL context, Maps grounding, inférence Flex (moins chère, plus lente)
et Priority, Batch.
