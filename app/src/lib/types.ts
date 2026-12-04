export type Connection = { url: string; token: string };

export type Session = {
  id: string;
  title: string;
  status: string;
  created_at: string;
  duration_ms: number;
  progress: number;
  stage_message: string;
  error: string;
};

export type Segment = {
  id: number;
  start_ms: number;
  end_ms: number;
  text: string;
  speaker_label: string;
};

export type Analysis = {
  id: string;
  title: string;
  status: string;
  content: string;
  error: string;
};

export type SessionDetail = {
  session: Session;
  segments: Segment[];
  analyses: Analysis[];
};

export type Prompt = { key: string; title: string; description: string };
export type AudioFile = { uri: string; name: string; mimeType: string; size?: number };

export const activeStatuses = new Set(['queued', 'preparing', 'transcribing', 'diarizing', 'analyzing']);
export const statusLabels: Record<string, string> = {
  uploaded: 'Hochgeladen', capturing: 'Aufnahme', queued: 'Warteschlange',
  preparing: 'Audio vorbereiten', transcribing: 'Transkription',
  diarizing: 'Sprecher erkennen', analyzing: 'Auswertung',
  done: 'Fertig', completed: 'Fertig', failed: 'Fehlgeschlagen',
};

export function timestamp(ms = 0) {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}

export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Ein unbekannter Fehler ist aufgetreten.';
}
