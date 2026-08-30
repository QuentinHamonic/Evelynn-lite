# Evelynn Lite — plan de construction

> Écrit le 2026-08-29, avant toute ligne de code.
> Projet **distinct** d'Evelynn : aucun code n'est extrait, tout est réécrit en petit.

---

## 1. Ce que c'est

Une page web unique, lancée par `docker compose up`, qui montre **comment une mémoire
d'agent se construit, s'oublie et se rappelle**.

Le visiteur branche son propre modèle Ollama, parle à une petite Evelynn, et **voit la
mémoire travailler à côté de la conversation**.

## 2. Ce que ça démontre

Le projet ne montre pas des fonctionnalités. Il montre **des partis pris** — ce qui sépare
une mémoire d'agent d'un simple historique de conversation.

**Parler n'écrit pas de souvenir.** La conversation produit des notes brutes, rien de plus.
C'est un traitement séparé, plus tard, qui les transforme en connaissances. C'est le point
le plus contre-intuitif, donc celui qu'il faut mettre en scène.

**Les souvenirs ne sont pas tous de même nature.** Un épisode raconté n'est pas un fait
détaché de son moment. Deux mémoires distinctes, pas un sac unique.

**Le rappel s'explique.** Chaque souvenir remonté affiche *pourquoi* il a été choisi —
son score et son motif. C'est le reproche classique fait aux mémoires vectorielles, et
c'est la meilleure réponse du projet.

**La pertinence n'est pas la recherche de mots.** Les deux voies s'affichent côte à côte :
ce que trouvent les mots-clés, ce que trouve le sens. Le visiteur voit la différence en
une ligne, sans qu'on la lui explique.

**L'oubli est une décision.** Un souvenir peut s'éteindre sans être supprimé — invisible au
rappel, toujours présent, réactivable.

Si ces cinq choses sont visibles en lançant le conteneur, le squelette est là.

## 3. Ce que ça n'est **pas**

**Pas un espace de travail IA.** Pas de documents, pas d'agents, pas de recherche web, pas
de notes, pas de calendrier. Ces projets existent déjà et sont bien meilleurs sur ce
terrain. Ici, une seule idée, montrée mieux que partout ailleurs.

