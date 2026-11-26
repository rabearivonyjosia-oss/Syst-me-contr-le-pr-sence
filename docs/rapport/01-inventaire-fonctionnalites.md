# 01 — Inventaire des fonctionnalités réellement implémentées

> Audit en **lecture seule** du dépôt. Aucune fonctionnalité n’est déduite de la documentation : chaque ligne est rattachée au code qui l’implémente, ou, pour les éléments `absent`, au fichier où l’absence est vérifiable.
>
> Conventions de citation :
>
> - `API/` = `backend/`
> - `FRONT/` = `front-end/système de controle de présence par QR code/`
> - `›` sépare le fichier de la classe, de la fonction ou du composant.
> - `Diag.` donne les **figures prévues** dans `03-diagrammes/` (la numérotation finale est fixée dans `00-plan-du-rapport.md`).
>
> Les noms de routes, de classes, de champs et de rôles sont ceux du code. Les rôles réels sont `ADMIN`, `ENSEIGNANT`, `ETUDIANT` (`API/gestion_utilisateur/models.py › CustomUser.Role`) ; `superuser` est traité comme administrateur par `CustomUser.est_admin`.

---

## Authentification

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F01 | Connexion JWT | Visiteur | Authentification par `email` + mot de passe ; renvoie `access`, `refresh` et le profil ; JWT enrichi de `role`, `username`, `email`. | `POST /api/auth/login/` (alias `POST /login/`) | `FRONT/src/login.jsx › Login`, `FRONT/src/context/AuthContext.jsx › connexion` | `API/gestion_utilisateur/views.py › ConnexionView` ; `API/gestion_utilisateur/serializers.py › ConnexionSerializer` | complet | 2, 3, 8, 19 |
| F02 | Renouvellement du jeton d’accès | Client API | Refresh rotation activé ; nouvelle valeur de `refresh` prise en compte ; en cas d’échec, événement `presenceqr:session-expiree`. | `POST /api/auth/refresh/` (alias `POST /token/refresh/`) | `FRONT/src/services/api.js › renouvelerJeton`, intercepteur réponse | `API/core/settings.py › SIMPLE_JWT` ; `rest_framework_simplejwt.views.TokenRefreshView` | complet | 8, 19 |
| F03 | Inscription publique étudiante | Visiteur, Étudiant | Création de compte ; `role` forcé à `ETUDIANT` ; email unique normalisé, matricule obligatoire, mot de passe ≥ 8. | `POST /api/auth/register/` (alias `POST /register/`) | `FRONT/src/register.jsx › Register` | `API/gestion_utilisateur/views.py › InscriptionView.create` ; `API/gestion_utilisateur/serializers.py › InscriptionSerializer.create` | complet | 2, 3, 18, 19 |
| F04 | Déconnexion | Tous | Appel API puis effacement des jetons côté client, même en cas d’échec ; **aucune révocation serveur**. | `POST /api/auth/logout/` | `FRONT/src/services/api.js › authApi.logout`, `FRONT/src/components/layout/AppLayout.jsx` (ConfirmDialog) | `API/gestion_utilisateur/views.py › DeconnexionView.post` ; `API/core/settings.py › SIMPLE_JWT` | partiel | 8, 14 |
| F05 | Limitation de débit | Système | `ScopedRateThrottle` : `connexion` 20/minute, `inscription` 10/heure, `scan` 60/minute. | — | — | `API/core/settings.py › REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` ; `throttle_scope` dans `ConnexionView`, `InscriptionView`, `ScanPresenceView` | complet | 19 |
| F06 | Format d’erreur uniforme | Système | Toute erreur DRF est reformattée en `{detail, errors, code}` ; codes par statut HTTP et `ErreurMetier`. | — | `FRONT/src/services/api.js › messageDepuisErreur`, `champsDepuisErreur`, `codeDepuisErreur` | `API/core/exceptions.py › gestionnaire_exceptions_api`, `ErreurMetier` | complet | 19 |

---

