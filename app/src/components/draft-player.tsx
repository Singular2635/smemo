import { useEffect } from 'react';
import { AppState, Text, View } from 'react-native';
import { Host, Slider } from '@expo/ui';
import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import { IconButton } from '@/components/ui';
import { timestamp } from '@/lib/types';
import { radius, space, type, usePalette } from '@/theme';

export function DraftPlayer({ uri, onError }: { uri: string; onError: (error: unknown) => void }) {
  const c = usePalette();
  const player = useAudioPlayer({ uri }, { updateInterval: 250 });
  const status = useAudioPlayerStatus(player);
  useEffect(() => {
    const subscription = AppState.addEventListener('change', next => { if (next !== 'active') player.pause(); });
    return () => subscription.remove();
  }, [player]);
  async function toggle() {
    try {
      if (status.playing) player.pause();
      else {
        await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
        if (status.didJustFinish || (status.duration > 0 && status.currentTime >= status.duration - 0.1)) await player.seekTo(0);
        player.play();
      }
    } catch (error) { onError(error); }
  }
  return <View style={{ padding: space.md, borderRadius: radius.lg, backgroundColor: c.surface, gap: space.xs }}>
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.xs }}>
      <IconButton label={status.playing ? 'Vorschau pausieren' : 'Aufnahme anhören'} icon={status.playing ? 'pause' : 'play'} onPress={toggle} disabled={!status.isLoaded} testID="preview-audio" />
      <View style={{ flex: 1 }}><Text style={[type.headline, { color: c.text }]}>Deine Aufnahme</Text><Text style={[type.caption, { color: c.muted }]}>{status.isLoaded ? 'Vor dem Hochladen anhören' : 'Audio wird vorbereitet …'}</Text></View>
      <Text style={[type.caption, { color: c.muted, fontVariant: ['tabular-nums'] }]}>{timestamp(status.currentTime * 1000)} / {timestamp(status.duration * 1000)}</Text>
    </View>
    <Host matchContents seedColor={c.accent}><Slider value={status.currentTime} min={0} max={Math.max(status.duration, 0.01)} disabled={!status.isLoaded} testID="preview-position" onValueChange={value => { void player.seekTo(value).catch(onError); }} /></Host>
  </View>;
}
