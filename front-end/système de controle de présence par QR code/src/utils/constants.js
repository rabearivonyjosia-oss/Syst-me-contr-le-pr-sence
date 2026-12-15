/** Constantes métier partagées par les écrans. */

export const ROLES = {
  ADMIN: 'ADMIN',
  ENSEIGNANT: 'ENSEIGNANT',
  ETUDIANT: 'ETUDIANT',
};

export const LIBELLES_ROLE = {
  ADMIN: 'Administrateur',
  ENSEIGNANT: 'Enseignant',
  ETUDIANT: 'Étudiant',
};

/** Rôles gérables depuis l'écran « Comptes » (réservé aux administrateurs). */
export const ROLES_PERSONNEL = [
  { value: 'ENSEIGNANT', label: 'Enseignant' },
  { value: 'ADMIN', label: 'Administrateur' },
];

export const NIVEAUX = [
  { value: 'L1', label: 'Licence 1' },
  { value: 'L2', label: 'Licence 2' },
  { value: 'L3', label: 'Licence 3' },
  { value: 'M1', label: 'Master 1' },
  { value: 'M2', label: 'Master 2' },
];

export const TYPES_SEANCE = [
  { value: 'CM', label: 'Cours magistral' },
  { value: 'TD', label: 'Travaux dirigés' },
  { value: 'TP', label: 'Travaux pratiques' },
  { value: 'EXAMEN', label: 'Examen' },
];

/** Statuts calculés par le serveur : couleur + icône + libellé. */
export const STATUTS_SEANCE = {
  a_venir: { label: 'À venir', variant: 'info', icone: 'calendrier' },
  ouverte: { label: 'Ouverte', variant: 'warning', icone: 'ouvert' },
  en_cours: { label: 'En cours', variant: 'success', icone: 'lecture' },
  terminee: { label: 'Terminée', variant: 'neutral', icone: 'termine' },
};

/** Durée affichée par défaut si l'API ne l'a pas encore transmise. */
export const MINUTES_OUVERTURE_AVANT_DEFAUT = 5;

export const STATUTS_PRESENCE = {
  PRESENT: { label: 'Présent', variant: 'success' },
  ABSENT: { label: 'Absent', variant: 'danger' },
  JUSTIFIE: { label: 'Justifié', variant: 'warning' },
};

export const TAILLE_PAGE = 10;
