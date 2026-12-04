import { useCallback, useState } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';
import { useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Button, colors, ErrorNotice, Screen, styles } from '../../components/ui';
import { AnalysisContent } from '../../components/analysis-content';
import { useApi, useConnection } from '../../lib/connection';
import { activeStatuses, errorMessage, statusLabels, timestamp, type Prompt, type SessionDetail } from '../../lib/types';

export default function SessionScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const api = useApi();
  const { configured } = useConnection();
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  useFocusEffect(useCallback(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    if (!configured || !id) return;
    async function load() {
      try {
        const data = await api.detail(id);
        if (!active) return;
        setDetail(data); setError('');
        if (activeStatuses.has(data.session.status) || data.analyses.some(a => a.status === 'running')) {
          timer = setTimeout(load, 2500);
        }
      } catch (e) { if (active) setError(errorMessage(e)); }
    }
    void load();
    api.prompts().then(data => { if (active) setPrompts(data.prompts); }).catch(e => { if (active) setError(errorMessage(e)); });
    return () => { active = false; clearTimeout(timer); };
  // Retry and new analyses intentionally restart polling while still focused.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, id, configured, refresh]));

  async function analyze(key: string) {
    setBusy(true); setError('');
    try { await api.analyze(id, key); setRefresh(n => n + 1); }
    catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  return <Screen>
    <ErrorNotice message={error} />
    {error && <Button title="Erneut laden" secondary onPress={() => setRefresh(n => n + 1)} />}
    {!detail && !error && <ActivityIndicator color={colors.accent} />}
    {detail && <>
      <Text style={styles.label}>{statusLabels[detail.session.status] || detail.session.status}</Text>
      <Text style={styles.title}>{detail.session.title}</Text>
      <Text style={styles.muted}>{timestamp(detail.session.duration_ms)} · {detail.session.stage_message || 'Dein Gespräch auf einen Blick'}</Text>
      {activeStatuses.has(detail.session.status) && <View style={styles.card}><ActivityIndicator color={colors.accent} /><Text style={styles.text}>Verarbeitung läuft · {detail.session.progress}%</Text></View>}
      <ErrorNotice message={detail.session.error || ''} />
      {detail.session.status === 'failed' && <Button title="Erneut verarbeiten" busy={busy} onPress={async () => {
        setBusy(true);
        try { await api.reprocess(id); setRefresh(n => n + 1); } catch (e) { setError(errorMessage(e)); }
        finally { setBusy(false); }
      }} />}
      <Text style={styles.heading}>KI-Auswertungen</Text>
      <View style={styles.row}>{prompts.map(prompt => <Button key={prompt.key} title={prompt.title} secondary busy={busy} disabled={!detail.segments.length || activeStatuses.has(detail.session.status) || detail.analyses.some(a => a.status === 'running')} onPress={() => analyze(prompt.key)} />)}</View>
      {detail.analyses.map(analysis => <View style={styles.card} key={analysis.id}><Text style={styles.heading}>{analysis.title}</Text>{analysis.status === 'running' && <ActivityIndicator color={colors.accent} />}<AnalysisContent content={analysis.content || (analysis.status === 'running' ? 'Wird auf deinem Server erstellt …' : '')} /><ErrorNotice message={analysis.error} /></View>)}
      <Text style={styles.heading}>Transkript</Text>
      {!detail.segments.length && <Text style={styles.muted}>Das Transkript erscheint nach der Verarbeitung.</Text>}
      {detail.segments.map(segment => <View style={styles.card} key={segment.id}><Text style={styles.label}>{segment.speaker_label || 'Sprecher'} · {timestamp(segment.start_ms)}</Text><Text selectable style={styles.text}>{segment.text}</Text></View>)}
    </>}
  </Screen>;
}
