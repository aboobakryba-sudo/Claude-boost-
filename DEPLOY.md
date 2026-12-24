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
- `MISTRAL_API_KEY` : nécessaire pour Voxtral et, si `COACH_LLM_PROVIDERS` est vide, pour l’agent Mistral externe ; ne jamais la mettre dans le frontend. Sans clé, le coaching local par règles reste disponible mais la transcription temps réel ne l’est pas.
- `COACH_LLM_PROVIDERS` : liste JSON ordonnée de fournisseurs LLM. `[]` désactive les appels externes ; une variable non renseignée conserve le comportement Mistral automatique. Chaque fournisseur OpenAI-compatible utilise `base_url`, `model` et optionnellement `api_key_env` (nom de la variable secrète, jamais sa valeur). Voir l’exemple dans `README.md` pour OmniRoute ou un serveur local.
- `COACH_LLM_TIMEOUT_SECONDS` et `COACH_LLM_MAX_TOKENS` : timeout et taille de réponse du coach, avec des bornes de sécurité.
- `TRANSCRIPTION_PROVIDER` : `voxtral` ou `faster-whisper`. Le second mode nécessite l’extra local documenté dans [DEMO.md](DEMO.md#transcription-locale-avec-faster-whisper), des ressources CPU/mémoire suffisantes et éventuellement un téléchargement initial du modèle.
- `SETTINGS_ADMIN_USER_IDS` : identifiants utilisateur exacts autorisés à modifier les paramètres persistants. Les clés API restent des noms de variables d’environnement côté serveur, jamais des valeurs dans la base ou le frontend.
- `DEMO_MODE` : active le panneau de données synthétiques dans l’interface ; ce n’est pas une validation de réunion réelle.
- `TAVILY_CREDENTIALS_NAME` : vide pour désactiver la recherche web. La recherche dans les documents importés est locale.
- Le gateway d’authentification doit fournir le jeton d’appelant et permettre la résolution de `/v1/users/me`. Sans cette identité vérifiable, les routes de réunion et de documents refusent l’accès ; ne pas contourner ce refus avec un en-tête utilisateur forgeable.

Pour le frontend, au moment du build :

- `VITE_API_URL=https://meeting-coach-api.onrender.com` : origine publique du service API.
- `APP_NAME=Meeting Coach`.

Le client HTTP utilise cette origine avec `credentials: "include"`. Les URL audio et les URL WebSocket sont construites depuis la même origine ; HTTPS devient automatiquement `wss`. Une URL same-origin reste utilisable derrière un reverse proxy qui route `/api` vers l’API.

## Documents et évaluation QHSE/ferroviaire

L’API accepte les imports PDF, DOCX, PPTX, TXT et Markdown jusqu’à 10 Mo via `POST /api/v1/documents/upload`. L’extraction est locale et conserve les localisations de page, paragraphe, tableau ou slide pour les références. Les documents restent filtrés par `owner_id` dans la recherche, la lecture et la suppression.

Pour les profils `qhse` et `rail`, le chat et le compte rendu comportent les sections faits établis, exigences réglementaires, hypothèses et recommandations. Une exigence non sourcée doit rester marquée non vérifiée ; le transcript seul ne suffit pas à établir une obligation réglementaire.

## Migrations et confidentialité

Le CMD de production de l’API ne lance pas les migrations. Exécuter une fois :

```bash
bash tools/db.sh migrate
```

avec `DATABASE_URL`, ou configurer la commande de pré-démarrage du service.

Les migrations `meeting_coach_0003` et `meeting_coach_0004` ajoutent respectivement les profils, le consentement d’enregistrement et les documents professionnels, puis la table des paramètres d’exécution non secrets. Les anciennes réunions restent sans consentement d’enregistrement et ne peuvent pas ouvrir le flux de transcription. Les réunions et documents peuvent être supprimés par leur propriétaire ; les anciennes réunions sans `owner_id` restent inaccessibles.

## Option gratuite et limites

Render Free peut héberger les deux services web et Neon Free Postgres, mais une instance Render Free se met en veille après 15 minutes d’inactivité et dispose de 512 Mo de RAM. Ces limites ne rendent pas la transcription locale ou la diarisation garantie. Aucun déploiement public n’est effectué par ce dépôt sans autorisation.

Le mode Free de Mistral ne fournit pas nécessairement un accès API payant. Sans identifiants valides, la transcription Voxtral et le coaching externe restent bloqués ; le moteur local par règles et la recherche documentaire locale ne dépendent pas de ces services.
