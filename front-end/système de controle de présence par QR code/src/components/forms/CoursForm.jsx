import { useRef, useState } from 'react';
import { Button, ConfirmDialog, Input, Select } from '../ui/index.js';
import { useToast } from '../../context/ToastContext.jsx';
import {
  champsDepuisErreur,
  coursApi,
  messageDepuisErreur,
} from '../../services/api.js';
import { NIVEAUX } from '../../utils/constants.js';
import { validerCours } from '../../utils/validation.js';

const VALEURS_INITIALES = { nom_cours: '', niveau: '', enseignant_id: '' };

/** Formulaire partagé de création / modification d'un cours. */
function CoursForm({ cours, enseignants = [], estAdmin, onFermer, onReussi }) {
  const { succes, erreur: notifierErreur } = useToast();
  const [valeurs, setValeurs] = useState(() => ({
    nom_cours: cours?.nom_cours ?? VALEURS_INITIALES.nom_cours,
    niveau: cours?.niveau ?? VALEURS_INITIALES.niveau,
    enseignant_id:
      cours?.enseignant != null ? String(cours.enseignant) : VALEURS_INITIALES.enseignant_id,
  }));
  const [erreurs, setErreurs] = useState({});
  const [erreur, setErreur] = useState('');
  const [envoi, setEnvoi] = useState(false);
  const [impact, setImpact] = useState(null);
  const resoluteurImpact = useRef(null);

  const demanderConfirmationNiveau = async (niveau) => {
    try {
      const details = await coursApi.impactNiveau(cours.id, niveau);
      return await new Promise((resoudre) => {
        resoluteurImpact.current = resoudre;
        setImpact(details);
      });
    } catch (probleme) {
      notifierErreur(
        messageDepuisErreur(
          probleme,
          'Impossible de vérifier l’impact du changement de niveau. Réessayez.',
        ),
      );
      return false;
    }
  };

  const repondreImpact = (accepte) => {
    resoluteurImpact.current?.(accepte);
    resoluteurImpact.current = null;
    setImpact(null);
  };

  const modifier = (champ) => (event) => {
    setValeurs((actuelles) => ({ ...actuelles, [champ]: event.target.value }));
  };

  const soumettre = async (event) => {
    event.preventDefault();
    setErreur('');
    const validation = validerCours(valeurs);
    if (estAdmin && !valeurs.enseignant_id) {
      validation.enseignant_id = 'Choisissez l’enseignant responsable du cours.';
    }
    setErreurs(validation);
    if (Object.keys(validation).length > 0) return;

    const charge = {
      nom_cours: valeurs.nom_cours.trim(),
      niveau: valeurs.niveau,
    };
    if (estAdmin) charge.enseignant_id = Number(valeurs.enseignant_id);

    setEnvoi(true);
    try {
      if (cours && valeurs.niveau !== cours.niveau) {
        const accepte = await demanderConfirmationNiveau(valeurs.niveau);
        if (!accepte) return;
      }
      if (cours) {
        await coursApi.update(cours.id, charge);
        succes('Le cours a été modifié.');
      } else {
        await coursApi.create(charge);
        succes('Le cours a été créé.');
      }
      onReussi();
      onFermer();
    } catch (probleme) {
      setErreurs(champsDepuisErreur(probleme));
      setErreur(
        messageDepuisErreur(
          probleme,
          'Impossible d’enregistrer le cours. Vérifiez les informations saisies.',
        ),
      );
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <form onSubmit={soumettre} className="space-y-4" noValidate>
      {erreur && (
        <p
          role="alert"
          className="rounded-app bg-danger-50 px-3 py-2 text-sm font-medium text-danger-800"
        >
          {erreur}
        </p>
      )}

      <Input
        id="cours-nom"
        label="Nom du cours"
        required
        value={valeurs.nom_cours}
        onChange={modifier('nom_cours')}
        error={erreurs.nom_cours}
        hint="Par exemple : Mathématiques appliquées."
        disabled={envoi}
        autoFocus
      />

      <Select
        id="cours-niveau"
        label="Niveau"
        required
        value={valeurs.niveau}
        onChange={modifier('niveau')}
        error={erreurs.niveau}
        disabled={envoi}
      >
        <option value="">Choisir un niveau</option>
        {NIVEAUX.map((niveau) => (
          <option key={niveau.value} value={niveau.value}>
            {niveau.label}
          </option>
        ))}
      </Select>

      {estAdmin && (
        <Select
          id="cours-enseignant"
          label="Enseignant responsable"
          required
          value={valeurs.enseignant_id}
          onChange={modifier('enseignant_id')}
          error={erreurs.enseignant_id}
          disabled={envoi}
        >
          <option value="">Choisir un enseignant</option>
          {enseignants.map((enseignant) => (
            <option key={enseignant.id} value={enseignant.id}>
              {enseignant.nom_complet || enseignant.username}
            </option>
          ))}
        </Select>
      )}

      <div className="flex flex-wrap justify-end gap-2 border-t border-slate-200 pt-4">
        <Button variant="secondary" onClick={onFermer} disabled={envoi}>
          Annuler
        </Button>
        <Button type="submit" variant="primary" loading={envoi}>
          {cours ? 'Enregistrer les modifications' : 'Créer le cours'}
        </Button>
      </div>

      <ConfirmDialog
        open={Boolean(impact)}
        titre="Changer le niveau du cours ?"
        description={
          impact
            ? `Le cours passe de ${impact.libelle_actuel} à ${impact.libelle_futur}. Le nombre d’étudiants ayant accès passe de ${impact.actuels} à ${impact.futurs}. Les étudiants actifs du nouveau niveau pourront immédiatement scanner les séances.`
            : ''
        }
        libelleConfirmer="Changer le niveau"
        danger={false}
        confirmerVariant="primary"
        onConfirmer={() => repondreImpact(true)}
        onAnnuler={() => repondreImpact(false)}
      />
    </form>
  );
}

export default CoursForm;
