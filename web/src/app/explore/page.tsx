import type { Metadata } from "next";
import { Suspense } from "react";
import DashboardSkeleton from "@/components/DashboardSkeleton";
import ExploreDashboard from "@/components/explore/ExploreDashboard";
import Header from "@/components/Header";

export const metadata: Metadata = {
  title: "Metrics Explorer · NBA Scout Pro",
  description: "Rank and filter NBA players by any metric, or compare teams and playing styles.",
};

export default function ExplorePage({ searchParams }: PageProps<"/explore">) {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <Header subtitle="Rank and filter players by any metric, or compare teams and archetypes." />
      <Suspense fallback={<DashboardSkeleton />}>
        <ExploreDashboard searchParams={searchParams} />
      </Suspense>
    </main>
  );
}