## Utilisateurs / Profil

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F07 | Consultation du profil | Tous | Renvoie les champs réels de `UtilisateurSerializer` ; le rôle utilisateur côté front vient toujours de cet appel, pas du JWT décodé. | `GET /api/auth/me/` | `FRONT/src/context/AuthContext.jsx › rechargerProfil` | `API/gestion_utilisateur/views.py › MoiView` | complet | 3, 4, 5, 8, 18 |
| F08 | Mise à jour du profil | Tous | Modifie `username`, `email`, `first_name`, `last_name`, `telephone`, `niveau`, `num_matricule` ; `role` non exposé ; contrôles d’unicité et de niveau/matricule. | `PUT /api/auth/me/`, `PATCH /api/auth/me/` | `FRONT/src/pages/Profil.jsx › FormulaireInformations` | `API/gestion_utilisateur/views.py › MoiView.update` ; `API/gestion_utilisateur/serializers.py › MiseAJourProfilSerializer` | complet | 3, 18 |
| F09 | Changement de mot de passe | Tous | Vérifie l’ancien mot de passe, la confirmation, la différence et applique les validateurs Django. | `POST /api/auth/change-password/` | `FRONT/src/pages/Profil.jsx › FormulaireMotDePasse` | `API/gestion_utilisateur/views.py › ChangementMotDePasseView.post` ; `API/gestion_utilisateur/serializers.py › ChangementMotDePasseSerializer` | complet | 3, 18 |
| F10 | Annuaire des utilisateurs | Enseignant, Admin | Liste filtrée par `role` (`ENSEIGNANT`/`ETUDIANT`), comptes actifs, recherche multi-champs, max 200 résultats, non paginé. | `GET /api/auth/utilisateurs/<str:role>/` | `FRONT/src/services/api.js › authApi.utilisateurs` (appelé par `Cours`, `CoursDetail`, `CoursForm`) | `API/gestion_utilisateur/annuaire.py › AnnuaireView.get` | complet | 4, 5, 19 |
| F11 | Permissions et périmètres par rôle | Système | `EstEtudiant`, `EstGestionnaire`, `EstAdmin` ; filtrage réel par `get_queryset()` et helpers `_cours_autorise` / `_verifier_proprietaire`. | — | `FRONT/src/components/routing/ProtectedRoute.jsx`, `FRONT/src/context/AuthContext.jsx` | `API/core/permissions.py` ; `API/gestion_cours/views.py › CoursViewSet.get_queryset` ; `API/gestion_seance/views.py › SeanceViewSet.get_queryset` | complet | 2, 3, 4, 5, 6, 14 |
| F12 | Jeu de démonstration reproductible | Démonstration | Commande idempotente créant comptes de démo, 3 cours, 5 séances et présences optionnelles ; option `--sans-presences`. | — | — | `API/core/management/commands/seed_demo.py › Command.handle` | complet | 19 |
| F13 | Diagnostic des niveaux historiques | Admin | Parcourt l’ancien M2M `cours.etudiants`, signale les incohérences sans rien supprimer. | — | — | `API/gestion_cours/management/commands/verifier_niveaux.py › Command.handle` | complet | 7, 19 |

---

