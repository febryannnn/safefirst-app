import { CheckCircle2, HelpCircle, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { AreaCode, PPEName, TimelineEvent, WorkerStatus } from "@/lib/types";

export const PPE_LABEL: Record<PPEName, string> = {
  helmet: "Helmet", vest: "Vest", gloves: "Gloves", goggles: "Goggles",
};

export const AREA_LABEL: Record<AreaCode, string> = {
  S1: "General area", S2: "Work at height", S3: "Heavy equipment", S4: "Cutting / hot work",
};

/** Timeline text. PPE events look like "vest_missing"; VLM events carry a rule id such as "#19". */
export function eventLabel(e: Pick<TimelineEvent, "event" | "source">, rules?: Record<string, string>): string {
  if (e.source === "vlm" || e.event.startsWith("#")) return `Rule ${e.event}${rules?.[e.event] ? `: ${rules[e.event]}` : ""}`;
  const [ppe] = e.event.split("_missing");
  return `${PPE_LABEL[ppe as PPEName] ?? ppe} not detected`;
}

export const STATUS = {
  patuh: { label: "Compliant", icon: CheckCircle2, cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  tidak_patuh: { label: "Non-compliant", icon: XCircle, cls: "bg-red-50 text-red-700 border-red-200" },
  tidak_pasti: { label: "Uncertain", icon: HelpCircle, cls: "bg-amber-50 text-amber-700 border-amber-200" },
} as const;

// Color + icon + text (never color alone).
export function StatusBadge({ status }: { status: WorkerStatus }) {
  const s = STATUS[status];
  return (
    <Badge variant="outline" className={`gap-1 ${s.cls}`}>
      <s.icon className="size-3.5" /> {s.label}
    </Badge>
  );
}

export function PpeCell({ value }: { value: boolean | null }) {
  if (value === null) return <span className="text-muted-foreground" title="Not selected / not evaluated">—</span>;
  return value ? (
    <span className="inline-flex items-center gap-1 text-emerald-700"><CheckCircle2 className="size-4" /> Present</span>
  ) : (
    <span className="inline-flex items-center gap-1 text-red-700"><XCircle className="size-4" /> Missing</span>
  );
}
