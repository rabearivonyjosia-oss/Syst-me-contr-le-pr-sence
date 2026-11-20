import { useCallback, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  ClipboardList,
  Clock,
  FileDown,
  MapPin,
  Pencil,
  QrCode,
  UserRound,
  XCircle,
} from 'lucide-react';
import Page from '../components/layout/Page.jsx';
import {
  Alert,
  Button,
  Card,
  CardBody,
  CardHeader,
  ConfirmDialog,
  DataTable,
  EmptyState,
  ErrorState,
  Input,
  PageHeader,
  Select,
  SkeletonCarte,
  StatCard,
  StatutPresenceBadge,
  StatutSeanceBadge,
} from '../components/ui/index.js';
import { usePageTitle } from '../hooks/usePageTitle.js';
import { useInterval, useRequete } from '../hooks/useRequete.js';
import { useToast } from '../context/ToastContext.jsx';
import {
  champsDepuisErreur,
  messageDepuisErreur,
  seancesApi,
  telechargerBlob,
} from '../services/api.js';
import { STATUTS_PRESENCE } from '../utils/constants.js';
import {
  formatDate,
  formatHeure,
  formatPlage,
  formatPourcentage,
} from '../utils/format.js';

const DELAI_RAFRAICHISSEMENT = 15000;

function nomComplet(ligne) {
  return [ligne.prenom, ligne.nom].filter(Boolean).join(' ') || 'Étudiant';
}