**Pas Mnemis bis.** [Mnemis](https://github.com/QuentinHamonic/Mnemis) montre déjà le
*retrieval* — BM25, fusion, reclassement. Evelynn Lite montre le **cycle** : écrire,
consolider, oublier, rappeler. Les deux se répondent, le README y renvoie.

**Pas une Evelynn amputée.** Aucune extraction depuis le dépôt Evelynn. Réécrire en petit
coûte dix fois moins cher et donne un résultat lisible.

**Pas une preuve que je sais coder.** L'objet est de montrer que **le squelette existe**.
La preuve de code, c'est Mnemis et `projet-jpa`.

La phrase à garder en tête du README, celle qui protège du glissement :

> Ce projet ne cherche pas à être un espace de travail IA. Il montre une seule chose :
> comment une mémoire d'agent se construit, s'oublie et se rappelle — et pourquoi.

## 4. Décisions actées

**Une seule page**, coupée en deux : la conversation à gauche, la mémoire en direct à
droite.

**Aucun modèle fourni.** L'utilisateur branche le sien : on interroge son Ollama, on liste
les modèles qu'il a **déjà**, il choisit dans un menu. Rien à saisir, rien à deviner. Un
champ « API compatible OpenAI » reste disponible en repli discret, pour ne pas exclure ceux
qui n'ont pas Ollama.

**Les embeddings passent par Ollama aussi.** Le même serveur expose une API d'embeddings :
zéro dépendance ajoutée au conteneur, pas de `torch`, pas de bibliothèque de modèles. Le
modèle d'embedding est téléchargé par l'utilisateur, comme son modèle de chat.

**Pas de base vectorielle.** Les vecteurs vivent dans SQLite, la similarité se calcule en
`numpy` sur l'ensemble des souvenirs. Instantané jusqu'à plusieurs milliers d'entrées — et
une base vectorielle ici doublonnerait Mnemis pour rien.

**Pas de framework front.** Une page HTML et un peu de JavaScript. FastAPI et SQLite côté
serveur, comme Evelynn, en dix fois plus simple.

## 5. Les étapes

Chacune a un **critère de fin observable**. Une étape n'est finie que lorsqu'on peut le
constater, pas lorsque le code est écrit.

### Étape 0 — Le squelette qui tourne

Docker, une page presque vide, un point de santé.

*Pourquoi en premier, alors qu'il n'y a rien à montrer :* c'est cette étape qui décide si
« n'importe qui peut lancer » est vrai. Si elle est bâclée, tout le reste est invisible pour
celui qui clone. On branche le chemin complet avant de le remplir.

**Fini quand** : sur une machine vierge, `git clone` puis `docker compose up` ouvre une page
qui répond.

### Étape 1 — Brancher son modèle

On interroge l'Ollama de l'utilisateur, on liste ses modèles, il en choisit un. Un bouton
teste la connexion et le dit.

*C'est la première chose qu'un visiteur fera, donc la première à ne pas rater.*

**Fini quand** : un utilisateur qui a Ollama voit ses propres modèles dans la liste et
obtient une réponse du modèle choisi. Un utilisateur sans Ollama voit un message clair, pas
un écran vide.

### Étape 2 — Parler, et ne rien mémoriser

Un chat minimal. À droite : « notes brutes : 4 messages ». Rien d'autre.

*Volontairement décevant.* C'est le point pédagogique : parler ne mémorise pas.

**Fini quand** : on échange trois messages et la colonne de droite ne montre que des notes.

### Étape 3 — Consolider

Un bouton « Digérer », déclenché par le visiteur lui-même. Les notes deviennent un épisode
et des faits, qui **apparaissent** à droite.

*C'est le cœur de la démonstration — le moment de bascule.*

**Fini quand** : après le clic, des souvenirs structurés apparaissent, et les notes brutes
restent visibles à part.

### Étape 4 — La provenance : d'où vient ce souvenir

Chaque fait extrait doit citer **l'extrait exact du transcript** qui le justifie. Un fait
dont la citation ne se retrouve pas dans ce qui a été dit est marqué **non vérifié** et
s'affiche comme tel.

*Pourquoi cette étape existe :* à la première exécution réelle de l'étape 3, le modèle a
inventé un fait qui n'avait jamais été dit — les domaines de recherche d'un laboratoire —
malgré un prompt l'interdisant. Ce n'est pas un accident de réglage, c'est le défaut
central des mémoires d'agent : une fois écrit, rien ne distingue l'invention du vrai.

**Fini quand** : on provoque une invention, et l'écran la signale au lieu de la ranger
avec les autres.

### Étape 5 — Rappeler, avec les raisons

À la question suivante, la colonne de droite montre **quels souvenirs sont entrés dans le
prompt**, avec leur score et leur motif. Les deux voies de recherche s'affichent côte à
côte : mots-clés et sens.

**Fini quand** : une question formulée avec d'autres mots que le souvenir le retrouve quand
même, et que l'écran montre pourquoi.

**FAIT le 2026-08-30, vérifié en vrai.** Deux souvenirs sur la restauration d'un voilier
(« The person is restoring a 1972 Folkboat »), puis la question « what vessel is being
repaired » : pas un seul mot en commun, score de mots à 0,00, score de sens à 0,75, souvenir
retrouvé. L'écran affiche les deux barres côte à côte et le motif.

Ce que la mesure a appris en passant, et qui ne se devinait pas : le seuil de similarité
n'est pas transférable d'un modèle d'embedding à l'autre, et surtout, une question **sans
sujet** (« rappelle-moi ce que j'ai dit ») marque 0,37 — exactement le score que donnent
« comment faire du pain » ou « explique Kubernetes » contre les mêmes souvenirs. Aucun seuil
ne peut les séparer. Ce n'est pas un réglage raté : cette question ne parle de rien, donc il
n'y a rien à rapprocher. Les chiffres sont gravés dans `app/recall.py` et dans un test
paramétré, pour qu'on ne les rebouge pas à l'aveugle.

**Si le projet s'arrête ici, il est déjà complet.** Le squelette est visible.

### Étape 6 — Oublier *(bonus)*

Un souvenir peut s'éteindre : grisé, absent du rappel, toujours en base, réactivable.

**Fini quand** : on éteint un souvenir, il disparaît des rappels suivants sans disparaître
de l'écran.

**FAIT le 2026-08-30, vérifié en vrai** — et sur la base déjà remplie par l'étape 5, donc la
migration additive est validée au passage. Avant : la question « what vessel is being
repaired » ramène 2 souvenirs. On éteint « The person is restoring a 1972 Folkboat ». Après :
elle en ramène 1. Le souvenir éteint est toujours à l'écran, barré, daté, avec sa citation
d'origine intacte. On le rallume : il revient. Un identifiant inconnu répond 404.

Le point de conception : **oublier n'est pas supprimer.** La ligne reste en base. Supprimer
aurait été plus court et strictement pire — plus moyen de distinguer un souvenir abandonné
volontairement d'un souvenir jamais appris, et rien de réversible. Vérifié par mutation :
remplacer la mise à jour par un `DELETE` fait rougir les tests.

Nuance à ne pas confondre avec l'étape 5 : un souvenir **non prouvé** est montré dans le
rappel mais pas injecté (c'est un jugement du système, il doit se voir) ; un souvenir
**éteint** ne remonte plus du tout (c'est une décision de la personne, elle doit tenir).

### Étape 7 — Le README

Il porte la moitié de la valeur : les partis pris, pourquoi la consolidation est différée,
pourquoi le rappel est explicable. C'est ce qu'on lira **avant** de lancer le conteneur.

**Fini quand** : quelqu'un qui ne lance pas le projet comprend quand même ce qu'il défend.

**FAIT le 2026-08-30.** Le README porte maintenant une section « ce que vous voyez en cinq
minutes » qui raconte le parcours complet avec les vraies sorties, une section sur ce que la
construction a appris (les deux mesures : le modèle qui se cite lui-même, et le seuil qui
n'est pas transférable), et une section « ce que ce n'est pas » qui dit les limites avant
qu'on les découvre.

Deux gestes de vérification plutôt qu'un : les chiffres cités ont été relus contre le code
(seuil, port, non-root, schéma fermé), et **le parcours décrit a été rejoué en entier dans le
conteneur depuis une base vide**. Il se reproduit à l'identique, 0,00 sur les mots et 0,75 sur
le sens compris. Un README qui décrit un parcours qu'on n'a pas rejoué est une promesse, pas
une documentation.

Une phrase a été retirée en route : elle affirmait que deux tests précis gardaient une leçon
du projet parent, ce que ce dépôt ne peut pas étayer. Remplacée par ce qui est vrai.

## 6. Points de friction connus

Ils sont écrits ici parce qu'ils font échouer les premiers lancements, et qu'on les
traitera au moment où ils tombent — pas après.

**Ollama n'est pas joignable depuis le conteneur par `localhost`.** Il tourne sur la machine
hôte. Il faut `host.docker.internal` (ou son équivalent Linux), et rendre l'adresse
configurable. À traiter dès l'étape 1 : c'est le piège classique du premier lancement.

**L'utilisateur n'aura pas de modèle d'embedding installé**, et il ne le saura pas. La liste
doit distinguer les modèles de chat et d'embedding. Sans modèle d'embedding, l'application
**le dit** et retombe sur la recherche par mots-clés — jamais un écran vide, jamais un
plantage.

**La colonne de droite est le vrai travail.** Pas la mémoire : sa mise en scène. Quoi
afficher, dans quel ordre, avec quels mots. C'est là que le projet réussit ou échoue, et
c'est ce qui prendra le plus de temps.

## 7. Hors périmètre

Voix, avatar, Discord, Twitch, vision, agents, outils, authentification, comptes,
multi-utilisateur, déploiement distant. Rien de tout cela n'entre, même « juste un peu ».

Une idée qui surgit pendant le travail devient une ligne dans ce fichier, jamais du code.

## 8. Après le plan : MCP (2026-08-30)

Ajouté hors du plan initial, parce que l'offre de stage visée cite MCP nommément. La
mémoire est exposée à d'autres agents via le Model Context Protocol, en **lecture seule**,
choix tranché par Arka.

Le serveur est une **façade** sur l'API HTTP de l'app, pas une seconde implémentation :
le classement, la provenance et l'oubli restent à un seul endroit. Dupliquer la logique
aurait été plus rapide à écrire et garanti de diverger en une semaine.

Deux outils. `search_memory` ne rend que les souvenirs dont la preuve a été vérifiée, et
dit combien il en a retenus ; `inspect_memory` montre tout, y compris les non prouvés et
les éteints, parce qu'un faux souvenir inauditable est un faux souvenir que personne ne
trouvera jamais.

**Vérifié en vrai** avec un client MCP réel en stdio contre le conteneur : les deux outils
sont découverts, la recherche par le sens répond (0,00 sur les mots, 0,58 sur le sens), et
un souvenir éteint dans le navigateur ne remonte pas par le protocole. Le garde-fou de la
décision est testé par mutation : ajouter un outil d'écriture fait rougir la suite.

Deux incidents à retenir de cette session. Le SDK MCP est passé en 2.x et `FastMCP` s'y
appelle désormais `MCPServer` : coder de mémoire aurait échoué, lire l'API installée a pris
deux minutes. Et un raccourci de conversion CRLF a **vidé** `app/mcp_server.py` : ouvrir le
fichier cible en écriture le tronque avant que la lecture ne soit évaluée. Lire, fermer,
puis écrire.

## 9. Mise en vitrine (2026-08-30)

**Intégration continue.** Suite + lint à chaque push, sur les **deux** versions de Python
que le projet promet (3.11 est le plancher annoncé, 3.12 est celle de l'image : n'en tester
qu'une laisserait la moitié de la promesse non vérifiée). Un second job construit l'image et
demande une vraie réponse au conteneur. L'extra `mcp` est installé, sinon un tiers de la
suite se *skipperait* en silence et le badge dirait vert pour rien.

Sa limite est écrite dans le workflow et dans le README : **aucun modèle n'est joignable sur
un runner**, donc la CI ne prouve rien sur la qualité de ce qui est extrait. Les chiffres du
README ont été mesurés à la main contre un vrai modèle, et aucun badge ne remplace ça.
Non vérifiée en vrai à ce stade : le dépôt n'a pas encore de remote GitHub. Les commandes
exactes du workflow ont été rejouées localement, c'est tout ce qu'on peut affirmer.

**Captures d'écran.** Quatre images, produites par `tools/capture_screenshots.py` : une vraie
conversation avec un vrai modèle, pilotée dans un vrai navigateur. C'est un script et pas un
dossier d'images parce qu'une capture périmée ment sans que personne puisse s'en rendre
compte en lisant.

Trois défauts trouvés en les **regardant**, ce qui est tout l'intérêt de les regarder. La
première série affichait `gemma3:4b` alors que `mistral-small:24b` avait écrit ces souvenirs
(le rechargement de page remet les sélecteurs sur le premier nom) : une capture qui ment sur
son modèle. Le compteur affichait « 1 EPISODES ». Et la dernière éteignait un souvenir absent
du rappel, donc ne démontrait rien — elle éteint maintenant celui que la recherche venait de
rendre, et on voit les résultats passer de deux à un.
