import { useState, type ReactNode } from 'react';
import { ActivityIndicator, Pressable, ScrollView, Text, TextInput, View, type StyleProp, type ViewStyle, type TextInputProps, type ScrollViewProps } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Animated, { cubicBezier, useReducedMotion } from 'react-native-reanimated';
import { Icon, type IconName } from './icon';
import { motion, radius, size, space, type, usePalette } from '@/theme';

export const contentStyle = { padding: space.xl, gap: space.xl, width: '100%', maxWidth: size.maxWidth, alignSelf: 'center' } as const;
export function Screen({ children, contentContainerStyle, ...props }: ScrollViewProps & { children: ReactNode }) {
  const insets = useSafeAreaInsets();
  const c = usePalette();
  return <ScrollView style={{ flex: 1, backgroundColor: c.bg }} contentInsetAdjustmentBehavior="automatic" automaticallyAdjustKeyboardInsets keyboardShouldPersistTaps="handled"
    keyboardDismissMode="on-drag" contentContainerStyle={[contentStyle, { paddingBottom: Math.max(insets.bottom, space.xl) + space.xl }, contentContainerStyle]} {...props}>{children}</ScrollView>;
}

// Branded actions combine icons, accessible loading labels and press feedback.
// Pickers, grouped lists and sliders use Expo UI's native controls.
export function Button({ title, onPress, variant = 'primary', icon, busy, disabled, style, testID }: {
  title: string; onPress: () => void; variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  icon?: IconName; busy?: boolean; disabled?: boolean; style?: StyleProp<ViewStyle>; testID?: string;
}) {
  const c = usePalette();
  const reduced = useReducedMotion();
  const [pressed, setPressed] = useState(false);
  const blocked = !!(busy || disabled);
  const foreground = variant === 'primary' ? c.onAccent : variant === 'danger' ? c.danger : c.text;
  const background = variant === 'primary' ? c.accent : variant === 'danger' ? c.dangerTint : variant === 'secondary' ? c.surface : 'transparent';
  return <Pressable onPress={onPress} onPressIn={() => setPressed(true)} onPressOut={() => setPressed(false)} disabled={blocked}
    accessibilityRole="button" accessibilityLabel={title} accessibilityState={{ disabled: blocked, busy: !!busy }} testID={testID} style={style}>
    <Animated.View style={{ opacity: blocked ? 0.45 : pressed ? 0.85 : 1, transform: [{ scale: pressed && !reduced ? 0.97 : 1 }],
      transitionProperty: ['transform', 'opacity'], transitionDuration: reduced ? 0 : motion.press, transitionTimingFunction: cubicBezier(0.23, 1, 0.32, 1) }}>
      <View style={{ minHeight: size.button, paddingVertical: space.sm, paddingHorizontal: space.lg, gap: space.xs, borderRadius: radius.lg,
        borderCurve: 'continuous', backgroundColor: background, alignItems: 'center', justifyContent: 'center', flexDirection: 'row' }}>
      {busy ? <ActivityIndicator color={foreground} /> : icon ? <Icon name={icon} color={foreground} /> : null}
      <Text style={[type.headline, { color: foreground, textAlign: 'center', flexShrink: 1 }]}>{title}</Text>
      </View>
    </Animated.View>
  </Pressable>;
}
export function IconButton({ label, icon, onPress, disabled, testID }: { label: string; icon: IconName; onPress: () => void; disabled?: boolean; testID?: string }) {
  const c = usePalette();
  return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: !!disabled }} disabled={disabled} testID={testID}
    onPress={onPress} style={({ pressed }) => ({ minHeight: size.touch, minWidth: size.touch, alignItems: 'center', justifyContent: 'center', opacity: disabled ? 0.4 : pressed ? 0.5 : 1 })}>
    <Icon name={icon} color={c.accent} />
  </Pressable>;
}
export function Input({ label, trailing, style, ...props }: TextInputProps & { label: string; trailing?: ReactNode }) {
  const c = usePalette();
  const [focused, setFocused] = useState(false);
  return <View style={{ gap: space.xs }}>
    <Text style={[type.subhead, { color: c.muted }]}>{label}</Text>
    <View style={{ flexDirection: 'row', alignItems: 'center', backgroundColor: c.surface, borderRadius: radius.lg, borderWidth: 1, borderColor: focused ? c.accent : c.line }}>
      <TextInput accessibilityLabel={label} placeholderTextColor={c.muted} selectionColor={c.accent} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}
        style={[type.body, { color: c.text, minHeight: size.button, padding: space.md, flex: 1 }, style]} {...props} />{trailing}
    </View>
  </View>;
}
export function ErrorNotice({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const c = usePalette();
  if (!message) return null;
  return <View accessibilityRole="alert" style={{ padding: space.md, gap: space.xs, borderRadius: radius.lg, backgroundColor: c.dangerTint }}>
    <View style={{ flexDirection: 'row', gap: space.sm }}><Icon name="alert" color={c.danger} /><Text selectable style={[type.subhead, { flex: 1, color: c.danger }]}>{message}</Text></View>
    {onRetry && <Button title="Erneut versuchen" icon="retry" variant="ghost" onPress={onRetry} />}
  </View>;
}
export function EmptyState({ title, message, icon = 'wave', children }: { title: string; message: string; icon?: IconName; children?: ReactNode }) {
  const c = usePalette();
  return <View style={{ alignItems: 'center', paddingVertical: space.xxl, gap: space.sm }}>
    <View style={{ padding: space.lg, borderRadius: radius.xl, backgroundColor: c.tint }}><Icon name={icon} size={size.largeIcon} color={c.accent} /></View>
    <Text style={[type.heading, { color: c.text, textAlign: 'center' }]}>{title}</Text>
    <Text style={[type.subhead, { color: c.muted, textAlign: 'center', maxWidth: 320 }]}>{message}</Text>{children}
  </View>;
}
export function Loading({ label = 'Wird geladen …' }: { label?: string }) {
  const c = usePalette();
  return <View accessibilityRole="progressbar" accessibilityLabel={label} style={{ padding: space.xxl, gap: space.sm, alignItems: 'center' }}><ActivityIndicator color={c.accent} /><Text style={[type.subhead, { color: c.muted }]}>{label}</Text></View>;
}
// Universal Picker has menu/wheel appearances but no segmented variant.
export function Segmented<T extends string>({ value, onChange, options, testID }: { value: T; onChange: (value: T) => void; options: { value: T; label: string }[]; testID?: string }) {
  const c = usePalette();
  return <View style={{ flexDirection: 'row', padding: space.xxs, borderRadius: radius.lg, backgroundColor: c.inset }}>
    {options.map(option => <Pressable key={option.value} accessibilityRole="button" accessibilityLabel={option.label} accessibilityState={{ selected: option.value === value }}
      testID={testID ? testID + '-' + option.value : undefined} onPress={() => onChange(option.value)}
      style={({ pressed }) => ({ flex: 1, minHeight: size.touch, paddingVertical: space.sm, paddingHorizontal: space.xxs, justifyContent: 'center', alignItems: 'center',
        borderRadius: radius.md, backgroundColor: option.value === value ? c.surface : 'transparent', opacity: pressed ? 0.6 : 1 })}>
      <Text style={[type.subhead, { fontWeight: option.value === value ? '700' : '500', color: option.value === value ? c.text : c.muted, textAlign: 'center' }]}>{option.label}</Text>
    </Pressable>)}
  </View>;
}