## Cours

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F14 | Liste des cours | Tous | Pagination 20/100, filtres `niveau` et `search`, tri par `nom_cours`. | `GET /api/cours/` (alias `GET /cours/`) | `FRONT/src/pages/Cours.jsx › Cours` | `API/gestion_cours/views.py › CoursViewSet.list` ; `API/core/pagination.py › PaginationStandard` | complet | 2, 4, 9, 17, 21 |
| F15 | Création d’un cours | Enseignant, Admin | `nom_cours` ≥ 2, niveau L1–M2, enseignant imposé à l’utilisateur pour un enseignant. | `POST /api/cours/` | `FRONT/src/components/forms/CoursForm.jsx`, modale dans `Cours.jsx` | `API/gestion_cours/views.py › CoursViewSet.create` ; `API/gestion_cours/serializers.py › CoursSerializer.validate/create` | complet | 4, 17 |
| F16 | Détail d’un cours | Tous | Fiche cours avec `nb_etudiants`, `nb_seances`, `nb_seances_a_venir`. | `GET /api/cours/{pk}/` | `FRONT/src/pages/CoursDetail.jsx › CoursDetail` | `API/gestion_cours/views.py › CoursViewSet.retrieve` ; `API/gestion_cours/serializers.py › CoursSerializer` | complet | 4, 9, 21 |
| F17 | Modification d’un cours | Enseignant propriétaire, Admin | Mêmes champs ; changement de niveau autorisé avec confirmation via l’impact. | `PUT /api/cours/{pk}/`, `PATCH /api/cours/{pk}/` | `FRONT/src/components/forms/CoursForm.jsx` | `API/gestion_cours/views.py › CoursViewSet.update` ; `API/gestion_cours/serializers.py › CoursSerializer` | complet | 4, 17 |
| F18 | Suppression d’un cours | Enseignant propriétaire, Admin | Suppression confirmée ; cascade sur séances et présences. | `DELETE /api/cours/{pk}/` | `FRONT/src/pages/Cours.jsx`, `FRONT/src/pages/CoursDetail.jsx` (ConfirmDialog) | `API/gestion_cours/views.py › CoursViewSet.destroy` ; `API/gestion_seance/models.py › Seance.cours (CASCADE)` | complet | 4, 17 |
| F19 | Étudiants du niveau d’un cours | Enseignant propriétaire, Admin | Lecture seule des comptes actifs du niveau ; **`POST`/`DELETE` supprimés (405)** ; `/etudiants/disponibles/` absent (404). | `GET /api/cours/{pk}/etudiants/` | `FRONT/src/pages/CoursDetail.jsx › EtudiantsDuNiveau` | `API/gestion_cours/views.py › CoursViewSet.etudiants` ; `API/gestion_cours/tests.py › AccesAutomatiqueNiveauTests` | partiel | 4, 7, 17 |
| F20 | Impact d’un changement de niveau | Enseignant propriétaire, Admin | Compteurs avant/après avant confirmation du changement. | `GET /api/cours/{pk}/impact-niveau/?niveau=<code>` | `FRONT/src/components/forms/CoursForm.jsx` | `API/gestion_cours/views.py › CoursViewSet.impact_niveau` | complet | 4, 17 |
| F21 | Séances d’un cours | Tous | Liste non paginée, triée par date et heure, sérialiseur allégé pour étudiant. | `GET /api/cours/{pk}/seances/` | `FRONT/src/pages/CoursDetail.jsx` | `API/gestion_cours/views.py › CoursViewSet.seances` | complet | 4, 9 |
| F22 | Accès automatique par niveau | Système | Source de vérité unique : `role=ETUDIANT`, `is_active=True`, `niveau == cours.niveau` ; le M2M historique est ignoré. | — | `FRONT/src/pages/CoursDetail.jsx › EtudiantsDuNiveau` | `API/gestion_utilisateur/annuaire.py › etudiants_actifs_du_niveau` ; `API/gestion_cours/views.py › CoursViewSet.get_queryset` | complet | 3, 6, 7, 17 |

---

## Séances

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F23 | Liste des séances | Tous | Filtres `cours`, `statut`, `a_venir`, dates, `search`, `ordering` whitelisté ; champs calculés exposés. | `GET /api/seances/` | `FRONT/src/pages/Seances.jsx › Seances` | `API/gestion_seance/views.py › SeanceViewSet.get_queryset/list` | complet | 2, 5, 9, 14, 21 |
| F24 | Création d’une séance | Enseignant, Admin | Cours, date, horaires, salle, type `CM`/`TD`/`TP`/`EXAMEN` ; validations métier. | `POST /api/seances/` | `FRONT/src/components/forms/SeanceForm.jsx` | `API/gestion_seance/views.py › SeanceViewSet.create` ; `API/gestion_seance/serializers.py › SeanceSerializer.validate` | complet | 4, 9, 17 |
| F25 | Détail d’une séance | Tous | Vue gestionnaire (20 champs) ou étudiante (14 champs avec `ma_presence`). | `GET /api/seances/{pk}/` | `FRONT/src/pages/SeanceDetail.jsx › SeanceDetail` | `API/gestion_seance/views.py › SeanceViewSet.retrieve` ; `API/gestion_seance/serializers.py › SeanceDetailEtudiantSerializer` | complet | 5, 9, 11, 18, 21 |
| F26 | Modification d’une séance | Enseignant propriétaire, Admin | `_verifier_proprietaire` puis mise à jour ; mêmes validations. | `PUT /api/seances/{pk}/`, `PATCH /api/seances/{pk}/` | `FRONT/src/components/forms/SeanceForm.jsx` | `API/gestion_seance/views.py › SeanceViewSet.update/_verifier_proprietaire` | complet | 4, 17 |
| F27 | Suppression d’une séance | Enseignant propriétaire, Admin | Suppression confirmée ; cascade sur présences. | `DELETE /api/seances/{pk}/` | `FRONT/src/pages/Seances.jsx`, `FRONT/src/pages/SeanceDetail.jsx` | `API/gestion_seance/views.py › SeanceViewSet.destroy` | complet | 4, 17 |
| F28 | Calcul du statut de séance | Système | `a_venir`, `ouverte`, `en_cours`, `terminee` ; mêmes frontières pour le filtre `statut`. | — | `FRONT/src/utils/constants.js › STATUTS_SEANCE`, `FRONT/src/pages/SeanceDetail.jsx` | `API/gestion_seance/models.py › Seance.statut` ; `API/gestion_seance/views.py › SeanceViewSet.get_queryset` | complet | 6, 9, 14 |
| F29 | Validation des horaires et chevauchements | Enseignant, Admin | Salle normalisée obligatoire, `fin > debut`, date non passée, aucun chevauchement cours/salle/enseignant. | — | `FRONT/src/utils/validation.js › validerSeance` | `API/gestion_seance/serializers.py › SeanceSerializer.validate` | complet | 6, 9, 17 |

