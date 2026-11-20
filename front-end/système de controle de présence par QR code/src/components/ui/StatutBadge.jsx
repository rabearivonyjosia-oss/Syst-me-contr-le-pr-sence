import { CalendarDays, CheckCircle2, Play, Unlock } from 'lucide-react';
import { STATUTS_PRESENCE, STATUTS_SEANCE } from '../../utils/constants.js';
import Badge from './Badge.jsx';

/** Icônes distinctes par statut : l'information ne repose pas sur la couleur. */
const ICONES_STATUT = {
  calendrier: CalendarDays,
  ouvert: Unlock,
  lecture: Play,
  termine: CheckCircle2,
};

/** Badge de statut de séance : couleur + icône + libellé. */
export function StatutSeanceBadge({ statut }) {
  const configuration = STATUTS_SEANCE[statut] ?? {
    label: statut || 'Inconnu',
    variant: 'neutral',
  };
  const Icone = ICONES_STATUT[configuration.icone];

  return (
    <Badge variant={configuration.variant} icon={Icone}>
      {configuration.label}
    </Badge>
  );
}

/** Badge de statut de présence : couleur + icône + libellé. */
export function StatutPresenceBadge({ statut }) {
  const configuration = STATUTS_PRESENCE[statut] ?? {
    label: statut || 'Inconnu',
    variant: 'neutral',
  };
  return <Badge variant={configuration.variant}>{configuration.label}</Badge>;
}

export default StatutSeanceBadge;
