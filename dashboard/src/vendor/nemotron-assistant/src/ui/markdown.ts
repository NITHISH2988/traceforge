const ALLOWED_LINK = /^(https?:|mailto:)/i;

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function renderMarkdown(source: string): string {
  const escaped = escapeHtml(source.replace(/\r\n/g, '\n'));
  const blocks = escaped.split(/\n{2,}/);
  return blocks.map(renderBlock).join('');
}

function renderBlock(block: string): string {
  const trimmed = block.trim();
  if (!trimmed) return '';

  if (trimmed.startsWith('```')) {
    const code = trimmed.replace(/^```[a-zA-Z0-9_-]*\n?/, '').replace(/```$/, '');
    return `<pre><code>${code}</code></pre>`;
  }

  if (/^#{1,3} /.test(trimmed)) {
    const level = trimmed.match(/^#+/)?.[0].length ?? 1;
    const text = trimmed.replace(/^#{1,3} /, '');
    return `<h${level}>${renderInline(text)}</h${level}>`;
  }

  if (/^[-*] /.test(trimmed)) {
    const items = trimmed
      .split('\n')
      .filter((line) => /^[-*] /.test(line))
      .map((line) => `<li>${renderInline(line.replace(/^[-*] /, ''))}</li>`)
      .join('');
    return `<ul>${items}</ul>`;
  }

  return `<p>${renderInline(trimmed).replace(/\n/g, '<br>')}</p>`;
}

function renderInline(text: string): string {
  return text
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em>$1</em>')
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_match, label: string, href: string) => {
      const decoded = href.replace(/&amp;/g, '&');
      if (!ALLOWED_LINK.test(decoded)) return label;
      return `<a href="${escapeHtml(decoded)}" rel="noopener noreferrer">${label}</a>`;
    });
}
