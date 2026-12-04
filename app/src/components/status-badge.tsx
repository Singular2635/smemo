import { Text, View } from 'react-native';
import { statusLabels, activeStatuses } from '@/lib/types';
import { radius, space, type, usePalette } from '@/theme';

export function StatusBadge({ status }: { status: string }) {
  const c = usePalette();
  const failed = status === 'failed';
  const active = activeStatuses.has(status) || status === 'capturing';
  const color = failed ? c.danger : active ? c.accent : c.success;
  return <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.xxs, alignSelf: 'flex-start', borderRadius: radius.pill, paddingHorizontal: space.xs, paddingVertical: space.xxs,
    backgroundColor: failed ? c.dangerTint : active ? c.tint : c.successTint }}>
    <View style={{ width: space.xxs, height: space.xxs, borderRadius: radius.pill, backgroundColor: color }} /><Text style={[type.caption, { color }]}>{statusLabels[status] || status}</Text>
  </View>;
}
