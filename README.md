# Meeting Coach

Application autonome de coaching de réunion : capture micro du navigateur, transcription française, suggestions en direct, documents professionnels, historique et comptes rendus.

## Fonctionnalités

- Capture du microphone et transcription française via Voxtral lorsque les identifiants serveur sont configurés, ou via faster-whisper local en mode dégradé (extra optionnel, sans diarisation fiable).
- Profils de coaching : général, QHSE, expertise ferroviaire, management, négociation, entretien professionnel et formation.
- Coaching externe principal lorsque au moins un fournisseur LLM est configuré. Le moteur heuristique local n’est utilisé qu’en cas d’indisponibilité, d’échec ou de timeout, et est affiché comme « secours local ».
- Architecture multi-LLM ordonnée : agent Mistral existant, serveur local compatible OpenAI (Ollama, vLLM, LM Studio) ou passerelle compatible OpenAI comme OmniRoute. Les fournisseurs sont essayés dans l’ordre.
- Suggestions écrites non intrusives : réponses, arguments, objections, contradictions potentielles, prise de parole et points d’action.
- Import et recherche locale dans des documents PDF, DOCX, PPTX, TXT et Markdown, avec isolation par propriétaire.
- Réponses documentaires avec références structurées : document, localisation (page, paragraphe, tableau ou slide) et extrait.
- Pour les profils QHSE et ferroviaire, distinctions obligatoires entre faits établis, exigences réglementaires, hypothèses et recommandations. Aucune exigence réglementaire n’est déduite du seul transcript.
- Mémoire contextuelle à partir des réunions précédentes, historique, résumés et plans d’action.
- Interface responsive pour PC et smartphone, avec suggestions dans un panneau non modal.
- Consentement requis avant l’ouverture du flux de transcription, isolation des enregistrements et suppression propriétaire de la réunion ou du document.

## Configuration du coaching multi-LLM

Les réglages sont lus par l’API, jamais par le frontend. Les secrets ne doivent pas être écrits dans `COACH_LLM_PROVIDERS` : chaque fournisseur indique seulement le nom d’une variable d’environnement contenant sa clé.

```bash
# Désactive les appels LLM externes et force le secours local.
COACH_LLM_PROVIDERS=[]

# Exemple de configuration ordonnée ; remplacer les valeurs par les vôtres.
COACH_LLM_PROVIDERS='[
  {"name":"local","base_url":"http://127.0.0.1:11434/v1","model":"qwen2.5:7b"},
  {"name":"omni","base_url":"https://<hote>/v1","model":"<provider>/<model>","api_key_env":"OMNIROUTE_API_KEY"}
]'
COACH_LLM_TIMEOUT_SECONDS=8
COACH_LLM_MAX_TOKENS=400
```

- `COACH_LLM_PROVIDERS` vide conserve le comportement historique : l’agent Mistral est utilisé si des identifiants Mistral sont disponibles. La valeur `[]` désactive explicitement ces appels.
- Un fournisseur `kind: "mistral"` utilise l’agent existant. Les autres fournisseurs utilisent `POST <base_url>/chat/completions` au format OpenAI.
- Pour OmniRoute, la documentation publique confirme `POST /v1/chat/completions`, l’authentification Bearer et une base URL de type `https://<hôte>/v1`. Configurez l’URL de votre déploiement et le préfixe de modèle fourni par votre tableau de bord ; ne réutilisez pas un endpoint public supposé. Voir la [référence OmniRoute](https://github.com/cheaper-inference/OmniRoute/wiki/API-Reference).
- `api_key_env` contient le nom de la variable, pas sa valeur. Un serveur local peut omettre cette option. Les redirections HTTP ne sont pas suivies afin de ne pas transmettre les identifiants à un autre hôte.
- En cas d’échec de tous les fournisseurs, le coach chat/compte rendu et les suggestions temps réel utilisent le repli local. Les réponses locales sont identifiées comme telles.
- Aucun appel payant n’est effectué par les tests. L’utilisation effective d’un fournisseur externe dépend de votre configuration et de son propre tarif ; aucune gratuitoité n’est garantie par ce dépôt.

## Documents et évaluations QHSE/ferroviaire

Le point d’API `POST /api/v1/documents/upload` accepte les fichiers jusqu’à 10 Mo. L’extraction est locale avec `pypdf`, `python-docx` et la lecture OOXML native des PPTX ; le texte extrait est limité à 200 000 caractères. Les PDF scannés sans couche texte, les PDF chiffrés et les anciens formats `.doc` sont refusés avec une erreur explicite. Les marqueurs `[Page N]`, `[Paragraphe N]`, `[Tableau N]` et `[Slide N]` sont conservés pour les références.

Les réponses de chat retournent aussi un tableau `sources` structuré. Les profils QHSE/rail retournent une évaluation avec `facts`, `requirements`, `hypotheses` et `recommendations`, y compris dans l’objet `assessment` des suggestions temps réel. Les sections sont normalisées côté API si le modèle externe les omet. Les propositions du transcript sont traitées comme des déclarations à vérifier, jamais comme des faits réglementaires établis.

## Prérequis et limites

- Les routes exigent un appelant authentifié. Le gateway Mistral fournit son jeton et l’API résout l’identité via `/v1/users/me` ; sans identité vérifiable, l’accès est refusé.
- `MISTRAL_API_KEY` est nécessaire pour la transcription Voxtral temps réel. Un LLM local ou OmniRoute ne remplace pas ce service de transcription. Pour la transcription locale, installez l’extra décrit dans [DEMO.md](DEMO.md#transcription-locale-avec-faster-whisper) ; le modèle peut être téléchargé une première fois et la diarisation n’y est pas fiable.
- Tavily reste optionnel. La recherche dans les documents importés est locale et ne nécessite aucun abonnement.
- Les tests avec doublures valident les contrats synthétiques, pas la capture microphone réelle, Voxtral, un fournisseur externe ou une réunion réelle.
- Aucun enregistrement français réel consenti, aucune mesure de latence et aucune évaluation de pertinence sur réunion réelle ne sont présents dans ce travail. Ces validations restent à faire avec votre accord et, si un service payant est utilisé, votre autorisation de dépense.
- Teams et Google Meet ne font pas partie des priorités de développement.

## Démonstration locale

Pour démarrer l’interface en local sans appel LLM externe :

```bash
COACH_LLM_PROVIDERS=[] mistral dev --no-open
```

La démonstration locale permet d’importer et rechercher des documents et d’utiliser le coach par règles. Le panneau de démo propose des données synthétiques et un test du microphone local qui n’envoie aucun audio. La transcription Voxtral reste indisponible sans `MISTRAL_API_KEY` ; faster-whisper nécessite son extra local. Cette démonstration ne doit pas être présentée comme une validation d’une réunion réelle. Voir [DEMO.md](DEMO.md) pour la configuration des fournisseurs, la télémétrie et les limites PC/smartphone.

## Développement

```bash
bun run install-all
mistral dev --no-open
```

## Vérifications

```bash
bun run check
bash tools/uv.sh run --no-sync pytest --confcutdir=. --rootdir=. apps/api/tests apps/agent/tests packages/py/db/tests --ignore=packages/py/db/tests/test_db_metrics_pg.py -q
cd apps/web && bun test --preload ./src/test/setup.js
```

Le workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) exécute aussi les contrats Postgres, les builds, les types, le lint et les audits. Une CI verte ne valide pas les intégrations externes ni le matériel microphone.

## Déploiement

Voir [DEPLOY.md](DEPLOY.md) pour la séparation frontend/API, les targets Docker de production et les prérequis d’authentification.
