export interface SseEvent {
  event: string;
  data: string;
}

/** Pull complete SSE events out of a text buffer. Returns the unparsed tail. */
export function consumeSseBuffer(buffer: string): { events: SseEvent[]; rest: string } {
  const chunks = buffer.split("\n\n");
  const rest = chunks.pop() ?? "";
  const events: SseEvent[] = [];
  for (const chunk of chunks) {
    if (!chunk.trim()) continue;
    let event = "message";
    const dataLines: string[] = [];
    for (const line of chunk.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
    }
    if (dataLines.length) events.push({ event, data: dataLines.join("\n") });
  }
  return { events, rest };
}

export interface Citation {
  id: number;
  kind: "filing" | "xbrl";
  ticker?: string;
  company_name?: string;
  form_type?: string;
  fiscal_year?: number;
  section?: string;
  filing_url?: string;
  excerpt?: string;
}
