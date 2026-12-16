import { cn } from "@/lib/utils";

// Jendela aplikasi gelap untuk menampilkan UI asli sebagai HTML (bukan gambar).
export function AppFrame({ title, children, className }: { title: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("overflow-hidden rounded-2xl border border-white/10 bg-[#141518] text-white shadow-2xl", className)}>
      <div className="flex items-center gap-2 border-b border-white/10 px-4 py-3">
        <span className="size-2.5 rounded-full bg-white/15" /><span className="size-2.5 rounded-full bg-white/15" /><span className="size-2.5 rounded-full bg-white/15" />
        <span className="ml-2 text-xs text-white/55">{title}</span>
      </div>
      {children}
    </div>
  );
}

const TONE = {
  patuh: "bg-emerald-500/15 text-emerald-300",
  tidak_patuh: "bg-red-500/15 text-red-300",
  tidak_pasti: "bg-amber-500/15 text-amber-300",
} as const;
const LABEL = { patuh: "Compliant", tidak_patuh: "Non-compliant", tidak_pasti: "Uncertain" } as const;

export function DarkStatus({ s }: { s: keyof typeof TONE }) {
  return <span className={cn("rounded-full px-2.5 py-1 text-xs font-medium", TONE[s])}>{LABEL[s]}</span>;
}
