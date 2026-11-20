# Hypothèses et décisions

Ce document recense les hypothèses prises pendant la conception et le
développement, les décisions d'architecture qui en découlent, et les points qui
restent à valider avec le commanditaire. Il permet de distinguer ce qui est
**spécifié**, ce qui est **supposé** et ce qui est **volontairement hors
périmètre**.

## 1. Contexte et périmètre

### 1.1 Hypothèses métier

| # | Hypothèse | Conséquence |
|---|---|---|
| H1 | Un cours est dispensé par **un seul enseignant**. | Champ `enseignant` unique ; l'administrateur choisit le responsable à la création. |
| H2 | Un étudiant peut suivre plusieurs cours, mais un cours correspond à **un niveau**. | Champ `niveau` sur le cours ; l'accès est calculé dynamiquement depuis le niveau des comptes actifs (voir R1). |
| H3 | Une séance appartient à **un seul cours** et dure dans la même journée. | Pas de séance multi-jours ; `date_seance`, `heure_debut`, `heure_fin` sur la même date. |
| H4 | Une présence est **unique par couple séance/étudiant**. | Contrainte de base `unique_presence_par_seance` ; un second scan renvoie `deja_present`. |
| H5 | L'émargement est ouvert **dans la même fenêtre que le QR**, de 5 minutes avant le début jusqu'à la fin. | Une seule méthode `est_ouverte()` côté serveur pilote projection, scan et `emargement_ouvert` ; les statuts `ouverte` et `en_cours` acceptent le scan. |
| H6 | Un **QR code est temporaire et à usage collectif**. | Jeton aléatoire de 16 octets, TTL 60 secondes, renouvellement manuel ou automatique. |
| H7 | Les absences sont **calculées**, pas saisies. | Tout étudiant actif du niveau sans ligne `Presence` est considéré absent dans la feuille et les statistiques. |
| H8 | La justification est saisie **par l'enseignant**, avec un motif libre. | Champ `motif_justification` (255 caractères), pas de workflow de validation. |
| H9 | Les étudiants s'inscrivent eux-mêmes, les enseignants sont créés par l'administration. | `/api/auth/register/` force `role=ETUDIANT` ; pas d'auto-promotion. |
| H10 | Un administrateur peut tout voir et tout gérer. | Périmètre global pour `role=ADMIN` et les superutilisateurs Django. |
| H11 | Les étudiants ne voient que **leurs** présences et statistiques. | Filtrage serveur, pas seulement masquage d'interface. |
| H12 | Le contrôle d'accès est **serveur d'abord**. | Les gardes React améliorent l'expérience mais ne remplacent pas les permissions DRF. |

### 1.2 Hypothèses techniques

| # | Hypothèse | Décision |
|---|---|---|
| T1 | Base de données **PostgreSQL** en développement et en production. | `psycopg2-binary`, configuration par `.env`, repli SQLite possible via `DB_ENGINE=sqlite`. |
| T2 | Le front et l'API sont servis sur des origines différentes en développement. | CORS configuré pour `localhost:5173` et `127.0.0.1:5173`, élargi en `DEBUG`. |
| T3 | Le navigateur cible supporte les modules ES, `fetch`, `localStorage` et les API caméra modernes. | React 19, Vite 8, `html5-qrcode` ; pas de polyfill navigateur ancien. |
| T4 | La caméra n'est accessible qu'en **HTTPS** ou sur `localhost`. | La saisie manuelle reste disponible ; la documentation de démo le précise. |
| T5 | Les utilisateurs acceptent le stockage des JWT dans `localStorage`. | Choix simple pour un projet pédagogique ; voir limite de sécurité ci-dessous. |
| T6 | Le fuseau de référence est `Africa/Dakar` (UTC). | Tous les calculs de statut et d'expiration passent par `timezone.localtime()`. |
| T7 | Les échanges sont en français et les formats `fr-FR`. | `LANGUAGE_CODE=fr-fr`, formatage explicite côté front. |
| T8 | Le volume reste celui d'un établissement : quelques milliers d'utilisateurs et de présences. | Pagination 20/100, pas de recherche full-text ni de cache distribué. |
| T9 | Aucun service de messagerie n'est requis. | Backend email console ; pas d'envoi réel. |
| T10 | Le déploiement n'est pas fourni clé en main. | `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, HTTPS et serveur d'application restent à configurer. |

## 2. Décisions d'architecture