/** Correction manuelle confirmée, sans quitter la feuille de présence. */
function CorrectionPresence({ ligne, seanceId, onFermer, onReussi }) {
  const { succes } = useToast();
  const [statut, setStatut] = useState(ligne.statut);
  const [motif, setMotif] = useState(ligne.motif_justification || '');
  const [erreurs, setErreurs] = useState({});
  const [erreur, setErreur] = useState('');
  const [envoi, setEnvoi] = useState(false);

  const confirmer = async () => {
    setErreur('');
    setErreurs({});
    setEnvoi(true);
    try {
      await seancesApi.corrigerPresence(seanceId, {
        etudiant: ligne.id,
        statut,
        motif_justification: statut === 'JUSTIFIE' ? motif.trim() : '',
      });
      succes(`La présence de ${nomComplet(ligne)} a été mise à jour.`);
      onReussi();
      onFermer();
    } catch (probleme) {
      setErreurs(champsDepuisErreur(probleme));
      setErreur(
        messageDepuisErreur(
          probleme,
          'Impossible de corriger cette présence. Réessayez dans un instant.',
        ),
      );
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <ConfirmDialog
      open
      titre="Corriger une présence"
      description="Vérifiez le statut avant de l’enregistrer. La modification est tracée."
      libelleConfirmer="Enregistrer"
      danger={false}
      chargement={envoi}
      onConfirmer={confirmer}
      onAnnuler={onFermer}
    >
      <div className="space-y-4">
        <p className="rounded-app bg-slate-50 px-3 py-2 font-semibold text-slate-900">
          {nomComplet(ligne)}
        </p>

        {erreur && (
          <p
            role="alert"
            className="rounded-app bg-danger-50 px-3 py-2 text-sm font-medium text-danger-800"
          >
            {erreur}
          </p>
        )}

        <Select
          id="correction-statut"
          label="Statut de présence"
          required
          value={statut}
          onChange={(event) => setStatut(event.target.value)}
          error={erreurs.statut}
          disabled={envoi}
        >
          {Object.entries(STATUTS_PRESENCE).map(([valeur, configuration]) => (
            <option key={valeur} value={valeur}>
              {configuration.label}
            </option>
          ))}
        </Select>

        {statut === 'JUSTIFIE' && (
          <Input
            id="correction-motif"
            label="Motif de la justification"
            value={motif}
            onChange={(event) => setMotif(event.target.value)}
            error={erreurs.motif_justification}
            hint="Ce motif apparaît dans la feuille de présence et dans l’export CSV."
            maxLength={255}
            disabled={envoi}
          />
        )}
      </div>
    </ConfirmDialog>
  );
}

/** Tableau d'un groupe (présents ou absents), avec recherche et pagination. */
function GroupePresences({ titre, description, lignes, titreVide, onCorriger }) {
  const colonnes = useMemo(
    () => [
      {
        cle: 'nom',
        entete: 'Étudiant',
        rendu: (ligne) => (
          <span className="font-semibold text-slate-900">{nomComplet(ligne)}</span>
        ),
      },
      {
        cle: 'statut',
        entete: 'Statut',
        rendu: (ligne) => <StatutPresenceBadge statut={ligne.statut} />,
      },
      {
        cle: 'heure_scan',
        entete: 'Scan',
        valeur: (ligne) => ligne.heure_scan || '',
        rendu: (ligne) => (
          <span className="tabular-nums">
            {ligne.heure_scan ? formatHeure(ligne.heure_scan) : '—'}
          </span>
        ),
        masquerMobile: true,
      },
      {
        cle: 'motif_justification',
        entete: 'Motif',
        rendu: (ligne) => ligne.motif_justification || '—',
        masquerMobile: true,
      },
      {
        cle: 'actions',
        entete: 'Actions',
        triable: false,
        rendu: (ligne) => (
          <Button
            variant="secondary"
            onClick={() => onCorriger(ligne)}
            aria-label={`Corriger la présence de ${nomComplet(ligne)}`}
          >
            <Pencil aria-hidden="true" className="h-4 w-4" />
            Corriger
          </Button>
        ),
      },
    ],
    [onCorriger],
  );

  return (
    <Card>
      <CardHeader title={titre} description={description} />
      <CardBody>
        <DataTable
          titre={titre}
          colonnes={colonnes}
          lignes={lignes}
          cleLigne="id"
          libelleRecherche={`Rechercher dans ${titre.toLowerCase()}`}
          placeholderRecherche="Nom ou prénom…"
          rechercheDans={['nom', 'prenom']}
          parPage={15}
          vide={
            <EmptyState
              icon={UserRound}
              title={titreVide}
              description="Le statut se met à jour automatiquement après le scan ou une correction."
            />
          }
        />
      </CardBody>
    </Card>
  );
}

function PresencesSeance() {
  const { id } = useParams();
  const { succes, erreur: notifierErreur } = useToast();
  const [correction, setCorrection] = useState(null);
  const [exportEnCours, setExportEnCours] = useState(false);
  const [erreurRafraichissement, setErreurRafraichissement] = useState(false);

  usePageTitle('Feuille de présence');

  const charger = useCallback(() => seancesApi.presences(id), [id]);
  const { donnees, chargement, erreur, recharger, setDonnees } = useRequete(charger);

  // Rafraîchissement silencieux : la feuille reste lisible pendant la mise à jour.
  const actualiser = useCallback(async () => {
    if (!donnees) return;
    try {
      const resultat = await seancesApi.presences(id);
      setDonnees(resultat);
      setErreurRafraichissement(false);
    } catch {
      setErreurRafraichissement(true);
    }
  }, [donnees, id, setDonnees]);

  useInterval(actualiser, DELAI_RAFRAICHISSEMENT);

  const seance = donnees?.seance;
  const presents = useMemo(
    () => donnees?.etudiants?.filter((ligne) => ligne.statut === 'PRESENT') ?? [],
    [donnees],
  );
  const absents = useMemo(
    () => donnees?.etudiants?.filter((ligne) => ligne.statut !== 'PRESENT') ?? [],
    [donnees],
  );

  const ouvrirCorrection = useCallback((ligne) => setCorrection(ligne), []);

  const exporter = useCallback(async () => {
    setExportEnCours(true);
    try {
      const { blob, nomFichier } = await seancesApi.exporterPdf(id);
      telechargerBlob(blob, nomFichier);
      succes(`Feuille exportée dans ${nomFichier}.`);
    } catch (probleme) {
      notifierErreur(
        messageDepuisErreur(
          probleme,
          'Impossible de générer le PDF. Réessayez dans un instant.',
        ),
      );
    } finally {
      setExportEnCours(false);
    }
  }, [id, notifierErreur, succes]);

  if (chargement && !donnees) {
    return (
      <Page>
        <SkeletonCarte className="h-32" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <SkeletonCarte key={index} />
          ))}
        </div>
        <SkeletonCarte className="h-64" />
      </Page>
    );
  }

  if (erreur || !donnees || !seance) {
    return (
      <Page>
        <ErrorState
          titre="Impossible de charger la feuille de présence"
          erreur={erreur}
          onRetry={recharger}
        />
        <div>
          <Link
            to="/seances"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-app px-3 font-semibold text-brand-700 no-underline hover:bg-brand-50"
          >
            <ArrowLeft aria-hidden="true" className="h-5 w-5" />
            Retour aux séances
          </Link>
        </div>
      </Page>
    );
  }

  return (
    <Page>
      <PageHeader
        titre="Feuille de présence"
        description={`${donnees.cours} · ${formatDate(
          seance.date_seance,
        )} · ${formatPlage(seance.heure_debut, seance.heure_fin)}`}
        icone={ClipboardList}
        fil={[
          { label: 'Séances', to: '/seances' },
          { label: 'Détail', to: `/seances/${seance.id}` },
          { label: 'Feuille de présence' },
        ]}
        action={<StatutSeanceBadge statut={seance.statut} />}
      />

      <Card>
        <CardBody className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-3">
          <p className="flex items-center gap-2 text-slate-700">
            <CalendarDays aria-hidden="true" className="h-4 w-4 text-brand-700" />
            {formatDate(seance.date_seance)}
          </p>
          <p className="flex items-center gap-2 text-slate-700">
            <Clock aria-hidden="true" className="h-4 w-4 text-brand-700" />
            {formatPlage(seance.heure_debut, seance.heure_fin)}
          </p>
          <p className="flex items-center gap-2 text-slate-700">
            <MapPin aria-hidden="true" className="h-4 w-4 text-brand-700" />
            Salle {seance.salle || 'non renseignée'} · {donnees.niveau}
          </p>
        </CardBody>
      </Card>

      <section aria-labelledby="resume-presences-titre" className="space-y-3">
        <h2 id="resume-presences-titre" className="sr-only">
          Résumé des présences
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            titre="Étudiants attendus"
            valeur={donnees.total}
            icone={UserRound}
            description="Comptes actifs du niveau"
          />
          <StatCard
            titre="Présents"
            valeur={donnees.presents}
            icone={CheckCircle2}
            description="Ayant scanné ou corrigé"
            variant="success"
          />
          <StatCard
            titre="Absents"
            valeur={donnees.absents}
            icone={XCircle}
            description="Non pointés ou justifiés"
            variant="danger"
          />
          <StatCard
            titre="Taux de présence"
            valeur={formatPourcentage(donnees.taux)}
            icone={ClipboardList}
            description="Présents / étudiants attendus"
          />
        </div>
      </section>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p role="status" aria-live="polite" className="text-sm text-slate-600">
          Mise à jour automatique toutes les 15 secondes.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button onClick={exporter} loading={exportEnCours}>
            <FileDown aria-hidden="true" className="h-4 w-4" />
            Exporter en PDF
          </Button>
          <Link
            to={`/seances/${seance.id}/qr`}
            className="inline-flex min-h-[44px] items-center gap-2 rounded-app border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-800 no-underline hover:bg-slate-50"
          >
            <QrCode aria-hidden="true" className="h-4 w-4" />
            QR code
          </Link>
          <Link
            to={`/seances/${seance.id}`}
            className="inline-flex min-h-[44px] items-center rounded-app px-3 text-sm font-semibold text-brand-700 no-underline hover:bg-brand-50"
          >
            Détail de la séance
          </Link>
        </div>
      </div>

      {erreurRafraichissement && (
        <Alert
          variant="warning"
          title="Mise à jour automatique interrompue"
        >
          <p>
            La dernière actualisation a échoué. Les données affichées peuvent être
            légèrement anciennes.
          </p>
          <Button variant="secondary" onClick={actualiser} className="mt-2">
            Réessayer
          </Button>
        </Alert>
      )}

      {donnees.total === 0 ? (
        <Card>
          <CardHeader
            title="Étudiants du niveau"
            description="La feuille se remplit dès qu’un étudiant du niveau scanne le QR code."
          />
          <CardBody>
            <EmptyState
              icon={UserRound}
              title="Aucun étudiant actif pour ce niveau"
              description="Les étudiants actifs du niveau du cours sont pris en compte automatiquement, sans inscription manuelle."
            />
          </CardBody>
        </Card>
      ) : (
        <>
          <GroupePresences
            titre={`Présents (${presents.length})`}
            description="Triés par nom — heure de scan affichée."
            lignes={presents}
            titreVide="Aucun étudiant présent"
            onCorriger={ouvrirCorrection}
          />
          <GroupePresences
            titre={`Absents (${absents.length})`}
            description="Non pointés ou absences justifiées, triés par nom."
            lignes={absents}
            titreVide="Aucun étudiant absent"
            onCorriger={ouvrirCorrection}
          />
        </>
      )}

      <p className="text-sm text-slate-600">
        Une correction manuelle remplace le statut précédent et conserve une trace
        de la modification. Aucune ligne d’absence n’est créée : les absents sont
        calculés à partir des étudiants actifs du niveau.
      </p>

      {correction && (
        <CorrectionPresence
          key={`${correction.id}-${correction.statut}`}
          ligne={correction}
          seanceId={seance.id}
          onFermer={() => setCorrection(null)}
          onReussi={actualiser}
        />
      )}
    </Page>
  );
}

export default PresencesSeance;
