export default function Card({ title, subtitle, children, className = "" }: {
  title?: string;
  subtitle?: string;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-2xl border border-slate-800 bg-slate-900/60 p-5 ${className}`}>
      {title && <h2 className="text-base font-semibold text-slate-100">{title}</h2>}
      {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
      {children && <div className={title ? "mt-4" : ""}>{children}</div>}
    </section>
  );
}
