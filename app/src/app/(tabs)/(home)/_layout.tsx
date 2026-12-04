import { Stack, router } from 'expo-router';
import { IconButton } from '@/components/ui';
import { usePalette } from '@/theme';

export default function HomeLayout() {
  const c = usePalette();
  return <Stack screenOptions={{ headerStyle: { backgroundColor: c.bg }, headerTintColor: c.text, headerShadowVisible: false, contentStyle: { backgroundColor: c.bg } }}>
    <Stack.Screen name="index" options={{ title: 'Gespräche', headerLargeTitleEnabled: true, headerRight: () => <IconButton label="Neue Aufnahme" icon="plus" onPress={() => router.push('/record')} /> }} />
  </Stack>;
}