---

## QR code

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F30 | État du QR d’une séance | Enseignant propriétaire, Admin | Renvoie `actif`, `emargement_ouvert`, `expires_in`, et `token`/`qr_payload` seulement si actif. **Endpoint implémenté mais non appelé par l’IHM** (helper front défini). | `GET /api/seances/{pk}/qr/` | `FRONT/src/services/api.js › seancesApi.qr` (non utilisé) | `API/gestion_seance/views.py › SeanceViewSet.qr` (branche GET) | complet | 4, 10, 15, 19 |
| F31 | Génération / renouvellement du QR | Enseignant propriétaire, Admin | `PQR:<seance_id>:<token>`, `token_urlsafe(16)`, TTL effectif 60 s, nouveau jeton hors fenêtre refusé. | `POST /api/seances/{pk}/qr/` | `FRONT/src/pages/QrSeance.jsx › generer` | `API/gestion_seance/views.py › SeanceViewSet.qr` (branche POST) ; `API/gestion_seance/models.py › Seance.generer_qr` | complet | 4, 10, 15 |
| F32 | Projection du QR à l’écran | Enseignant, Admin | Image SVG 280 px, `role="img"` avec libellé, code de secours et plein écran. | — | `FRONT/src/pages/QrSeance.jsx › QrSeance` (route `/seances/:id/qr`) | `FRONT/src/pages/QrSeance.jsx › QRCodeSVG` | complet | 4, 10, 21 |
| F33 | Compte à rebours et renouvellement automatique | Enseignant, Admin | Rafraîchissement silencieux de la séance toutes les 15 s ; renouvellement piloté par `expires_in`. | — | `FRONT/src/pages/QrSeance.jsx › useInterval` | `FRONT/src/pages/QrSeance.jsx` ; `FRONT/src/hooks/useRequete.js › useInterval` | complet | 10, 14, 15 |
| F34 | Copie du code et mode plein écran | Enseignant, Admin | Copie de `qr_payload` via presse-papiers, toast de succès/erreur, `requestFullscreen`. | — | `FRONT/src/pages/QrSeance.jsx` | `FRONT/src/pages/QrSeance.jsx › copierCode`, `pleinEcran` | complet | 10, 19 |

---

