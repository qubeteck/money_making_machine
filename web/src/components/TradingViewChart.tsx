/* TradingView Lightweight Charts component
 * -------------------------------------------------
 * Reads realtime price data from the SSE endpoint
 * (/api/advanced/stream?symbol=…) and feeds it to the
 * TradingView widget. No backend changes required – the app
 * already publishes the same data via that endpoint.
 *
 * Usage:
 *   <TradingViewChart symbol="BTC/USDT:USDT" interval="15m" />
 *
 * Props
 * -----
 * symbol – MEXC‑style symbol (e.g. "BTC/USDT:USDT").
 * interval – one of VALID_TIMEFRAMES ("1m","5m","15m", …).
 * endpoint – optional override for the SSE URL; defaults to
 *   /api/advanced/stream?symbol=SYMBOL.
 *
 * Note: the Lightweight Charts CDN script must be present in the page
 * (added via public/index.html). The component will wait for
 * window.TradingView to become available before creating the widget.
 */

import React, { useEffect, useRef, useState } from "react";
import { apiUrl } from "../lib/config";

export interface TradingViewChartProps {
  symbol: string;
  interval: string;
  endpoint?: string;
}

/* ---------- Lightweight‑Charts factory ---------- */

function createChart(
  container: HTMLDivElement,
  symbol: string,
  interval: string
) {
  // Defensive check – if TradingView is still not ready, abort.
  if ((window as any).TradingView === undefined) {
    console.error("TradingView widget not available yet.");
    return null;
  }
  const chart = new (window as any).TradingView.widget({
    symbol,
    interval,
    timezone: "UTC",
    theme: "dark",
    style: "1",
    locale: "en",
    toolbar_bg: "#f1f3f6",
    enable_publishing: false,
    allow_symbol_change: false,
    container,
    logo: { visible: false },
    scaleMode: "linear",
    rightPriceScale: { borderVisible: false },
    timeScale: { borderVisible: false, secondsVisible: false },
  });
  return chart;
}

/* ---------- SSE iterator (simple, no extra deps) ---------- */

async function* sseIterator(endpoint: string) {
  const response = await fetch(endpoint, {
    headers: {
      Accept: "text/event-stream",
    },
  });
  if (!response.ok) throw new Error(`SSE fetch failed ${response.status}`);
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop()!; // keep possibly incomplete line
    for (const line of lines) {
      if (!line.trim()) continue;
      if (line.startsWith("data:")) {
        try {
          const payload = JSON.parse(line.slice(5).trim());
          yield payload; // expected { time: number, price: number }
        } catch (e) {
          // ignore malformed lines
        }
      }
    }
  }
}

/* ---------- Chart component ---------- */

export const TradingViewChart: React.FC<TradingViewChartProps> = ({
  symbol,
  interval,
  endpoint: explicitEndpoint,
}) => {
  // -----------------------------------------------------------------
  // 0️⃣ Build the SSE URL once – it only changes when symbol/endpoint
  //     props change, so we compute it at the top of the function.
  // -----------------------------------------------------------------
  const sseUrl = apiUrl(
    explicitEndpoint ?? `/api/advanced/stream?symbol=${encodeURIComponent(symbol)}`,
  );

  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<(TVChartInstance | null)>(null);
  const [ready, setReady] = useState(false);

  // -----------------------------------------------------------------
  // 1️⃣ Wait for the Lightweight Charts CDN to define window.TradingView.
  // -----------------------------------------------------------------
  useEffect(() => {
    const check = setInterval(() => {
      if ((window as any).TradingView !== undefined) {
        clearInterval(check);
        setReady(true);
      }
    }, 100);
    return () => clearInterval(check);
  }, []);

  // -----------------------------------------------------------------
  // 2️⃣ Create the chart once the library is ready.
  // -----------------------------------------------------------------
  useEffect(() => {
    if (!ready || !containerRef.current) return;

    const chart = createChart(containerRef.current, symbol, interval);
    if (chart) {
      chartRef.current = chart;
    }
  }, [ready, symbol, interval]);

  // -----------------------------------------------------------------
  // 3️⃣ Subscribe to realtime data via SSE – only after the widget exists.
  // -----------------------------------------------------------------
  useEffect(() => {
    if (!chartRef.current || !ready) return;

    let alive = true;

    ;(async () => {
      try {
        for await (const tick of sseIterator(sseUrl)) {
          if (!alive) return;
          // Lightweight Charts expects a numeric timestamp (seconds) and a price.
          // The app's SSE sends {time: epoch_seconds, price: close}.
          chartRef.current?.set_data(
            [
              {
                time: tick.time,
                close: tick.price,
                open: tick.price,
                high: tick.price,
                low: tick.price,
              },
            ],
            { force_update: true }
          );
        }
      } catch (err) {
        console.error("SSE/Chart error:", err);
      }
    })();

    return () => {
      alive = false;
      chartRef.current?.unsubscribe?.();
      chartRef.current?.remove?.();
    };
  }, [ready, sseUrl]); // re‑run if URL or readiness changes

  // -----------------------------------------------------------------
  // 4️⃣ Fallback UI while waiting for the chart library.
  // -----------------------------------------------------------------
  if (!ready) {
    return (
      <div
        ref={containerRef}
        className="h-96 w-full border dashed border-slate-500/60 rounded"
      >
        <span className="text-sm text-slate-400">
          Loading TradingView charts…
        </span>
      </div>
    );
  }

  return <div ref={containerRef} className="h-96 w-full" />;
};

/* Minimal type for the tick object the SSE emits */
export interface Tick {
  time: number; // epoch seconds UTC
  price: number;
}

/* -----------------------------------------------------------------
   Dummy type – we only need it for the ref signature.
   ----------------------------------------------------------------- */
type TVChartInstance = any;