import type { Metadata } from "next";
import { Suspense } from "react";
import DashboardSkeleton from "@/components/DashboardSkeleton";
import Header from "@/components/Header";
import ImpactDashboard from "@/components/impact/ImpactDashboard";

export const metadata: Metadata = {
  title: "True Impact · NBA Scout Pro",
  description: "Causal player impact with propensity score matching and double machine learning.",
};

export default function ImpactPage({ searchParams }: PageProps<"/impact">) {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <Header subtitle="True Impact: what a player is worth to his team's margin once his supporting cast is accounted for." />
      <Suspense fallback={<DashboardSkeleton />}>
        <ImpactDashboard searchParams={searchParams} />
      </Suspense>
    </main>
  );
}
