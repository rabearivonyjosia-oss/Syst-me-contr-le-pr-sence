import { useCallback, useMemo, useState } from 'react';
import { Pencil, Plus, ShieldCheck, Trash2, UserCog } from 'lucide-react';
import Page from '../components/layout/Page.jsx';
import CompteForm from '../components/forms/CompteForm.jsx';
import {
  Badge,
  Button,
  ConfirmDialog,
  DataTable,
  EmptyState,
  ErrorState,
  Modal,
  PageHeader,
  Select,
  SkeletonTable,
} from '../components/ui/index.js';
import { useAuth } from '../context/AuthContext.jsx';
import { useToast } from '../context/ToastContext.jsx';
import { usePageTitle } from '../hooks/usePageTitle.js';
import { useRequete } from '../hooks/useRequete.js';
import { comptesApi, messageDepuisErreur } from '../services/api.js';
import { ROLES_PERSONNEL } from '../utils/constants.js';
import { formatDate } from '../utils/format.js';

/** Gestion des comptes enseignants et administrateurs (administrateurs uniquement). */
function Comptes() {
  const { utilisateur } = useAuth();
  const { succes, erreur: notifierErreur } = useToast();
  const [roleFiltre, setRoleFiltre] = useState('');
  const [edition, setEdition] = useState(null);
  const [suppression, setSuppression] = useState(null);
  const [suppressionEnCours, setSuppressionEnCours] = useState(false);

  usePageTitle('Comptes');

  const charger = useCallback(() => comptesApi.list(), []);
  const { donnees, chargement, erreur, recharger } = useRequete(charger);

  const comptes = useMemo(() => (Array.isArray(donnees) ? donnees : []), [donnees]);
  const comptesFiltres = useMemo(
    () => (roleFiltre ? comptes.filter((c) => c.role === roleFiltre) : comptes),
    [comptes, roleFiltre],
  );

  const supprimer = async () => {
    if (!suppression) return;
    setSuppressionEnCours(true);
    try {
      await comptesApi.remove(suppression.id);
      succes(`Le compte de ${suppression.nom_complet} a été supprimé.`);
      setSuppression(null);
      recharger();
    } catch (probleme) {
      notifierErreur(
        messageDepuisErreur(probleme, 'Impossible de supprimer ce compte. Réessayez.'),
      );
      setSuppression(null);
    } finally {
      setSuppressionEnCours(false);
    }
  };

  const colonnes = useMemo(
    () => [
      {
        cle: 'nom_complet',
        entete: 'Nom',
        rendu: (ligne) => (
          <span>
            <span className="block font-semibold text-slate-900">
              {ligne.nom_complet}
              {ligne.id === utilisateur?.id && (
                <span className="ml-2 text-xs font-normal text-slate-500">(vous)</span>
              )}
            </span>
            <span className="block text-sm text-slate-600">{ligne.username}</span>
          </span>
        ),
      },
      { cle: 'email', entete: 'Email' },
      {
        cle: 'role_libelle',
        entete: 'Rôle',
        rendu: (ligne) =>
          ligne.role === 'ADMIN' ? (
            <Badge variant="info" icon={ShieldCheck}>Administrateur</Badge>
          ) : (
            <Badge variant="neutral" icon={UserCog}>Enseignant</Badge>
          ),
      },
      {
        cle: 'nb_cours',
        entete: 'Cours',
        valeur: (ligne) => ligne.nb_cours ?? 0,
      },
      {
        cle: 'is_active',
        entete: 'Statut',
        valeur: (ligne) => (ligne.is_active ? 'Actif' : 'Désactivé'),
        rendu: (ligne) =>
          ligne.is_active ? (
            <Badge variant="success">Actif</Badge>
          ) : (
            <Badge variant="danger">Désactivé</Badge>
          ),
      },
      {
        cle: 'date_joined',
        entete: 'Créé le',
        masquerMobile: true,
        rendu: (ligne) => formatDate(ligne.date_joined),
      },
      {
        cle: 'actions',
        entete: 'Actions',
        triable: false,
        rendu: (ligne) => {
          const soiMeme = ligne.id === utilisateur?.id;
          return (
            <div className="flex flex-wrap items-center gap-1">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setEdition({ compte: ligne })}
                aria-label={`Modifier le compte de ${ligne.nom_complet}`}
                title="Modifier"
              >
                <Pencil aria-hidden="true" className="h-4 w-4" />
              </Button>
              {!soiMeme && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-danger-700 hover:bg-danger-50"
                  onClick={() => setSuppression(ligne)}
                  aria-label={`Supprimer le compte de ${ligne.nom_complet}`}
                  title="Supprimer"
                >
                  <Trash2 aria-hidden="true" className="h-4 w-4" />
                </Button>
              )}
            </div>
          );
        },
      },
    ],
    [utilisateur?.id],
  );

  return (
    <Page>
      <PageHeader
        titre="Comptes"
        description="Créez et gérez les comptes des enseignants et des administrateurs. Les étudiants s’inscrivent eux-mêmes."
        icone={UserCog}
        action={
          <Button variant="primary" onClick={() => setEdition({ compte: null })}>
            <Plus aria-hidden="true" className="h-5 w-5" />
            Nouveau compte
          </Button>
        }
      />

      {chargement && <SkeletonTable />}

      {!chargement && erreur && (
        <ErrorState
          titre="Impossible de charger les comptes"
          erreur={erreur}
          onRetry={recharger}
        />
      )}

      {!chargement && !erreur && (
        <>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <Select
              id="filtre-role-compte"
              label="Filtrer par rôle"
              value={roleFiltre}
              onChange={(event) => setRoleFiltre(event.target.value)}
              className="w-full sm:max-w-xs"
            >
              <option value="">Tous les rôles</option>
              {ROLES_PERSONNEL.map((role) => (
                <option key={role.value} value={role.value}>
                  {role.label}
                </option>
              ))}
            </Select>
            <p className="text-sm text-slate-600" role="status">
              {comptesFiltres.length} compte{comptesFiltres.length > 1 ? 's' : ''} affiché
              {comptesFiltres.length > 1 ? 's' : ''}
            </p>
          </div>

          <DataTable
            titre="Liste des comptes"
            colonnes={colonnes}
            lignes={comptesFiltres}
            libelleRecherche="Rechercher un compte"
            placeholderRecherche="Nom, email, nom d’utilisateur…"
            rechercheDans={['nom_complet', 'username', 'email']}
            parPage={10}
            vide={
              <EmptyState
                icon={UserCog}
                title="Aucun compte"
                description={
                  roleFiltre
                    ? 'Aucun compte ne correspond à ce rôle.'
                    : 'Créez le premier compte enseignant.'
                }
                action={
                  <Button variant="primary" onClick={() => setEdition({ compte: null })}>
                    <Plus aria-hidden="true" className="h-5 w-5" />
                    Créer un compte
                  </Button>
                }
              />
            }
          />
        </>
      )}

      <Modal
        open={Boolean(edition)}
        onClose={() => setEdition(null)}
        title={edition?.compte ? 'Modifier le compte' : 'Nouveau compte'}
        description={
          edition?.compte
            ? 'Laissez le mot de passe vide pour le conserver.'
            : 'Le titulaire se connectera avec son email et ce mot de passe initial.'
        }
      >
        {edition && (
          <CompteForm
            key={edition.compte?.id ?? 'nouveau'}
            compte={edition.compte}
            roleParDefaut={roleFiltre || 'ENSEIGNANT'}
            estSoiMeme={edition.compte?.id === utilisateur?.id}
            onFermer={() => setEdition(null)}
            onReussi={recharger}
          />
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(suppression)}
        titre="Supprimer ce compte ?"
        description={
          suppression
            ? `Le compte de ${suppression.nom_complet} (${suppression.email}) sera définitivement supprimé.`
            : ''
        }
        libelleConfirmer="Supprimer le compte"
        onConfirmer={supprimer}
        onAnnuler={() => setSuppression(null)}
        chargement={suppressionEnCours}
      >
        <p className="text-sm text-slate-600">
          {suppression?.nb_cours
            ? `Ce compte est responsable de ${suppression.nb_cours} cours : la suppression sera refusée. Réattribuez ses cours ou désactivez plutôt le compte.`
            : 'Cette action est irréversible. Pour suspendre temporairement l’accès, préférez la désactivation.'}
        </p>
      </ConfirmDialog>
    </Page>
  );
}

export default Comptes;
