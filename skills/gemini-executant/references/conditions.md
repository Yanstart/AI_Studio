# Conditions d'utilisation — ce qui encadre l'orchestrateur (lues le 2026-12-06)

Textes officiels : https://antigravity.google/terms/ (non daté, réécrit fin novembre 2026) et
https://aistudio.google.com/docs/terms (« Effective March 23, 2026 »). Non lus : Google Terms of
Service, Prohibited Use Policy, liste des régions. **Relire les textes avant tout usage commercial.**

## Antigravity (abonnement, `orch.py run`)

| Point | Texte (§) | Conséquence pour nous |
|---|---|---|
| Headless / sous-agent | § 6 : « using the Antigravity CLI in headless mode », « calling it as a tool or subagent from another harness » — harness **non modifié** | notre usage est explicitement permis |
| Jetons OAuth | § 6 : interdit de les utiliser « directly within third-party software … outside the official Antigravity runtime » | ne jamais lire/copier les identifiants d'Antigravity |
| Proxy | § 6 : interdit de l'utiliser comme « raw model proxy » d'une boucle d'agent externe | déléguer des tâches complètes, pas relayer des appels de modèle |
| Partage | § 6 : interdit « sharing, pooling, or reselling individual entitlements » | un abonnement = une personne |
| Sanction | § 6 : suspension de l'accès Antigravity, recours possible, « no impact on your broader Google account » | |
| Données | § 5 : interactions utilisées pour améliorer les produits ; « employees and contractors may … review » ; désactivable dans les réglages (télémétrie) | **pas de données confidentielles** ; télémétrie à couper |

## API Gemini (clé, `orch.py api`)

| Point | Texte | Conséquence |
|---|---|---|
| Public visé | « for professional or business purposes, not for consumer use » | usage de développeur |
| Âge | 18 ans minimum | |
| Données, quota gratuit | utilisées pour améliorer les produits, relecture humaine possible ; « Do not submit sensitive, confidential, or personal information » | hors EEE : rien de sensible sur une clé gratuite |
| Données, EEE/Suisse/UK | les règles des services payants s'appliquent « to all Services, including … unpaid quota » | depuis la Belgique : pas d'entraînement sur nos requêtes |
| Données, payant | pas d'usage pour améliorer les produits ; journalisation limitée (abus) | |
| Agents | « You will not automatically bypass any requests for human confirmation » | jamais de `--confirm-cost` sans accord réel |
| Santé | « You may not use the Services in clinical practice, to provide medical advice » | Gemini hors de toute décision clinique |
| Concurrence | interdit de développer des modèles concurrents | |
| Apps publiées en UE | seuls les services payants pour des clients API offerts aux utilisateurs EEE/CH/UK | si AI Studio devient une app publique |
