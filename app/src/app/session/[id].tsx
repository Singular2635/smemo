import { useCallback, useMemo, useState } from 'react';
import { RefreshControl, Share, Text, TextInput, View } from 'react-native';
import { Stack, router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Button, EmptyState, ErrorNotice, IconButton, Loading, Screen, Segmented } from '@/components/ui';
import { Icon } from '@/components/icon';
import { StatusBadge } from '@/components/status-badge';
import { AnalysisContent } from '@/components/analysis-content';
import { useApi, useConnection } from '@/lib/connection';
import { activeStatuses, errorMessage, timestamp, type SessionDetail } from '@/lib/types';
import { durationLabel, searchable } from '@/lib/presentation';
import { radius, size, space, type, usePalette } from '@/theme';

export default function SessionScreen() {
  const c = usePalette();
  const { id } = useLocalSearchParams<{ id: string }>();
  const api = useApi();
  const { configured } = useConnection();
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [tab, setTab] = useState<'overview' | 'transcript'>('overview');
  const [query, setQuery] = useState('');
  useFocusEffect(useCallback(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    if (!configured || !id) return;
    async function load() {
      try {
        const data = await api.detail(id);
        if (!active) return;
        setDetail(data); setError('');
        if (activeStatuses.has(data.session.status) || data.analyses.some(a => a.status === 'running')) timer = setTimeout(load, 2500);
      } catch (e) { if (active) setError(errorMessage(e)); }
      finally { if (active) setRefreshing(false); }
    }
    void load();
    return () => { active = false; clearTimeout(timer); };
    // Returning from the native template sheet or refreshing restarts polling.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, id, configured, refresh]));
  const segments = useMemo(() => (detail?.segments || []).filter(segment => searchable(segment.text + ' ' + segment.speaker_label).includes(searchable(query))), [detail, query]);
  const speakers = Array.from(new Set((detail?.segments || []).map(s => s.speaker_label || 'Sprecher')));
  const processing = !!detail && activeStatuses.has(detail.session.status);
  const analyzing = !!detail?.analyses.some(a => a.status === 'running');
  async function share() {
    if (!detail) return;
    const text = tab === 'transcript' ? detail.segments.map(s => (s.speaker_label || 'Sprecher') + ' · ' + timestamp(s.start_ms) + '\n' + s.text).join('\n\n')
      : detail.analyses.filter(a => a.content).map(a => a.title + '\n\n' + a.content).join('\n\n');
    try { await Share.share({ title: detail.session.title, message: detail.session.title + '\n\n' + text }); }
    catch (e) { setError(errorMessage(e)); }
  }
  return <Screen refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); setRefresh(n => n + 1); }} tintColor={c.accent} colors={[c.accent]} />}>
    <Stack.Screen options={{ headerRight: () => <IconButton label={tab === 'transcript' ? 'Transkript teilen' : 'Auswertung teilen'} icon="share" onPress={share} disabled={tab === 'transcript' ? !detail?.segments.length : !detail?.analyses.some(a => !!a.content)} /> }} />
    {!configured ? <EmptyState title="Verbinde deinen Server" message="Damit du dieses Gespräch öffnen kannst, braucht Smemo eine Verbindung zu deinem Server."><Button title="Verbindung einrichten" onPress={() => router.push('/settings')} /></EmptyState>
      : !detail && !error ? <Loading label="Gespräch wird geöffnet …" /> : null}
    <ErrorNotice message={error} onRetry={() => setRefresh(n => n + 1)} />
    {detail && <>
      <View style={{ gap: space.md }}>
        <StatusBadge status={detail.session.status} />
        <Text selectable style={[type.title, { color: c.text }]}>{detail.session.title}</Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.md }}>
          <Text style={[type.caption, { color: c.muted }]}>{new Date(detail.session.created_at).toLocaleDateString('de-CH', { day: 'numeric', month: 'long', year: 'numeric' })}</Text>
          <Text style={[type.caption, { color: c.muted }]}>{durationLabel(detail.session.duration_ms)}</Text>
          {!!speakers.length && <Text style={[type.caption, { color: c.muted }]}>{speakers.length} {speakers.length === 1 ? 'Stimme' : 'Stimmen'}</Text>}
        </View>
      </View>
      {processing && <View style={{ backgroundColor: c.tint, padding: space.lg, gap: space.sm, borderRadius: radius.lg }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}><Icon name="wave" color={c.accent} /><Text style={[type.headline, { color: c.text, flex: 1 }]}>{detail.session.stage_message || 'Dein Gespräch wird verarbeitet'}</Text></View>
        <View accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: 100, now: detail.session.progress }} style={{ height: space.xxs, backgroundColor: c.inset, borderRadius: radius.pill, overflow: 'hidden' }}><View style={{ width: Math.max(0, Math.min(100, detail.session.progress)) + '%' as `${number}%`, height: '100%', backgroundColor: c.accent }} /></View>
        <Text style={[type.caption, { color: c.muted }]}>Du kannst diese Ansicht verlassen. Die Verarbeitung läuft auf deinem Server weiter.</Text>
      </View>}
      <ErrorNotice message={detail.session.error || ''} />
      {detail.session.status === 'failed' && <Button title="Erneut verarbeiten" icon="retry" busy={busy} onPress={async () => {
        setBusy(true);
        try { await api.reprocess(id); setRefresh(n => n + 1); } catch (e) { setError(errorMessage(e)); }
        finally { setBusy(false); }
      }} />}
      <Segmented value={tab} onChange={setTab} testID="detail-tab" options={[{ value: 'overview', label: 'Auswertungen' }, { value: 'transcript', label: 'Transkript' }]} />
      {tab === 'overview' ? <>
        <View style={{ flexDirection: 'row', gap: space.sm, alignItems: 'center' }}><Icon name="sparkle" color={c.violet} /><Text style={[type.heading, { color: c.text, flex: 1 }]}>Das Wesentliche.</Text><Text style={[type.caption, { color: c.muted }]}>{detail.analyses.length}</Text>
          <IconButton label="Neue Auswertung" icon="plus" disabled={!detail.segments.length || processing || analyzing} testID="new-analysis" onPress={() => router.push({ pathname: '/analysis/[id]', params: { id } })} />
        </View>
        {detail.analyses.map(analysis => <View key={analysis.id} style={{ backgroundColor: c.surface, borderRadius: radius.xl, borderCurve: 'continuous', padding: space.xl, gap: space.lg }}>
          <View style={{ flexDirection: 'row', gap: space.sm, alignItems: 'center' }}><View style={{ padding: space.xs, backgroundColor: c.violetTint, borderRadius: radius.sm }}><Icon name="sparkle" color={c.violet} size={size.smallIcon} /></View><Text style={[type.headline, { color: c.text, flex: 1 }]}>{analysis.title}</Text></View>
          {analysis.status === 'running' && <Loading label="Deine KI arbeitet auf dem Server …" />}
          {!!analysis.content && <AnalysisContent content={analysis.content} />}
          <ErrorNotice message={analysis.error} />
        </View>)}
        {!detail.analyses.length && <EmptyState title="Mach mehr aus deinem Gespräch." message={processing ? 'Sobald das Transkript fertig ist, kannst du eine Auswertung erstellen.' : 'Lass dir eine Zusammenfassung, Aufgaben oder Entscheidungen herausarbeiten.'} icon="sparkle" />}
        {!detail.analyses.length && <Button title="Neue Auswertung" icon="plus" disabled={!detail.segments.length || processing || analyzing}
          onPress={() => router.push({ pathname: '/analysis/[id]', params: { id } })} />}
      </> : <>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm, paddingHorizontal: space.md, borderRadius: radius.lg, backgroundColor: c.surface }}>
          <Icon name="search" color={c.muted} /><TextInput accessibilityLabel="Im Transkript suchen" testID="transcript-search" placeholder="Im Gespräch suchen …" placeholderTextColor={c.muted}
            value={query} onChangeText={setQuery} style={[type.body, { color: c.text, flex: 1, paddingVertical: space.md, minHeight: size.button }]} />
          {!!query && <IconButton label="Suche löschen" icon="close" onPress={() => setQuery('')} />}
        </View>
        {!!query && <Text style={[type.caption, { color: c.muted }]}>{segments.length} {segments.length === 1 ? 'passender Abschnitt' : 'passende Abschnitte'}</Text>}
        {segments.map(segment => <View key={segment.id} style={{ flexDirection: 'row', gap: space.md, paddingBottom: space.lg, borderBottomWidth: 0.5, borderColor: c.line }}>
          <View style={{ width: size.avatar, height: size.avatar, borderRadius: radius.pill, backgroundColor: speakers.indexOf(segment.speaker_label || 'Sprecher') % 2 ? c.violetTint : c.tint, alignItems: 'center', justifyContent: 'center' }}><Icon name="person" color={speakers.indexOf(segment.speaker_label || 'Sprecher') % 2 ? c.violet : c.accent} size={size.smallIcon} /></View>
          <View style={{ flex: 1, gap: space.xs }}><View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.xs, alignItems: 'center' }}><Text style={[type.headline, { color: c.text }]}>{segment.speaker_label || 'Sprecher'}</Text><Text style={[type.caption, { color: c.muted, fontVariant: ['tabular-nums'] }]}>{timestamp(segment.start_ms)}</Text></View><Text selectable style={[type.body, { color: c.text }]}>{segment.text}</Text></View>
        </View>)}
        {!segments.length && <EmptyState title={query ? 'Nichts gefunden' : 'Das Transkript folgt.'} message={query ? 'Versuche einen anderen Begriff oder suche nach einem Sprecher.' : 'Nach der Verarbeitung erscheinen hier alle gesprochenen Abschnitte.'} icon={query ? 'search' : 'text'} />}
      </>}
    </>}
  </Screen>;
}