### 2.1 Backend

- **Django 6 + DRF** : structure existante conservée, applications séparées
  (`gestion_utilisateur`, `gestion_cours`, `gestion_seance`,
  `gestion_presence`, `core`).
- **JWT SimpleJWT** : access 30 min, refresh 7 jours, rotation activée. Le rôle
  est ajouté au jeton pour le débogage, mais le front recharge `/api/auth/me/`.
- **Format d'erreur uniforme** : `{detail, errors, code}` via un gestionnaire
  d'exceptions global. Les codes sont stables et documentés dans `API.md`.
- **Permissions réutilisables** : `EstEtudiant`, `EstGestionnaire`, `EstAdmin`,
  `ProprietaireCours`, `ProprietaireSeance`. Les querysets filtrent aussi le
  périmètre pour éviter les fuites par identifiant.
- **Pagination standard** : `PageNumberPagination`, 20 par défaut, 100 maximum.
- **Throttling ciblé** : connexion 20/min, inscription 10/h, scan 60/min.
- **Pas de liste noire de refresh tokens** : la déconnexion est locale ; choix
  assumé pour un projet sans infrastructure de révocation.
- **QR** : jeton `secrets.token_urlsafe(16)`, payload `PQR:<seance>:<token>`,
  TTL 60 s, fenêtre de projection et de scan de −5 min à la fin. Le jeton est
  stocké sur la séance et remplacé à chaque renouvellement.
- **Statistiques** : calcul à la volée à partir des étudiants actifs du niveau
  et des présences. `attendu` inclut ces étudiants pour chaque séance ; `absents` est le
  reste. Pas de table d'agrégats.
- **Export CSV** : BOM UTF-8, séparateur `;`, en-tête `X-Nombre-Lignes`, 404
  `export_vide` si aucune ligne. Pas de PDF.

### 2.2 Frontend

- **React 19 + Vite + Tailwind 4 + React Router 7**.
- **Un seul client API** (`src/services/api.js`) : intercepteur d'ajout du
  jeton, renouvellement automatique sur 401, file d'attente d'un seul
  rafraîchissement, événement `presenceqr:session-expiree`.
- **Contexte d'authentification** : état `chargement` / `connecte` /
  `deconnecte` / `erreur`, profil réel, mise à jour après édition.
- **Garde de route** : rôle vérifié après chargement du profil ; 403 dédiée ;
  redirection vers la connexion avec mémorisation de la page demandée.
- **Composants UI maison** : `Button`, `Card`, `Input`, `Select`, `Modal`,
  `DataTable`, `BarChart`, `StatCard`, `StatutBadge`, `Skeleton`, `ErrorState`,
  `EmptyState`, `Toast`, `ConfirmDialog`.
- **Formulaires partagés** : `CoursForm` et `SeanceForm` utilisés par les pages
  de liste et de détail, pour éviter les divergences de validation.
- **Lazy loading** : `Scan` et `QrSeance` sont chargés à la demande, car
  `html5-qrcode` et `qrcode.react` alourdissent le bundle.
- **Graphiques sans bibliothèque** : barres HTML/CSS + tableau alternatif
  accessible, conformément à l'objectif d'accessibilité et de sobriété.
- **Tests** : Vitest + Testing Library (56 tests) sur les utilitaires, le client
  API, les composants critiques et les gardes de route.

### 2.3 Sécurité

- Aucun secret versionné : `.env` ignoré, `.env.example` fourni.
- Mots de passe hachés par Django, validateurs actifs.
- Contrôle d'accès serveur sur chaque action, y compris les actions
  personnalisées (`qr`, `presences`, `etudiants`).
- Les erreurs ne distinguent pas une ressource inexistante d'une ressource hors
  périmètre lorsque cela pourrait fuiter de l'information.
- CORS restreint hors `DEBUG`.
- **Limite assumée** : les JWT sont dans `localStorage`, donc exposés en cas de
  XSS. Une version de production devrait envisager des cookies `HttpOnly` +
  protection CSRF, ou un stockage mémoire avec refresh en cookie.

## 3. Hypothèses de données et de démonstration

- Le seed `seed_demo` crée un jeu reproductible : 3 comptes de gestion
  (admin + 2 enseignants), 7 étudiants, 3 cours, 5 séances relatives à
  maintenant, dont une séance en cours avec QR actif.
