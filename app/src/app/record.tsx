import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, AppState, Platform, Text, View } from 'react-native';
import { router, usePreventRemove } from 'expo-router';
import { AudioModule, RecordingPresets, setAudioModeAsync, useAudioRecorder, useAudioRecorderState } from 'expo-audio';
import * as DocumentPicker from 'expo-document-picker';
import { File, Paths } from 'expo-file-system';
import { Button, colors, ErrorNotice, Input, Screen, styles } from '../components/ui';
import { useApi, useConnection } from '../lib/connection';
import { errorMessage, timestamp, type AudioFile } from '../lib/types';

type Draft = AudioFile & { title: string; language: string };
const languages = [{ value: '', label: 'Automatisch' }, { value: 'de', label: 'Deutsch' }, { value: 'gsw', label: 'Schweizerdeutsch' }, { value: 'en', label: 'Englisch' }];
const draftFile = () => new File(Paths.document, 'smemo-draft.json');
function saveDraft(value: Draft) {
  const file = draftFile();
  if (!file.exists) file.create();
  file.write(JSON.stringify(value));
}

export default function RecordScreen() {
  const api = useApi();
  const { configured } = useConnection();
  const [title, setTitle] = useState('');
  const [language, setLanguage] = useState('');
  const [draft, setDraft] = useState<Draft | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [draftReady, setDraftReady] = useState(false);
  const operating = useRef(false);
  const metadata = useRef({ title, language });
  useEffect(() => { metadata.current = { title, language }; }, [title, language]);

  const preserve = useCallback((uri: string) => {
    if (Platform.OS === 'web') return;
    const next: Draft = { uri, name: 'aufnahme.m4a', mimeType: 'audio/mp4', ...metadata.current };
    setDraft(next);
    saveDraft(next);
  }, []);
  const recorder = useAudioRecorder({ ...RecordingPresets.HIGH_QUALITY, directory: 'document' }, status => {
    if (status.hasError) setError(status.error || 'Die Aufnahme wurde unterbrochen.');
    if (status.isFinished && status.url) {
      try { preserve(status.url); } catch (e) { setError(errorMessage(e)); }
    }
  });
  const state = useAudioRecorderState(recorder);
  usePreventRemove(state.isRecording || busy, () => {
    Alert.alert('Aufnahme sichern', 'Bitte zuerst die Aufnahme stoppen bzw. den laufenden Vorgang abwarten.');
  });

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        if (Platform.OS !== 'web' && draftFile().exists) {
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

  const stop = useCallback(async () => {
    if (operating.current) return;
    operating.current = true; setBusy(true);
    try {
      await recorder.stop();
      if (recorder.uri) preserve(recorder.uri);
      await setAudioModeAsync({ allowsRecording: false });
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
      if (!permission.granted) throw new Error('Bitte den Mikrofonzugriff in den Geräteeinstellungen erlauben.');
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      recorder.record();
    } catch (e) { setError(errorMessage(e)); }
    finally { operating.current = false; setBusy(false); }
  }
  async function upload() {
    if (!draft || operating.current) return;
    operating.current = true; setBusy(true); setError('');
    try {
      const result = await api.upload(draft, title, language);
      // Only clear metadata after the server has accepted the audio. Retain the
      // local audio itself; users can remove it later through the app's storage.
      try { if (draftFile().exists) draftFile().delete(); } catch { /* Upload already accepted. */ }
      setDraft(null);
      // Release navigation lock before replacing the screen.
      setBusy(false);
      setTimeout(() => router.replace({ pathname: '/session/[id]', params: { id: result.session.id } }), 0);
    } catch (e) { setError(errorMessage(e)); }
    finally { operating.current = false; setBusy(false); }
  }
  async function pickAudio() {
    setBusy(true); setError('');
    try {
      const picked = await DocumentPicker.getDocumentAsync({ type: ['audio/*', 'video/mp4'], copyToCacheDirectory: true, multiple: false });
      if (picked.canceled) return;
      const file = picked.assets[0];
      // Copy imported audio into Documents so failed uploads survive cache cleanup.
      const extension = file.name.split('.').pop()?.toLowerCase() || 'm4a';
      const destination = new File(Paths.document, `smemo-import-${Date.now()}.${extension.replace(/[^a-z0-9]/g, '')}`);
      new File(file.uri).copy(destination);
      const next: Draft = { uri: destination.uri, name: file.name, mimeType: file.mimeType || 'application/octet-stream', size: file.size, title, language };
      saveDraft(next); setDraft(next);
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  function discard() {
    Alert.alert('Audio verwerfen?', 'Der lokale Entwurf wird gelöscht.', [
      { text: 'Behalten', style: 'cancel' },
      { text: 'Verwerfen', style: 'destructive', onPress: () => {
        try {
          if (draft && new File(draft.uri).exists) new File(draft.uri).delete();
          if (draftFile().exists) draftFile().delete();
          setDraft(null);
        } catch (e) { setError(errorMessage(e)); }
      } },
    ]);
  }
  if (Platform.OS === 'web') return <Screen><Text style={styles.title}>Auf deinem Smartphone aufnehmen.</Text><Text style={styles.text}>Mikrofonaufnahme und Audio-Import sind für die native iOS- und Android-App eingerichtet. Verwende am Rechner die bestehende Smemo-Weboberfläche.</Text></Screen>;
  return <Screen>
    <Text style={styles.label}>Raum für deine Gedanken</Text>
    <Text style={styles.title}>{state.isRecording ? 'Wir hören zu.' : draft ? 'Bereit zum Hochladen.' : 'Ein Gespräch. Alles festgehalten.'}</Text>
    <Input label="Titel" value={title} onChangeText={setTitle} placeholder="Zum Beispiel: Projektbesprechung" maxLength={200} editable={!busy && !state.isRecording} />
    <Text style={styles.muted}>Sprache</Text>
    <View style={styles.row}>{languages.map(item => <Button key={item.label} title={item.label} secondary={language !== item.value} disabled={busy || state.isRecording} onPress={() => setLanguage(item.value)} />)}</View>
    <View style={[styles.card, { alignItems: 'center', paddingVertical: 36 }]}>
      <Text style={{ color: state.isRecording ? colors.error : colors.accent, fontSize: 52, fontWeight: '300' }}>{timestamp(state.durationMillis)}</Text>
      <Text style={styles.muted}>{state.isRecording ? 'Mikrofonaufnahme läuft' : draft ? draft.name : 'Dein Mikrofon ist bereit'}</Text>
    </View>
    <ErrorNotice message={error} />
    {!configured && <Button title="Zuerst mit Server verbinden" onPress={() => router.push('/settings')} />}
    {state.isRecording ? <Button title="Aufnahme stoppen und sichern" busy={busy} onPress={stop} /> : draft ? <>
      <Button title="Hochladen und transkribieren" busy={busy} disabled={!configured} onPress={upload} />
      <Button title="Entwurf verwerfen" secondary disabled={busy} onPress={discard} />
      <Text style={styles.muted}>Der Entwurf bleibt bei einem Verbindungsfehler auf deinem Gerät. Du kannst den Upload erneut versuchen.</Text>
    </> : <>
      <Button title="● Aufnahme starten" busy={busy} disabled={!draftReady} onPress={start} />
      <Button title="Audio-Datei importieren" secondary disabled={busy || !draftReady} onPress={pickAudio} />
    </>}
    <Text style={styles.muted}>Informiere alle Teilnehmenden vor der Aufnahme. Diese erste Version nimmt im Vordergrund auf; beim Verlassen der App wird die Aufnahme gestoppt und als Entwurf gesichert. Systemaudio anderer Apps wird nicht aufgenommen.</Text>
  </Screen>;
}
