# Démonstration privée de Meeting Coach

## Statut réel

Cette branche contient une interface responsive, une capture microphone dans le navigateur, une transcription Voxtral lorsque le service est configuré, un moteur de coaching multi-LLM et un mode démo avec données synthétiques. Les tests automatisés valident des contrats synthétiques ; ils ne prouvent ni une réunion française réelle, ni la latence, ni la pertinence des suggestions sur votre voix.

Aucun déploiement public, aucune souscription payante et aucune exécution de votre installation OmniRoute n’ont été effectués. Le test du micro du panneau démo reste dans le navigateur : il mesure seulement le niveau et n’envoie aucun audio.

## Démarrage local

Depuis une installation locale du dépôt, avec les dépendances déjà installées :

```bash
COACH_LLM_PROVIDERS=[] DEMO_MODE=true mistral dev --no-open
```

Ouvrez uniquement l’URL loopback affichée par l’outil de développement. `COACH_LLM_PROVIDERS=[]` désactive les appels LLM externes et conserve le coach local de secours. Le mode démo affiche des données explicitement synthétiques ; il ne simule pas une transcription réelle.

Pour autoriser la modification des fournisseurs dans les paramètres, renseignez votre identifiant utilisateur exact dans `SETTINGS_ADMIN_USER_IDS` côté serveur. Sans cette liste, les utilisateurs ne peuvent pas modifier les réglages. Les clés ne sont jamais envoyées dans le formulaire : seuls les noms de variables d’environnement sont acceptés.

## Transcription locale avec faster-whisper

Le fournisseur `faster-whisper` est implémenté mais son extra Python n’est pas installé par la CI ni par l’application de base. Sur votre PC, installez-le dans l’environnement Python du projet :

```bash
uv pip install --python .venv/bin/python -r apps/api/requirements-local-transcription.txt
```

Puis sélectionnez `faster-whisper` dans **Paramètres des fournisseurs**, avec par exemple :

- modèle : `base` pour commencer, ou `small` si la machine dispose de ressources suffisantes ;
- périphérique : `cpu` ;
- précision : `int8` ;
- dossier de modèles : un dossier local de cache, facultatif.

Au premier chargement, faster-whisper peut télécharger le modèle depuis Hugging Face. Cette opération utilise de la bande passante et peut prendre du temps ; elle n’est pas un appel API de transcription payant. Le modèle reste en cache local. La transcription est faite en français, par morceaux PCM de deux secondes, avec latence mesurée et coût API affiché à zéro. Elle ne fournit pas de diarisation fiable : les locuteurs ne sont pas identifiés dans ce mode.

La faisabilité temps réel dépend du CPU, de la mémoire et du modèle. Aucun modèle n’a été téléchargé et aucun audio réel n’a été transcrit dans cet environnement. Si l’extra est absent, l’API renvoie une erreur explicite au lieu de simuler une transcription.

## OmniRoute et fournisseurs LLM

Un fournisseur compatible OpenAI peut pointer vers votre installation OmniRoute avec une URL de la forme `https://<hôte>/v1`, un modèle fourni par votre installation et `api_key_env` contenant uniquement le nom d’une variable secrète côté serveur. L’API utilise `POST /v1/chat/completions` et ne suit pas les redirections.

La compatibilité avec votre installation n’est pas vérifiée automatiquement. Elle doit être testée avec vos propres identifiants et votre accord. Le bouton de test ne fait aucun appel externe tant que l’option correspondante n’est pas confirmée ; un appel externe peut avoir un coût et demande une confirmation dans l’interface.

Lorsque OmniRoute renvoie ses en-têtes documentés, l’interface affiche le fournisseur upstream, la latence et le coût communiqué, y compris `0.0000000000` pour un cache hit. Sans en-têtes ni tarif configuré, le coût est indiqué comme non estimé plutôt que comme gratuit. Un serveur sur `localhost`, `127.0.0.1` ou `::1` est présenté comme une inférence locale, hors coût matériel.

## PC et smartphone

L’interface est responsive, mais cette session de sandbox ne fournit aucun accès réseau depuis votre PC ou votre smartphone. Elle ne crée ni tunnel, ni URL publique, ni listener accessible depuis vos appareils. Pour une démo sur vos deux appareils, déployez séparément l’application sur une infrastructure privée que vous contrôlez, avec authentification et règles CORS adaptées ; ce déploiement n’est pas inclus ici.

## Vérifications et limites

- Les routes HTTP et WebSocket sont limitées au propriétaire de la réunion et exigent le consentement d’enregistrement.
- Les documents et les paramètres n’exposent pas les secrets ; les réglages admin sont protégés par une allowlist d’identifiants.
- Les tests synthétiques et la CI verte ne valident pas Voxtral, OmniRoute, faster-whisper, le micro réel ou une réunion consentie.
- Tavily reste optionnel. Les imports et la recherche dans vos documents sont locaux.
- Teams et Google Meet ne sont pas prioritaires.

Pour le premier test réel, utilisez votre microphone avec le consentement de tous les participants, notez la latence et évaluez manuellement les suggestions. N’activez aucun fournisseur externe payant sans votre autorisation explicite.
