# Meeting Coach

Application Mistral Apps pour enregistrer une réunion en présentiel, transcrire l’audio en direct avec identification des locuteurs, poser des questions au coach, rechercher des informations web avec citations et générer un compte rendu avec des actions.

## Fonctionnalités

- Capture du micro du navigateur et transcription Mistral temps réel.
- Transcript live et segments par locuteur.
- Enregistrement audio conservé dans Postgres pour relecture.
- Chat de coaching adossé à l’agent et au connecteur Tavily.
- Compte rendu et plan d’action à la fin de la réunion.
- Tableau de bord TanStack Start et API FastAPI.

## Prérequis

- Docker pour Postgres en développement local.
- `MISTRAL_API_KEY` pour la transcription temps réel.
- Un connecteur Tavily avec une connexion workspace nommée `tavily-shared`.
- Paiement à l’usage ou offre Enterprise pour le déploiement managed.
- Consentement des participants avant enregistrement ; définir une durée de rétention de l’audio.

## Développement

```bash
bun run install-all
mistral dev --no-open
```

## Vérifications

```bash
bun run check
bash tools/uv.sh run --all-packages pytest apps/api/tests
bash tools/uv.sh run --all-packages pytest apps/agent/tests
```

Le déploiement se fait depuis un commit poussé sur GitHub avec `mistral deploy`.
