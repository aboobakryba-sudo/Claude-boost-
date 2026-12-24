# Meeting Coach

Application autonome de coaching de réunion : capture micro du navigateur, transcription française, suggestions en direct, documents professionnels, historique et comptes rendus.

## Fonctionnalités

- Capture du microphone et transcription française temps réel via Voxtral lorsque les identifiants serveur sont configurés.
- Profils de coaching : général, QHSE, expertise ferroviaire, management, négociation, entretien professionnel et formation.
- Suggestions écrites non intrusives : réponses, arguments, objections, contradictions potentielles, prise de parole et points d’action.
- Moteur local de coaching et de compte rendu lorsque aucune API payante n’est configurée ; les réponses locales sont explicitement étiquetées « règles ».
- Import et recherche locale dans des documents professionnels TXT ou Markdown, avec isolation par propriétaire.
- Mémoire contextuelle à partir des réunions précédentes, historique, résumés et plans d’action.
- Interface responsive pour PC et smartphone, avec suggestions dans un panneau non modal.
- Consentement requis avant l’ouverture du flux de transcription, isolation des enregistrements et suppression propriétaire de la réunion ou du document.

## Prérequis et limites

- Les routes exigent un appelant authentifié. Le gateway Mistral fournit son jeton et l’API résout l’identité via `/v1/users/me` ; sans identité vérifiable, l’accès est refusé.
- `MISTRAL_API_KEY` est nécessaire pour la transcription Voxtral et l’agent externe. Sans cette clé, le coaching local et les comptes rendus par règles restent disponibles, mais la transcription temps réel ne l’est pas.
- Tavily reste optionnel. La recherche dans les documents importés est locale et ne nécessite aucun abonnement.
- Les tests avec doublures ne valident pas la capture microphone réelle, Voxtral ou un service externe.
- Teams et Google Meet ne font pas partie des priorités de développement.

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

Le workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) exécute aussi les contrats Postgres, les builds, les types, le lint et les audits. Une CI verte ne valide pas les intégrations externes ni le matériel microphone.

## Déploiement

Voir [DEPLOY.md](DEPLOY.md) pour la séparation frontend/API, les targets Docker de production et les prérequis d’authentification.
