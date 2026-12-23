import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import DashboardSkeleton from "@/components/DashboardSkeleton";
import Header from "@/components/Header";
import ModelsDashboard from "@/components/models/ModelsDashboard";
import { modelsTabEnabled } from "@/lib/mlflow";

export const metadata: Metadata = {
  title: "Models · NBA Scout Pro",
  description: "How the pipeline's models have changed over time, from the local MLflow store.",
  robots: { index: false },
};

export default function ModelsPage() {
  if (!modelsTabEnabled()) notFound();
  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <Header subtitle="Models: how the archetype and true-impact models have changed across pipeline runs (local MLflow store)." />
      <Suspense fallback={<DashboardSkeleton />}>
        <ModelsDashboard />
      </Suspense>
    </main>
  );
}