- Mot de passe commun de démonstration : `Demo2026!`.
- Comptes principaux :
  - `admin@presence.local` (administrateur) ;
  - `enseignant@presence.local` (enseignant) ;
  - `enseignant2@presence.local` (enseignant) ;
  - `etudiant@presence.local` (étudiant, L2).
- Le seed est **idempotent** : il peut être relancé avant une démonstration.
- Les dates des séances sont recalculées par rapport à la date d'exécution ;
  relancer le seed après un changement de jour évite les séances « passées ».
- Les présences de démonstration sont créées sur les séances passées, sauf
  option `--sans-presences`.

## 4. Choix d'expérience utilisateur

- **Mobile-first pour le scan**, desktop-first pour la gestion : les tableaux
  deviennent des cartes sous 768 px.
- **Une action principale par écran** : bouton primaire unique, actions
  secondaires en style secondaire ou fantôme.
- **Messages métier en français** : les codes d'erreur restent techniques mais
  ne sont jamais affichés.
- **Double scan = information** : l'étudiant ne doit pas croire à une erreur
  alors que sa présence est bien enregistrée.
- **QR renouvelé automatiquement** : l'enseignant n'a pas à surveiller le
  minuteur, mais peut forcer un renouvellement.
- **Filtres de séances dans l'URL** : un lien depuis un cours ouvre la liste
  déjà filtrée.
- **Export CSV traité comme une action aboutie** : toast avec nombre de lignes
  et nom du fichier.
- **Page Aide intégrée** : réduit la dépendance à une documentation externe
  pendant la démonstration.

## 5. Points à valider avec le commanditaire

| # | Question | Hypothèse actuelle | Impact si différente |
|---|---|---|---|
| V1 | Un cours peut-il avoir plusieurs enseignants ? | Non | Modèle many-to-many, permissions et formulaires à revoir |
| V2 | Les séances peuvent-elles durer plusieurs jours ou être récurrentes ? | Non | Modèle et validation des chevauchements à adapter |
| V3 | Un étudiant peut-il justifier lui-même une absence ? | Non | Nouvel écran et workflow de validation |
| V4 | Faut-il un export PDF ou Excel natif ? | Non, CSV seul | Ajout d'une dépendance et d'un format |
| V5 | Le QR doit-il être nominatif (un par étudiant) ? | Non, collectif | Changement du modèle de jeton et du scan |
| V6 | Faut-il une révocation serveur des refresh tokens ? | Non | Liste noire SimpleJWT + table dédiée |
| V7 | Les enseignants peuvent-ils créer des comptes étudiants ? | Non, inscription autonome | Endpoint d'administration et interface |
| V8 | Faut-il des notifications (email, push) ? | Non | Service d'envoi et préférences |
| V9 | Le fuseau doit-il être configurable par établissement ? | Oui, via `.env` | Interface d'administration supplémentaire |
| V10 | Faut-il conserver un historique des corrections de présence ? | Non, seule la dernière modification est tracée (`modifie_par`, `modifie_le`) | Table d'audit dédiée |

## 6. Risques et mitigations

| Risque | Probabilité | Impact | Mitigation |
|---|---|---|---|
| Caméra indisponible ou refusée | Moyenne | Étudiant bloqué | Saisie manuelle toujours visible + message d'aide |
| Réseau faible en salle | Moyenne | Scan échoué | Timeout 20 s, message clair, réessai, saisie manuelle |
| QR photographié et partagé | Faible | Présence frauduleuse | TTL 60 s, renouvellement, contrôle d'inscription, scan pendant la séance |
| Double scan | Élevée | Confusion | Réponse `deja_present` traitée comme information |
| Chevauchement de séances | Moyenne | Conflit de salle/enseignant | Validation serveur + messages par champ |
| JWT volé (XSS) | Faible | Usurpation | CSP et échappement React, durée de vie courte ; cookies HttpOnly en production |
| Fuite de données entre rôles | Faible | Gravité élevée | Filtrage des querysets + permissions + tests |
| Bundle initial trop lourd | Moyenne | Premier chargement lent | Lazy loading QR/scan, build Splitchunks |
| Décalage de fuseau | Faible | Statut de séance erroné | `USE_TZ`, `timezone.localtime()`, fuseau configurable |
| Perte de données à la suppression d'un cours | Faible | Irréversible | Confirmation explicite, cascade documentée |

## 7. Limites connues

