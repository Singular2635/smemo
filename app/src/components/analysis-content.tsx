import { Text } from 'react-native';
import { styles } from './ui';

// Built-in analysis prompts emit Markdown headings. Style those headings while
// keeping the remaining generated text intact and the entire result selectable.
export function AnalysisContent({ content }: { content: string }) {
  const lines = content.split('\n');
  return <Text selectable style={styles.text}>
    {lines.map((line, index) => {
      const heading = /^#{1,6}[ \t]+(.+)$/.exec(line);
      return <Text key={index} style={heading ? styles.heading : undefined}>
        {heading ? heading[1] : line}{index < lines.length - 1 ? '\n' : ''}
      </Text>;
    })}
  </Text>;
}
