import { useState } from 'react';
import { Text, View } from 'react-native';
import { router } from 'expo-router';
import { Button, ErrorNotice, Input, Screen, styles } from '../components/ui';
import { useConnection } from '../lib/connection';
import { errorMessage } from '../lib/types';

export default function SettingsScreen() {
  const { connection, save, disconnect, configured } = useConnection();
  const [url, setUrl] = useState(connection.url);
  const [token, setToken] = useState(connection.token);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function connect() {
    setBusy(true); setError('');
    try { await save({ url, token }); router.replace('/'); }
    catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  return <Screen>
    <Text style={styles.label}>Dein eigener Server</Text>
    <Text style={styles.title}>Mit Smemo verbinden.</Text>
    <Text style={styles.muted}>Aufnahmen und KI-Verarbeitung bleiben auf deinem Smemo-Rechner. Das Smartphone verbindet sich direkt mit ihm.</Text>
    <Input label="Server-Adresse" value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false} keyboardType="url" placeholder="https://smemo.example.org" editable={!busy} />
    <Input label="API-Token" value={token} onChangeText={setToken} secureTextEntry autoCapitalize="none" autoCorrect={false} placeholder="Token aus der Smemo-Konfiguration" editable={!busy} />
    <ErrorNotice message={error} />
    <Button title="Prüfen und verbinden" onPress={connect} busy={busy} />
    <View style={styles.card}><Text style={styles.heading}>Direkte Verbindung</Text><Text style={styles.muted}>Für ein echtes Smartphone brauchst du eine erreichbare Server-Adresse. „localhost“ bezeichnet auf dem Smartphone das Smartphone selbst. Verwende HTTPS für Verbindungen ausserhalb deines vertrauenswürdigen Heimnetzes.</Text><Text style={styles.muted}>Der Token wird auf iOS im Schlüsselbund und auf Android verschlüsselt gespeichert.</Text></View>
    {configured && <Button title="Verbindung entfernen" secondary disabled={busy} onPress={async () => {
      try { await disconnect(); router.replace('/'); } catch (e) { setError(errorMessage(e)); }
    }} />}
  </Screen>;
}
