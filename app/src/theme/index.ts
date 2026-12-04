import { useMemo } from 'react';
import { Platform, useColorScheme, type ColorSchemeName, type TextStyle } from 'react-native';
import { Color } from 'expo-router';

// Native surfaces follow system appearance; only the brand palette is fixed.
function semanticColors(scheme: ColorSchemeName | null) {
  const web = scheme === 'dark'
    ? { bg: '#12151A', surface: '#1D2328', inset: '#2C333A', text: '#F2F4F6', muted: '#A8B1BA', line: '#414B55' }
    : { bg: '#F8F9FA', surface: '#FFFFFF', inset: '#ECEEF0', text: '#182127', muted: '#5C6671', line: '#DDE2E6' };
  // Android's Color proxy resolves to a value at access time. Re-read it when
  // appearance changes instead of freezing the first scheme at module load.
  return {
    bg: Platform.select({ ios: Color.ios.systemGroupedBackground, android: Color.android.dynamic.surface, default: web.bg })!,
    surface: Platform.select({ ios: Color.ios.secondarySystemGroupedBackground, android: Color.android.dynamic.surfaceContainerLowest, default: web.surface })!,
    inset: Platform.select({ ios: Color.ios.tertiarySystemFill, android: Color.android.dynamic.surfaceContainerHigh, default: web.inset })!,
    text: Platform.select({ ios: Color.ios.label, android: Color.android.dynamic.onSurface, default: web.text })!,
    muted: Platform.select({ ios: Color.ios.secondaryLabel, android: Color.android.dynamic.onSurfaceVariant, default: web.muted })!,
    line: Platform.select({ ios: Color.ios.separator, android: Color.android.dynamic.outlineVariant, default: web.line })!,
  };
}
const brand = {
  light: { accent: '#BF4328', onAccent: '#FFFFFF', tint: '#FFF0E9', success: '#22654C', successTint: '#E4F3EB', danger: '#B52F36', dangerTint: '#FCECEE', hero: '#202D34', onHero: '#FFFFFF', heroMuted: '#C1CCD0', heroAccent: '#FFAD8E', violet: '#62529B', violetTint: '#EEEAF8' },
  dark: { accent: '#FFAD8E', onAccent: '#361208', tint: '#45271E', success: '#99D6B7', successTint: '#203B30', danger: '#FFB3B8', dangerTint: '#48252A', hero: '#283A42', onHero: '#FFFFFF', heroMuted: '#D0DADD', heroAccent: '#FFAD8E', violet: '#D2BFFC', violetTint: '#383047' },
} as const;
export function usePalette() {
  const scheme = useColorScheme();
  const semantic = useMemo(() => semanticColors(scheme), [scheme]);
  return { ...semantic, ...brand[scheme === 'dark' ? 'dark' : 'light'] };
}
export const space = { xxs: 4, xs: 8, sm: 12, md: 16, lg: 20, xl: 24, xxl: 32, huge: 40, giant: 48, section: 64 } as const;
export const radius = { sm: 8, md: 12, lg: 16, xl: 24, hero: 28, pill: 999 } as const;
export const size = { smallIcon: 16, icon: 22, largeIcon: 28, avatar: 44, touch: 48, button: 54, record: 88, maxWidth: 760 } as const;
export const motion = { press: 120, feedback: 180, pulse: 1200 } as const;
export const type = {
  display: { fontSize: 34, lineHeight: 40, fontWeight: '700', letterSpacing: -1.1 },
  title: { fontSize: 26, lineHeight: 33, fontWeight: '700', letterSpacing: -0.7 },
  heading: { fontSize: 20, lineHeight: 27, fontWeight: '700', letterSpacing: -0.3 },
  headline: { fontSize: 17, lineHeight: 24, fontWeight: '600', letterSpacing: -0.15 },
  body: { fontSize: 16, lineHeight: 25, fontWeight: '400' },
  subhead: { fontSize: 14, lineHeight: 21, fontWeight: '400' },
  caption: { fontSize: 12, lineHeight: 18, fontWeight: '500' },
  eyebrow: { fontSize: 11, lineHeight: 16, fontWeight: '700', letterSpacing: 1.2, textTransform: 'uppercase' },
  timer: { fontSize: 56, lineHeight: 68, fontWeight: '300', letterSpacing: -2, fontVariant: ['tabular-nums'] },
} as const satisfies Record<string, TextStyle>;
