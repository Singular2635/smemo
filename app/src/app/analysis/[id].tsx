import { useEffect, useRef, useState } from 'react';
import { Text, View } from 'react-native';
import { router, useLocalSearchParams, usePreventRemove } from 'expo-router';
import { Host, List, ListItem, Text as NativeText } from '@expo/ui';
import { Button, ErrorNotice, Loading } from '@/components/ui';
import { useApi } from '@/lib/connection';
import { errorMessage, type Prompt } from '@/lib/types';
import { space, type, usePalette } from '@/theme';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

export default function AnalysisScreen() {
  const c = usePalette();
  const insets = useSafeAreaInsets();
  const api = useApi();
  const { id } = useLocalSearchParams<{ id: string }>();
  const [prompts, setPrompts] = useState<Prompt[] | null>(null);
  const [selected, setSelected] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const submitting = useRef(false);
  usePreventRemove(busy, () => { /* The submit action disables dismissal until accepted. */ });
  useEffect(() => {
    let active = true;
    api.prompts().then(data => {
      if (!active) return;
      setPrompts(data.prompts); setError('');
      setSelected(current => current || data.prompts.find(p => p.key === 'summary')?.key || data.prompts[0]?.key || '');
    }).catch(e => { if (active) setError(errorMessage(e)); });
    return () => { active = false; };
  }, [api, refresh]);
  async function generate() {
    if (!selected || submitting.current) return;
    submitting.current = true; setBusy(true); setError('');
    try {
      await api.analyze(id, selected);
      setBusy(false);
      setTimeout(() => router.back(), 0);
    } catch (e) { setError(errorMessage(e)); }
    finally { submitting.current = false; setBusy(false); }
  }
  return <View style={{ flex: 1, backgroundColor: c.bg, paddingBottom: Math.max(insets.bottom, space.md) }}>
    <View style={{ padding: space.xl, gap: space.xs }}><Text style={[type.heading, { color: c.text }]}>Was möchtest du mitnehmen?</Text><Text style={[type.subhead, { color: c.muted }]}>Wähle eine Vorlage. Die KI wertet dein Transkript auf deinem Server aus.</Text></View>
    {!prompts && !error && <Loading label="Vorlagen werden geladen …" />}
    {prompts && <Host style={{ flex: 1 }} seedColor={c.accent}><List>{prompts.map(prompt => <ListItem key={prompt.key} testID={'template-' + prompt.key} onPress={() => { if (!busy) setSelected(prompt.key); }}
      supportingText={prompt.description} colors={{ containerColor: c.surface }} trailing={selected === prompt.key ? <NativeText textStyle={{ color: c.accent, fontWeight: '700' }}>Gewählt</NativeText> : undefined}>
      <NativeText textStyle={{ fontWeight: selected === prompt.key ? '700' : '400' }}>{prompt.title}</NativeText>
    </ListItem>)}</List></Host>}
    <View style={{ paddingHorizontal: space.xl, paddingTop: space.md, gap: space.sm }}>
      <ErrorNotice message={error} onRetry={!prompts ? () => setRefresh(n => n + 1) : undefined} />
      {prompts?.length === 0 && <Text style={[type.subhead, { color: c.muted }]}>Auf deinem Server sind keine Vorlagen eingerichtet.</Text>}
      {!!selected && <Text style={[type.caption, { color: c.muted }]}>Gewählt: {prompts?.find(prompt => prompt.key === selected)?.title}</Text>}
      <Button title="Auswertung erstellen" icon="sparkle" busy={busy} disabled={!selected} onPress={generate} testID="generate-analysis" />
      <Button title="Abbrechen" variant="ghost" disabled={busy} onPress={() => router.back()} />
    </View>
  </View>;
}
