import type { ReactNode } from 'react';

function renderInlineBold(text: string): ReactNode[] {
  // Collapse doubled/escaped markdown asterisks (e.g. "****Topic:****" or "\*\*")
  const normalized = text.replace(/\\?\*{3,}/g, '**').replace(/\\\*\*/g, '**');
  const parts = normalized.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-white">
          {part.slice(2, -2).replace(/\*\*/g, '')}
        </strong>
      );
    }
    return <span key={idx}>{part.replace(/\*\*/g, '')}</span>;
  });
}

function renderBulletContent(content: string): ReactNode {
  const cleaned = content.replace(/\\?\*{3,}/g, '**').replace(/\\\*\*/g, '**');
  if (cleaned.includes('**')) {
    return renderInlineBold(cleaned);
  }
  const colonIdx = cleaned.indexOf(':');
  if (colonIdx > 0 && colonIdx < 36) {
    return (
      <>
        <strong className="font-semibold text-white">{cleaned.slice(0, colonIdx + 1)}</strong>
        <span>{cleaned.slice(colonIdx + 1)}</span>
      </>
    );
  }
  return <span>{cleaned}</span>;
}

export function FormattedBriefing({ text }: { text: string }) {
  const lines = text.split(/\r?\n/);

  return (
    <div className="space-y-2 text-sm leading-relaxed text-neutral-300">
      {lines.map((rawLine, idx) => {
        const trimmed = rawLine.trim();
        if (!trimmed) {
          return <div key={idx} className="h-1" />;
        }

        // Heading lines like "### Summary" or "**Summary:**"
        const headingMatch = trimmed.match(/^#{1,4}\s+(.+)$/);
        if (headingMatch) {
          return (
            <h4
              key={idx}
              className="pt-1 text-xs font-semibold uppercase tracking-wider text-[#4ade80]"
            >
              {headingMatch[1].replace(/\*\*/g, '')}
            </h4>
          );
        }

        if (/^\*\*[^*]+:?\*\*$/.test(trimmed)) {
          return (
            <h4
              key={idx}
              className="pt-1 text-xs font-semibold uppercase tracking-wider text-[#4ade80]"
            >
              {trimmed.slice(2, -2)}
            </h4>
          );
        }

        // Bullet lines (supports nested indentation)
        const bulletMatch = rawLine.match(/^(\s*)([-*•]|\d+\.)\s+(.+)$/);
        if (bulletMatch) {
          const indentSpaces = bulletMatch[1].length;
          const isNested = indentSpaces >= 2;
          const content = bulletMatch[3];
          return (
            <div
              key={idx}
              className={`flex items-start gap-2.5 ${isNested ? 'pl-5 text-xs text-neutral-400' : 'pl-1'}`}
            >
              <span
                className={`mt-2 shrink-0 rounded-full ${
                  isNested ? 'size-1 bg-neutral-500' : 'size-1.5 bg-[#4ade80]'
                }`}
              />
              <span>{renderBulletContent(content)}</span>
            </div>
          );
        }

        return <p key={idx}>{renderInlineBold(trimmed)}</p>;
      })}
    </div>
  );
}
