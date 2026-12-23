import { Suspense } from "react";
import Dashboard from "@/components/Dashboard";
import DashboardSkeleton from "@/components/DashboardSkeleton";

export default function Page({ searchParams }: PageProps<"/">) {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <header className="mb-8 flex flex-col gap-1">
        <h1 className="text-3xl font-semibold tracking-tight">
          <span aria-hidden>🏀</span> NBA Scout Pro
        </h1>
        <p className="text-sm text-slate-400">
          Head-to-head player comparison from the gold layer: per-100 percentiles, shot charts and archetypes.
        </p>
      </header>
      <Suspense fallback={<DashboardSkeleton />}>
        <Dashboard searchParams={searchParams} />
      </Suspense>
    </main>
  );
}
