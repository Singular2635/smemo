import type { ConfigContext, ExpoConfig } from 'expo/config';

export default ({ config }: ConfigContext): ExpoConfig => {
  const developmentHttp = process.env.SMEMO_DEV_HTTP === '1';
  return {
    ...config,
    name: 'Smemo', slug: 'smemo-mobile', scheme: 'smemo', version: '0.1.0',
    orientation: 'portrait', userInterfaceStyle: 'automatic',
    ios: {
      supportsTablet: true, bundleIdentifier: 'com.singular2635.smemo',
      infoPlist: {
        NSLocalNetworkUsageDescription: 'Smemo verbindet sich mit deinem eigenen Server im lokalen Netzwerk.',
        NSAppTransportSecurity: developmentHttp
          ? { NSAllowsLocalNetworking: true, NSAllowsArbitraryLoads: true }
          : { NSAllowsArbitraryLoads: false },
        ITSAppUsesNonExemptEncryption: false,
      },
    },
    android: { package: 'com.singular2635.smemo', permissions: ['RECORD_AUDIO'] },
    plugins: [
      'expo-router', 'expo-secure-store', 'expo-asset', 'expo-dev-client', 'expo-system-ui',
      ['expo-audio', { microphonePermission: 'Smemo benötigt dein Mikrofon, um Gespräche aufzunehmen.', enableBackgroundRecording: false, enableBackgroundPlayback: false }],
      ['expo-build-properties', { android: { usesCleartextTraffic: developmentHttp } }],
    ],
  };
};
