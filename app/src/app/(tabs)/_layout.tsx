import { NativeTabs } from 'expo-router/native-tabs';
import { usePalette } from '@/theme';

export default function TabsLayout() {
  const c = usePalette();
  return <NativeTabs tintColor={c.accent} backgroundColor={c.surface} indicatorColor={c.tint} labelVisibilityMode="labeled">
    <NativeTabs.Trigger name="(home)"><NativeTabs.Trigger.Icon sf={{ default: 'bubble.left.and.bubble.right', selected: 'bubble.left.and.bubble.right.fill' }} md="forum" /><NativeTabs.Trigger.Label>Gespräche</NativeTabs.Trigger.Label></NativeTabs.Trigger>
    <NativeTabs.Trigger name="(server)"><NativeTabs.Trigger.Icon sf="server.rack" md="dns" /><NativeTabs.Trigger.Label>Verbindung</NativeTabs.Trigger.Label></NativeTabs.Trigger>
  </NativeTabs>;
}
