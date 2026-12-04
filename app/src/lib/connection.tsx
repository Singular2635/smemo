import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import { createApi, normalizeUrl } from './api';
import type { Connection } from './types';

const storageKey = 'smemo.connection.v1';
const initial: Connection = {
  url: process.env.EXPO_PUBLIC_API_URL || (Platform.OS === 'android' ? 'http://10.0.2.2:8080' : 'http://127.0.0.1:8080'),
  token: '',
};

type Context = {
  connection: Connection;
  ready: boolean;
  configured: boolean;
  save: (value: Connection) => Promise<void>;
  disconnect: () => Promise<void>;
};
const ConnectionContext = createContext<Context | null>(null);

export function ConnectionProvider({ children }: { children: ReactNode }) {
  const [connection, setConnection] = useState(initial);
  const [ready, setReady] = useState(false);
  const [configured, setConfigured] = useState(false);
  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const stored = Platform.OS === 'web' ? null : await SecureStore.getItemAsync(storageKey);
        if (stored && mounted) {
          const parsed = JSON.parse(stored);
          if (typeof parsed.token === 'string') {
            setConnection({ url: normalizeUrl(parsed.url), token: parsed.token });
            setConfigured(true);
          }
        }
      } catch { /* A missing or invalid credential requires reconnecting. */ }
      finally { if (mounted) setReady(true); }
    })();
    return () => { mounted = false; };
  }, []);

  async function save(value: Connection) {
    const next = { url: normalizeUrl(value.url), token: value.token.trim() };
    await createApi(next).verify();
    if (Platform.OS !== 'web') {
      await SecureStore.setItemAsync(storageKey, JSON.stringify(next), {
        keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
      });
    }
    setConnection(next);
    setConfigured(true);
  }
  async function disconnect() {
    if (Platform.OS !== 'web') await SecureStore.deleteItemAsync(storageKey);
    setConnection(initial);
    setConfigured(false);
  }
  return <ConnectionContext.Provider value={{ connection, ready, configured, save, disconnect }}>{children}</ConnectionContext.Provider>;
}

export function useConnection() {
  const context = useContext(ConnectionContext);
  if (!context) throw new Error('ConnectionProvider fehlt.');
  return context;
}
export function useApi() {
  const { connection } = useConnection();
  return useMemo(() => createApi(connection), [connection]);
}
