import { Text, View } from 'react-native';
import { space, type, usePalette } from '@/theme';

// Render the server's Markdown without changing the generated wording.
// Paragraphs and headings remain selectable, including long results.
export function AnalysisContent({ content }: { content: string }) {
  const c = usePalette();
  const blocks: { heading: boolean; text: string }[] = [];
  let paragraph: string[] = [];
  function flush() {
    if (paragraph.length) blocks.push({ heading: false, text: paragraph.join('\n') });
    paragraph = [];
  }
  for (const line of content.split('\n')) {
    const heading = /^#{1,6}[ \t]+(.+)$/.exec(line);
    if (heading) { flush(); blocks.push({ heading: true, text: heading[1] }); }
    else if (!line.trim()) flush();
    else paragraph.push(line.replace(/^[-*][ \t]+/, '• '));
  }
  flush();
  return <View style={{ gap: space.md }}>{blocks.map((block, index) => <Text key={index} selectable
    style={[block.heading ? type.headline : type.body, { color: c.text }]}>{block.text.split(/(\*\*[^*]+\*\*)/g).map((part, i) => <Text key={i} style={part.startsWith('**') && part.endsWith('**') ? { fontWeight: '700' } : undefined}>{part.startsWith('**') && part.endsWith('**') ? part.slice(2, -2) : part}</Text>)}</Text>)}</View>;
}
