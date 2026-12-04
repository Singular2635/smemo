import { Stack } from 'expo-router';
import { usePalette } from '@/theme';

export default function ServerLayout() {
  const c = usePalette();
  return <Stack screenOptions={{ headerStyle: { backgroundColor: c.bg }, headerTintColor: c.text, headerShadowVisible: false, contentStyle: { backgroundColor: c.bg } }}>
    <Stack.Screen name="settings" options={{ title: 'Verbindung', headerLargeTitleEnabled: true }} />
  </Stack>;
}
