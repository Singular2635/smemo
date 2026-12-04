import { useCallback, useMemo, useRef, useState } from 'react';
import { FlatList, Pressable, RefreshControl, Text, TextInput, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Button, contentStyle, EmptyState, ErrorNotice, IconButton, Loading, Segmented } from '@/components/ui';
import { Icon } from '@/components/icon';
import { StatusBadge } from '@/components/status-badge';
import { useApi, useConnection } from '@/lib/connection';
import { activeStatuses, errorMessage, type Session } from '@/lib/types';
import { durationLabel, searchable, shortDate } from '@/lib/presentation';
import { radius, size, space, type, usePalette } from '@/theme';

type Filter = 'all' | 'ready' | 'active';
export default function HomeScreen() {
  const c = usePalette();
  const api = useApi();
  const { configured } = useConnection();
  const previousApi = useRef(api);
  const [sessions, setSessions] = useState<Session[] | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<Filter>('all');
  useFocusEffect(useCallback(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    if (!configured) { setSessions(null); setError(''); return; }
    if (previousApi.current !== api) { setSessions(null); previousApi.current = api; }
    async function load() {
      try {
        const data = await api.sessions();
        if (!active) return;
        setSessions(data.sessions); setError('');
        if (data.sessions.some(s => activeStatuses.has(s.status) || s.status === 'capturing')) timer = setTimeout(load, 4000);
      } catch (e) { if (active) setError(errorMessage(e)); }
      finally { if (active) setRefreshing(false); }
    }
    void load();
    return () => { active = false; clearTimeout(timer); };
    // Pull-to-refresh restarts the focused request and its polling timer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, configured, refresh]));
  const visible = useMemo(() => (sessions || []).filter(s => searchable(s.title).includes(searchable(query)) &&
    (filter === 'all' || (filter === 'ready' ? ['done', 'completed'].includes(s.status) : activeStatuses.has(s.status) || s.status === 'capturing'))), [sessions, query, filter]);
  const total = (sessions || []).reduce((sum, s) => sum + s.duration_ms, 0);
  const reset = () => { setQuery(''); setFilter('all'); };
  return <FlatList style={{ flex: 1, backgroundColor: c.bg }} contentInsetAdjustmentBehavior="automatic" keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag"
    data={visible} keyExtractor={item => item.id} testID="meeting-list" contentContainerStyle={[contentStyle, { gap: 0, paddingTop: space.md, paddingBottom: space.xxl }]}
    refreshControl={<RefreshControl refreshing={refreshing && configured} onRefresh={() => { setRefreshing(true); setRefresh(n => n + 1); }} tintColor={c.accent} colors={[c.accent]} />}
    ListHeaderComponent={<View style={{ gap: space.sm }}>
      <Pressable accessibilityRole="button" accessibilityLabel={configured ? 'Aufnahme starten' : 'Server verbinden'} testID="new-recording" onPress={() => router.push(configured ? '/record' : '/settings')}
        style={({ pressed }) => ({ backgroundColor: c.hero, borderRadius: radius.xl, borderCurve: 'continuous', padding: space.lg, gap: space.md, flexDirection: 'row', alignItems: 'center', opacity: pressed ? 0.85 : 1 })}>
        <View style={{ flex: 1, gap: space.xxs }}><Text style={[type.heading, { color: c.onHero }]}>{configured ? 'Aufnahme starten' : 'Server verbinden'}</Text><Text style={[type.subhead, { color: c.heroMuted }]}>Du hörst zu.{ '\n' }Smemo hält fest.</Text></View>
        <View style={{ width: size.button, height: size.button, borderRadius: radius.pill, backgroundColor: c.heroAccent, justifyContent: 'center', alignItems: 'center' }}><Icon name={configured ? 'mic' : 'server'} size={size.largeIcon} color={c.hero} /></View>
      </Pressable>
      <ErrorNotice message={error} onRetry={() => setRefresh(n => n + 1)} />
      {configured && <>
        <View style={{ minHeight: size.button, flexDirection: 'row', alignItems: 'center', gap: space.sm, paddingLeft: space.md, backgroundColor: c.surface, borderRadius: radius.lg }}>
          <Icon name="search" color={c.muted} /><TextInput value={query} onChangeText={setQuery} accessibilityLabel="Gespräche suchen" testID="meeting-search" placeholder="Gespräch suchen …" placeholderTextColor={c.muted} returnKeyType="search"
            style={[type.body, { color: c.text, flex: 1, minHeight: size.button, paddingVertical: space.sm }]} />
          {!!query && <IconButton label="Suche löschen" icon="close" onPress={() => setQuery('')} />}
        </View>
        <Segmented value={filter} onChange={setFilter} testID="meeting-filter" options={[{ value: 'all', label: 'Alle' }, { value: 'ready', label: 'Fertig' }, { value: 'active', label: 'In Arbeit' }]} />
        <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: space.xs, paddingTop: space.xs, paddingBottom: space.xs }}>
          <Text style={[type.caption, { color: c.muted }]}>{query || filter !== 'all' ? visible.length + ' von ' + (sessions?.length || 0) + (sessions?.length === 1 ? ' Gespräch' : ' Gesprächen') : sessions ? sessions.length + (sessions.length === 1 ? ' Gespräch · ' : ' Gespräche · ') + durationLabel(total) : 'Deine Gespräche'}</Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.xxs }}><View style={{ width: space.xxs, height: space.xxs, borderRadius: radius.pill, backgroundColor: error ? c.danger : sessions ? c.success : c.muted }} /><Text style={[type.caption, { color: error ? c.danger : c.muted }]}>{error ? 'Nicht erreichbar' : sessions ? 'Verbunden' : 'Verbinde …'}</Text></View>
        </View>
      </>}
    </View>}
    ListEmptyComponent={!configured ? <EmptyState title="Alles beginnt mit einem Gespräch." message="Aufnahmen, Transkripte und Auswertungen bleiben auf deinem eigenen Server." icon="shield" />
      : sessions === null ? (error ? undefined : <Loading label="Gespräche werden geladen …" />)
      : query || filter !== 'all' ? <EmptyState title="Kein passendes Gespräch" message="Versuche einen anderen Suchbegriff oder ändere den Filter." icon="search"><Button title="Alle Gespräche anzeigen" variant="ghost" onPress={reset} /></EmptyState>
      : <EmptyState title="Dein erstes Gespräch wartet." message="Tippe auf Aufnahme starten oder importiere eine Audio-Datei." />}
    renderItem={({ item }) => <Pressable onPress={() => router.push({ pathname: '/session/[id]', params: { id: item.id } })} accessibilityRole="button" accessibilityLabel={item.title + ', ' + durationLabel(item.duration_ms)} testID={'meeting-' + item.id}
      style={({ pressed }) => ({ flexDirection: 'row', alignItems: 'center', paddingVertical: space.lg, gap: space.md, borderBottomWidth: 0.5, borderColor: c.line, backgroundColor: pressed ? c.inset : 'transparent' })}>
      <View style={{ width: size.avatar, height: size.avatar, borderRadius: radius.md, alignItems: 'center', justifyContent: 'center', backgroundColor: c.tint }}><Icon name="wave" color={c.accent} /></View>
      <View style={{ flex: 1, gap: space.xs }}><Text numberOfLines={2} style={[type.headline, { color: c.text }]}>{item.title}</Text>
        <Text style={[type.caption, { color: c.muted }]}>{shortDate(item.created_at)} · {durationLabel(item.duration_ms)}</Text><StatusBadge status={item.status} />
      </View><Icon name="chevron" size={size.smallIcon} color={c.muted} />
    </Pressable>}
    ListFooterComponent={sessions && sessions.length > 0 ? <View style={{ paddingVertical: space.xl, gap: space.xs, flexDirection: 'row', justifyContent: 'center', alignItems: 'center' }}><Icon name="shield" size={size.smallIcon} color={c.muted} /><Text style={[type.caption, { color: c.muted }]}>Deine Gespräche bleiben bei dir.</Text></View> : undefined} />;
}