## Scan et présence

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F35 | Scan du QR ou saisie manuelle | Étudiant | Accepte `PQR:<id>:<token>` ou le jeton seul ; crée `Presence(statut=PRESENT, source=SCAN)` et répond 201. | `POST /api/presences/scan/` | `FRONT/src/pages/Scan.jsx › Scan` (route `/scan`) | `API/gestion_presence/views.py › ScanPresenceView.post` ; `API/gestion_presence/views.py › _analyser_code` | complet | 3, 11, 18, 19 |
| F36 | Refus de scan et codes d’erreur | Système | `qr_invalide` (400/404), `compte_inactif` (403), `niveau_incompatible` (403), `seance_non_ouverte`/`seance_terminee` (409), `qr_expire` (410), `deja_present` (409). | `POST /api/presences/scan/` | `FRONT/src/pages/Scan.jsx › TITRES_ERREUR` | `API/gestion_presence/views.py › ScanPresenceView.post` | complet | 6, 11, 18 |
| F37 | Caméra avec repli manuel | Étudiant | `html5-qrcode`, caméra arrière, arrêt/nettoyage à la sortie, détection HTTPS/`getUserMedia`, messages d’erreur par type. | — | `FRONT/src/pages/Scan.jsx › demarrerCamera`, `mode manuel` | `FRONT/src/pages/Scan.jsx` ; `FRONT/package.json › html5-qrcode` | complet | 11, 18, 20 |
| F38 | Correction manuelle d’une présence | Enseignant propriétaire, Admin | `update_or_create`, `source=MANUEL`, `modifie_par` tracé, motif conservé seulement pour `JUSTIFIE`. | `POST /api/seances/{pk}/presences/` | `FRONT/src/pages/PresencesSeance.jsx › CorrectionPresence` | `API/gestion_seance/views.py › SeanceViewSet._corriger_presence` ; `API/gestion_seance/serializers.py › CorrectionPresenceSerializer` | complet | 4, 12, 16 |
| F39 | Unicité présence / séance / étudiant | Système | Contrainte SQL `unique_presence_par_seance` ; un doublon renvoie `deja_present` sans créer de ligne. | — | — | `API/gestion_presence/models.py › Presence.Meta.constraints` ; `API/gestion_presence/migrations/0002_presence_statut_source_trace.py` | complet | 6, 7, 11, 16 |

---

## Feuille de présence

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F40 | Feuille JSON complète | Enseignant propriétaire, Admin | `{seance, cours, niveau, total, presents, absents, taux, etudiants}` avec `id, nom, prenom, statut, heure_scan, motif_justification`. | `GET /api/seances/{pk}/presences/` | `FRONT/src/pages/PresencesSeance.jsx › PresencesSeance` | `API/gestion_seance/views.py › SeanceViewSet.presences` ; `API/gestion_presence/services.py › construire_feuille_seance` | complet | 4, 12, 19 |
| F41 | Absents calculés, jamais persistés | Système | Tout étudiant actif du niveau sans présence est absent ; `JUSTIFIE` reste dans le groupe des absents. | — | Message explicite dans `FRONT/src/pages/PresencesSeance.jsx` | `API/gestion_presence/services.py › construire_feuille_seance` | complet | 6, 7, 12, 16 |
| F42 | Tri présents puis absents | Système | Tri alphabétique `last_name`, `first_name`, `username` dans chaque groupe. | — | `FRONT/src/pages/PresencesSeance.jsx › groupes` | `API/gestion_presence/services.py › construire_feuille_seance` | complet | 12 |
| F43 | Rafraîchissement silencieux de la feuille | Enseignant, Admin | Actualisation toutes les 15 s via `setDonnees`, sans squelette ; alerte dédiée si le rafraîchissement échoue. | `GET /api/seances/{pk}/presences/` | `FRONT/src/pages/PresencesSeance.jsx › useInterval(actualiser, 15000)` | `FRONT/src/pages/PresencesSeance.jsx` ; `FRONT/src/hooks/useRequete.js › useInterval` | complet | 12, 19 |
| F44 | Recherche et groupes Présents/Absents | Enseignant, Admin | Tableaux filtrables par nom/prénom, colonnes masquées sur mobile, compteurs. | — | `FRONT/src/pages/PresencesSeance.jsx › DataTable` | `FRONT/src/pages/PresencesSeance.jsx` ; `FRONT/src/components/ui/DataTable.jsx` | complet | 12, 19 |

---

## Export PDF

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F45 | Export PDF de la feuille | Enseignant propriétaire, Admin | `application/pdf`, `Content-Disposition: attachment`, nom `feuille-presence-seance-<id>-<JJMMAAAA>.pdf`. | `GET /api/seances/{pk}/presences/export-pdf/` | Bouton dans `FRONT/src/pages/PresencesSeance.jsx` | `API/gestion_seance/views.py › SeanceViewSet.export_pdf` ; `API/gestion_presence/pdf.py › generer_pdf_feuille` | complet | 4, 13, 19 |
| F46 | Mise en page lisible du PDF | Système | A4, marges 20 mm, Helvetica unique, `Paragraph` partout, en-tête blanc sur fond foncé, 5 colonnes, deux tableaux, synthèse, pied de page `Page x / y`. | — | — | `API/gestion_presence/pdf.py › _styles`, `_tableau`, `PiedPageCanvas`, `_formater_nom` | complet | 7, 13, 16 |
| F47 | Téléchargement blob côté front | Enseignant, Admin | `responseType: 'blob'`, nom issu de `Content-Disposition`, `URL.createObjectURL` puis `revokeObjectURL`. | `GET /api/seances/{pk}/presences/export-pdf/` | `FRONT/src/services/api.js › seancesApi.exporterPdf`, `telechargerBlob` | `FRONT/src/services/api.js › telechargerBlob` | complet | 13, 19 |

