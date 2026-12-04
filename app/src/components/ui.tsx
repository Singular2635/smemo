import type { ReactNode } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View, type TextInputProps } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

export const colors = { bg: '#101918', panel: '#1B2826', line: '#344640', text: '#F0F4EF', muted: '#A8BCB3', accent: '#CAEC9A', error: '#FFB3A8' };
export const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  content: { padding: 22, gap: 18, paddingBottom: 50, width: '100%', maxWidth: 760, alignSelf: 'center' },
  title: { color: colors.text, fontSize: 32, fontWeight: '700', letterSpacing: -0.7 },
  heading: { color: colors.text, fontSize: 20, fontWeight: '600' },
  text: { color: colors.text, fontSize: 16, lineHeight: 25 },
  muted: { color: colors.muted, fontSize: 14, lineHeight: 22 },
  label: { color: colors.accent, fontSize: 12, fontWeight: '700', letterSpacing: 1.6, textTransform: 'uppercase' },
  card: { backgroundColor: colors.panel, borderRadius: 20, padding: 20, gap: 12, borderWidth: 1, borderColor: colors.line },
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 10 },
  input: { backgroundColor: colors.panel, color: colors.text, padding: 16, borderRadius: 12, borderColor: colors.line, borderWidth: 1, fontSize: 16 },
  button: { backgroundColor: colors.accent, paddingVertical: 15, paddingHorizontal: 20, borderRadius: 14, alignItems: 'center', justifyContent: 'center', minHeight: 50 },
  buttonSecondary: { backgroundColor: colors.panel, borderWidth: 1, borderColor: colors.line },
  buttonText: { color: colors.bg, fontWeight: '700', fontSize: 15 },
});

export function Screen({ children }: { children: ReactNode }) {
  return <SafeAreaView style={styles.screen} edges={['bottom', 'left', 'right']}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.content}>{children}</ScrollView></SafeAreaView>;
}
export function Button({ title, onPress, secondary, disabled, busy }: { title: string; onPress: () => void; secondary?: boolean; disabled?: boolean; busy?: boolean }) {
  return <Pressable accessibilityRole="button" accessibilityState={{ disabled: !!disabled || !!busy }} disabled={disabled || busy} onPress={onPress} style={({ pressed }) => [styles.button, secondary && styles.buttonSecondary, { opacity: disabled || busy ? 0.5 : pressed ? 0.75 : 1 }]}>{busy ? <ActivityIndicator color={secondary ? colors.accent : colors.bg} /> : <Text style={[styles.buttonText, secondary && { color: colors.text }]}>{title}</Text>}</Pressable>;
}
export function Input({ label, ...props }: TextInputProps & { label: string }) {
  return <View style={{ gap: 7 }}><Text style={styles.muted}>{label}</Text><TextInput accessibilityLabel={label} placeholderTextColor={colors.muted} style={styles.input} {...props} /></View>;
}
export function ErrorNotice({ message }: { message: string }) {
  return message ? <Text accessibilityRole="alert" style={{ color: colors.error, lineHeight: 23 }}>{message}</Text> : null;
}
