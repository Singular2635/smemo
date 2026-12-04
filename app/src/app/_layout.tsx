import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { ConnectionProvider } from '../lib/connection';
import { colors } from '../components/ui';

export default function Layout() {
  return <ConnectionProvider><StatusBar style="light" /><Stack screenOptions={{ headerStyle: { backgroundColor: colors.bg }, headerTintColor: colors.text, contentStyle: { backgroundColor: colors.bg }, headerShadowVisible: false }}>
    <Stack.Screen name="index" options={{ title: 'smemo', headerLargeTitle: false }} />
    <Stack.Screen name="settings" options={{ title: 'Verbindung' }} />
    <Stack.Screen name="record" options={{ title: 'Neue Aufnahme' }} />
    <Stack.Screen name="session/[id]" options={{ title: 'Meeting' }} />
  </Stack></ConnectionProvider>;
}
