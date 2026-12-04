import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, AppState, Pressable, Text, View } from 'react-native';
import { router, usePreventRemove } from 'expo-router';
import { AudioModule, RecordingPresets, setAudioModeAsync, useAudioRecorder, useAudioRecorderState } from 'expo-audio';
import * as DocumentPicker from 'expo-document-picker';
import * as Haptics from 'expo-haptics';
import { File, Paths } from 'expo-file-system';
import { Host, Picker } from '@expo/ui';
import Animated, { useReducedMotion } from 'react-native-reanimated';
import { Button, ErrorNotice, Input, Loading, Screen } from '@/components/ui';
import { DraftPlayer } from '@/components/draft-player';
import { Icon } from '@/components/icon';
import { useApi, useConnection } from '@/lib/connection';
import { errorMessage, timestamp, type AudioFile } from '@/lib/types';
import { motion, radius, size, space, type, usePalette } from '@/theme';

type Draft = AudioFile & { title: string; language: string; durationMs?: number };
const languages = [{ value: '', label: 'Automatisch erkennen' }, { value: 'de', label: 'Deutsch' }, { value: 'gsw', label: 'Schweizerdeutsch' }, { value: 'en', label: 'Englisch' }];
const draftFile = () => new File(Paths.document, 'smemo-draft.json');
function saveDraft(value: Draft) {
  const file = draftFile();
  if (!file.exists) file.create();
  file.write(JSON.stringify(value));
}
const emptyLevels = () => Array.from({ length: 32 }, () => 0);

