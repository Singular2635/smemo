export function shortDate(value: string) {
  return new Date(value).toLocaleDateString('de-CH', { day: 'numeric', month: 'short' });
}
export function durationLabel(ms: number) {
  return ms < 60_000 ? Math.max(0, Math.round(ms / 1000)) + ' Sek.' : Math.ceil(ms / 60_000) + ' Min.';
}
export function searchable(value: string) {
  return value.normalize('NFKD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('de').trim();
}
