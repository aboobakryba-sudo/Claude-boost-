# Meeting Coach

Application de coaching de réunion avec capture micro du navigateur, transcription en direct, coaching contextuel et compte rendu.

## Fonctionnalités

- Création et liste des réunions réservées à leur propriétaire authentifié.
- Capture du micro et transcription Mistral temps réel lorsque les identifiants de l’appelant sont disponibles.
- Transcription, messages, audio, résumé et plan d’action scopés par utilisateur sur les routes HTTP et WebSocket.
- Coaching proactif local affiché dans le flux WebSocket à partir du transcript.
- Chat de coaching et génération du compte rendu via l’agent configuré.
- Consentement explicite dans l’interface avant le démarrage de l’enregistrement.

## Prérequis et limites

- Les routes de réunion exigent un appelant authentifié. Le gateway Mistral fourni son jeton ; l’API résout alors l’identité via `/v1/users/me`. Sans identité vérifiable, les routes répondent 401 et le WebSocket est refusé avant acceptation.
- `MISTRAL_API_KEY` est nécessaire pour la transcription Voxtral et l’agent externe dans l’implémentation actuelle. Le gateway est requis pour authentifier les routes. Tavily reste optionnel.
- Les enregistrements créés avant l’activation de la propriété restent inaccessibles après la migration `meeting_coach_0002` ; ils ne sont pas attribués arbitrairement à un utilisateur.
- Teams/Meet n’est pas un mode opérationnel. Voir [TEAMS_MEET.md](TEAMS_MEET.md) pour le consentement individuel et l’intégration officielle requises.
- Les tests avec doublures ne valident pas une capture Teams/Meet, un modèle Whisper local ou un service Mistral externe.

## Développement

```bash
bun run install-all
mistral dev --no-open
```

## Vérifications

```bash
bun run check
bash tools/uv.sh run --all-packages pytest --confcutdir=. --rootdir=. apps/api/tests apps/agent/tests packages/py/db/tests --ignore=packages/py/db/tests/test_db_metrics_pg.py -q
cd apps/web && bun test --preload ./src/test/setup.js
```

Le workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) exécute aussi les contrats Postgres, les builds, les types, le lint et les audits. Une CI verte ne vaut pas validation des intégrations externes ou d’une réunion Teams/Meet réelle.

## Déploiement

Voir [DEPLOY.md](DEPLOY.md) pour la séparation frontend/API, les targets Docker de production et les prérequis d’authentification.