export default function RecordScreen() {
  const c = usePalette();
  const reduced = useReducedMotion();
  const api = useApi();
  const { configured } = useConnection();
  const [title, setTitle] = useState('');
  const [language, setLanguage] = useState('');
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [draftReady, setDraftReady] = useState(false);
  const [levels, setLevels] = useState(emptyLevels);
  const operating = useRef(false);
  const metadata = useRef({ title, language, durationMs: 0 });
  const preserve = useCallback((uri: string) => {
    if (process.env.EXPO_OS === 'web') return;
    const next: Draft = { uri, name: 'aufnahme.m4a', mimeType: 'audio/mp4', ...metadata.current };
    setDraft(next); saveDraft(next);
  }, []);
  const recorder = useAudioRecorder({ ...RecordingPresets.HIGH_QUALITY, directory: 'document', isMeteringEnabled: true }, status => {
    if (status.hasError) setError(status.error || 'Die Aufnahme wurde unterbrochen.');
    if (status.isFinished && status.url) {
      try { preserve(status.url); } catch (e) { setError(errorMessage(e)); }
    }
  });
  const state = useAudioRecorderState(recorder, 150);
  useEffect(() => { metadata.current = { title, language, durationMs: state.durationMillis }; }, [title, language, state.durationMillis]);
  useEffect(() => {
    if (!state.isRecording) return;
    const timer = setInterval(() => {
      const value = Math.max(0, Math.min(1, ((recorder.getStatus().metering ?? -60) + 60) / 60));
      setLevels(previous => [...previous.slice(1), value]);
    }, 150);
    return () => clearInterval(timer);
  }, [recorder, state.isRecording]);
  usePreventRemove(state.isRecording || busy, () => {
    Alert.alert('Deine Aufnahme läuft', 'Stoppe zuerst die Aufnahme oder warte, bis der laufende Vorgang abgeschlossen ist.');
  });
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        if (process.env.EXPO_OS !== 'web' && draftFile().exists) {
          const saved = JSON.parse(await draftFile().text()) as Draft;
          if (active && saved.uri && new File(saved.uri).exists) {
            setDraft(saved); setTitle(saved.title || ''); setLanguage(saved.language || '');
          }
        }
      } catch { if (active) setError('Der Aufnahme-Entwurf konnte nicht geladen werden.'); }
      finally { if (active) setDraftReady(true); }
    })();
    return () => { active = false; };
  }, []);
  function updateTitle(value: string) {
    setTitle(value); metadata.current.title = value;
    if (draft) {
      try { saveDraft({ ...draft, title: value, language }); } catch (e) { setError(errorMessage(e)); }
    }
  }
  function updateLanguage(value: string) {
    setLanguage(value); metadata.current.language = value;
    if (draft) {
      try { saveDraft({ ...draft, title, language: value }); } catch (e) { setError(errorMessage(e)); }
    }
  }

  const stop = useCallback(async () => {
    if (operating.current) return;
    operating.current = true; setBusy(true);
    try {
      await recorder.stop();
      if (recorder.uri) preserve(recorder.uri);
      await setAudioModeAsync({ allowsRecording: false });
      if (process.env.EXPO_OS === 'ios') void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
    } catch (e) { setError(errorMessage(e)); }
    finally { operating.current = false; setBusy(false); }
  }, [recorder, preserve]);
  useEffect(() => {
    const subscription = AppState.addEventListener('change', next => {
      if (next !== 'active' && recorder.isRecording) void stop();
    });
    return () => subscription.remove();
  }, [recorder, stop]);

  async function start() {
    if (operating.current) return;
    operating.current = true; setBusy(true); setError('');
    try {
      const permission = await AudioModule.requestRecordingPermissionsAsync();
      if (!permission.granted) throw new Error('Bitte erlaube den Mikrofonzugriff in den Geräteeinstellungen und versuche es erneut.');
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      setLevels(emptyLevels());
      recorder.record();
      if (process.env.EXPO_OS === 'ios') void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
    } catch (e) { setError(errorMessage(e)); }
    finally { operating.current = false; setBusy(false); }
  }
  async function upload() {
    if (!draft || operating.current) return;
    operating.current = true; setBusy(true); setUploading(true); setError('');
    try {
      const result = await api.upload(draft, title, language);
      try { if (draftFile().exists) draftFile().delete(); } catch { /* Server already accepted the audio. */ }
      setDraft(null); setBusy(false);
      setTimeout(() => router.replace({ pathname: '/session/[id]', params: { id: result.session.id } }), 0);
    } catch (e) { setError(errorMessage(e)); }
    finally { operating.current = false; setBusy(false); setUploading(false); }
  }
  async function pickAudio() {
    if (operating.current) return;
    operating.current = true; setBusy(true); setError('');
    try {
      const picked = await DocumentPicker.getDocumentAsync({ type: ['audio/*', 'video/mp4'], copyToCacheDirectory: true, multiple: false });
      if (picked.canceled) return;
      const file = picked.assets[0];
      const extension = file.name.split('.').pop()?.toLowerCase() || 'm4a';
      const destination = new File(Paths.document, 'smemo-import-' + Date.now() + '.' + extension.replace(/[^a-z0-9]/g, ''));
      new File(file.uri).copy(destination);
      const next: Draft = { uri: destination.uri, name: file.name, mimeType: file.mimeType || 'application/octet-stream', size: file.size, title, language };
      saveDraft(next); setDraft(next);
    } catch (e) { setError(errorMessage(e)); }
    finally { operating.current = false; setBusy(false); }
  }
  function discard() {
    Alert.alert('Aufnahme verwerfen?', 'Dieser lokale Entwurf wird gelöscht. Hochgeladene Gespräche bleiben erhalten.', [
      { text: 'Behalten', style: 'cancel' },
      { text: 'Verwerfen', style: 'destructive', onPress: () => {
        try {
          if (draft && new File(draft.uri).exists) new File(draft.uri).delete();
          if (draftFile().exists) draftFile().delete();
          setDraft(null); setLevels(emptyLevels()); setError('');
        } catch (e) { setError(errorMessage(e)); }
      } },
    ]);
  }
  if (process.env.EXPO_OS === 'web') return <Screen><Text style={[type.title, { color: c.text }]}>Nimm dein Smartphone zur Hand.</Text><Text style={[type.body, { color: c.muted }]}>Aufnahme und Audio-Import sind in der iOS- und Android-App verfügbar.</Text></Screen>;
  return <Screen>
    <View style={{ gap: space.xs }}><Text style={[type.heading, { color: c.text }]}>{draft ? 'Gut festgehalten.' : state.isRecording ? 'Ganz bei deinem Gespräch.' : 'Dein nächstes gutes Gespräch.'}</Text><Text style={[type.subhead, { color: c.muted }]}>{draft ? 'Hör kurz rein. Den Rest übernimmt dein Server.' : state.isRecording ? 'Deine Aufnahme bleibt auf deinem Gerät.' : 'Ein Tippen genügt. Bleib ganz im Moment.'}</Text></View>
    {!draftReady ? <Loading label="Aufnahme wird vorbereitet …" /> : draft ? <View style={{ gap: space.md }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.xs }}><Icon name="check" color={c.success} /><Text style={[type.subhead, { color: c.success }]}>Entwurf auf deinem Gerät gesichert</Text></View>
      <DraftPlayer uri={draft.uri} onError={e => setError(errorMessage(e))} />
      <Text numberOfLines={2} style={[type.caption, { color: c.muted }]}>{draft.name}</Text>
    </View> : <View style={{ paddingVertical: space.xl, alignItems: 'center', backgroundColor: c.surface, borderRadius: radius.hero, gap: space.md }}>
      <View accessibilityLiveRegion="polite" style={{ flexDirection: 'row', alignItems: 'center', gap: space.xs }}>
        <Animated.View style={{ width: space.xs, height: space.xs, borderRadius: radius.pill, backgroundColor: state.isRecording ? c.danger : c.muted,
          ...(state.isRecording && !reduced ? { animationName: { '0%': { opacity: 1 }, '50%': { opacity: 0.3 }, '100%': { opacity: 1 } }, animationDuration: motion.pulse, animationIterationCount: 'infinite' as const } : {}) }} />
        <Text style={[type.caption, { color: state.isRecording ? c.danger : c.muted }]}>{state.isRecording ? 'Aufnahme läuft' : 'Bereit für deine Aufnahme'}</Text>
      </View>
      <Text accessibilityLabel={'Aufnahmedauer ' + timestamp(state.durationMillis)} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.5} style={[type.timer, { color: c.text, maxWidth: '100%' }]}>{timestamp(state.durationMillis)}</Text>
      <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" style={{ flexDirection: 'row', height: space.giant, alignItems: 'center', gap: space.xxs }}>
        {levels.map((level, index) => <View key={index} style={{ width: space.xxs, height: Math.max(space.xxs, level * space.giant), borderRadius: radius.pill, backgroundColor: state.isRecording ? c.accent : c.line }} />)}
      </View>
      <Pressable testID="record-toggle" accessibilityRole="button" accessibilityLabel={state.isRecording ? 'Aufnahme stoppen und sichern' : 'Mikrofonaufnahme starten'} accessibilityState={{ disabled: busy, busy }} disabled={busy} onPress={state.isRecording ? stop : start}
        style={({ pressed }) => ({ width: size.record, height: size.record, borderRadius: radius.pill, alignItems: 'center', justifyContent: 'center', backgroundColor: state.isRecording ? c.danger : c.accent, opacity: busy ? 0.5 : pressed ? 0.7 : 1 })}>
        <Icon name={state.isRecording ? 'stop' : 'mic'} size={size.largeIcon} color={c.onAccent} />
      </Pressable>
      <Text style={[type.subhead, { color: c.muted }]}>{state.isRecording ? 'Tippen zum Stoppen und Sichern' : 'Tippen zum Starten'}</Text>
    </View>}
    <ErrorNotice message={error} />
    <View style={{ gap: space.lg }}>
      <Input label="Gesprächstitel (optional)" value={title} onChangeText={updateTitle} placeholder="Zum Beispiel: Unser nächster Schritt" maxLength={200} editable={!busy && !state.isRecording} testID="record-title" />
      <View style={{ gap: space.xxs }}><Text style={[type.subhead, { color: c.muted }]}>Sprache</Text><Host matchContents seedColor={c.accent}><Picker selectedValue={language} onValueChange={updateLanguage} enabled={!busy && !state.isRecording} accessibilityLabel="Sprache der Aufnahme" testID="record-language">
        {languages.map(item => <Picker.Item key={item.value} value={item.value} label={item.label} />)}
      </Picker></Host></View>
    </View>
    {draft ? <>
      {!configured && <Button title="Server verbinden" icon="server" onPress={() => router.push('/settings')} />}
      <Button title={uploading ? 'Wird hochgeladen …' : 'Hochladen & transkribieren'} icon="upload" busy={busy} disabled={!configured} onPress={upload} testID="upload-recording" />
      <Text style={[type.caption, { color: c.muted }]}>Bei einem Verbindungsfehler bleibt dein Entwurf hier. Du kannst es jederzeit erneut versuchen.</Text>
      <Button title="Entwurf verwerfen" variant="ghost" icon="trash" disabled={busy} onPress={discard} testID="discard-recording" />
    </> : !state.isRecording && <Button title="Vorhandene Audio-Datei importieren" icon="upload" variant="secondary" disabled={busy || !draftReady} onPress={pickAudio} testID="import-audio" />}
    <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: space.xs }}><Icon name="info" size={size.smallIcon} color={c.muted} /><Text style={[type.caption, { color: c.muted, flex: 1 }]}>Informiere alle Teilnehmenden vor der Aufnahme. Beim Verlassen der App wird die Aufnahme gestoppt und als Entwurf gesichert.</Text></View>
  </Screen>;
}
