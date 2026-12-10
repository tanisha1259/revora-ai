import type { ReactNode } from "react";

type Block =
  | { type: "paragraph"; text: string }
  | { type: "heading"; level: number; text: string }
  | { type: "bullets"; items: string[] }
  | { type: "numbers"; items: string[] }
  | { type: "table"; header: string[]; rows: string[][] };

const INLINE_PATTERN = /(\*\*[^*]+\*\*|`[^`]+`)/g;
const TABLE_SEPARATOR = /^\s*\|?[\s:|-]+\|?\s*$/;

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  return text
    .split(INLINE_PATTERN)
    .filter((part) => part.length > 0)
    .map((part, index) => {
      const key = `${keyPrefix}-${index}`;
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return <strong key={key}>{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
        return (
          <code className="rounded bg-canvas px-1 py-0.5 text-[0.85em]" key={key}>
            {part.slice(1, -1)}
          </code>
        );
      }
      return part;
    });
}

function splitCells(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function parseBlocks(content: string): Block[] {
  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let paragraph: string[] = [];

  function flushParagraph() {
    if (paragraph.length > 0) {
      blocks.push({ type: "paragraph", text: paragraph.join(" ") });
      paragraph = [];
    }
  }

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    if (!line.trim()) {
      flushParagraph();
      continue;
    }

    const heading = /^(#{1,3})\s+(.*)$/.exec(line);
    if (heading) {
      flushParagraph();
      blocks.push({
        type: "heading",
        level: heading[1].length,
        text: heading[2].trim(),
      });
      continue;
    }

    if (
      line.includes("|") &&
      index + 1 < lines.length &&
      TABLE_SEPARATOR.test(lines[index + 1]) &&
      lines[index + 1].includes("-")
    ) {
      flushParagraph();
      const header = splitCells(line);
      const rows: string[][] = [];
      index += 2;
      while (index < lines.length && lines[index].includes("|") && lines[index].trim()) {
        rows.push(splitCells(lines[index]));
        index += 1;
      }
      index -= 1;
      blocks.push({ type: "table", header, rows });
      continue;
    }

    const bullet = /^\s*[-*+]\s+(.*)$/.exec(line);
    if (bullet) {
      flushParagraph();
      const items = [bullet[1]];
      while (
        index + 1 < lines.length &&
        /^\s*[-*+]\s+/.test(lines[index + 1])
      ) {
        index += 1;
        items.push(lines[index].replace(/^\s*[-*+]\s+/, ""));
      }
      blocks.push({ type: "bullets", items });
      continue;
    }

    const numbered = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (numbered) {
      flushParagraph();
      const items = [numbered[1]];
      while (
        index + 1 < lines.length &&
        /^\s*\d+[.)]\s+/.test(lines[index + 1])
      ) {
        index += 1;
        items.push(lines[index].replace(/^\s*\d+[.)]\s+/, ""));
      }
      blocks.push({ type: "numbers", items });
      continue;
    }

    paragraph.push(line.trim());
  }

  flushParagraph();
  return blocks;
}

export function MarkdownText({ content }: { content: string }) {
  const blocks = parseBlocks(content);
  return (
    <div className="space-y-2 text-sm leading-6 text-ink">
      {blocks.map((block, index) => {
        if (block.type === "heading") {
          const className =
            block.level === 1
              ? "text-base font-semibold"
              : block.level === 2
                ? "text-sm font-semibold"
                : "text-[11px] font-semibold uppercase tracking-wide text-muted";
          return (
            <p className={className} key={`block-${index}`}>
              {renderInline(block.text, `heading-${index}`)}
            </p>
          );
        }
        if (block.type === "bullets" || block.type === "numbers") {
          const List = block.type === "bullets" ? "ul" : "ol";
          return (
            <List
              className={`ml-5 space-y-1 ${block.type === "bullets" ? "list-disc" : "list-decimal"}`}
              key={`block-${index}`}
            >
              {block.items.map((item, itemIndex) => (
                <li key={`item-${index}-${itemIndex}`}>
                  {renderInline(item, `item-${index}-${itemIndex}`)}
                </li>
              ))}
            </List>
          );
        }
        if (block.type === "table") {
          return (
            <div className="overflow-x-auto" key={`block-${index}`}>
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-line text-muted">
                    {block.header.map((cell, cellIndex) => (
                      <th className="py-1 pr-3 font-semibold" key={`head-${index}-${cellIndex}`}>
                        {renderInline(cell, `head-${index}-${cellIndex}`)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rowIndex) => (
                    <tr className="border-b border-line/60" key={`row-${index}-${rowIndex}`}>
                      {row.map((cell, cellIndex) => (
                        <td className="py-1 pr-3 align-top" key={`cell-${index}-${rowIndex}-${cellIndex}`}>
                          {renderInline(cell, `cell-${index}-${rowIndex}-${cellIndex}`)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        return (
          <p key={`block-${index}`}>{renderInline(block.text, `paragraph-${index}`)}</p>
        );
      })}
    </div>
  );
}
