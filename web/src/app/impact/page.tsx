import type { Metadata } from "next";
import { Suspense } from "react";
import DashboardSkeleton from "@/components/DashboardSkeleton";
import Header from "@/components/Header";
import ImpactDashboard from "@/components/impact/ImpactDashboard";

export const metadata: Metadata = {
  title: "Estimated Impact · NBA Scout Pro",
  description: "Estimated player impact on team margin, adjusted for teammates and opponents (network adjusted plus-minus).",
};

export default function ImpactPage({ searchParams }: PageProps<"/impact">) {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <Header subtitle="Estimated Impact: how a player's team fares with him on court, adjusted for teammates and opponents." />
      <Suspense fallback={<DashboardSkeleton />}>
        <ImpactDashboard searchParams={searchParams} />
      </Suspense>
    </main>
  );
}
