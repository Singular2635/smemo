import { Stack } from 'expo-router/stack';
import { ThemeProvider, DefaultTheme, DarkTheme } from 'expo-router/react-navigation';
import { StatusBar } from 'expo-status-bar';
import { useColorScheme } from 'react-native';
import { useReducedMotion } from 'react-native-reanimated';
import { ConnectionProvider, useConnection } from '@/lib/connection';
import { usePalette } from '@/theme';

function Navigation() {
  const { ready } = useConnection();
  const scheme = useColorScheme();
  const c = usePalette();
  const reduced = useReducedMotion();
  if (!ready) return null;
  return <ThemeProvider value={scheme === 'dark' ? DarkTheme : DefaultTheme}><StatusBar style="auto" />
    <Stack screenOptions={{ headerStyle: { backgroundColor: c.bg }, headerTintColor: c.text, contentStyle: { backgroundColor: c.bg }, headerShadowVisible: false,
      headerBackButtonDisplayMode: 'minimal', ...(reduced ? { animation: 'fade' as const } : {}) }}>
      <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      <Stack.Screen name="record" options={{ title: 'Aufnahme', presentation: 'modal' }} />
      <Stack.Screen name="session/[id]" options={{ title: 'Gespräch' }} />
      <Stack.Screen name="analysis/[id]" options={{ title: 'Neue Auswertung', presentation: 'formSheet', sheetAllowedDetents: [1], sheetGrabberVisible: true }} />
    </Stack>
  </ThemeProvider>;
}
export default function Layout() {
  return <ConnectionProvider><Navigation /></ConnectionProvider>;
}
