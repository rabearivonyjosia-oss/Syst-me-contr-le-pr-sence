import { useState } from 'react';
import { Button, Input, Select } from '../ui/index.js';
import { useToast } from '../../context/ToastContext.jsx';
import {
  champsDepuisErreur,
  comptesApi,
  messageDepuisErreur,
} from '../../services/api.js';
import { ROLES_PERSONNEL } from '../../utils/constants.js';
import { validerCompte } from '../../utils/validation.js';

/**
 * Formulaire de création / modification d'un compte enseignant ou administrateur.
 * - Création : mot de passe initial obligatoire.
 * - Modification : mot de passe facultatif (laisser vide pour le conserver).
 * - L'administrateur ne peut ni se rétrograder ni se désactiver (contrôlé aussi côté serveur).
 */
function CompteForm({ compte, roleParDefaut = 'ENSEIGNANT', estSoiMeme = false, onFermer, onReussi }) {
  const { succes } = useToast();
  const creation = !compte;
  const [valeurs, setValeurs] = useState(() => ({
    username: compte?.username ?? '',
    email: compte?.email ?? '',
    first_name: compte?.first_name ?? '',
    last_name: compte?.last_name ?? '',
    telephone: compte?.telephone ?? '',
    role: compte?.role ?? roleParDefaut,
    is_active: compte?.is_active ?? true,
    password: '',
    password_confirm: '',
  }));
  const [erreurs, setErreurs] = useState({});
  const [erreur, setErreur] = useState('');
  const [envoi, setEnvoi] = useState(false);

  const modifier = (champ) => (event) => {
    const valeur = event.target.type === 'checkbox' ? event.target.checked : event.target.value;
    setValeurs((actuelles) => ({ ...actuelles, [champ]: valeur }));
  };

  const soumettre = async (event) => {
    event.preventDefault();
    setErreur('');
    const validation = validerCompte(valeurs, { creation });
    setErreurs(validation);
    if (Object.keys(validation).length > 0) return;

    const charge = {
      username: valeurs.username.trim(),
      email: valeurs.email.trim(),
      first_name: valeurs.first_name.trim(),
      last_name: valeurs.last_name.trim(),
      telephone: valeurs.telephone.trim(),
      role: valeurs.role,
      is_active: valeurs.is_active,
    };
    if (valeurs.password) charge.password = valeurs.password;

    setEnvoi(true);
    try {
      if (creation) {
        await comptesApi.create(charge);
        succes('Le compte a été créé.');
      } else {
        await comptesApi.update(compte.id, charge);
        succes('Le compte a été modifié.');
      }
      onReussi();
      onFermer();
    } catch (probleme) {
      setErreurs(champsDepuisErreur(probleme));
      setErreur(
        messageDepuisErreur(
          probleme,
          'Impossible d’enregistrer le compte. Vérifiez les informations saisies.',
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

      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          id="compte-prenom"
          label="Prénom"
          value={valeurs.first_name}
          onChange={modifier('first_name')}
          error={erreurs.first_name}
          disabled={envoi}
          autoComplete="off"
          autoFocus
        />
        <Input
          id="compte-nom"
          label="Nom"
          value={valeurs.last_name}
          onChange={modifier('last_name')}
          error={erreurs.last_name}
          disabled={envoi}
          autoComplete="off"
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          id="compte-username"
          label="Nom d’utilisateur"
          required
          value={valeurs.username}
          onChange={modifier('username')}
          error={erreurs.username}
          disabled={envoi}
          autoComplete="off"
        />
        <Input
          id="compte-email"
          type="email"
          label="Adresse email"
          required
          value={valeurs.email}
          onChange={modifier('email')}
          error={erreurs.email}
          hint="Sert d’identifiant de connexion."
          disabled={envoi}
          autoComplete="off"
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Select
          id="compte-role"
          label="Rôle"
          required
          value={valeurs.role}
          onChange={modifier('role')}
          error={erreurs.role}
          disabled={envoi || estSoiMeme}
        >
          {ROLES_PERSONNEL.map((role) => (
            <option key={role.value} value={role.value}>
              {role.label}
            </option>
          ))}
        </Select>
        <Input
          id="compte-telephone"
          type="tel"
          label="Téléphone"
          value={valeurs.telephone}
          onChange={modifier('telephone')}
          error={erreurs.telephone}
          disabled={envoi}
          autoComplete="off"
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          id="compte-password"
          type="password"
          label={creation ? 'Mot de passe initial' : 'Nouveau mot de passe'}
          required={creation}
          value={valeurs.password}
          onChange={modifier('password')}
          error={erreurs.password}
          hint={creation ? '8 caractères minimum.' : 'Laisser vide pour conserver l’actuel.'}
          disabled={envoi}
          autoComplete="new-password"
        />
        <Input
          id="compte-password-confirm"
          type="password"
          label="Confirmation"
          required={creation}
          value={valeurs.password_confirm}
          onChange={modifier('password_confirm')}
          error={erreurs.password_confirm}
          disabled={envoi || (!creation && !valeurs.password)}
          autoComplete="new-password"
        />
      </div>

      <label className="flex items-start gap-3 rounded-app border border-slate-200 p-3">
        <input
          type="checkbox"
          className="mt-1 h-5 w-5 accent-brand-700"
          checked={valeurs.is_active}
          onChange={modifier('is_active')}
          disabled={envoi || estSoiMeme}
        />
        <span>
          <span className="block text-sm font-semibold text-slate-800">Compte actif</span>
          <span className="block text-sm text-slate-600">
            Un compte désactivé ne peut plus se connecter ; ses cours et données sont conservés.
          </span>
        </span>
      </label>

      {estSoiMeme && (
        <p className="text-sm text-slate-600">
          Il s’agit de votre propre compte : le rôle et l’activation ne sont pas modifiables ici.
        </p>
      )}

      <div className="flex flex-wrap justify-end gap-2 border-t border-slate-200 pt-4">
        <Button variant="secondary" onClick={onFermer} disabled={envoi}>
          Annuler
        </Button>
        <Button type="submit" variant="primary" loading={envoi}>
          {creation ? 'Créer le compte' : 'Enregistrer les modifications'}
        </Button>
      </div>
    </form>
  );
}

export default CompteForm;
