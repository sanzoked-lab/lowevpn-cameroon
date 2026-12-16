import { SupportChat } from '../components/SupportChat';

type Props = { t: (key: string) => string };

export function AssistantPage({ t }: Props) {
  return (
    <div className="page-stack narrow">
      <div className="page-title">
        <div><p className="eyebrow">{t('assistantEyebrow')}</p><h1>{t('aiSupport')}</h1></div>
      </div>
      <SupportChat t={t} />
    </div>
  );
}