---

## Statistiques

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F48 | Statistiques de présence | Tous (périmètre par rôle) | `resume`, `par_cours`, `par_etudiant`, `par_periode`, `genere_le` ; `absents = attendus - presents - justifies`, taux arrondi à 1 décimale. | `GET /api/stats/` | `FRONT/src/pages/Statistiques.jsx › Statistiques` | `API/gestion_presence/views.py › StatistiquesView.get` ; `API/gestion_presence/services.py › calculer_statistiques` | complet | 2, 5, 9, 19 |
| F49 | Export CSV des présences | Tous (périmètre par rôle) | BOM UTF-8, séparateur `;`, 13 colonnes, `X-Nombre-Lignes`, 404 `export_vide` si vide. | `GET /api/exports/presences/` | `FRONT/src/pages/Statistiques.jsx › exporter` | `API/gestion_presence/views.py › ExportPresencesView.get` ; `API/gestion_presence/services.py › exporter_csv` | complet | 5, 9, 19 |
| F50 | Filtres et périmètre statistiques | Système | `cours`, `etudiant`, `date_debut`, `date_fin` ; étudiant forcé à son propre identifiant ; dates invalides → `filtre_invalide`. | `GET /api/stats/`, `GET /api/exports/presences/` | `FRONT/src/pages/Statistiques.jsx › filtres` | `API/gestion_presence/services.py › construire_perimetre`, `_entier`, `_date` | complet | 7, 9, 19 |

---

## Tableau de bord

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F51 | Tableau de bord différencié | Tous | KPI et sections adaptées au rôle ; séances du jour, 4 prochaines séances, total cours. | `GET /api/stats/`, `GET /api/seances/`, `GET /api/cours/` | `FRONT/src/pages/Dashboard.jsx › Dashboard` (route `/accueil`) | `FRONT/src/pages/Dashboard.jsx` | complet | 2, 3, 4, 5, 21 |
| F52 | Limite à 5 cours + lien « Voir tous mes cours » | Étudiant | Liste tronquée côté front avec lien vers `/cours`. | `GET /api/cours/?page_size=5` | `FRONT/src/pages/Dashboard.jsx › Mes cours` | `FRONT/src/pages/Dashboard.jsx` | complet | 3, 21 |
| F53 | États chargement / erreur / vide du dashboard | Tous | Skeleton `role="status"`, `ErrorState` avec « Réessayer », `EmptyState` par section. | — | `FRONT/src/pages/Dashboard.jsx` | `FRONT/src/pages/Dashboard.jsx` ; `FRONT/src/components/ui/ErrorState.jsx`, `EmptyState.jsx`, `Skeleton.jsx` | complet | 19 |

---

