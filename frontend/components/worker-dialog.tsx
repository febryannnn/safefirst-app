"use client";

import { CheckCircle2, Clock, XCircle } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { mediaUrl } from "@/lib/api";
import type { DetectionResult, PPEName, Worker } from "@/lib/types";
import { PPE_LABEL, StatusBadge } from "./status";

const fmtT = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

const VERDICT: Record<Worker["status"], string> = {
  patuh: "All selected PPE is present.",
  tidak_patuh: "Violation: the PPE below was not detected.",
  tidak_pasti: "Not enough evidence for a verdict: the person is too small, cut off, or tracked too briefly.",
};

export function WorkerDialog({
  r, worker, onClose, onSeek,
}: { r: DetectionResult; worker: Worker | null; onClose: () => void; onSeek: (t: number) => void }) {
  const isVideo = r.media.type === "video";
  const events = worker ? r.timeline.filter((e) => e.worker_id === worker.worker_id) : [];
  const checked = (Object.keys(PPE_LABEL) as PPEName[]).filter((p) => r.required_ppe.includes(p));

  return (
    <Dialog open={!!worker} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        {worker && (
          <>
            <DialogHeader>
              <DialogTitle className="flex items-center gap-3 text-2xl">Worker {worker.worker_id} <StatusBadge status={worker.status} /></DialogTitle>
              <DialogDescription>{VERDICT[worker.status]}</DialogDescription>
            </DialogHeader>

            <div className="grid gap-6 sm:grid-cols-[minmax(0,220px)_1fr]">
              <div className="overflow-hidden rounded-2xl bg-muted ring-1 ring-foreground/10">
                {worker.crop_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={mediaUrl(worker.crop_url)} alt={`Worker ${worker.worker_id}, cropped from the footage`} className="h-full max-h-80 w-full object-contain" />
                ) : (
                  <div className="grid aspect-[3/4] place-items-center p-4 text-center text-sm text-muted-foreground">No cropped photo available</div>
                )}
              </div>

              <div className="space-y-5">
                <div>
                  <p className="mb-2 text-sm font-medium">What was checked</p>
                  <ul className="space-y-2 text-sm">
                    {checked.map((p) => {
                      const ok = worker.ppe[p];
                      return (
                        <li key={p} className="flex items-center gap-2">
                          {ok ? <CheckCircle2 className="size-4 text-emerald-600" /> : <XCircle className="size-4 text-red-600" />}
                          <span>{PPE_LABEL[p]}</span>
                          <span className={ok ? "text-emerald-700" : "text-red-700"}>{ok ? "Present" : "Not detected"}</span>
                        </li>
                      );
                    })}
                  </ul>
                </div>

                {worker.missing.length > 0 && (
                  <div className="rounded-xl bg-red-50 p-3 text-sm text-red-800 ring-1 ring-red-200">
                    <p className="font-medium">Violations ({worker.missing.length})</p>
                    <p className="mt-0.5">Missing: {worker.missing.map((p) => PPE_LABEL[p]).join(", ")}.</p>
                  </div>
                )}

                {isVideo && (
                  <p className="text-sm text-muted-foreground">
                    On screen from {fmtT(worker.first_frame / (r.media.fps ?? 25))} to {fmtT(worker.last_frame / (r.media.fps ?? 25))}.
                  </p>
                )}
              </div>
            </div>

            {isVideo && events.length > 0 && (
              <div>
                <p className="mb-2 text-sm font-medium">Violation moments</p>
                <ul className="grid gap-3 sm:grid-cols-2">
                  {events.map((e, i) => (
                    <li key={i}>
                      <button
                        className="flex w-full items-center gap-3 rounded-xl p-2 text-left text-sm ring-1 ring-foreground/10 transition-colors hover:bg-muted"
                        onClick={() => { onSeek(e.t); onClose(); }}
                      >
                        {e.crop_url && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img src={mediaUrl(e.crop_url)} alt="" className="h-16 w-12 rounded-lg bg-muted object-cover" />
                        )}
                        <span>
                          <span className="flex items-center gap-1 text-muted-foreground"><Clock className="size-3.5" /> {fmtT(e.t)}</span>
                          <span className="text-red-700">{PPE_LABEL[e.event.split("_missing")[0] as PPEName] ?? e.event} not detected</span>
                          <span className="block text-xs text-muted-foreground">Jump to this moment</span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