- **Pas de PDF** : uniquement CSV UTF-8.
- **Pas de notifications** : les changements ne sont visibles qu'au rechargement.
- **Pas de temps réel** : la feuille de présence ne se met pas à jour seule.
- **Pas de révocation de refresh token** : la déconnexion efface les jetons
  locaux, un refresh volé reste valide jusqu'à expiration.
- **Pas d'audit complet** : seule la dernière modification de présence est
  conservée.
- **Pas de gestion avancée des comptes dans le front** : l'administration Django
  reste la voie pour créer des enseignants ou réinitialiser un compte.
- **Pas de déploiement fourni** : le projet est prêt pour le développement et la
  démonstration, pas pour une mise en production sans configuration.
- **Audits Lighthouse/axe non automatisés dans ce dépôt** : la méthode et les
  points de contrôle sont décrits dans `IHM-CHECKLIST.md`.

## 8. Corrections ciblées (novembre 2026)

### 8.1 Cohérence des niveaux

| # | Hypothèse / décision | Conséquence |
|---|---|---|
| C1 | Un étudiant ne peut être inscrit qu'à un cours **de son niveau** (`CustomUser.niveau == cours.niveau`). | Validation dans `InscriptionEtudiantsSerializer`, source de vérité ; la vue lui transmet le cours cible. |
| C2 | Aucune exception n'est accordée aux enseignants ni aux administrateurs pour cette règle. | L'administrateur conserve son droit de gérer tous les cours, mais ne peut pas inscrire un étudiant d'un autre niveau. |
| C3 | Un compte étudiant désactivé (`is_active=False`) ne peut pas être inscrit. | Contrôle dans le même sérialiseur + filtrage de la liste des étudiants disponibles. |
| C4 | Le retrait d'un étudiant reste toujours possible, y compris pour un compte inactif ou un niveau hérité incohérent. | Le contrôle d'éligibilité ne s'applique qu'à l'ajout (`POST`), pas au retrait (`DELETE`). |
| C5 | Un étudiant dont le niveau est vide ne voit aucun cours ni aucune séance. | Filtrage strict `niveau=utilisateur.niveau` ; le niveau est obligatoire à l'inscription et à la mise à jour du profil étudiant. |
| C6 | Les inscriptions historiques incohérentes ne sont pas corrigées automatiquement. | Commande `python manage.py verifier_niveaux` : liste les cas, ne supprime rien. |
| C7 | Le scan applique aussi le contrôle de niveau pour les données historiques. | Un étudiant inscrit par erreur à un cours d'un autre niveau reçoit `niveau_incompatible` (403). |

### 8.2 Tableau de bord étudiant et QR codes

| # | Hypothèse / décision | Conséquence |
|---|---|---|
| C8 | Le tableau de bord étudiant affiche au plus 5 cours, puis un lien « Voir tous mes cours ». | `GET /api/cours/?page_size=5` ; le champ `count` de la pagination DRF détermine si la liste est tronquée. |
| C9 | Le nombre de séances à venir est calculé par le serveur. | Champ `nb_seances_a_venir` ajouté à `CoursSerializer` (même logique que le filtre `a_venir` des séances). |
| C10 | Le compteur « Mes cours » est un lien vers `/cours`. | Le lien porte un libellé accessible ; la carte existante n'est pas dupliquée. |
| C11 | Les QR codes ne sont pas des images serveur. | `QrSeance` utilise `qrcode.react` avec `qr_payload` (`PQR:<id>:<token>`) renvoyé par l'API ; aucun `MEDIA_URL`, fichier, base64 ou appel CORS supplémentaire n'est impliqué. Le diagnostic conclut qu'il n'y a pas de correctif média à appliquer. |

### 8.3 Accès automatique par niveau (novembre 2026)