## Navigation / IHM

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F54 | Routes protégées et garde par rôle | Tous | `ProtectedRoute` : chargement, erreur session, redirection connexion avec `state.from`, redirection `/acces-refuse` si rôle non autorisé. | `GET /api/auth/me/` | `FRONT/src/App.jsx`, `FRONT/src/components/routing/ProtectedRoute.jsx` | `FRONT/src/App.jsx › Routes` ; `FRONT/src/components/routing/ProtectedRoute.jsx` | complet | 2, 3, 4, 5, 14, 21 |
| F55 | Navigation principale et bandeau hors ligne | Tous | 7 entrées filtrées par rôle, `aria-current`, lien d’évitement, barre mobile 5 entrées, bandeau `role="status"`. | — | `FRONT/src/components/layout/AppLayout.jsx › AppLayout` | `FRONT/src/components/layout/AppLayout.jsx` ; `FRONT/src/hooks/useRequete.js › useEnLigne` | complet | 19, 21 |
| F56 | Déconnexion confirmée | Tous | `ConfirmDialog` avant appel API, navigation vers `/connexion` en `replace`. | `POST /api/auth/logout/` | `FRONT/src/components/layout/AppLayout.jsx` | `FRONT/src/components/layout/AppLayout.jsx` ; `FRONT/src/components/ui/ConfirmDialog.jsx` | complet | 8, 14, 19 |
| F57 | Bibliothèque de composants UI accessibles | Tous | `Button`, `Card`, `Badge`, `Input`, `Select`, `Alert`, `Modal`, `EmptyState`, `Spinner`, `DataTable`, `BarChart`, `StatCard`, `StatutSeanceBadge`, `StatutPresenceBadge`, `ConfirmDialog`, `ErrorState`, `PageHeader`, `Skeleton`, tableaux. | — | `FRONT/src/components/ui/index.js` | `FRONT/src/components/ui/*` | complet | 19 |
| F58 | Notifications toast | Tous | 4 variantes, `aria-live="polite"`, max 4 visibles, durée 6 s, minuteries nettoyées. | — | `FRONT/src/context/ToastContext.jsx` | `FRONT/src/context/ToastContext.jsx › ToastProvider` | complet | 19 |
| F59 | Accessibilité transversale | Tous | `lang="fr"`, titres par route via `usePageTitle`, `:focus-visible`, labels/ARIA, `role="alert"`/`status`, piège de focus dans `Modal`. | — | `FRONT/src/index.css`, `FRONT/src/hooks/usePageTitle.js`, composants UI | `FRONT/index.html` ; `FRONT/src/hooks/usePageTitle.js` ; `FRONT/src/components/ui/Modal.jsx` | complet | 19 |
| F60 | Responsive et cartes mobiles | Tous | `DataTable` tableau ↔ cartes `<dl>` à `md`, grilles `sm:`/`lg:`, cibles 44 px sur navigation, `viewport-fit=cover`. | — | `FRONT/src/components/ui/DataTable.jsx`, `FRONT/src/components/layout/AppLayout.jsx` | `FRONT/src/components/ui/DataTable.jsx` ; `FRONT/src/components/layout/AppLayout.jsx` ; `FRONT/index.html` | complet | 19, 20, 21 |
| F61 | Pages d’erreur 403 et 404 | Tous | `AccesRefuse` (hors layout) et `NonTrouvee` (route `*`), avec liens de sortie. | — | `FRONT/src/pages/AccesRefuse.jsx`, `FRONT/src/pages/NonTrouvee.jsx` | `FRONT/src/App.jsx › Routes` | complet | 14, 21 |
| F62 | Aide intégrée | Tous | Parcours enseignant/étudiant, règles QR, accessibilité et FAQ `<details>` ; aucun appel API. | — | `FRONT/src/pages/Aide.jsx` (route `/aide`) | `FRONT/src/pages/Aide.jsx` | complet | 21 |
| F63 | Chargement paresseux QR et Scan | Système | `React.lazy` + `Suspense` pour `QrSeance` et `Scan` uniquement. | — | `FRONT/src/App.jsx` | `FRONT/src/App.jsx` | complet | 19 |
| F64 | Formulaires partagés cours/séance | Enseignant, Admin | `CoursForm` (confirmation d’impact niveau) et `SeanceForm` (validations) réutilisés liste et détail. | `POST/PATCH /api/cours/`, `POST/PATCH /api/seances/` | `FRONT/src/components/forms/CoursForm.jsx`, `SeanceForm.jsx` | `FRONT/src/components/forms/*` | complet | 17, 19 |

---

## Qualité / outillage (transverse)

