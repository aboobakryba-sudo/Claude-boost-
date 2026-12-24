# Déploiement

## Séparation frontend et API

Deux services web distincts sont attendus :

- **API FastAPI** avec `deploy/docker/Dockerfile.api`, target `production`, port `3000`.
- **Frontend TanStack Start** avec `deploy/docker/Dockerfile.web`, target `production`, port `3001`.
- L’agent utilise `deploy/docker/Dockerfile.agent`, target `production`.

Les stages `production` sont les derniers stages de leurs Dockerfiles, donc un build Docker sans `--target` ne retombe plus sur un serveur de développement. `mistral.json` sélectionne explicitement ces targets.

### Variables et URL

Pour l’API :

- `DATABASE_URL` : URL Postgres/Neon au format `postgresql+asyncpg://...`.
- `CORS_ORIGIN` : origine du frontend, par exemple `https://meeting-coach-web.onrender.com`. Plusieurs origines peuvent être séparées par des virgules. Les cookies sont autorisés avec cette liste.
- `MISTRAL_API_KEY` : nécessaire pour Voxtral et l’agent externe dans l’implémentation actuelle ; ne jamais la mettre dans le frontend. Le gateway d’authentification est un réglage distinct.
- `TAVILY_CREDENTIALS_NAME` : vide pour désactiver la recherche web.
- Le gateway d’authentification doit fournir le jeton d’appelant et permettre la résolution de `/v1/users/me`. Sans cette identité vérifiable, les routes de réunion refusent l’accès ; ne pas contourner ce refus avec un en-tête utilisateur forgeable.

Pour le frontend, au moment du build :

- `VITE_API_URL=https://meeting-coach-api.onrender.com` : origine publique du service API, sans `/api` final obligatoire.
- `APP_NAME=Meeting Coach`.

Le client HTTP utilise cette origine avec `credentials: "include"`. Les URL audio et les URL WebSocket sont construites depuis la même origine ; HTTPS devient automatiquement `wss`. Une URL same-origin reste utilisable derrière un reverse proxy qui route `/api` vers l’API.

## Migrations

Le CMD de production de l’API ne lance pas les migrations. Exécuter une fois :

```bash
bash tools/db.sh migrate
```

avec `DATABASE_URL`, ou configurer la commande de pré-démarrage du service. La migration `meeting_coach_0002` ajoute `owner_id` et laisse les anciennes réunions sans propriétaire accessible à personne.

## Option gratuite et limites

Render Free peut héberger les deux services web et Neon Free Postgres, mais une instance Render Free se met en veille après 15 minutes d’inactivité et dispose de 512 Mo de RAM. Ces limites ne rendent pas la transcription locale ou la diarisation garantie. Aucun déploiement public n’est effectué par ce dépôt sans autorisation.

Le mode Free de Mistral ne fournit pas nécessairement un accès API payant. Sans identifiants valides, la transcription Voxtral et le coaching externe restent bloqués ; Tavily reste optionnel.

## Teams et Meet

Le mode d’écoute Teams/Meet n’est pas activé. Voir [TEAMS_MEET.md](TEAMS_MEET.md) pour l’intégration officielle, le consentement individuel des participants, la révocation et les tests nécessaires.