| # | Hypothèse / décision | Conséquence |
|---|---|---|
| R1 | La source de vérité des étudiants d'un cours est l'ensemble des comptes **actifs** dont `niveau == cours.niveau`. | Une seule fonction `etudiants_actifs_du_niveau()` dans `gestion_utilisateur/annuaire.py`, réutilisée par les cours, séances, scan, statistiques, exports et le seed. |
| R2 | La table many-to-many `cours.etudiants` est conservée **sans migration destructrice**. | Aucune donnée n'est supprimée ; le champ est masqué dans l'admin, ignoré par toutes les vues. La commande `verifier_niveaux` ne fait que signaler d'anciennes incohérences. |
| R3 | Les endpoints d'inscription manuelle au cours sont supprimés. | `POST`/`DELETE /api/cours/{id}/etudiants/` renvoient 405 (route de lecture seule) et `/etudiants/disponibles/` renvoie 404. `/api/auth/register/` reste un endpoint de **création de compte**, pas d'inscription à un cours. |
| R4 | Un cours d'un autre niveau est une ressource inexistante pour l'étudiant. | Les querysets filtrent sur `cours__niveau`, donc 404 (et non 403), y compris pour un lien M2M historique. |
| R5 | Le changement de niveau d'un cours est autorisé et immédiat. | `GET /api/cours/{id}/impact-niveau/?niveau=X` fournit les compteurs avant/après ; le formulaire demande confirmation avant d'enregistrer. |
| R6 | Un compte étudiant désactivé est exclu du cours, du scan et de la feuille. | Filtre `is_active=True` dans la source de vérité ; le scan renvoie `compte_inactif` (403). |
| R7 | Le fuseau de référence est `Indian/Antananarivo` (`settings.TIME_ZONE`, `USE_TZ=True`). | Tous les calculs passent par `timezone.now()` / `timezone.localtime()`. `.env.example` mentionne encore `Africa/Dakar` : valeur historique non utilisée par défaut, à corriger lors d'une configuration explicite par établissement. |

### 8.4 Fenêtre QR de 5 minutes (novembre 2026)

| # | Hypothèse / décision | Conséquence |
|---|---|---|
| W1 | `MINUTES_OUVERTURE_AVANT = 5` est défini une seule fois dans `core/settings.py`. | `gestion_seance.models` l'aliase ; les sérialiseurs exposent `minutes_ouverture_avant`, `heure_ouverture` et `ouverture_qr` (ISO) au front, sans duplication de la règle. |
| W2 | Projection et scan partagent la **même** fenêtre : `début − 5 min` inclus jusqu'à `fin` exclu. | `est_ouverte()` est l'unique garde-fou serveur ; `seance_non_ouverte` avant, `seance_terminee` à partir de la fin. Le scan anticipé crée une présence `PRESENT`. |
| W3 | Statuts API en minuscules : `a_venir`, `ouverte`, `en_cours`, `terminee`. | `ouverte` n'est plus un simple état d'attente : il autorise le scan. Le filtre `/api/seances/?statut=` suit les mêmes frontières, y compris `ouverte`. |
| W4 | Le front affiche un compte à rebours avant ouverture et masque le QR après la fin. | Le compte à rebours utilise l'instant ISO `ouverture_qr` (indépendant de l'horloge du navigateur) ; la page se recharge à l'ouverture et arrête le renouvellement une fois terminée. |
| W5 | Le badge de statut associe couleur, icône et texte. | `STATUTS_SEANCE` porte l'icône ; `Badge` accepte une icône personnalisée, sans perdre le fallback par variante. |

### 8.5 Feuille de présence complète (novembre 2026)

| # | Hypothèse / décision | Conséquence |
|---|---|---|
| F1 | Le contrat de `GET /api/seances/{id}/presences/` est `{ seance, cours, niveau, total, presents, absents, taux, etudiants }`. | Les compteurs sont plats (plus de `resume`) ; `cours` est le nom du cours et `niveau` son libellé. Les tests vérifient l'ensemble exact des clés. |
| F2 | `etudiants` est ordonné **présents puis absents**, avec tri alphabétique par nom puis prénom dans chaque groupe. | Un `JUSTIFIE` fait partie du groupe des absents ; `absents = total - presents` et `taux = presents / total` arrondi à un décimal. |
| F3 | Chaque ligne expose `id`, `nom`, `prenom`, `statut`, `heure_scan` (format `HH:mm`, fuseau local). | `motif_justification` est ajouté pour préremplir la correction d'une absence justifiée ; `heure_scan` vaut `null` sans présence. |
| F4 | Les absents sont **calculés** et jamais persistés. | `construire_feuille_seance()` ne crée aucun `Presence` ; un test vérifie que la base reste vide après lecture de la feuille. La lecture reste réservée aux gestionnaires (403 pour un étudiant). |
| F5 | La feuille se met à jour toutes les 15 secondes sans clignotement. | Le rafraîchissement utilise `setDonnees` de `useRequete` et non `recharger` : aucun squelette pendant la mise à jour, avec un `role="status"` et un bouton « Réessayer » en cas d'échec silencieux. |

### 8.6 Export PDF de la feuille (novembre 2026)