| ID | Fonctionnalité | Acteur(s) | Description | Route API | Page/composant front | Source (fichier) | État | Diag. |
|---|---|---|---|---|---|---|---|---|
| F65 | Validation automatisée | Système | 61 tests Django et 60 tests Vitest ; scripts `check`, `lint`, `build`, `test`. | — | `FRONT/package.json › scripts` | `API/gestion_presence/tests.py`, `API/gestion_seance/tests.py`, `API/gestion_cours/tests.py`, `FRONT/src/**/*.test.*`, `FRONT/vite.config.js` | complet | 19 |
| F66 | Inscription manuelle à un cours | Enseignant, Admin | **Non implémenté** : route en lecture seule, `POST`/`DELETE` → 405, `/etudiants/disponibles/` → 404 ; la table M2M reste en base mais inutilisée. | `POST /api/cours/{pk}/etudiants/`, `DELETE ...` | Aucun composant | `API/gestion_cours/views.py › CoursViewSet.get_permissions` ; `API/gestion_cours/tests.py › AccesAutomatiqueNiveauTests` ; `API/gestion_cours/models.py › cours.etudiants` | absent | 7, 17 |
| F67 | Révocation serveur des jetons | Système | **Non implémenté** : `BLACKLIST_AFTER_ROTATION=False`, app `token_blacklist` absente ; `/logout/` ne fait que répondre. | `POST /api/auth/logout/` | `FRONT/src/services/api.js › clearTokens` | `API/core/settings.py › SIMPLE_JWT, INSTALLED_APPS` ; `API/gestion_utilisateur/views.py › DeconnexionView.post` | absent | 8, 14 |
| F68 | Sélecteur de thème / mode sombre | Tous | **Non implémenté** : un seul thème clair défini, aucun contrôle d’interface. | — | Aucun composant | `FRONT/tailwind.config.js › theme` ; `FRONT/src/index.css` | absent | 19 |
| F69 | File d’attente hors-ligne | Tous | **Non implémenté** : le bandeau signale l’absence de réseau, aucun stockage/rejeu des requêtes (l’aide annonce pourtant une reprise automatique). | — | `FRONT/src/components/layout/AppLayout.jsx › bandeau` | `FRONT/src/services/api.js › intercepteur réponse` ; `FRONT/src/hooks/useRequete.js › useEnLigne` ; `FRONT/src/pages/Aide.jsx` | absent | 19, 20 |
| F70 | QR code généré côté serveur | Enseignant | **Non implémenté** : `qrcode` et `pillow` figurent dans les dépendances mais ne sont importés nulle part ; le QR est produit dans le navigateur par `qrcode.react`. | — | `FRONT/src/pages/QrSeance.jsx › QRCodeSVG` | `API/requirements.txt` ; `FRONT/package.json › qrcode.react` ; absence d’import dans `API/` | absent | 10, 19 |
| F71 | CRUD utilisateurs par administrateur | Admin | **Non implémenté** : seuls `register`, `me` et l’annuaire existent ; aucun endpoint de création/modification/suppression de compte. | — | Aucun composant | `API/gestion_utilisateur/urls.py › urlpatterns` ; `API/core/urls.py › urlpatterns` | absent | 5, 21 |

---

## Récapitulatif par état

| État | Nombre | Identifiants |
|---|---:|---|
| **complet** | **63** | F01–F03, F05–F18, F20–F65 |
| **partiel** | **2** | F04 (déconnexion sans révocation), F19 (étudiants du cours en lecture seule) |
| **absent** | **6** | F66–F71 |
| **Total** | **71** | F01–F71 |

> Les éléments `absent` sont volontairement conservés dans l’inventaire : ils correspondent à des attentes fréquentes (inscription manuelle, blacklist JWT, thème sombre, hors-ligne, QR serveur, CRUD admin) et permettront de rédiger la section « Perspectives » sans inventer de fonctionnalité livrée.

---

## Points de vigilance relevés pendant l’inventaire

Ces constats sont des lecture du code, pas des hypothèses ; ils seront repris dans `05-ecarts-et-limites.md` :

- `estAdmin` est utilisé par `FRONT/src/pages/Cours.jsx`, `CoursDetail.jsx` et `CoursForm.jsx` mais **n’est pas exposé** par `FRONT/src/context/AuthContext.jsx` : les branches administrateur concernées sont donc inertes (F10, F15, F22).
- `GET /api/seances/{pk}/qr/` est codé mais non appelé par l’interface (F30).
- Les champs `search_fields`/`ordering_fields` de `CoursViewSet` sont déclarés sans `SearchFilter`/`OrderingFilter` : le tri via `?ordering=` est ignoré (F14).
- `QR_TTL_SECONDS` est lu par `getattr` mais n’est défini nulle part : TTL effectif figé à 60 s (F31).
- Le défaut de fuseau du code est `Indian/Antananarivo`, alors que `backend/.env.example` et certains documents historiques mentionnent `Africa/Dakar` (F28).
- Aucun secret (clé secrète, mot de passe, contenu de `.env`) n’est reproduit dans cet inventaire.
