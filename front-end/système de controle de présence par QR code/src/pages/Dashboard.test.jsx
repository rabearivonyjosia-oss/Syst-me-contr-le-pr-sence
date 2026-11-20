import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Dashboard from './Dashboard.jsx';
import { coursApi, seancesApi, statsApi } from '../services/api.js';

vi.mock('../context/AuthContext.jsx', () => ({
  useAuth: () => ({
    utilisateur: { first_name: 'Awa' },
    estEtudiant: true,
    estGestionnaire: false,
  }),
}));

vi.mock('../services/api.js', () => ({
  coursApi: { list: vi.fn() },
  seancesApi: { list: vi.fn() },
  statsApi: { get: vi.fn() },
  estErreurReseau: () => false,
  messageDepuisErreur: (_erreur, messageParDefaut) => messageParDefaut,
}));

const RESUME = {
  nb_cours: 2,
  nb_seances: 3,
  nb_seances_aujourdhui: 1,
  taux_presence: 75,
  presents: 3,
  attendu: 4,
  justifies: 0,
  nb_etudiants: 0,
};

function cours(id, nom, extra = {}) {
  return {
    id,
    nom_cours: nom,
    enseignant_nom: 'Mme Diop',
    niveau_libelle: 'Licence 2',
    nb_seances_a_venir: 2,
    ...extra,
  };
}

function afficher() {
  return render(
    <MemoryRouter>
      <Dashboard />
    </MemoryRouter>,
  );
}

describe('Dashboard étudiant', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    statsApi.get.mockResolvedValue({ resume: RESUME });
    seancesApi.list.mockResolvedValue({ results: [] });
  });

  it('affiche les cours de l’étudiant avec leur nombre de séances à venir', async () => {
    coursApi.list.mockResolvedValue({
      count: 2,
      results: [cours(1, 'Web avancé'), cours(2, 'Bases de données')],
    });

    afficher();

    expect(
      await screen.findByRole('heading', { name: 'Mes cours', level: 2 }),
    ).toBeInTheDocument();
    expect(screen.getByText('Web avancé')).toBeInTheDocument();
    expect(screen.getByText('Bases de données')).toBeInTheDocument();
    expect(screen.getAllByText('Mme Diop')).toHaveLength(2);
    expect(screen.getAllByText('Licence 2')).toHaveLength(2);
    expect(screen.getAllByText('2 séances à venir')).toHaveLength(2);
    expect(
      screen.getByRole('link', { name: 'Voir le cours Web avancé' }),
    ).toHaveAttribute('href', '/cours/1');
  });

  it('limite la liste à cinq cours et propose le lien complet', async () => {
    coursApi.list.mockResolvedValue({
      count: 6,
      results: Array.from({ length: 5 }).map((_, index) =>
        cours(index + 1, `Cours ${index + 1}`),
      ),
    });

    afficher();

    expect(await screen.findByText('Cours 5')).toBeInTheDocument();
    expect(screen.queryByText('Cours 6')).not.toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: 'Voir tous mes cours' }),
    ).toHaveAttribute('href', '/cours');
  });

  it('affiche un état vide explicite quand aucun cours n’est disponible', async () => {
    coursApi.list.mockResolvedValue({ count: 0, results: [] });

    afficher();

    expect(
      await screen.findByText(
        'Aucun cours n’est encore planifié pour votre niveau. Contactez votre enseignant ou l’administration.',
      ),
    ).toBeInTheDocument();
  });

  it('affiche une erreur avec un bouton Réessayer', async () => {
    coursApi.list.mockRejectedValue(new Error('panne réseau'));

    afficher();

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Réessayer' }),
    ).toBeInTheDocument();
  });
});