| # | Hypothèse / décision | Conséquence |
|---|---|---|
| P1 | Le fichier des dépendances est renommé `backend/requirements.txt` (ancien `requirement.text`, encodé en UTF-16). | Le fichier est réécrit en UTF-8 et **épinglé** ; `reportlab==5.1.0` et sa dépendance `charset-normalizer==3.5.2` sont ajoutés. La commande `pip install -r requirements.txt` est mise à jour dans le README. |
| P2 | Le PDF est généré côté serveur avec `reportlab`, sans stockage de fichier. | `gestion_presence/pdf.py` construit un `SimpleDocTemplate` A4 en mémoire (`BytesIO`) et renvoie les octets ; l'endpoint `GET /api/seances/{id}/presences/export-pdf/` répond en `application/pdf` avec `Content-Disposition: attachment`. |
| P3 | Le PDF réutilise `construire_feuille_seance()`. | Pas de seconde règle métier : mêmes étudiants actifs du niveau, même tri, mêmes compteurs, aucun absent persisté. Les en-têtes reprennent cours, niveau, date (`JJ/MM/AAAA`), horaires (`HH:mm`) et salle. |
| P4 | Le téléchargement passe par `api.js` en `responseType: 'blob'`. | `seancesApi.exporterPdf(id)` extrait le nom de fichier de `Content-Disposition` ; `telechargerBlob()` centralise `createObjectURL` / `revokeObjectURL` et est partagé avec l'export CSV. Le bouton affiche un état de chargement et un toast d'erreur. |
| P5 | L'accès à l'export suit les mêmes permissions que la feuille. | Action classée `actions_gestion` : `403` pour un étudiant, `404` pour un enseignant hors périmètre (cohérent avec les autres actions de `SeanceViewSet`). |

### 8.7 Lisibilité du tableau PDF (novembre 2026)

| # | Hypothèse / décision | Conséquence |
|---|---|---|
| P6 | Toutes les cellules (y compris l'heure) sont des `Paragraph` avec une seule famille Helvetica. | Le `TEXTCOLOR` du `TableStyle` ne colore que les chaînes brutes : les libellés sont donc colorés par des `ParagraphStyle` dédiés (`style_entete` blanc sur fond bleu nuit, `style_cellule` noir, statuts vert/rouge en gras). Plus de police différente ni d'en-tête invisible. |
| P7 | Les colonnes sont fixes : N°, Nom et prénom, Statut, Heure de scan, Observation. | `repeatRows=1`, grille `#CBD5E1` 0,5 pt, alternance blanc/`#F1F5F9`, padding 6 pt/8 pt, `VALIGN MIDDLE`, lignes non coupées. Le libellé textuel accompagne toujours la couleur des statuts. |
| P8 | Les comptes sans nom ni prénom doivent être **complétés dans le profil**. | En attendant, l'affichage dérive « Yvonne Ramilison » de la partie avant `@` de l'e-mail (`yvonne.ramilison@…`) ; l'adresse complète n'est jamais imprimée. Aucun appel ni champ d'API supplémentaire : `generer_pdf_feuille()` lit les profils par identifiant sans modifier le contrat de la feuille. |
| P9 | Le pied de page est dessiné en deux passes. | `PiedPageCanvas` rejoue les états de page après la première passe pour afficher « Généré le jj/mm/aaaa à HH:mm » et « Page x / y » sur chaque page. |
| P10 | Le contrôle automatisé du contenu n'ajoute aucune dépendance au projet. | Le test tente `pymupdf`/`pypdf` s'ils sont déjà présents, sinon décode les flux PDF avec la bibliothèque standard (`zlib` + `base64`). Il vérifie le statut 200, le préfixe `%PDF`, les cinq libellés de colonnes et les noms, y compris celui dérivé de l'e-mail. |

## 9. Critères d'acceptation transverses

Une fonctionnalité est considérée comme livrée lorsque :

1. elle est couverte par l'API et le front, sans donnée en dur ni `TODO` ;
2. les rôles et périmètres sont vérifiés côté serveur ;
3. les états chargement, vide, erreur, succès et hors-ligne sont prévus ;
4. les messages sont en français et les formats `fr-FR` ;
5. elle est utilisable au clavier et sur 360 px ;
6. `npm run lint`, `npm test`, `npm run build` et les tests Django passent ;
7. la documentation (`API.md`, `UX.md`, ce document) est à jour.
