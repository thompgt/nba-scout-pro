"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/", label: "Player A vs B" },
  { href: "/impact", label: "Estimated Impact" },
  { href: "/explore", label: "Explorer" },
  // Developer tab: reads the local MLflow store, so it is only shown where the page is enabled (see lib/mlflow.ts).
  ...(process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_MODELS_TAB === "1"
    ? [{ href: "/models", label: "Models" }] : []),
];

export default function Nav() {
  const path = usePathname();
  return (
    <nav aria-label="Sections" className="flex max-w-full gap-1 overflow-x-auto [scrollbar-width:none] rounded-xl border border-slate-800 bg-slate-900/60 p-1 text-sm">
      {TABS.map((t) => {
        const active = t.href === "/" ? path === "/" : path.startsWith(t.href);
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={active ? "page" : undefined}
            className={`whitespace-nowrap rounded-lg px-3 py-1.5 font-medium transition ${
              active ? "bg-slate-800 text-slate-100" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
