import { SymbolView } from 'expo-symbols';
import type { ColorValue } from 'react-native';
import { size } from '@/theme';

const symbols = {
  mic: { ios: 'mic.fill', android: 'mic', web: 'mic' },
  wave: { ios: 'waveform', android: 'graphic_eq', web: 'graphic_eq' },
  plus: { ios: 'plus', android: 'add', web: 'add' },
  arrow: { ios: 'arrow.right', android: 'arrow_forward', web: 'arrow_forward' },
  chevron: { ios: 'chevron.right', android: 'chevron_right', web: 'chevron_right' },
  search: { ios: 'magnifyingglass', android: 'search', web: 'search' },
  close: { ios: 'xmark', android: 'close', web: 'close' },
  check: { ios: 'checkmark', android: 'check', web: 'check' },
  clock: { ios: 'clock', android: 'schedule', web: 'schedule' },
  server: { ios: 'server.rack', android: 'dns', web: 'dns' },
  shield: { ios: 'lock.shield', android: 'verified_user', web: 'verified_user' },
  upload: { ios: 'arrow.up.doc', android: 'upload_file', web: 'upload_file' },
  sparkle: { ios: 'sparkles', android: 'auto_awesome', web: 'auto_awesome' },
  text: { ios: 'text.alignleft', android: 'notes', web: 'notes' },
  play: { ios: 'play.fill', android: 'play_arrow', web: 'play_arrow' },
  pause: { ios: 'pause.fill', android: 'pause', web: 'pause' },
  stop: { ios: 'stop.fill', android: 'stop', web: 'stop' },
  share: { ios: 'square.and.arrow.up', android: 'ios_share', web: 'share' },
  retry: { ios: 'arrow.clockwise', android: 'refresh', web: 'refresh' },
  info: { ios: 'info.circle', android: 'info', web: 'info' },
  alert: { ios: 'exclamationmark.circle', android: 'error_outline', web: 'error_outline' },
  trash: { ios: 'trash', android: 'delete_outline', web: 'delete_outline' },
  person: { ios: 'person.fill', android: 'person', web: 'person' },
} as const;
export type IconName = keyof typeof symbols;
export function Icon({ name, color, size: iconSize = size.icon }: { name: IconName; color: ColorValue; size?: number }) {
  return <SymbolView name={symbols[name]} tintColor={color} size={iconSize} style={{ width: iconSize, height: iconSize }} />;
}
