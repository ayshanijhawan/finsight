"use client";

import { FormEvent, useMemo, useState } from "react";
import { Citation, consumeSseBuffer } from "@/lib/sse";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8080";

const COMPANIES = [
  { ticker: "AAPL", name: "Apple" },
  { ticker: "MSFT", name: "Microsoft" },
  { ticker: "JPM", name: "JPMorgan" },
  { ticker: "WFC", name: "Wells Fargo" },
  { ticker: "BAC", name: "Bank of America" },
];

const YEARS = [2026, 2025, 2024];

const SAMPLES = [
  "How did Apple's risk factors change between the FY2025 and FY2026 10-K?",
  "Compare JPMorgan's and Wells Fargo's provision for credit losses for 2023",
  "What was Microsoft's revenue in FY2024?",
  "What credit risks does Bank of America discuss in its latest 10-K MD&A?",
];

interface Turn {
  role: "user" | "assistant";
  text: string;
  citations?: Citation[];
  grounded?: boolean;
}

export default function Page() {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tickers, setTickers] = useState<string[]>([]);
  const [years, setYears] = useState<number[]>([]);
  const [token, setToken] = useState("");

  const selected = useMemo(() => ({ tickers, fiscal_years: years }), [tickers, years]);

  async function ensureToken(): Promise<string> {
    if (token) return token;
    const response = await fetch(`${API}/auth/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ subject: "demo-analyst" }),
    });
    if (!response.ok) throw new Error(`Auth failed (${response.status})`);
    const body = (await response.json()) as { access_token: string };
    setToken(body.access_token);
    return body.access_token;
  }

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setError("");
    setBusy(true);
    setQuestion("");
    setTurns((current) => [...current, { role: "user", text: trimmed }, { role: "assistant", text: "", citations: [] }]);
    try {
      const access = await ensureToken();
      const response = await fetch(`${API}/api/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${access}`,
        },
        body: JSON.stringify({
          message: trimmed,
          tickers: selected.tickers.length ? selected.tickers : undefined,
          fiscal_years: selected.fiscal_years.length ? selected.fiscal_years : undefined,
        }),
      });
      if (!response.ok || !response.body) {
        throw new Error(`Gateway returned ${response.status}`);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let answer = "";
      let citations: Citation[] = [];
      let grounded = true;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parsed = consumeSseBuffer(buffer);
        buffer = parsed.rest;
        for (const event of parsed.events) {
          const data = JSON.parse(event.data) as Record<string, unknown>;
          if (event.event === "citation") {
            citations = [...citations, data as unknown as Citation];
          } else if (event.event === "token") {
            answer += String(data.text ?? "");
          } else if (event.event === "replace") {
            answer = String(data.text ?? "");
          } else if (event.event === "done") {
            answer = String(data.answer ?? answer);
            grounded = Boolean(data.grounded);
            if (Array.isArray(data.citations)) citations = data.citations as Citation[];
          }
          const snapshot = { answer, citations, grounded };
          setTurns((current) => {
            const next = [...current];
            next[next.length - 1] = {
              role: "assistant",
              text: snapshot.answer,
              citations: snapshot.citations,
              grounded: snapshot.grounded,
            };
            return next;
          });
        }
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : "Request failed";
      setError(message);
      setTurns((current) => {
        const next = [...current];
        const last = next[next.length - 1];
        if (last?.role === "assistant" && !last.text) {
          next[next.length - 1] = { role: "assistant", text: message };
        }
        return next;
      });
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void ask(question);
  }

  function toggleTicker(ticker: string) {
    setTickers((current) =>
      current.includes(ticker) ? current.filter((item) => item !== ticker) : [...current, ticker],
    );
  }

  function toggleYear(year: number) {
    setYears((current) => (current.includes(year) ? current.filter((item) => item !== year) : [...current, year]));
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col px-4 py-8 md:px-8">
      <header className="mb-8 flex flex-col gap-3 border-b border-line pb-6 md:flex-row md:items-end md:justify-between">
        <div>
          <p className="text-xs uppercase tracking-[0.22em] text-gold">SEC filings · XBRL facts</p>
          <h1 className="font-serif text-4xl text-cream">FinSight</h1>
          <p className="mt-2 max-w-xl text-sm text-moss">
            Grounded answers over 10-K and 10-Q filings. Numbers come from structured XBRL, and every
            excerpt links back to EDGAR.
          </p>
        </div>
        <p className="text-xs text-moss">API {API}</p>
      </header>

      <section className="mb-4 flex flex-wrap gap-2">
        {COMPANIES.map((company) => (
          <button
            key={company.ticker}
            type="button"
            onClick={() => toggleTicker(company.ticker)}
            className={`rounded-full border px-3 py-1 text-xs ${
              tickers.includes(company.ticker) ? "border-gold bg-gold text-ink" : "border-line text-cream"
            }`}
          >
            {company.ticker}
            <span className="ml-1 opacity-70">{company.name}</span>
          </button>
        ))}
        {YEARS.map((year) => (
          <button
            key={year}
            type="button"
            onClick={() => toggleYear(year)}
            className={`rounded-full border px-3 py-1 text-xs ${
              years.includes(year) ? "border-moss bg-moss text-ink" : "border-line text-cream"
            }`}
          >
            FY{year}
          </button>
        ))}
      </section>

      <section className="mb-6 flex flex-wrap gap-2">
        {SAMPLES.map((sample) => (
          <button
            key={sample}
            type="button"
            disabled={busy}
            onClick={() => void ask(sample)}
            className="rounded-md border border-line bg-panel px-3 py-2 text-left text-xs text-cream hover:border-gold disabled:opacity-50"
          >
            {sample}
          </button>
        ))}
      </section>

      <section className="flex-1 space-y-4">
        {turns.length === 0 && (
          <p className="text-sm text-moss">Ask about a seed company, or pick one of the sample questions.</p>
        )}
        {turns.map((turn, index) => (
          <article key={index} className={turn.role === "user" ? "text-right" : ""}>
            <div
              className={`inline-block max-w-[90%] rounded-2xl px-4 py-3 text-left text-sm ${
                turn.role === "user" ? "bg-gold text-ink" : "bg-panel text-cream"
              }`}
            >
              <p className="prose-answer">{turn.text || (busy ? "Reading filings…" : "")}</p>
              {turn.role === "assistant" && turn.grounded === false && (
                <p className="mt-2 text-xs text-gold">Not enough indexed evidence to answer.</p>
              )}
              {turn.citations && turn.citations.length > 0 && (
                <ul className="mt-3 flex flex-col gap-2">
                  {turn.citations.map((citation) => (
                    <li key={`${citation.kind}-${citation.id}-${citation.ticker}`}>
                      <a
                        href={citation.filing_url || "https://www.sec.gov/edgar/search/"}
                        target="_blank"
                        rel="noreferrer"
                        className="block rounded-md border border-line px-3 py-2 text-xs hover:border-gold"
                      >
                        <span className="text-gold">
                          [{citation.id}] {citation.ticker} {citation.form_type} FY{citation.fiscal_year}
                        </span>
                        <span className="mt-1 block text-moss">
                          {citation.kind === "xbrl" ? "XBRL" : citation.section}
                        </span>
                        {citation.excerpt && <span className="mt-1 block text-cream/80">{citation.excerpt}</span>}
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </article>
        ))}
        {error && <p className="text-sm text-gold">{error}</p>}
      </section>

      <form onSubmit={onSubmit} className="sticky bottom-4 mt-6 flex gap-2">
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Ask about a filing or a reported figure"
          className="flex-1 rounded-full border border-line bg-panel px-4 py-3 text-sm text-cream outline-none focus:border-gold"
        />
        <button
          type="submit"
          disabled={busy || !question.trim()}
          className="rounded-full bg-gold px-5 py-3 text-sm font-medium text-ink disabled:opacity-40"
        >
          {busy ? "…" : "Ask"}
        </button>
      </form>
    </main>
  );
}
