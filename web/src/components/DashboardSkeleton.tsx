export default function DashboardSkeleton() {
  return (
    <div className="animate-pulse space-y-6" aria-busy="true" aria-label="Loading dashboard">
      <div className="h-16 rounded-2xl bg-slate-900" />
      <div className="h-40 rounded-2xl bg-slate-900" />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="h-96 rounded-2xl bg-slate-900" />
        <div className="h-96 rounded-2xl bg-slate-900" />
      </div>
    </div>
  );
}
