import { Link } from 'react-router-dom';

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="brand" aria-label="LoweVPN Cameroon home">
      <span className="brand-badge">
        <img src="/brand/lowe-mark.svg" alt="LoweVPN logo" width={compact ? 34 : 42} height={compact ? 34 : 42} />
      </span>
      <span className="brand-word">
        <strong>LOWEVPN</strong>
        <small>CAMEROON</small>
      </span>
    </Link>
  );
}
