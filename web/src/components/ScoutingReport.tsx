"use client";

import { useState } from "react";

type State = { status: "idle" | "loading" | "done" | "error"; text?: string; unverified?: string[] };

export default function ScoutingReport({ season, a, b }: { season: string; a: number; b: number }) {
  const [state, setState] = useState<State>({ status: "idle" });

  async function generate() {
    setState({ status: "loading" });
    try {
      const res = await fetch("/api/report", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ season, a, b }),
      });
      const data = (await res.json()) as { text?: string; unverified?: string[]; error?: string };
      if (!res.ok || !data.text) throw new Error(data.error ?? "Report generation failed");
      setState({ status: "done", text: data.text, unverified: data.unverified ?? [] });
    } catch (e) {
      setState({ status: "error", text: e instanceof Error ? e.message : "Report generation failed" });
    }
  }

  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={generate}
        disabled={state.status === "loading"}
        className="rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
      >
        {state.status === "loading" ? "Analyzing…" : state.status === "done" ? "Regenerate" : "Generate front-office analysis"}
      </button>
      {state.status === "error" && <p className="text-sm text-red-400">{state.text}</p>}
      {state.status === "done" && (
        // Rendered as plain text (no HTML injection); markdown bold markers are stripped.
        <div className="space-y-3 text-sm leading-relaxed text-slate-300">
          {state.text!.replaceAll("**", "").split("\n").map((l) => l.trim()).filter(Boolean).map((line, i) => (
            line.startsWith("#")
              ? <h3 key={i} className="pt-2 font-semibold text-slate-100">{line.replace(/^#+\s*/, "")}</h3>
              : <p key={i} className="max-w-prose">{line}</p>
          ))}
          {state.unverified!.length > 0 ? (
            <p className="text-xs text-amber-300">
              Check before using: {state.unverified!.join(", ")} {state.unverified!.length === 1 ? "is" : "are"} not in the data behind this report.
            </p>
          ) : (
            <p className="text-xs text-slate-500">
              Every number above was found in the data behind this report. The wording and conclusions are the AI&apos;s own.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
