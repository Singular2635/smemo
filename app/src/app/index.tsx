import { useCallback, useState } from 'react';
import { ActivityIndicator, FlatList, Pressable, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { router, useFocusEffect } from 'expo-router';
import { Button, colors, ErrorNotice, styles } from '../components/ui';
import { useApi, useConnection } from '../lib/connection';
import { errorMessage, statusLabels, timestamp, type Session } from '../lib/types';

export default function HomeScreen() {
  const api = useApi();
  const { ready, configured } = useConnection();
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [refresh, setRefresh] = useState(0);
  useFocusEffect(useCallback(() => {
    let active = true;
    if (!configured) { setSessions([]); setError(''); return; }
    setLoading(true);
    api.sessions().then(data => { if (active) { setSessions(data.sessions); setError(''); } })
      .catch(e => { if (active) setError(errorMessage(e)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  // The explicit refresh signal also reloads a focused screen after a pull.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, configured, refresh]));
  if (!ready) return <SafeAreaView style={styles.screen}><ActivityIndicator color={colors.accent} /></SafeAreaView>;
  return <SafeAreaView style={styles.screen} edges={['bottom', 'left', 'right']}><FlatList data={sessions} keyExtractor={item => item.id}
    contentContainerStyle={styles.content} refreshing={loading} onRefresh={() => setRefresh(value => value + 1)}
    ListHeaderComponent={<View style={{ gap: 18 }}>
      <View style={styles.row}><Text style={styles.label}>Privat. Lokal. Bei dir.</Text><View style={{ flex: 1 }} /><Pressable accessibilityRole="button" onPress={() => router.push('/settings')}><Text style={{ color: colors.accent }}>Verbindung</Text></Pressable></View>
      <Text style={styles.title}>Gedanken festhalten.{ '\n' }Gespräche verstehen.</Text>
      <Text style={styles.muted}>Deine Meetings, Transkripte und nächsten Schritte an einem Ort.</Text>
      <Button title={configured ? '＋ Aufnahme oder Audio importieren' : 'Mit deinem Server verbinden'} onPress={() => router.push(configured ? '/record' : '/settings')} />
      <Text style={[styles.heading, { marginTop: 14 }]}>Deine Meetings</Text>
      <ErrorNotice message={error} />
    </View>}
    ListEmptyComponent={!loading ? <View style={styles.card}><Text style={styles.heading}>{configured ? 'Platz für dein erstes Meeting.' : 'Dein Smemo wartet.'}</Text><Text style={styles.muted}>{configured ? 'Nimm ein Gespräch auf oder importiere eine vorhandene Audio-Datei.' : 'Verbinde die App mit deinem lokalen Smemo-Server.'}</Text></View> : undefined}
    renderItem={({ item }) => <Pressable accessibilityRole="button" onPress={() => router.push({ pathname: '/session/[id]', params: { id: item.id } })} style={styles.card}>
      <Text style={styles.label}>{statusLabels[item.status] || item.status}</Text><Text style={styles.heading}>{item.title}</Text>
      <Text style={styles.muted}>{new Date(item.created_at).toLocaleDateString('de-CH')} · {timestamp(item.duration_ms)}</Text>
      {!!item.stage_message && <Text style={styles.muted}>{item.stage_message}</Text>}
    </Pressable>} />
  </SafeAreaView>;
}
