import { useState } from 'react';
import { Text, View } from 'react-native';
import * as Haptics from 'expo-haptics';
import { router } from 'expo-router';
import { Button, ErrorNotice, Input, Screen } from '@/components/ui';
import { Icon } from '@/components/icon';
import { useConnection } from '@/lib/connection';
import { errorMessage } from '@/lib/types';
import { radius, size, space, type, usePalette } from '@/theme';

export default function SettingsScreen() {
  const c = usePalette();
  const { connection, save, disconnect, configured } = useConnection();
  const [url, setUrl] = useState(connection.url);
  const [token, setToken] = useState(connection.token);
  const [busy, setBusy] = useState(false);
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState('');
  const changed = url !== connection.url || token !== connection.token;
  const saved = configured && !changed;
  async function connect() {
    if (busy) return;
    setBusy(true); setError(''); setVerified(false);
    try {
      await save({ url, token }); setVerified(true);
      if (process.env.EXPO_OS === 'ios') void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
    } catch (e) { setError(errorMessage(e)); }
    finally { setBusy(false); }
  }
  return <Screen>
    <View style={{ padding: space.xl, backgroundColor: saved ? c.successTint : c.tint, borderRadius: radius.hero, gap: space.md }}>
      <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.md }}><Icon name={verified && saved ? 'check' : 'server'} color={saved ? c.success : c.accent} size={size.largeIcon} />
        <View style={{ flex: 1, gap: space.xxs }}><Text style={[type.headline, { color: c.text }]}>{changed ? 'Änderungen noch nicht gespeichert' : verified ? 'Erfolgreich verbunden' : configured ? 'Dein Server ist eingerichtet' : 'Dein Server. Deine Daten.'}</Text><Text style={[type.subhead, { color: c.muted }]}>{changed ? 'Prüfe die Verbindung, um die neuen Angaben zu übernehmen.' : verified ? 'Die Verbindung wurde gerade geprüft.' : configured ? 'Die Verbindung ist auf diesem Gerät gespeichert.' : 'Verbinde Smemo mit deinem eigenen Rechner.'}</Text></View>
      </View>
    </View>
    <View style={{ gap: space.xs }}><Text style={[type.heading, { color: c.text }]}>Mit deinem Server verbinden</Text><Text style={[type.subhead, { color: c.muted }]}>Aufnahme am Smartphone. Transkription und KI auf deinem Smemo-Server.</Text></View>
    <View style={{ gap: space.lg }}>
      <Input label="Server-Adresse" value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false} keyboardType="url" placeholder="https://dein-smemo-server.ch" editable={!busy} testID="server-url" />
      <Input label="API-Token" value={token} onChangeText={setToken} secureTextEntry autoCapitalize="none" autoCorrect={false} placeholder="Dein persönlicher Zugang zum Server" editable={!busy} testID="server-token" />
      <Text style={[type.caption, { color: c.muted }]}>Den API-Token findest du in der Konfiguration deines Smemo-Servers.</Text>
    </View>
    <ErrorNotice message={error} />
    <Button title={changed || !configured ? 'Prüfen und verbinden' : 'Verbindung prüfen'} icon="server" onPress={connect} busy={busy} testID="connect-server" />
    {verified && !changed && <Button title="Zu deinen Gesprächen" icon="arrow" variant="secondary" onPress={() => router.navigate('/')} />}
    <View style={{ flexDirection: 'row', gap: space.sm, paddingTop: space.xs }}><Icon name="shield" color={c.muted} /><Text style={[type.subhead, { color: c.muted, flex: 1 }]}>Dein Token wird im geschützten Gerätespeicher abgelegt. Deine Aufnahmen werden direkt an deinen Server übertragen.</Text></View>
    {configured && <Button title="Verbindung entfernen" variant="ghost" disabled={busy} onPress={async () => {
      try { await disconnect(); setToken(''); setVerified(false); setError(''); }
      catch (e) { setError(errorMessage(e)); }
    }} />}
  </Screen>;
}
