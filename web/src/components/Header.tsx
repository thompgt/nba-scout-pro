import Nav from "./Nav";

export default function Header({ subtitle }: { subtitle: string }) {
  return (
    <header className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex flex-col gap-1">
        <h1 className="text-3xl font-semibold tracking-tight">
          <span aria-hidden>🏀</span> NBA Scout Pro
        </h1>
        <p className="text-sm text-slate-400">{subtitle}</p>
      </div>
      <Nav />
    </header>
  );
}
