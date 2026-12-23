# Déploiement

## Option gratuite recommandée : Render + Neon

- **Render Free** héberge l’API FastAPI et le frontend avec leurs Dockerfiles existants. Les WebSockets sont supportés. Une instance gratuite se met en veille après 15 minutes sans trafic, y compris les messages WebSocket existants, puis se réveille au prochain appel.
- **Neon Free** fournit Postgres gratuit : 1 Go de stockage et 100 CU-heures par projet, sans carte bancaire.
- Le stockage audio est dans Postgres, donc il survit aux redémarrages de l’instance Render.

### Configuration

1. Créer un projet Neon Free et copier son URL de connexion.
2. Créer un service Render **web** pour l’API avec `deploy/docker/Dockerfile.api`.
   - `DATABASE_URL` : URL Neon au format `postgresql+asyncpg://...`.
   - `MISTRAL_API_KEY` : clé API Mistral valide.
   - `TAVILY_CREDENTIALS_NAME` : laisser vide pour désactiver la recherche web, ou `tavily-shared` si le connecteur est configuré.
   - `CORS_ORIGIN` : URL du service frontend.
   - `APP_NAME=Meeting Coach`.
3. Créer un second service Render **web** pour le frontend avec `deploy/docker/Dockerfile.web`.
   - Variables de build `VITE_API_URL` : URL publique du service API.
   - Variable de build `APP_NAME=Meeting Coach`.
4. Le CMD de l’API ne lance pas les migrations : exécuter une fois `bash tools/db.sh migrate` avec `DATABASE_URL`, ou adapter la commande de démarrage du service pour lancer `python -m cli pre-start` avant Uvicorn.

## Autres options

- **Vercel Free** pour le frontend seulement : les Functions Vercel ne sont pas un remplacement direct pour ce backend FastAPI avec WebSocket persistant.
- **Oracle Cloud Always Free** : VM toujours active, mais compte et carte bancaire requis, avec administration de la VM.
- **Mistral Apps managed** : nécessite PAYG ou Enterprise ; le plan Free actuelle a une limite de 0 application.

## Limite importante

Le mode Free de Mistral ne comprend pas l’accès à l’API payante. Sans `MISTRAL_API_KEY` valide avec usage activé, la transcription Voxtral et l’agent de coaching ne peuvent pas fonctionner. Tavily reste optionnel, mais il ne supprime pas cette dépendance à l’API Mistral.
