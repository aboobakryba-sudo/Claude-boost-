# Teams et Google Meet

## État actuel

Le mode d’écoute Teams/Meet n’est pas opérationnel. Le navigateur ne peut pas capter directement l’audio d’une réunion Teams ou Meet, et aucune connexion à une réunion n’est simulée dans Meeting Coach. Le coaching proactif actuel est une aide locale basée sur le transcript ; il ne valide ni la capture Teams/Meet ni la transcription externe.

## Intégration à prévoir

Utiliser uniquement un connecteur officiellement supporté par Teams ou Meet, ou une capture opérée localement par un participant autorisé. Un bot qui rejoint une réunion doit passer par l’API officielle du fournisseur, avec une identité identifiable et des permissions minimales. Ne pas contourner les restrictions techniques ou de consentement.

## Consentement des participants

- Informer tous les participants avant la réunion et recueillir leur accord explicite, individuel et révocable.
- Ne jamais utiliser le consentement de l’organisateur comme consentement des autres participants.
- Enregistrer le participant, la finalité, la date et la version de l’avis de consentement, sans stocker le contenu audio dans ce registre.
- Bloquer l’ingestion audio tant que les consentements requis ne sont pas complets ; permettre le retrait du consentement et l’arrêt immédiat de la capture.
- Définir la durée de rétention de l’audio et du transcript, et prévoir leur suppression.
- Faire valider le dispositif par les obligations applicables de l’organisation avant toute utilisation réelle.

## Confidentialité et accès

Les participants ne doivent pas récupérer les enregistrements des autres utilisateurs. L’API de consentement ne doit exposer que son propre statut ; les transcripts, messages, résumés et audio restent limités au propriétaire authentifié. Les jetons d’invitation, s’ils sont utilisés, doivent être à usage unique, aléatoires, hashés en base et transmis uniquement par HTTPS.

## Validation requise

Avant activation, ajouter des tests d’intégration avec le connecteur choisi : refus sans consentement, consentement individuel, révocation, arrêt de capture, isolation des utilisateurs et suppression selon la rétention. Un test avec une réunion synthétique ne valide pas ces points.
